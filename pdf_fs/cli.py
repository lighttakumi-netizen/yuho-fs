"""CLIエントリポイント"""

from __future__ import annotations

import argparse
import os
import sys

import pdfplumber

from .page_finder import find_statement_pages
from .table_extractor import extract_financial_tables
from .validator import run_all_validations, ValidationResult
from .output import write_csv, write_excel, print_preview


def main():
    parser = argparse.ArgumentParser(
        description="有報PDFから連結財務三表をCSV出力",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用例:
  python -m pdf_fs report.pdf
  python -m pdf_fs report.pdf -o ~/Downloads/
  python -m pdf_fs report.pdf --no-validate
        """,
    )
    parser.add_argument("pdf", help="有価証券報告書のPDFファイルパス")
    parser.add_argument("-o", "--output", help="出力ディレクトリ（デフォルト: カレント）")
    parser.add_argument("--no-validate", action="store_true", help="バリデーションを無効化")
    parser.add_argument("--no-preview", action="store_true", help="プレビューを非表示")
    parser.add_argument("--individual", action="store_true", help="個別財務諸表を抽出（デフォルトは連結）")

    args = parser.parse_args()

    if not os.path.exists(args.pdf):
        print(f"❌ ファイルが見つかりません: {args.pdf}", file=sys.stderr)
        sys.exit(1)

    print(f"📄 PDF読み込み: {args.pdf}")

    # Step 1: PDF読み込み
    try:
        pdf = pdfplumber.open(args.pdf)
    except Exception as e:
        print(f"❌ PDF読み込みエラー: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"   {len(pdf.pages)}ページ")

    # Step 2: 財務諸表ページを特定
    print("\n🔍 財務諸表のページを検索中...")
    pages = find_statement_pages(pdf)

    if not args.individual:
        # 連結
        bs_pages = pages.bs_pages
        pl_pages = pages.pl_pages
        cf_pages = pages.cf_pages
        label = "連結"
    else:
        bs_pages = pages.bs_individual_pages
        pl_pages = pages.pl_individual_pages
        cf_pages = []
        label = "個別"

    if bs_pages:
        print(f"   {label}BS: ページ {', '.join(str(p+1) for p in bs_pages)}")
    else:
        print(f"   ⚠️ {label}貸借対照表が見つかりません")

    if pl_pages:
        print(f"   {label}PL: ページ {', '.join(str(p+1) for p in pl_pages)}")
    else:
        print(f"   ⚠️ {label}損益計算書が見つかりません")

    if cf_pages:
        print(f"   {label}CF: ページ {', '.join(str(p+1) for p in cf_pages)}")
    elif not args.individual:
        print(f"   ⚠️ {label}キャッシュ・フロー計算書が見つかりません")

    if not bs_pages and not pl_pages:
        print("❌ 財務諸表が見つかりませんでした。")
        pdf.close()
        sys.exit(1)

    # Step 3: テーブル抽出
    print("\n⬇️ テーブル抽出中...")
    tables = []

    if bs_pages:
        bs = extract_financial_tables(pdf, bs_pages, "bs")
        if bs:
            print(f"   ✓ BS: {len(bs.rows)}行")
            tables.append(bs)

    if pl_pages:
        pl = extract_financial_tables(pdf, pl_pages, "pl")
        if pl:
            print(f"   ✓ PL: {len(pl.rows)}行")
            tables.append(pl)

    if cf_pages:
        cf = extract_financial_tables(pdf, cf_pages, "cf")
        if cf:
            print(f"   ✓ CF: {len(cf.rows)}行")
            tables.append(cf)

    pdf.close()

    if not tables:
        print("❌ テーブルの抽出に失敗しました。")
        sys.exit(1)

    # Step 4: バリデーション
    if not args.no_validate:
        print("\n🔍 会計チェックサム検証中...")
        bs_table = next((t for t in tables if "貸借" in t.title), None)
        pl_table = next((t for t in tables if "損益" in t.title), None)
        cf_table = next((t for t in tables if "キャッシュ" in t.title), None)

        validations = run_all_validations(bs_table, pl_table, cf_table)
        _print_validations(validations)

    # Step 5: Excel出力（三表をシート分け）
    output_dir = args.output or "."
    pdf_basename = os.path.splitext(os.path.basename(args.pdf))[0]
    filename = f"{pdf_basename}_financials.xlsx"
    output_path = os.path.join(output_dir, filename)

    write_excel(tables, output_path)
    print(f"\n✅ Excel出力: {output_path}")
    print(f"   シート: {', '.join(t.title for t in tables)}")

    # プレビュー
    if not args.no_preview:
        print()
        print_preview(tables)


def _print_validations(results: list[ValidationResult]):
    """バリデーション結果を表示"""
    if not results:
        print("   バリデーション項目なし")
        return

    passed = sum(1 for r in results if r.passed)
    rounding = sum(1 for r in results if r.rounding_diff)
    total = len(results)

    for r in results:
        if r.passed and not r.rounding_diff:
            print(f"   ✓ {r.check_name}")
        elif r.passed and r.rounding_diff:
            print(f"   ≈ {r.check_name}  (±1 端数差)")
        else:
            print(f"   ✗ {r.check_name}")
            print(f"     → {r.message}")

    if passed == total:
        if rounding > 0:
            print(f"\n   🎯 全{total}件パス（うち{rounding}件は百万円表示の端数差±1）")
        else:
            print(f"\n   🎯 全{total}件のチェックをパス！数値の整合性が確認されました。")
    else:
        failed = total - passed
        print(f"\n   ⚠️  {total}件中{failed}件のチェックが不一致。数値を確認してください。")


if __name__ == "__main__":
    main()
