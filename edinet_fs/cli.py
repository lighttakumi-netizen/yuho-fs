"""CLIエントリポイント"""

import argparse
import os
import shutil
import sys
import tempfile
from datetime import datetime

from .edinet_client import EdinetClient
from .csv_parser import parse_csv
from .xbrl_parser import parse_hierarchy
from .merger import merge_single_year, merge_multiple_years
from .output import write_csv, print_preview


def main():
    parser = argparse.ArgumentParser(
        description="EDINET 有報から連結財務三表をCSV出力",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用例:
  python -m edinet_fs 2809                    # 最新1期分
  python -m edinet_fs 2809 --years 5          # 過去5年分
  python -m edinet_fs 2809 --from 2019 --to 2024  # 期間指定
  python -m edinet_fs 2809 --years 3 -o ~/Downloads/
        """,
    )
    parser.add_argument("code", help="証券コード（4桁）")
    parser.add_argument("--years", type=int, default=1, help="取得年数（デフォルト: 1）")
    parser.add_argument("--from", dest="from_year", type=int, help="開始年度（期末年）")
    parser.add_argument("--to", dest="to_year", type=int, help="終了年度（期末年）")
    parser.add_argument("-o", "--output", help="出力ディレクトリ（デフォルト: カレント）")
    parser.add_argument("--api-key", help="EDINET APIキー（省略時は環境変数 EDINET_API_KEY）")
    parser.add_argument("--no-preview", action="store_true", help="コンソールプレビューを非表示")

    args = parser.parse_args()

    # 期間の決定
    # 有報は過去の決算年度のもの。現在が2026年3月なら最新は2024年度か2025年度
    # 安全のため、デフォルトはcurrent_year - 1を上限とする
    current_year = datetime.now().year
    default_to_year = current_year - 1

    if args.from_year and args.to_year:
        from_year = args.from_year
        to_year = args.to_year
    elif args.from_year:
        from_year = args.from_year
        to_year = default_to_year
    elif args.to_year:
        from_year = args.to_year - args.years + 1
        to_year = args.to_year
    else:
        to_year = default_to_year
        from_year = to_year - args.years + 1

    print(f"📋 証券コード: {args.code}")
    print(f"📅 対象期間: {from_year}年 〜 {to_year}年")
    print()

    # EDINET API接続
    try:
        client = EdinetClient(api_key=args.api_key)
    except ValueError as e:
        print(f"❌ {e}", file=sys.stderr)
        sys.exit(1)

    # Step 1: 有報を検索
    print("🔍 有価証券報告書を検索中...")
    reports = client.search_annual_reports(args.code, from_year, to_year)

    if not reports:
        print("❌ 有価証券報告書が見つかりませんでした。")
        print("   証券コードと期間を確認してください。")
        sys.exit(1)

    # needed_yearsを広めに取っているため、要求年数を超える場合は最新N件に絞る
    requested_count = to_year - from_year + 1
    if len(reports) > requested_count:
        reports = reports[-requested_count:]

    print(f"\n📄 {len(reports)}件の有報を処理します")
    for r in reports:
        print(f"   {r.period_end[:4]}年 {r.filer_name} ({r.doc_id})")
    print()

    # Step 2-3: 各有報からデータ取得
    yearly_data = []
    hierarchy = None
    filer_name = reports[-1].filer_name  # 最新の企業名

    for i, report in enumerate(reports):
        period_label = report.period_end[:7].replace("-", "/")  # e.g., "2024/11"
        print(f"⬇️  [{i+1}/{len(reports)}] {period_label} データ取得中...")

        tmp_dirs = []
        try:
            # CSV取得
            csv_dir = client.download_csv(report.doc_id)
            tmp_dirs.append(csv_dir)
            data = parse_csv(csv_dir)

            # XBRL取得（最新年度のみ、階層構造用）
            if i == len(reports) - 1:
                xbrl_dir = client.download_xbrl(report.doc_id)
                tmp_dirs.append(xbrl_dir)
                hierarchy = parse_hierarchy(xbrl_dir)

            yearly_data.append((period_label, data))
            print(f"   ✓ {len(data.values)}科目取得")

        except Exception as e:
            print(f"   ⚠️  スキップ: {e}")
        finally:
            for d in tmp_dirs:
                shutil.rmtree(d, ignore_errors=True)

    if not yearly_data or hierarchy is None:
        print("❌ データの取得に失敗しました。")
        sys.exit(1)

    # Step 4: マージ
    print("\n🔄 データ統合中...")
    period_labels = [label for label, _ in yearly_data]

    if len(yearly_data) == 1:
        label, data = yearly_data[0]
        rows = merge_single_year(hierarchy, data, label)
    else:
        rows = merge_multiple_years(hierarchy, yearly_data)

    # Step 5: 出力
    output_dir = args.output or "."
    safe_name = filer_name.replace(" ", "_").replace("　", "_")
    filename = f"{args.code}_{safe_name}_financials.csv"
    output_path = os.path.join(output_dir, filename)

    write_csv(rows, period_labels, output_path)
    print(f"\n✅ CSV出力: {output_path}")

    # プレビュー
    if not args.no_preview:
        print()
        print_preview(rows, period_labels)


if __name__ == "__main__":
    main()
