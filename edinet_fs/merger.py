"""複数年度の財務データをマージし、階層構造付きの統合データを生成"""

from dataclasses import dataclass, field
from typing import Optional

from .csv_parser import FinancialData, get_current_value
from .xbrl_parser import HierarchyNode


@dataclass
class OutputRow:
    """出力CSVの1行"""
    depth: int
    label_ja: str
    element_id: str
    is_abstract: bool
    # 年度ラベル → 値（百万円）
    values: dict[str, Optional[int]] = field(default_factory=dict)


def merge_single_year(
    hierarchy: dict[str, list[HierarchyNode]],
    data: FinancialData,
    period_label: str,
) -> list[OutputRow]:
    """
    1つの年度の階層構造と数値データを結合。

    hierarchy: {"bs": [...], "pl": [...], "cf": [...]}
    data: CSVから解析した財務データ
    period_label: 年度ラベル (e.g., "2024/11")
    """
    rows: list[OutputRow] = []

    statement_titles = {
        "bs": "連結貸借対照表",
        "pl": "連結損益計算書",
        "cf": "連結キャッシュ・フロー計算書",
    }

    for stmt_key in ["bs", "pl", "cf"]:
        nodes = hierarchy.get(stmt_key, [])
        if not nodes:
            continue

        # セクションヘッダー
        if rows:
            rows.append(OutputRow(depth=0, label_ja="", element_id="", is_abstract=True))

        title = statement_titles[stmt_key]
        rows.append(OutputRow(
            depth=0,
            label_ja=f"【{title}】",
            element_id="",
            is_abstract=True,
            values={period_label: None},
        ))

        for node in nodes:
            csv_id = node.csv_element_id
            label = node.label_ja

            # CSVからラベルを上書き（CSVのラベルの方が正確）
            if csv_id in data.labels:
                label = data.labels[csv_id]

            value = None
            if not node.is_abstract and csv_id in data.values:
                raw = get_current_value(data.values[csv_id])
                if raw is not None:
                    value = raw // 1_000_000  # 百万円

            row = OutputRow(
                depth=node.depth,
                label_ja=label,
                element_id=csv_id if not node.is_abstract else "",
                is_abstract=node.is_abstract,
                values={period_label: value},
            )
            rows.append(row)

    return rows


def merge_multiple_years(
    hierarchy: dict[str, list[HierarchyNode]],
    yearly_data: list[tuple[str, FinancialData]],
) -> list[OutputRow]:
    """
    複数年度のデータをマージ。

    hierarchy: 最新年度の階層構造を使用
    yearly_data: [(period_label, FinancialData), ...] 古い順
    """
    if not yearly_data:
        return []

    # 最新年度の階層構造を基本にする
    latest_label, latest_data = yearly_data[-1]

    # まず最新年度で行構造を確定
    rows = merge_single_year(hierarchy, latest_data, latest_label)

    # 他の年度のデータを追加
    for period_label, data in yearly_data[:-1]:
        for row in rows:
            if row.is_abstract or not row.element_id:
                row.values[period_label] = None
                continue

            csv_id = row.element_id
            if csv_id in data.values:
                raw = get_current_value(data.values[csv_id])
                if raw is not None:
                    row.values[period_label] = raw // 1_000_000
                else:
                    row.values[period_label] = None
            else:
                row.values[period_label] = None

    return rows
