"""EDINET API v2 クライアント"""

import calendar
import io
import os
import time
import zipfile
import tempfile
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

import requests


EDINET_BASE_URL = "https://api.edinet-fsa.go.jp/api/v2"
REQUEST_INTERVAL = 3.1  # 秒（レート制限対策）


@dataclass
class AnnualReport:
    """有価証券報告書のメタデータ"""
    doc_id: str
    filer_name: str
    sec_code: str
    edinet_code: str
    period_start: str
    period_end: str
    submit_date: str
    doc_description: str


class EdinetClient:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get("EDINET_API_KEY")
        if not self.api_key:
            raise ValueError(
                "EDINET APIキーが必要です。環境変数 EDINET_API_KEY を設定するか、"
                "api_key引数で渡してください。"
            )
        self._last_request_time = 0.0

    def _rate_limit(self):
        """レート制限: 前回リクエストから最低3秒空ける"""
        elapsed = time.time() - self._last_request_time
        if elapsed < REQUEST_INTERVAL:
            time.sleep(REQUEST_INTERVAL - elapsed)
        self._last_request_time = time.time()

    def _get(self, url: str, params: dict, stream: bool = False) -> requests.Response:
        self._rate_limit()
        params["Subscription-Key"] = self.api_key
        resp = requests.get(url, params=params, timeout=60, stream=stream)
        resp.raise_for_status()
        return resp

    def _scan_date(self, date_str: str, sec_code_4: str) -> list[dict]:
        """1日分の書類一覧から対象企業の有報をフィルタ"""
        try:
            resp = self._get(
                f"{EDINET_BASE_URL}/documents.json",
                {"date": date_str, "type": 2},
            )
            data = resp.json()
            if data.get("metadata", {}).get("status") != "200":
                return []

            results = []
            for doc in data.get("results", []):
                doc_sec = doc.get("secCode") or ""
                if not doc_sec.startswith(sec_code_4):
                    continue
                ordinance = doc.get("ordinanceCode") or ""
                form = doc.get("formCode") or ""
                if ordinance == "010" and form == "030000":
                    results.append(doc)
            return results
        except requests.exceptions.RequestException:
            return []

    def search_annual_reports(
        self,
        sec_code: str,
        from_year: int,
        to_year: int,
        verbose: bool = True,
    ) -> list[AnnualReport]:
        """
        指定期間の有価証券報告書を検索する。

        sec_code: 証券コード（4桁）
        from_year〜to_year: 検索対象の決算年度（期末年）

        戦略: 有報提出が集中する日（月末付近）を優先的にスキャンし、
        見つからなければ全日をスキャンする。
        """
        sec_code_4 = sec_code[:4]
        reports: list[AnnualReport] = []
        seen_doc_ids = set()
        # 要求年数（最大何件見つけるか）
        max_reports = to_year - from_year + 1
        # period_end年の許容範囲（決算月が12月以外の企業も考慮）
        year_min = from_year - 1
        year_max = to_year

        def _found_enough() -> bool:
            return len(reports) >= max_reports

        def _check_and_add(doc: dict, submit_date: str) -> bool:
            doc_id = doc.get("docID") or ""
            if doc_id in seen_doc_ids:
                return False
            period_end = doc.get("periodEnd") or ""
            if not period_end:
                return False
            try:
                pe_year = int(period_end[:4])
            except (ValueError, IndexError):
                return False
            if pe_year < year_min or pe_year > year_max:
                return False

            report = AnnualReport(
                doc_id=doc_id,
                filer_name=doc.get("filerName", ""),
                sec_code=doc.get("secCode", ""),
                edinet_code=doc.get("edinetCode", ""),
                period_start=doc.get("periodStart", ""),
                period_end=period_end,
                submit_date=submit_date,
                doc_description=doc.get("docDescription", ""),
            )
            reports.append(report)
            seen_doc_ids.add(doc_id)
            if verbose:
                print(f"\n  ✓ {report.doc_description} (docID: {doc_id})")
            return True

        # Phase 1: 高確率日を先にスキャン（月末5日 + 月初5日）
        # 有報提出は月末付近に集中する
        high_prob_days = [28, 27, 26, 25, 30, 29, 15, 14, 1, 2, 3]

        # スキャン対象月: from_year〜to_year+1年の全月
        scan_months = []
        for y in range(from_year, to_year + 2):
            # 有報提出が集中する月を優先
            for m in [2, 3, 6, 7, 1, 4, 5, 8, 9, 10, 11, 12]:
                if y == to_year + 1 and m > 9:
                    continue
                scan_months.append((y, m))

        scanned_dates = set()

        for y, m in scan_months:
            if _found_enough():
                break

            max_day = calendar.monthrange(y, m)[1]
            for day in high_prob_days:
                if day > max_day:
                    continue
                if _found_enough():
                    break

                date_str = f"{y}-{m:02d}-{day:02d}"
                if date_str in scanned_dates:
                    continue
                if date_str > date.today().isoformat():
                    continue

                scanned_dates.add(date_str)
                if verbose:
                    print(f"\r  スキャン中: {date_str}...", end="", flush=True)

                for doc in self._scan_date(date_str, sec_code_4):
                    _check_and_add(doc, date_str)

        # Phase 2: まだ足りなければ全日スキャン
        if not _found_enough() and verbose:
            remaining = max_reports - len(reports)
            print(f"\n  残り{remaining}件を全日スキャンで検索中...")

        for y, m in scan_months:
            if _found_enough():
                break
            max_day = calendar.monthrange(y, m)[1]
            for day in range(1, max_day + 1):
                if _found_enough():
                    break
                date_str = f"{y}-{m:02d}-{day:02d}"
                if date_str in scanned_dates:
                    continue
                if date_str > date.today().isoformat():
                    continue

                scanned_dates.add(date_str)
                if verbose:
                    print(f"\r  全日スキャン: {date_str}...", end="", flush=True)

                for doc in self._scan_date(date_str, sec_code_4):
                    _check_and_add(doc, date_str)

        if verbose:
            print(f"\r  スキャン完了: {len(reports)}件の有報を発見" + " " * 40)

        reports.sort(key=lambda r: r.period_end)
        return reports

    def download_csv(self, doc_id: str, dest_dir: Optional[str] = None) -> str:
        """
        type=5 (CSV) をダウンロード・展開し、展開先ディレクトリを返す。
        """
        dest_dir = dest_dir or tempfile.mkdtemp(prefix="edinet_csv_")
        resp = self._get(
            f"{EDINET_BASE_URL}/documents/{doc_id}",
            {"type": 5},
        )
        if resp.headers.get("Content-Type", "").startswith("application"):
            z = zipfile.ZipFile(io.BytesIO(resp.content))
            z.extractall(dest_dir)
            return dest_dir
        else:
            raise RuntimeError(f"CSV取得失敗 (docID={doc_id}): {resp.text[:200]}")

    def download_xbrl(self, doc_id: str, dest_dir: Optional[str] = None) -> str:
        """
        type=1 (XBRL) をダウンロード・展開し、展開先ディレクトリを返す。
        """
        dest_dir = dest_dir or tempfile.mkdtemp(prefix="edinet_xbrl_")
        resp = self._get(
            f"{EDINET_BASE_URL}/documents/{doc_id}",
            {"type": 1},
        )
        if resp.headers.get("Content-Type", "").startswith("application"):
            z = zipfile.ZipFile(io.BytesIO(resp.content))
            z.extractall(dest_dir)
            return dest_dir
        else:
            raise RuntimeError(f"XBRL取得失敗 (docID={doc_id}): {resp.text[:200]}")
