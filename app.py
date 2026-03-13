"""有報財務三表 CSV抽出ツール — Retro Windows UI"""

import io
import os
import csv
import shutil
import tempfile
from datetime import datetime

import streamlit as st
import pandas as pd
import pdfplumber

# ── Page config ──
st.set_page_config(
    page_title="有報FS抽出.exe",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ═══════════════════════════════════════════════
#  Retro Windows CSS
# ═══════════════════════════════════════════════
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;700&display=swap');

:root {
    --win-bg: #c0c0c0;
    --win-dark: #808080;
    --win-light: #ffffff;
    --win-title: #000080;
    --win-btn: #c0c0c0;
    --win-text: #000000;
    --win-input-bg: #ffffff;
    --win-border-raised: inset -1px -1px 0 #000000, inset 1px 1px 0 #ffffff, inset -2px -2px 0 #808080, inset 2px 2px 0 #dfdfdf;
    --win-border-sunken: inset 1px 1px 0 #808080, inset -1px -1px 0 #ffffff, inset 2px 2px 0 #000000, inset -2px -2px 0 #dfdfdf;
}

/* ══ Full-screen maximized window ══ */
.stApp,
[data-testid="stAppViewContainer"],
[data-testid="stMain"] {
    background-color: var(--win-bg) !important;
}
[data-testid="stMainBlockContainer"] {
    background-color: var(--win-bg) !important;
    color: var(--win-text) !important;
    font-family: 'Noto Sans JP', 'MS PGothic', sans-serif !important;
    max-width: 100% !important;
    margin: 0 !important;
    padding: 0 !important;
}

/* ══ Hide Streamlit UI chrome ══ */
#MainMenu, footer, header[data-testid="stHeader"],
[data-testid="stStatusWidget"], [data-testid="stDecoration"],
button[kind="header"], [data-testid="stToolbar"],
section[data-testid="stSidebar"],
[data-testid="stSidebarCollapsedControl"] {
    display: none !important;
}

/* ══ Remove default padding, set window padding ══ */
.block-container {
    padding: 0 !important;
}
/* inner content padding (below title + menu bar) */
.win-content {
    padding: 6px 12px 8px 12px;
    max-width: 960px;
}

/* ══ Title bar ══ */
.win-titlebar {
    background: linear-gradient(90deg, #000080, #1084d0);
    color: white;
    padding: 2px 4px;
    font-size: 12px;
    font-weight: bold;
    display: flex;
    align-items: center;
    gap: 4px;
    user-select: none;
    font-family: 'Noto Sans JP', sans-serif;
    letter-spacing: 0.5px;
}
.win-titlebar-buttons {
    margin-left: auto;
    display: flex;
    gap: 2px;
}
.win-titlebar-btn {
    display: inline-block;
    width: 16px; height: 14px;
    background: var(--win-btn);
    box-shadow: var(--win-border-raised);
    font-size: 9px;
    line-height: 14px;
    text-align: center;
    color: black;
}

/* ══ Menu bar ══ */
.win-menubar {
    background: var(--win-bg);
    padding: 1px 2px;
    font-size: 12px;
    border-bottom: 1px solid var(--win-dark);
    display: flex;
    gap: 0;
    font-family: 'Noto Sans JP', sans-serif;
}
.win-menu-item {
    padding: 1px 8px;
    cursor: default;
    color: var(--win-text);
}
.win-menu-item:hover {
    background: var(--win-title);
    color: white;
}

/* ══ Group box ══ */
.win-group {
    border: 2px groove var(--win-bg);
    padding: 10px 10px 6px 10px;
    margin: 4px 0;
    position: relative;
}
.win-group-title {
    position: absolute;
    top: -9px; left: 10px;
    background: var(--win-bg);
    padding: 0 4px;
    font-size: 11px;
    color: var(--win-text);
    font-family: 'Noto Sans JP', sans-serif;
}

/* ══ Status bar (inside window) ══ */
.win-statusbar {
    background: var(--win-bg);
    box-shadow: var(--win-border-sunken);
    padding: 2px 4px;
    font-size: 11px;
    display: flex;
    gap: 2px;
    font-family: 'Noto Sans JP', sans-serif;
}
.win-statusbar-section {
    box-shadow: var(--win-border-sunken);
    padding: 1px 6px;
    flex: 1;
    white-space: nowrap;
    overflow: hidden;
}

/* ══ Buttons ══ */
.stButton > button,
.stDownloadButton > button {
    background-color: var(--win-btn) !important;
    color: var(--win-text) !important;
    border: none !important;
    box-shadow: var(--win-border-raised) !important;
    border-radius: 0 !important;
    font-family: 'Noto Sans JP', 'MS PGothic', sans-serif !important;
    font-size: 12px !important;
    padding: 3px 16px !important;
    min-height: 24px !important;
    transition: none !important;
}
.stButton > button:hover,
.stDownloadButton > button:hover {
    background-color: var(--win-btn) !important;
    color: var(--win-text) !important;
}
.stButton > button:active,
.stDownloadButton > button:active {
    box-shadow: var(--win-border-sunken) !important;
}
[data-testid="stBaseButton-primary"] {
    border: 2px dotted black !important;
}

/* ══ Input fields ══ */
.stTextInput > div > div > input,
.stNumberInput > div > div > input {
    background-color: var(--win-input-bg) !important;
    color: var(--win-text) !important;
    border: none !important;
    box-shadow: var(--win-border-sunken) !important;
    border-radius: 0 !important;
    font-family: 'Noto Sans JP', 'MS PGothic', sans-serif !important;
    font-size: 12px !important;
    padding: 2px 4px !important;
}

/* ══ Labels ══ */
[data-testid="stMarkdownContainer"] p,
.stRadio label span,
[data-testid="stWidgetLabel"] label p {
    font-family: 'Noto Sans JP', 'MS PGothic', sans-serif !important;
    font-size: 12px !important;
    color: var(--win-text) !important;
}

/* ══ Radio ══ */
.stRadio > div { background: transparent !important; gap: 0 !important; }
.stRadio [role="radiogroup"] { gap: 4px !important; }

/* ══ File uploader ══ */
[data-testid="stFileUploader"],
[data-testid="stFileUploader"] > div,
[data-testid="stFileUploader"] section,
[data-testid="stFileUploader"] section > div,
[data-testid="stFileUploaderDropzone"],
[data-testid="stFileUploaderDropzoneInstructions"] {
    background: var(--win-input-bg) !important;
    background-color: var(--win-input-bg) !important;
    color: var(--win-text) !important;
    border: none !important;
    border-radius: 0 !important;
}
[data-testid="stFileUploader"] {
    box-shadow: var(--win-border-sunken) !important;
    padding: 2px !important;
}
[data-testid="stFileUploaderDropzone"] {
    border: 1px dashed var(--win-dark) !important;
}
[data-testid="stFileUploader"] small,
[data-testid="stFileUploader"] span,
[data-testid="stFileUploader"] p,
[data-testid="stFileUploader"] div {
    color: var(--win-text) !important;
}
[data-testid="stFileUploader"] svg { fill: var(--win-dark) !important; }
[data-testid="stFileUploader"] button {
    border-radius: 0 !important;
    background-color: var(--win-btn) !important;
    color: var(--win-text) !important;
    box-shadow: var(--win-border-raised) !important;
}

/* ══ Tabs ══ */
.stTabs [data-baseweb="tab-list"] {
    gap: 0 !important;
    background: var(--win-bg) !important;
    border-bottom: none !important;
}
.stTabs [data-baseweb="tab"] {
    background: var(--win-bg) !important;
    color: var(--win-text) !important;
    border-radius: 0 !important;
    border: none !important;
    box-shadow: var(--win-border-raised);
    font-family: 'Noto Sans JP', 'MS PGothic', sans-serif !important;
    font-size: 11px !important;
    padding: 3px 12px !important;
    margin-right: 1px !important;
}
.stTabs [aria-selected="true"] {
    box-shadow: inset -1px 0 0 #000, inset 1px 1px 0 #fff, inset -2px 0 0 #808080, inset 2px 2px 0 #dfdfdf !important;
    border-bottom: 2px solid var(--win-bg) !important;
    font-weight: bold !important;
}
.stTabs [data-baseweb="tab-highlight"],
.stTabs [data-baseweb="tab-border"] { display: none !important; }

/* ══ DataFrame ══ */
[data-testid="stDataFrame"], .stDataFrame {
    box-shadow: var(--win-border-sunken) !important;
    border-radius: 0 !important;
}
[data-testid="stDataFrame"] iframe { border-radius: 0 !important; }

/* ══ Alerts ══ */
[data-testid="stAlert"] {
    border-radius: 0 !important;
    box-shadow: var(--win-border-sunken) !important;
    font-family: 'Noto Sans JP', sans-serif !important;
    font-size: 12px !important;
}

/* ══ Expander ══ */
[data-testid="stExpander"] {
    border: 2px groove var(--win-bg) !important;
    border-radius: 0 !important;
    background: var(--win-bg) !important;
}
[data-testid="stExpander"] details summary {
    font-family: 'Noto Sans JP', sans-serif !important;
    font-size: 12px !important;
}

/* ══ Progress ══ */
.stProgress > div > div > div {
    background-color: var(--win-title) !important;
    border-radius: 0 !important;
}
.stProgress > div > div {
    background-color: var(--win-input-bg) !important;
    box-shadow: var(--win-border-sunken) !important;
    border-radius: 0 !important;
}

/* ══ Headings ══ */
h1, h2, h3 {
    font-family: 'Noto Sans JP', sans-serif !important;
    color: var(--win-text) !important;
}

/* ══ Metric ══ */
[data-testid="stMetric"] {
    box-shadow: var(--win-border-sunken);
    padding: 6px;
    background: var(--win-input-bg);
}

/* ══ Spinner ══ */
.stSpinner > div {
    border-color: var(--win-title) transparent transparent transparent !important;
}

/* ══ Column gap ══ */
[data-testid="stHorizontalBlock"] { gap: 8px !important; }

/* ══ Fixed status bar at bottom ══ */
.win-fixed-statusbar {
    position: fixed;
    bottom: 0; left: 0; right: 0;
    background: var(--win-bg);
    border-top: 2px solid var(--win-light);
    padding: 2px 4px;
    display: flex;
    gap: 2px;
    z-index: 9999;
    font-family: 'Noto Sans JP', sans-serif;
    font-size: 11px;
}
.win-fixed-statusbar .sb {
    box-shadow: var(--win-border-sunken);
    padding: 1px 8px;
    white-space: nowrap;
    overflow: hidden;
}
</style>
""", unsafe_allow_html=True)

# ═══════════════════════════════════════════════
#  Window chrome: Title bar + Menu bar
# ═══════════════════════════════════════════════
st.markdown("""
<div class="win-titlebar">
    <span>📊</span>
    有報FS抽出.exe
    <div class="win-titlebar-buttons">
        <span class="win-titlebar-btn">_</span>
        <span class="win-titlebar-btn">□</span>
        <span class="win-titlebar-btn">×</span>
    </div>
</div>
<div class="win-menubar">
    <span class="win-menu-item">ファイル(F)</span>
    <span class="win-menu-item">編集(E)</span>
    <span class="win-menu-item">表示(V)</span>
    <span class="win-menu-item">ヘルプ(H)</span>
</div>
""", unsafe_allow_html=True)

# ── Window content wrapper ──
st.markdown('<div class="win-content">', unsafe_allow_html=True)


# ═══════════════════════════════════════════════
#  共通ユーティリティ
# ═══════════════════════════════════════════════

def _validation_badge(results) -> str:
    if not results:
        return ""
    passed = sum(1 for r in results if r.passed)
    rounding = sum(1 for r in results if r.rounding_diff)
    total = len(results)
    if passed == total:
        if rounding:
            return f"✓ 全{total}件パス（±1端数差 {rounding}件）"
        return f"✓ 全{total}件パス"
    failed = total - passed
    return f"✗ {failed}/{total}件 不一致"


def _show_validation_details(results):
    if not results:
        return
    for r in results:
        if r.passed and not r.rounding_diff:
            st.markdown(f"✅ `{r.check_name}`")
        elif r.passed and r.rounding_diff:
            st.markdown(f"☑️ `{r.check_name}` *(±1 端数差)*")
        else:
            st.markdown(f"❌ `{r.check_name}`")
            st.code(r.message, language=None)


def _financial_table_to_df(table) -> pd.DataFrame:
    rows_data = []
    for row in table.rows:
        indent = "　" * row.depth
        entry = {"勘定科目": indent + row.label}
        for p in table.period_labels:
            v = row.values.get(p)
            entry[f"{p}({table.unit})"] = v
        rows_data.append(entry)
    return pd.DataFrame(rows_data)


def _show_table(title: str, table, key_prefix: str):
    df = _financial_table_to_df(table)
    display_df = df.copy()
    for col in display_df.columns:
        if col != "勘定科目":
            display_df[col] = display_df[col].apply(
                lambda x: f"{x:,.0f}" if pd.notna(x) else ""
            )
    st.dataframe(
        display_df,
        use_container_width=True,
        height=min(len(df) * 35 + 40, 500),
        hide_index=True,
    )


# ═══════════════════════════════════════════════
#  抽出方法の選択
# ═══════════════════════════════════════════════
st.markdown("""
<div class="win-group">
    <div class="win-group-title">抽出方法</div>
    <div style="height:2px"></div>
</div>
""", unsafe_allow_html=True)

mode = st.radio(
    "抽出方法",
    ["📄 PDF アップロード", "🔍 EDINET API 検索"],
    horizontal=True,
    label_visibility="collapsed",
)


# ═══════════════════════════════════════════════
#  Mode 1: PDF アップロード
# ═══════════════════════════════════════════════

if mode == "📄 PDF アップロード":
    st.markdown("""
    <div class="win-group">
        <div class="win-group-title">ファイル選択</div>
        <div style="height:2px"></div>
    </div>
    """, unsafe_allow_html=True)

    uploaded = st.file_uploader(
        "有価証券報告書 (PDF)",
        type=["pdf"],
        label_visibility="collapsed",
    )

    if uploaded is not None:
        with st.spinner("📖 解析中..."):
            tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
            tmp.write(uploaded.read())
            tmp.close()

            try:
                from pdf_fs.page_finder import find_statement_pages
                from pdf_fs.table_extractor import extract_financial_tables
                from pdf_fs.validator import run_all_validations

                pdf = pdfplumber.open(tmp.name)
                pages = find_statement_pages(pdf)

                tables = []
                titles = []

                if pages.bs_pages:
                    bs = extract_financial_tables(pdf, pages.bs_pages, "bs")
                    if bs:
                        tables.append(bs)
                        titles.append(bs.title)
                if pages.pl_pages:
                    pl = extract_financial_tables(pdf, pages.pl_pages, "pl")
                    if pl:
                        tables.append(pl)
                        titles.append(pl.title)
                if pages.cf_pages:
                    cf = extract_financial_tables(pdf, pages.cf_pages, "cf")
                    if cf:
                        tables.append(cf)
                        titles.append(cf.title)

                pdf.close()

                if not tables:
                    st.error("財務諸表の抽出に失敗しました")
                else:
                    bs_t = next((t for t in tables if "貸借" in t.title), None)
                    pl_t = next((t for t in tables if "損益" in t.title), None)
                    cf_t = next((t for t in tables if "キャッシュ" in t.title), None)
                    validations = run_all_validations(bs_t, pl_t, cf_t)
                    badge = _validation_badge(validations)

                    page_info_parts = []
                    if pages.bs_pages:
                        page_info_parts.append(f"BS: p{','.join(str(p+1) for p in pages.bs_pages)}")
                    if pages.pl_pages:
                        page_info_parts.append(f"PL: p{','.join(str(p+1) for p in pages.pl_pages)}")
                    if pages.cf_pages:
                        page_info_parts.append(f"CF: p{','.join(str(p+1) for p in pages.cf_pages)}")
                    total_rows = sum(len(t.rows) for t in tables)

                    st.markdown(f"""
                    <div class="win-statusbar" style="margin-bottom:8px;">
                        <div class="win-statusbar-section" style="flex:2;">{' / '.join(page_info_parts)}</div>
                        <div class="win-statusbar-section">{total_rows}科目</div>
                        <div class="win-statusbar-section">{badge}</div>
                    </div>
                    """, unsafe_allow_html=True)

                    with st.expander("📋 会計チェックサム検証 詳細"):
                        _show_validation_details(validations)

                    tab_objects = st.tabs(titles)
                    sheet_map = {}  # sheet_name → DataFrame
                    for tab, table, title in zip(tab_objects, tables, titles):
                        with tab:
                            _show_table(title, table, title)
                            sheet_map[title] = _financial_table_to_df(table)

                    # Excel download (sheets = BS / PL / CF)
                    base_name = os.path.splitext(uploaded.name)[0]
                    xlsx_buf = io.BytesIO()
                    with pd.ExcelWriter(xlsx_buf, engine="openpyxl") as writer:
                        for sheet_name, df in sheet_map.items():
                            # Excel sheet名は31文字制限
                            safe_sheet = sheet_name[:31]
                            df.to_excel(writer, sheet_name=safe_sheet, index=False)
                    xlsx_buf.seek(0)

                    st.download_button(
                        "💾 Excelを保存(S)",
                        data=xlsx_buf.getvalue(),
                        file_name=f"{base_name}_financials.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )

            except Exception as e:
                st.error(f"エラー: {e}")
                import traceback
                st.code(traceback.format_exc())
            finally:
                os.unlink(tmp.name)


# ═══════════════════════════════════════════════
#  Mode 2: EDINET API 検索
# ═══════════════════════════════════════════════

elif mode == "🔍 EDINET API 検索":
    st.markdown("""
    <div class="win-group">
        <div class="win-group-title">検索条件</div>
        <div style="height:2px"></div>
    </div>
    """, unsafe_allow_html=True)

    col1, col2, col3 = st.columns([2, 1, 3])
    with col1:
        sec_code = st.text_input("証券コード", placeholder="例: 2809")
    with col2:
        years = st.number_input("年数", min_value=1, max_value=10, value=1)
    with col3:
        api_key = st.text_input(
            "EDINET API Key",
            value=os.environ.get("EDINET_API_KEY", ""),
            type="password",
        )

    if st.button("🔍 検索開始(S)", type="primary", disabled=not sec_code):
        if not api_key:
            st.error("EDINET API Key を入力してください")
        else:
            try:
                from edinet_fs.edinet_client import EdinetClient
                from edinet_fs.csv_parser import parse_csv
                from edinet_fs.xbrl_parser import parse_hierarchy
                from edinet_fs.merger import merge_single_year, merge_multiple_years

                client = EdinetClient(api_key=api_key)
                current_year = datetime.now().year
                to_year = current_year - 1
                from_year = to_year - years + 1

                with st.spinner(f"📡 有報を検索中... ({sec_code})"):
                    reports = client.search_annual_reports(
                        sec_code, from_year, to_year, verbose=False,
                    )

                if not reports:
                    st.error("有報が見つかりませんでした")
                else:
                    requested = to_year - from_year + 1
                    if len(reports) > requested:
                        reports = reports[-requested:]

                    filer_name = reports[-1].filer_name

                    st.markdown(f"""
                    <div class="win-statusbar" style="margin-bottom:8px;">
                        <div class="win-statusbar-section" style="flex:2;">{filer_name}</div>
                        <div class="win-statusbar-section">{len(reports)}期分</div>
                        <div class="win-statusbar-section">
                            {', '.join(r.period_end[:7] for r in reports)}
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

                    yearly_data = []
                    hierarchy = None

                    progress = st.progress(0, text="データ取得中...")
                    for i, report in enumerate(reports):
                        period_label = report.period_end[:7].replace("-", "/")
                        progress.progress(
                            (i + 1) / len(reports),
                            text=f"{period_label} 取得中...",
                        )
                        tmp_dirs = []
                        try:
                            csv_dir = client.download_csv(report.doc_id)
                            tmp_dirs.append(csv_dir)
                            data = parse_csv(csv_dir)
                            if i == len(reports) - 1:
                                xbrl_dir = client.download_xbrl(report.doc_id)
                                tmp_dirs.append(xbrl_dir)
                                hierarchy = parse_hierarchy(xbrl_dir)
                            yearly_data.append((period_label, data))
                        except Exception as e:
                            st.warning(f"{period_label} スキップ: {e}")
                        finally:
                            for d in tmp_dirs:
                                shutil.rmtree(d, ignore_errors=True)
                    progress.empty()

                    if not yearly_data or hierarchy is None:
                        st.error("データ取得に失敗しました")
                    else:
                        period_labels = [l for l, _ in yearly_data]
                        if len(yearly_data) == 1:
                            label, data = yearly_data[0]
                            rows = merge_single_year(hierarchy, data, label)
                        else:
                            rows = merge_multiple_years(hierarchy, yearly_data)

                        # Split rows by section header (【...】)
                        sections = {}
                        current_section = "その他"
                        current_rows = []
                        for row in rows:
                            if row.label_ja.startswith("【") and row.label_ja.endswith("】"):
                                if current_rows:
                                    sections[current_section] = current_rows
                                current_section = row.label_ja.strip("【】")
                                current_rows = []
                                continue
                            current_rows.append(row)
                        if current_rows:
                            sections[current_section] = current_rows

                        # Build DataFrames per section
                        sheet_map = {}
                        for section_name, sec_rows in sections.items():
                            df_rows = []
                            for row in sec_rows:
                                indent = "　" * row.depth
                                entry = {
                                    "勘定科目": indent + row.label_ja,
                                    "要素ID": row.element_id if row.element_id else "",
                                }
                                for p in period_labels:
                                    v = row.values.get(p)
                                    entry[f"{p}(百万円)"] = v
                                df_rows.append(entry)
                            sheet_map[section_name] = pd.DataFrame(df_rows)

                        # Display tabs
                        tab_names = list(sheet_map.keys())
                        tab_objects = st.tabs(tab_names)
                        for tab, name in zip(tab_objects, tab_names):
                            with tab:
                                df = sheet_map[name]
                                display_df = df.copy()
                                for col in display_df.columns:
                                    if "百万円" in col:
                                        display_df[col] = display_df[col].apply(
                                            lambda x: f"{x:,.0f}" if pd.notna(x) else ""
                                        )
                                st.dataframe(
                                    display_df,
                                    use_container_width=True,
                                    height=min(len(df) * 35 + 40, 500),
                                    hide_index=True,
                                )

                        # Excel download
                        safe_name = filer_name.replace(" ", "_").replace("　", "_")
                        xlsx_buf = io.BytesIO()
                        with pd.ExcelWriter(xlsx_buf, engine="openpyxl") as writer:
                            for sheet_name, df in sheet_map.items():
                                safe_sheet = sheet_name[:31]
                                df.to_excel(writer, sheet_name=safe_sheet, index=False)
                        xlsx_buf.seek(0)

                        st.download_button(
                            "💾 Excelを保存(S)",
                            data=xlsx_buf.getvalue(),
                            file_name=f"{sec_code}_{safe_name}_financials.xlsx",
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        )

            except Exception as e:
                st.error(f"エラー: {e}")
                import traceback
                st.code(traceback.format_exc())


# ── Close content wrapper ──
st.markdown('</div>', unsafe_allow_html=True)

# ── Fixed status bar at bottom ──
now = datetime.now().strftime("%H:%M")
st.markdown(f"""
<div class="win-fixed-statusbar">
    <span class="sb" style="flex:3;">準備完了</span>
    <span class="sb" style="flex:1;">pdfplumber + XBRL/CSV</span>
    <span class="sb">{now}</span>
</div>
<div style="height:24px;"></div>
""", unsafe_allow_html=True)
