"""CSV出力"""

import csv
import os
from typing import Optional

from .merger import OutputRow


def write_csv(
    rows: list[OutputRow],
    period_labels: list[str],
    output_path: str,
) -> str:
    """
    階層構造付き財務三表CSVを出力。

    rows: OutputRowのリスト
    period_labels: 年度ラベルリスト（古い順）
    output_path: 出力ファイルパス
    """
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)

        # ヘッダー
        header = ["階層", "勘定科目", "要素ID"]
        header.extend([f"{label}(百万円)" for label in period_labels])
        writer.writerow(header)

        for row in rows:
            indent = "　" * row.depth  # 全角スペースでインデント
            label = indent + row.label_ja

            values = []
            for period in period_labels:
                v = row.values.get(period)
                if v is not None:
                    values.append(v)
                else:
                    values.append("")

            writer.writerow([row.depth, label, row.element_id] + values)

    return output_path


def print_preview(
    rows: list[OutputRow],
    period_labels: list[str],
    max_periods: int = 5,
) -> None:
    """コンソールにプレビュー表示"""
    # 表示する期間を制限
    display_periods = period_labels[-max_periods:]

    # ヘッダー
    header_label = f"{'勘定科目':50s}"
    for p in display_periods:
        header_label += f" {p:>14s}"
    print(header_label)
    print("─" * (50 + 15 * len(display_periods)))

    for row in rows:
        indent = "  " * row.depth
        label = indent + row.label_ja

        if not label.strip():
            print()
            continue

        line = f"{label:50s}"
        for p in display_periods:
            v = row.values.get(p)
            if v is not None:
                line += f" {v:>13,}"
            else:
                line += " " * 14
        print(line)
