"""会計恒等式によるバリデーション"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .table_extractor import FinancialTable, FinancialRow


@dataclass
class ValidationResult:
    """バリデーション結果"""
    check_name: str
    passed: bool
    expected: Optional[int]
    actual: Optional[int]
    message: str
    rounding_diff: bool = False  # ±1の端数差かどうか


# 百万円表示の端数差許容値（百万円単位の四捨五入で±1のずれが発生しうる）
ROUNDING_TOLERANCE = 1


def _make_result(
    name: str,
    calc: int,
    expected: int,
    message: str,
) -> ValidationResult:
    """バリデーション結果を生成（±1端数差を自動判定）"""
    if calc == expected:
        return ValidationResult(
            check_name=name, passed=True,
            expected=expected, actual=calc,
            message=message,
        )
    elif abs(calc - expected) <= ROUNDING_TOLERANCE:
        return ValidationResult(
            check_name=name, passed=True,
            expected=expected, actual=calc,
            message=message,
            rounding_diff=True,
        )
    else:
        return ValidationResult(
            check_name=name, passed=False,
            expected=expected, actual=calc,
            message=message,
        )


def validate_bs(table: FinancialTable) -> list[ValidationResult]:
    """
    貸借対照表の整合性チェック:
    1. 資産合計 = 負債純資産合計
    2. 流動資産 + 固定資産 = 資産合計
    3. 流動負債 + 固定負債 = 負債合計
    4. 負債合計 + 純資産合計 = 負債純資産合計
    """
    results = []

    for period in table.period_labels:
        lookup = _build_lookup(table.rows, period)

        assets = lookup.get("資産合計")
        liab_eq = lookup.get("負債純資産合計")
        if assets is not None and liab_eq is not None:
            results.append(_make_result(
                f"[{period}] 資産合計 = 負債純資産合計",
                assets, liab_eq,
                f"資産合計={assets:,} vs 負債純資産合計={liab_eq:,}",
            ))

        ca = lookup.get("流動資産合計")
        nca = lookup.get("固定資産合計")
        total_a = lookup.get("資産合計")
        if ca is not None and nca is not None and total_a is not None:
            calc = ca + nca
            results.append(_make_result(
                f"[{period}] 流動資産 + 固定資産 = 資産合計",
                calc, total_a,
                f"流動{ca:,} + 固定{nca:,} = {calc:,} (期待: {total_a:,})",
            ))

        cl = lookup.get("流動負債合計")
        ncl = lookup.get("固定負債合計")
        total_l = lookup.get("負債合計")
        if cl is not None and ncl is not None and total_l is not None:
            calc = cl + ncl
            results.append(_make_result(
                f"[{period}] 流動負債 + 固定負債 = 負債合計",
                calc, total_l,
                f"流動負債{cl:,} + 固定負債{ncl:,} = {calc:,} (期待: {total_l:,})",
            ))

        total_l = lookup.get("負債合計")
        total_eq = lookup.get("純資産合計")
        if total_l is not None and total_eq is not None and liab_eq is not None:
            calc = total_l + total_eq
            results.append(_make_result(
                f"[{period}] 負債合計 + 純資産合計 = 負債純資産合計",
                calc, liab_eq,
                f"負債{total_l:,} + 純資産{total_eq:,} = {calc:,} (期待: {liab_eq:,})",
            ))

    return results


def validate_pl(table: FinancialTable) -> list[ValidationResult]:
    """
    損益計算書の整合性チェック:
    1. 売上高 - 売上原価 = 売上総利益
    2. 売上総利益 - 販売費及び一般管理費 = 営業利益
    3. 法人税等合計のチェック
    """
    results = []

    for period in table.period_labels:
        lookup = _build_lookup(table.rows, period)

        revenue = lookup.get("売上高")
        cogs = lookup.get("売上原価")
        gross = lookup.get("売上総利益")
        if revenue is not None and cogs is not None and gross is not None:
            # GAAP: 売上高 - 売上原価 = 売上総利益
            # IFRS: 売上収益 + 売上原価(△) = 売上総利益（原価がマイナス値）
            if cogs < 0:
                # IFRS: 原価がマイナスで記録されている
                calc = revenue + cogs
                results.append(_make_result(
                    f"[{period}] 売上収益 + 売上原価 = 売上総利益",
                    calc, gross,
                    f"売上{revenue:,} + 原価{cogs:,} = {calc:,} (期待: {gross:,})",
                ))
            else:
                # GAAP: 原価がプラスで記録されている
                calc = revenue - cogs
                results.append(_make_result(
                    f"[{period}] 売上高 - 売上原価 = 売上総利益",
                    calc, gross,
                    f"売上高{revenue:,} - 売上原価{cogs:,} = {calc:,} (期待: {gross:,})",
                ))

        sga = lookup.get("販売費及び一般管理費")
        op_income = lookup.get("営業利益")
        if gross is not None and sga is not None and op_income is not None:
            if sga < 0:
                # IFRS: 販管費がマイナスで記録 → 中間項目が多いため粗利チェックのみ
                pass
            else:
                # GAAP: 粗利 - 販管費 = 営業利益
                calc = gross - sga
                results.append(_make_result(
                    f"[{period}] 売上総利益 - 販管費 = 営業利益",
                    calc, op_income,
                    f"粗利{gross:,} - 販管費{sga:,} = {calc:,} (期待: {op_income:,})",
                ))

        tax = lookup.get("法人税、住民税及び事業税")
        deferred = lookup.get("法人税等調整額")
        total_tax = lookup.get("法人税等合計")
        if tax is not None and deferred is not None and total_tax is not None:
            calc = tax + deferred
            results.append(_make_result(
                f"[{period}] 法人税等合計チェック",
                calc, total_tax,
                f"法人税{tax:,} + 調整{deferred:,} = {calc:,} (期待: {total_tax:,})",
            ))

    return results


def validate_cf(table: FinancialTable) -> list[ValidationResult]:
    """
    キャッシュ・フロー計算書の整合性チェック:
    1. 営業CF + 投資CF + 財務CF + 換算差額 = CF増減額
    2. 期首残高 + 増減額 = 期末残高
    """
    results = []

    for period in table.period_labels:
        lookup = _build_lookup(table.rows, period)

        op_cf = lookup.get("営業活動によるキャッシュ・フロー")
        inv_cf = lookup.get("投資活動によるキャッシュ・フロー")
        fin_cf = lookup.get("財務活動によるキャッシュ・フロー")
        fx = lookup.get("現金及び現金同等物に係る換算差額")
        change = lookup.get("現金及び現金同等物の増減額（△は減少）")

        if all(v is not None for v in [op_cf, inv_cf, fin_cf, fx, change]):
            calc = op_cf + inv_cf + fin_cf + fx
            results.append(_make_result(
                f"[{period}] 営業CF+投資CF+財務CF+換算=増減額",
                calc, change,
                f"営業{op_cf:,}+投資{inv_cf:,}+財務{fin_cf:,}+換算{fx:,}={calc:,} (期待: {change:,})",
            ))

        begin = lookup.get("現金及び現金同等物の期首残高")
        end = lookup.get("現金及び現金同等物の期末残高")
        if begin is not None and change is not None and end is not None:
            calc = begin + change
            results.append(_make_result(
                f"[{period}] 期首残高 + 増減額 = 期末残高",
                calc, end,
                f"期首{begin:,} + 増減{change:,} = {calc:,} (期待: {end:,})",
            ))

    return results


def _build_lookup(rows: list[FinancialRow], period: str) -> dict[str, int]:
    """ラベル → 値のルックアップテーブルを構築（IFRS/GAAP両対応）"""
    lookup = {}
    for row in rows:
        v = row.values.get(period)
        if v is not None:
            lookup[row.label] = v

    # IFRS → GAAP ラベルのエイリアス（lookup にGAAP名でもアクセスできるようにする）
    _aliases = {
        # BS
        "負債純資産合計": ["負債及び資本合計"],
        "固定資産合計": ["非流動資産合計"],
        "固定負債合計": ["非流動負債合計"],
        "純資産合計": ["資本合計"],
        # PL
        "売上高": ["売上収益"],
        # CF
        "現金及び現金同等物の増減額（△は減少）": [
            "現金及び現金同等物の増減額(△は減少)",
        ],
    }
    for gaap_name, ifrs_names in _aliases.items():
        if gaap_name not in lookup:
            for ifrs_name in ifrs_names:
                if ifrs_name in lookup:
                    lookup[gaap_name] = lookup[ifrs_name]
                    break

    return lookup


def run_all_validations(
    bs: Optional[FinancialTable],
    pl: Optional[FinancialTable],
    cf: Optional[FinancialTable],
) -> list[ValidationResult]:
    """全バリデーションを実行"""
    results = []
    if bs:
        results.extend(validate_bs(bs))
    if pl:
        results.extend(validate_pl(pl))
    if cf:
        results.extend(validate_cf(cf))
    return results
