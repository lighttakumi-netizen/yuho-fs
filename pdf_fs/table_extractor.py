"""PDFテーブルからの数値抽出と正規化"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

import pdfplumber


@dataclass
class FinancialRow:
    """1行の財務データ"""
    label: str
    values: dict[str, Optional[int]]  # period_label → 百万円
    depth: int = 0  # インデント深度
    is_header: bool = False  # セクション見出し
    is_total: bool = False  # 合計行


@dataclass
class FinancialTable:
    """1つの財務諸表"""
    title: str
    period_labels: list[str]  # ["前連結会計年度...", "当連結会計年度..."]
    period_dates: list[str]  # ["2023年11月30日", "2024年11月30日"]
    unit: str  # "百万円" or "千円"
    rows: list[FinancialRow] = field(default_factory=list)


def extract_financial_tables(
    pdf: pdfplumber.PDF,
    page_indices: list[int],
    statement_type: str,  # "bs", "pl", "cf"
) -> Optional[FinancialTable]:
    """
    指定ページからテーブルを抽出し、FinancialTable として返す。

    2段階戦略:
    1. pdfplumber のテーブル抽出を試行（日本基準でうまくいく）
    2. 抽出結果が少ない場合、テキストベース解析にフォールバック（IFRS対応）
    """
    # まず pdfplumber テーブル抽出を試行
    result = _extract_via_tables(pdf, page_indices, statement_type)

    # 行数が少なすぎる場合はテキストベースにフォールバック
    if result is None or len(result.rows) < 5:
        text_result = _extract_via_text(pdf, page_indices, statement_type)
        if text_result and len(text_result.rows) > (len(result.rows) if result else 0):
            return text_result

    return result


def _extract_via_tables(
    pdf: pdfplumber.PDF,
    page_indices: list[int],
    statement_type: str,
) -> Optional[FinancialTable]:
    """pdfplumber テーブル抽出（日本基準向け）"""
    all_table_rows = []
    unit = "百万円"
    period_labels = []
    period_dates = []

    for page_idx in page_indices:
        page = pdf.pages[page_idx]
        tables = page.extract_tables()

        for table in tables:
            if not table or len(table) < 2:
                continue

            for row in table:
                if row and any("単位" in (c or "") for c in row):
                    unit = _extract_unit(row)
                    continue
                if row and any("連結会計年度" in (c or "") or "事業年度" in (c or "") for c in row):
                    period_labels, period_dates = _parse_period_header(row)
                    continue

                all_table_rows.append(row)

    if not all_table_rows or not period_labels:
        return None

    rows = []
    for raw_row in all_table_rows:
        parsed = _parse_data_row(raw_row, period_labels, unit)
        if parsed:
            rows.append(parsed)

    title = _statement_title(statement_type)

    return FinancialTable(
        title=title,
        period_labels=period_labels,
        period_dates=period_dates,
        unit=unit,
        rows=rows,
    )


def _normalize_digits(text: str) -> str:
    """全角数字→半角数字に変換"""
    trans = str.maketrans("０１２３４５６７８９", "0123456789")
    return text.translate(trans)


def _extract_via_text(
    pdf: pdfplumber.PDF,
    page_indices: list[int],
    statement_type: str,
) -> Optional[FinancialTable]:
    """
    テキストベース解析（IFRS等、テーブル抽出が失敗する場合のフォールバック）。

    行パターン: "勘定科目名 [注記番号...] 前期値 当期値"
    注記番号は単独の数字(1-2桁)がスペース区切りで並ぶ。
    値はカンマ区切り数値 or △付き数値。
    """
    unit = "百万円"
    period_labels = []
    period_dates = []
    rows = []

    # 数値パターン: カンマ区切り数値（△付きも含む）
    NUM_PAT = r"[△▲]?\d{1,3}(?:,\d{3})*"
    # 行末の2値パターン: "前期値 当期値"
    TWO_VALUES_PAT = re.compile(
        rf"({NUM_PAT})\s+({NUM_PAT})\s*$"
    )
    # 行末の1値パターン（CF等で1期分しかない行対応）
    ONE_VALUE_PAT = re.compile(
        rf"({NUM_PAT})\s*$"
    )
    # ヘッダー・スキップパターン
    SKIP_PAT = re.compile(
        r"^(EDINET|有価証券報告書|.*株式会社|[\d/]+$)"
    )
    # 丸数字見出し（①【連結財政状態計算書】等）は財務諸表タイトルとしてスキップ
    SECTION_TITLE_PAT = re.compile(
        r"^[①②③④⑤]?\s*【.*】"
    )

    # まず全ページのテキストを結合して期間ヘッダーを先に検出
    all_lines = []
    for page_idx in page_indices:
        page = pdf.pages[page_idx]
        text = _normalize_digits(page.extract_text() or "")
        all_lines.extend(text.split("\n"))

    # --- Phase 1: 期間ラベル検出 ---
    for i, line in enumerate(all_lines):
        line_s = line.strip()

        # 単位検出
        if "単位" in line_s:
            if "千円" in line_s:
                unit = "千円"
            continue

        # 期間ヘッダー行を検出
        if "連結会計年度" in line_s or "事業年度" in line_s:
            # ヘッダー周辺のテキストを集約（最大5行先まで）
            header_block = line_s
            for j in range(i + 1, min(i + 5, len(all_lines))):
                next_line = all_lines[j].strip()
                # データ行に到達したら終了
                if re.search(r"\d{1,3}(?:,\d{3})+", next_line) and "年" not in next_line:
                    break
                header_block += " " + next_line

            # PL/CF: 「自...至...」パターンがある場合は「至」の日付を使用
            ato_dates = re.findall(r"至\s*(\d{4})年\s*(\d{1,2})月", header_block)
            if ato_dates:
                for y, m in ato_dates:
                    label = f"{y}/{m}"
                    if label not in period_labels:
                        period_labels.append(label)
                        period_dates.append(label)
                continue

            # BS: 時点の日付（「自至」がない）
            dates = re.findall(r"[(（]?\s*(\d{4})年\s*(\d{1,2})月", header_block)
            if dates:
                for y, m in dates:
                    label = f"{y}/{m}"
                    if label not in period_labels:
                        period_labels.append(label)
                        period_dates.append(label)
            continue

    # --- Phase 2: データ行解析 ---
    for line in all_lines:
        line_s = line.strip()
        if not line_s:
            continue

        # スキップ行
        if SKIP_PAT.match(line_s):
            continue
        if SECTION_TITLE_PAT.match(line_s):
            continue
        # 「数字 【...】」パターン（"1 【連結財務諸表等】"等）
        if re.match(r"^\d+\s*【", line_s):
            continue
        if "単位" in line_s:
            continue
        if "連結会計年度" in line_s or "事業年度" in line_s:
            continue
        # 注記番号ヘッダー行
        if line_s == "注記番号" or line_s.startswith("注記番号"):
            continue
        # ページ番号行
        if re.match(r"^\d+/\d+$", line_s):
            continue
        # 注記番号のみの行（数字とスペースだけ）
        if re.match(r"^[\d\s]+$", line_s) and len(line_s) < 20:
            continue
        # 日付行（期間ヘッダーの続き）— 「自/至 YYYY年」パターン
        if re.match(r"^[(（]?\s*(自|至)\s*\d{4}年", line_s):
            continue
        if re.match(r"^至\s*\d{4}年", line_s):
            continue
        # 括弧付き日付行 "(2023年3月31日)"
        if re.match(r"^[(（]\d{4}年", line_s):
            continue
        # 「１株当たり」等の参考情報行はスキップ
        if "1株当たり" in line_s:
            continue
        # EPS関連行（改行で分割された「1株当たり当期利益（円）」等）
        if re.match(r"^(基本的|希薄化後)?.*当期利益\s*[(（]円[)）]", line_s):
            continue
        # 「連結財務諸表」等のメタ行
        if re.match(r"^[(（]\d+[)）]\s*【", line_s):
            continue

        # 値を持つ行の解析
        m = TWO_VALUES_PAT.search(line_s)
        if m:
            val1_str = m.group(1)
            val2_str = m.group(2)
            label_part = line_s[:m.start()].strip()

            # ラベルから注記番号を除去
            label = _strip_note_numbers(label_part)
            if not label:
                continue

            depth = _estimate_depth_from_label(label)
            is_total = _is_total_row(label)

            values = {}
            if len(period_labels) >= 2:
                values[period_labels[0]] = _parse_number(val1_str, unit)
                values[period_labels[1]] = _parse_number(val2_str, unit)
            elif len(period_labels) == 1:
                values[period_labels[0]] = _parse_number(val2_str, unit)

            rows.append(FinancialRow(
                label=label,
                values=values,
                depth=depth,
                is_header=False,
                is_total=is_total,
            ))
        else:
            # 値がない行 = セクション見出し
            label = line_s.strip()
            # 注記番号のみの行を除外
            if re.match(r"^[\d\s]+$", label):
                continue
            # 短すぎる行を除外
            if not label or len(label) <= 1:
                continue
            # 「連結」「(1)」等のメタ行を除外
            if re.match(r"^[(（]\d+[)）]", label):
                continue

            depth = _estimate_depth_from_label(label)
            rows.append(FinancialRow(
                label=label,
                values={p: None for p in period_labels},
                depth=depth,
                is_header=True,
                is_total=False,
            ))

    if not rows or not period_labels:
        return None

    title = _statement_title(statement_type)

    return FinancialTable(
        title=title,
        period_labels=period_labels,
        period_dates=period_dates,
        unit=unit,
        rows=rows,
    )


def _strip_note_numbers(text: str) -> str:
    """ラベル末尾の注記番号（1-2桁の数字の並び）を除去"""
    # 末尾から連続する数字+スペースを除去: "現金及び現金同等物 8 32" → "現金及び現金同等物"
    text = re.sub(r"(\s+\d{1,2})+\s*$", "", text).strip()
    return text


def _estimate_depth_from_label(label: str) -> int:
    """IFRS対応: ラベルからインデント深度を推定"""
    clean = label.strip()

    # 大分類（depth=0）
    top_sections = ["資産", "負債及び資本", "負債", "資本"]
    if clean in top_sections:
        return 0

    # 中分類（depth=1）
    mid_sections = [
        "流動資産", "非流動資産", "流動負債", "非流動負債",
        "営業活動によるキャッシュ・フロー",
        "投資活動によるキャッシュ・フロー",
        "財務活動によるキャッシュ・フロー",
    ]
    if clean in mid_sections:
        return 1

    # 合計行
    if "合計" in clean:
        if any(k in clean for k in ["資産合計", "負債合計", "資本合計", "負債及び資本合計"]):
            return 0
        if any(k in clean for k in ["流動資産合計", "非流動資産合計", "流動負債合計", "非流動負債合計"]):
            return 1
        return 1

    # それ以外は detail（depth=2）
    return 2


def _statement_title(statement_type: str) -> str:
    """statement_type → 日本語タイトル"""
    return {
        "bs": "連結貸借対照表",
        "pl": "連結損益計算書",
        "ci": "連結包括利益計算書",
        "cf": "連結キャッシュ・フロー計算書",
    }.get(statement_type, statement_type)


def _extract_unit(row: list) -> str:
    """単位行から単位を抽出"""
    text = " ".join(c or "" for c in row)
    if "千円" in text:
        return "千円"
    return "百万円"


def _parse_period_header(row: list) -> tuple[list[str], list[str]]:
    """期間ヘッダーを解析"""
    labels = []
    dates = []

    for cell in row:
        if not cell:
            continue
        cell = cell.strip()
        if not cell:
            continue

        # "前連結会計年度\n(2023年11月30日)" (BS: 時点)
        # "前連結会計年度\n(自 2022年12月１日\n至 2023年11月30日)" (PL/CF: 期間)
        if "連結会計年度" in cell or "事業年度" in cell:
            # 全ての日付を抽出し、最後の日付（＝末日）を使用
            all_dates = re.findall(r"(\d{4})年(\d{1,2})月", cell)
            if all_dates:
                # 最後の日付を使う（BSは1つ、PL/CFは2つ目=期末日）
                y, m = all_dates[-1]
                date_str = f"{y}/{m}"
                dates.append(date_str)
                labels.append(date_str)
            else:
                # 日付が見つからない場合
                first_line = cell.split("\n")[0].strip()
                labels.append(first_line)
                dates.append(first_line)

    return labels, dates


def _parse_data_row(
    row: list,
    period_labels: list[str],
    unit: str,
) -> Optional[FinancialRow]:
    """1行のデータをパースする"""
    if not row or not row[0]:
        return None

    label = row[0].strip()
    if not label:
        return None

    # 空行スキップ
    if all(not (c or "").strip() for c in row):
        return None

    # インデント深度を推定
    depth = _estimate_depth(label, row)

    # セクション見出し判定
    is_header = _is_section_header(label, row)

    # 合計行判定
    is_total = _is_total_row(label)

    # 数値パース
    values = {}
    value_cells = row[1:]

    for i, period in enumerate(period_labels):
        if i < len(value_cells):
            cell = value_cells[i]
            values[period] = _parse_number(cell, unit)
        else:
            values[period] = None

    return FinancialRow(
        label=_clean_label(label),
        values=values,
        depth=depth,
        is_header=is_header,
        is_total=is_total,
    )


def _estimate_depth(label: str, row: list) -> int:
    """インデント深度を推定"""
    # pdfplumberではインデントがスペースで表現される
    stripped = label.lstrip()
    leading_spaces = len(label) - len(stripped)

    # 全角スペースもカウント
    leading_zenkaku = 0
    for c in label:
        if c == "　":
            leading_zenkaku += 1
        elif c == " ":
            continue
        else:
            break

    depth = leading_zenkaku + (leading_spaces // 2)

    # 合計行は親と同じ深度
    if "合計" in label:
        depth = max(0, depth)

    # セクション見出しは depth=0
    section_keywords = [
        "資産の部", "負債の部", "純資産の部",
        "流動資産", "固定資産", "流動負債", "固定負債",
        "株主資本", "有形固定資産", "無形固定資産",
        "投資その他の資産", "営業外収益", "営業外費用",
        "特別利益", "特別損失", "その他の包括利益累計額",
    ]
    clean = stripped.strip()
    if clean in section_keywords:
        if clean in ["資産の部", "負債の部", "純資産の部"]:
            depth = 0
        elif clean in ["流動資産", "固定資産", "流動負債", "固定負債",
                        "株主資本", "その他の包括利益累計額",
                        "営業外収益", "営業外費用", "特別利益", "特別損失"]:
            depth = 1
        elif clean in ["有形固定資産", "無形固定資産", "投資その他の資産"]:
            depth = 2

    return depth


def _is_section_header(label: str, row: list) -> bool:
    """セクション見出しかどうか"""
    clean = label.strip()
    # 値がすべて空の場合はセクション見出し
    value_cells = row[1:]
    all_empty = all(not (c or "").strip() for c in value_cells)
    if all_empty and clean:
        return True
    return False


def _is_total_row(label: str) -> bool:
    """合計行かどうか"""
    clean = label.strip()
    total_patterns = [
        "合計", "純資産合計", "負債合計", "資産合計",
        "負債純資産合計", "小計",
    ]
    return any(p in clean for p in total_patterns)


def _clean_label(label: str) -> str:
    """ラベルの不要な空白を除去（構造は保持）"""
    # 改行を除去
    label = label.replace("\n", "")
    # 前後の空白除去
    return label.strip()


def _parse_number(cell: Optional[str], unit: str) -> Optional[int]:
    """
    セル値を整数（百万円単位）にパース。

    精度向上のための処理:
    1. ※注釈番号の除去: "※１64,515" → 64515
    2. △▲マイナス: "△370" → -370
    3. ()マイナス: "(370)" → -370 (ない場合も想定)
    4. − ー ─ ― をNoneとして処理
    5. カンマ除去
    6. 全角数字→半角変換
    """
    if cell is None:
        return None

    cell = cell.strip()
    if not cell:
        return None

    # ダッシュ系 → データなし
    if cell in ("−", "ー", "─", "―", "-", "–", "—", "…", "※"):
        return None
    # ※だけの場合
    if re.match(r"^※[０-９\d]*$", cell):
        return None

    # ※注釈番号を除去
    # 注釈番号は全角数字(※１, ※２等)、実際の数値は半角
    # "※１64,515" → "64,515", "※３,※４102,636" → "102,636"
    cell = re.sub(r"※\s*[０-９]+[，,]?\s*", "", cell).strip()
    # 半角の※N（フォールバック: ※1 など）
    cell = re.sub(r"※\s*", "", cell).strip()
    # ※のみが残った場合
    if not cell or cell in ("−", "ー", "─", "―", "-"):
        return None

    # マイナス判定
    is_negative = False

    # △ / ▲ パターン
    if "△" in cell or "▲" in cell:
        is_negative = True
        cell = cell.replace("△", "").replace("▲", "").strip()

    # () パターン
    if cell.startswith("(") and cell.endswith(")"):
        is_negative = True
        cell = cell[1:-1].strip()

    # 全角数字→半角
    trans_table = str.maketrans("０１２３４５６７８９", "0123456789")
    cell = cell.translate(trans_table)

    # カンマ除去
    cell = cell.replace(",", "").replace("，", "")

    # 残りのスペース除去
    cell = cell.replace(" ", "").replace("　", "")

    # ダッシュ再チェック
    if cell in ("−", "ー", "─", "―", "-", "–", "—", ""):
        return None

    try:
        value = int(cell)
        if is_negative:
            value = -value

        # 単位変換: 千円の場合は百万円に変換
        if unit == "千円":
            value = value // 1000

        return value
    except ValueError:
        # 小数対応
        try:
            value = int(float(cell))
            if is_negative:
                value = -value
            if unit == "千円":
                value = value // 1000
            return value
        except ValueError:
            return None
