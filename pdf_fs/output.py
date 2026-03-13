"""CSV / Excel 出力"""

from __future__ import annotations

import csv
import os
from typing import Optional

import pandas as pd

from .table_extractor import FinancialTable


def _table_to_df(table: FinancialTable) -> pd.DataFrame:
    """FinancialTable → DataFrame"""
    rows_data = []
    for row in table.rows:
        indent = "　" * row.depth
        entry = {"勘定科目": indent + row.label}
        for p in table.period_labels:
            v = row.values.get(p)
            entry[f"{p}({table.unit})"] = v
        rows_data.append(entry)
    return pd.DataFrame(rows_data)


def write_excel(
    tables: list[FinancialTable],
    output_path: str,
) -> str:
    """
    財務三表をExcelに出力（シート = BS / PL / CF）。
    """
    if not tables:
        raise ValueError("出力するテーブルがありません")

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        for table in tables:
            df = _table_to_df(table)
            sheet_name = table.title[:31]  # Excel 31文字制限
            df.to_excel(writer, sheet_name=sheet_name, index=False)

    return output_path


def write_csv(
    tables: list[FinancialTable],
    output_path: str,
) -> str:
    """
    財務三表を1つのCSVに出力（後方互換）。
    """
    if not tables:
        raise ValueError("出力するテーブルがありません")

    period_labels = tables[0].period_labels

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)

        unit = tables[0].unit
        header = ["勘定科目"]
        header.extend([f"{p}({unit})" for p in period_labels])
        writer.writerow(header)

        for i, table in enumerate(tables):
            if i > 0:
                writer.writerow([""])

            title_row = [f"【{table.title}】"]
            title_row.extend([""] * len(period_labels))
            writer.writerow(title_row)

            for row in table.rows:
                indent = "　" * row.depth
                label = indent + row.label

                values = []
                for p in period_labels:
                    v = row.values.get(p)
                    if v is not None:
                        values.append(v)
                    else:
                        values.append("")

                writer.writerow([label] + values)

    return output_path


def print_preview(
    tables: list[FinancialTable],
    max_rows: int = 60,
) -> None:
    """コンソールにプレビュー表示"""
    if not tables:
        return

    period_labels = tables[0].period_labels

    # ヘッダー
    header = f"{'勘定科目':50s}"
    for p in period_labels:
        header += f" {p:>14s}"
    print(header)
    print("─" * (50 + 15 * len(period_labels)))

    row_count = 0
    for table in tables:
        if row_count > 0:
            print()
        print(f"【{table.title}】")
        row_count += 1

        for row in table.rows:
            if row_count >= max_rows:
                print(f"  ... (残り省略)")
                return

            indent = "  " * row.depth
            label = indent + row.label

            if not label.strip():
                continue

            line = f"{label:50s}"
            for p in period_labels:
                v = row.values.get(p)
                if v is not None:
                    line += f" {v:>13,}"
                else:
                    line += " " * 14
            print(line)
            row_count += 1
