"""EDINET type=5 CSVデータ解析"""

import csv
import glob
import os
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class FinancialData:
    """1つの有報から抽出された財務データ"""
    # element_id → {period: value}  (period = '当期末'/'当期'/'前期末'/'前期' etc.)
    values: dict[str, dict[str, Optional[int]]] = field(default_factory=dict)
    # element_id → 日本語ラベル
    labels: dict[str, str] = field(default_factory=dict)


def find_main_csv(csv_dir: str) -> str:
    """展開済みCSVディレクトリから有報本体のCSVファイルを見つける"""
    # jpcrp030000-asr-*.csv が有報本体
    patterns = [
        os.path.join(csv_dir, "**", "jpcrp030000-asr-*.csv"),
        os.path.join(csv_dir, "**", "jpcrp*.csv"),
    ]
    for pattern in patterns:
        matches = glob.glob(pattern, recursive=True)
        if matches:
            return matches[0]
    raise FileNotFoundError(f"有報CSVが見つかりません: {csv_dir}")


def parse_csv(csv_dir: str) -> FinancialData:
    """
    type=5 CSVを解析し、連結財務データを抽出する。

    返却:
        FinancialData: 要素ID→数値、要素ID→日本語ラベルの辞書
    """
    csv_path = find_main_csv(csv_dir)
    data = FinancialData()

    with open(csv_path, "r", encoding="utf-16") as f:
        reader = csv.reader(f, delimiter="\t")
        headers = next(reader)

        for row in reader:
            if len(row) < 9:
                continue

            element_id = row[0]  # e.g., jppfs_cor:CashAndDeposits
            label = row[1]       # e.g., 現金及び預金
            period = row[3]      # e.g., 当期末, 前期末, 当期, 前期
            scope = row[4]       # 連結 or 個別 or その他
            unit = row[7]        # 円 or 株 etc.
            value = row[8]       # 数値

            # 連結データのみ
            if scope != "連結":
                continue

            # ラベル登録（上書き可、最新が残る）
            if element_id and label:
                data.labels[element_id] = label

            # 数値データ（円単位のもののみ）
            if unit != "円":
                continue

            if element_id not in data.values:
                data.values[element_id] = {}

            try:
                data.values[element_id][period] = int(value)
            except (ValueError, TypeError):
                # "－" や空値
                data.values[element_id][period] = None

    return data


def get_current_value(values: dict[str, Optional[int]]) -> Optional[int]:
    """当期の値を優先的に取得"""
    for key in ["当期末", "当期"]:
        if key in values and values[key] is not None:
            return values[key]
    return None


def get_previous_value(values: dict[str, Optional[int]]) -> Optional[int]:
    """前期の値を優先的に取得"""
    for key in ["前期末", "前期"]:
        if key in values and values[key] is not None:
            return values[key]
    return None
