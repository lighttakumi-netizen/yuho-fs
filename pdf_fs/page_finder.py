"""有報PDFから連結財務諸表のページを特定する"""

import re
from dataclasses import dataclass
from typing import Optional

import pdfplumber


@dataclass
class StatementPages:
    """各財務諸表のページ番号（0-indexed）"""
    bs_pages: list[int]  # 連結貸借対照表
    pl_pages: list[int]  # 連結損益計算書
    ci_pages: list[int]  # 連結包括利益計算書
    cf_pages: list[int]  # 連結キャッシュ・フロー計算書

    # 個別（連結がない場合のフォールバック）
    bs_individual_pages: list[int]
    pl_individual_pages: list[int]


def find_statement_pages(pdf: pdfplumber.PDF) -> StatementPages:
    """
    有報PDFから連結財務三表のページを特定する。

    戦略:
    1. 目次（第5 経理の状況）から大まかな位置を特定
    2. 正式な見出し（①【連結貸借対照表】等）でページを確定
    3. 見出しがない場合はキーワードマッチングでフォールバック
    """
    result = StatementPages(
        bs_pages=[], pl_pages=[], ci_pages=[], cf_pages=[],
        bs_individual_pages=[], pl_individual_pages=[],
    )

    # 経理の状況セクションの開始ページを推定
    keiri_start = _find_keiri_section(pdf)

    # 連結財務諸表の正式な見出しを検索
    # 検索範囲を経理の状況セクション以降に限定
    search_start = keiri_start if keiri_start else max(0, len(pdf.pages) // 3)

    for i in range(search_start, len(pdf.pages)):
        page = pdf.pages[i]
        text = page.extract_text() or ""

        # 正式見出しパターン: ①【連結貸借対照表】 等
        # 連結BS
        if re.search(r"[①②③④⑤]?\s*【連結貸借対照表】", text):
            result.bs_pages.append(i)
        # 連結PL（損益計算書）
        if re.search(r"【連結損益計算書】", text):
            result.pl_pages.append(i)
        # 連結包括利益
        if re.search(r"【連結包括利益計算書】", text):
            result.ci_pages.append(i)
        # 連結CF
        if re.search(r"[①②③④⑤]?\s*【連結キャッシュ・フロー計算書】", text):
            result.cf_pages.append(i)

        # 個別BS
        if re.search(r"[①②③④⑤]?\s*【貸借対照表】", text) and "連結" not in text[:50]:
            result.bs_individual_pages.append(i)
        # 個別PL
        if re.search(r"[①②③④⑤]?\s*【損益計算書】", text) and "連結" not in text[:50]:
            result.pl_individual_pages.append(i)

    # 連結BSが見つかった場合、次のページも含む（複数ページにまたがる場合）
    result.bs_pages = _expand_multipage(pdf, result.bs_pages, "負債純資産合計")
    result.cf_pages = _expand_multipage(pdf, result.cf_pages, "現金及び現金同等物の期末残高")

    return result


def _find_keiri_section(pdf: pdfplumber.PDF) -> Optional[int]:
    """経理の状況セクションの開始ページを探す"""
    for i in range(min(50, len(pdf.pages))):
        text = pdf.pages[i].extract_text() or ""
        if re.search(r"第\s*[５5]\s*.*経理の状況", text):
            return i
    return None


def _expand_multipage(
    pdf: pdfplumber.PDF,
    start_pages: list[int],
    end_keyword: str,
) -> list[int]:
    """
    財務諸表が複数ページにまたがる場合、続きのページを追加。
    end_keyword が見つかるまでページを追加する。
    """
    if not start_pages:
        return start_pages

    expanded = []
    for start in start_pages:
        expanded.append(start)
        # 開始ページに end_keyword がなければ次ページを追加
        text = pdf.pages[start].extract_text() or ""
        if end_keyword in text:
            continue

        for j in range(start + 1, min(start + 5, len(pdf.pages))):
            next_text = pdf.pages[j].extract_text() or ""
            if j not in expanded:
                expanded.append(j)
            if end_keyword in next_text:
                break

    return sorted(set(expanded))
