"""PDFテーブルからの数値抽出と正規化"""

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

    精度向上のための工夫:
    1. △ / ▲ / () をマイナス値として正規化
    2. ※注釈番号を除去
    3. − / ー / ─ をNone（データなし）として処理
    4. カンマ区切り数値を正確にパース
    5. セクション見出しと合計行を識別
    """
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

            # ヘッダー解析
            for row in table:
                if row and any("単位" in (c or "") for c in row):
                    unit = _extract_unit(row)
                    continue
                if row and any("連結会計年度" in (c or "") or "事業年度" in (c or "") for c in row):
                    period_labels, period_dates = _parse_period_header(row)
                    continue

                # データ行
                all_table_rows.append(row)

    if not all_table_rows or not period_labels:
        return None

    # 行をパース
    rows = []
    for raw_row in all_table_rows:
        parsed = _parse_data_row(raw_row, period_labels, unit)
        if parsed:
            rows.append(parsed)

    title = {
        "bs": "連結貸借対照表",
        "pl": "連結損益計算書",
        "ci": "連結包括利益計算書",
        "cf": "連結キャッシュ・フロー計算書",
    }.get(statement_type, statement_type)

    return FinancialTable(
        title=title,
        period_labels=period_labels,
        period_dates=period_dates,
        unit=unit,
        rows=rows,
    )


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
