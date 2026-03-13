"""XBRL表示リンク（_pre.xml）解析 — 財務諸表の階層構造を取得"""

import glob
import os
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

from lxml import etree


NS = {
    "link": "http://www.xbrl.org/2003/linkbase",
    "xlink": "http://www.w3.org/1999/xlink",
}

# 財務三表のroleキーワード
STATEMENT_ROLES = {
    "bs": "ConsolidatedBalanceSheet",
    "pl": "ConsolidatedStatementOfIncome",
    "cf": "ConsolidatedStatementOfCashFlows",
}

# メタデータ要素（階層構造に含めない）
SKIP_SUFFIXES = {"Heading", "Table", "LineItems", "Axis", "Member"}


@dataclass
class HierarchyNode:
    """階層構造のノード"""
    element_name: str       # XBRL要素名 (e.g., jppfs_cor_CashAndDeposits)
    csv_element_id: str     # CSV要素ID (e.g., jppfs_cor:CashAndDeposits)
    label_ja: str           # 日本語ラベル
    is_abstract: bool       # セクション見出しか
    depth: int              # 階層の深さ
    children: list["HierarchyNode"] = field(default_factory=list)


def find_xbrl_files(xbrl_dir: str) -> tuple[str, str]:
    """展開済みXBRLディレクトリからpre.xmlとlab.xmlを見つける"""
    pre_files = glob.glob(os.path.join(xbrl_dir, "**", "*_pre.xml"), recursive=True)
    lab_files = glob.glob(os.path.join(xbrl_dir, "**", "*_lab.xml"), recursive=True)

    # lab-en.xml を除外（日本語ラベルが欲しい）
    lab_files = [f for f in lab_files if "lab-en" not in f]

    if not pre_files:
        raise FileNotFoundError(f"_pre.xml が見つかりません: {xbrl_dir}")
    if not lab_files:
        raise FileNotFoundError(f"_lab.xml が見つかりません: {xbrl_dir}")

    return pre_files[0], lab_files[0]


def _xbrl_elem_to_csv_id(elem_name: str) -> str:
    """
    XBRL要素名をCSVの要素IDフォーマットに変換。
    jppfs_cor_CashAndDeposits → jppfs_cor:CashAndDeposits
    """
    known_prefixes = [
        "jppfs_cor_",
        "jpcrp_cor_",
        "jpdei_cor_",
        "jpigp_cor_",
    ]
    for prefix in known_prefixes:
        if elem_name.startswith(prefix):
            ns_part = prefix[:-1]
            local = elem_name[len(prefix):]
            return f"{ns_part}:{local}"

    # 企業固有拡張タクソノミ (e.g., jpcrp030000..._E00464-000_SomeName)
    # _E + 5数字 + - + 3数字 + _ のパターンを探す
    import re
    m = re.search(r"(_E\d{5}-\d{3}_)", elem_name)
    if m:
        idx = m.start()
        prefix_part = elem_name[:idx + len(m.group(1)) - 1]
        local_part = elem_name[idx + len(m.group(1)):]
        return f"{prefix_part}:{local_part}"

    return elem_name


def _build_label_map(lab_path: str) -> dict[str, str]:
    """_lab.xmlから要素名→日本語ラベルのマッピングを構築"""
    tree = etree.parse(lab_path)
    root = tree.getroot()

    # locator: label_attr → element_name
    loc_to_elem = {}
    for loc in root.findall(".//link:loc", NS):
        href = loc.get(f"{{{NS['xlink']}}}href", "")
        label_attr = loc.get(f"{{{NS['xlink']}}}label", "")
        elem = href.split("#")[-1] if "#" in href else href
        loc_to_elem[label_attr] = elem

    # labelArc: locator_label → resource_label
    arc_map: dict[str, list[str]] = defaultdict(list)
    for arc in root.findall(".//link:labelArc", NS):
        f = arc.get(f"{{{NS['xlink']}}}from", "")
        t = arc.get(f"{{{NS['xlink']}}}to", "")
        arc_map[f].append(t)

    # resource: resource_label → text
    resource_texts = {}
    for lab_elem in root.findall(".//link:label", NS):
        lab_attr = lab_elem.get(f"{{{NS['xlink']}}}label", "")
        lang = lab_elem.get("{http://www.w3.org/XML/1998/namespace}lang", "")
        role = lab_elem.get(f"{{{NS['xlink']}}}role", "")
        # 標準ラベル（verboseLabel等ではなく）
        if lang == "ja" and ("label" in role.lower() and "verbose" not in role.lower()):
            resource_texts[lab_attr] = lab_elem.text or ""

    # 結合: element_name → Japanese label
    elem_to_ja = {}
    for loc_label, elem_name in loc_to_elem.items():
        if loc_label in arc_map:
            for res_label in arc_map[loc_label]:
                if res_label in resource_texts:
                    elem_to_ja[elem_name] = resource_texts[res_label]
                    break

    return elem_to_ja


def _parse_single_role(
    pre_root: etree._Element,
    role_keyword: str,
    label_map: dict[str, str],
    exclude: str = "Notes",
) -> list[HierarchyNode]:
    """1つのroleの表示リンクから階層構造を構築"""

    target_plink = None
    for plink in pre_root.findall(".//link:presentationLink", NS):
        role = plink.get(f"{{{NS['xlink']}}}role", "")
        if role_keyword in role and (not exclude or exclude not in role):
            target_plink = plink
            break

    if target_plink is None:
        return []

    # locator: label → element_name
    locs = {}
    for loc in target_plink.findall("link:loc", NS):
        label = loc.get(f"{{{NS['xlink']}}}label", "")
        href = loc.get(f"{{{NS['xlink']}}}href", "")
        elem = href.split("#")[-1] if "#" in href else href
        locs[label] = elem

    # arc: parent → [(child, order)]
    children_map: dict[str, list[tuple[str, float]]] = defaultdict(list)
    all_children = set()
    for arc in target_plink.findall("link:presentationArc", NS):
        f = arc.get(f"{{{NS['xlink']}}}from", "")
        t = arc.get(f"{{{NS['xlink']}}}to", "")
        order = float(arc.get("order", 0))
        children_map[f].append((t, order))
        all_children.add(t)

    for k in children_map:
        children_map[k].sort(key=lambda x: x[1])

    # ルートノードの特定
    roots = [k for k in children_map if k not in all_children]

    # 既に訪問した要素を追跡（重複表示防止）
    visited_as_parent = set()

    def build_nodes(label: str, depth: int) -> list[HierarchyNode]:
        elem = locs.get(label, "")
        short = elem.split("_")[-1] if "_" in elem else elem

        # メタデータ要素はスキップ（子は展開する）
        if any(short.endswith(s) for s in SKIP_SUFFIXES):
            nodes = []
            if label in children_map:
                for child_label, _ in children_map[label]:
                    nodes.extend(build_nodes(child_label, depth))
            return nodes

        is_abstract = "Abstract" in short
        csv_id = _xbrl_elem_to_csv_id(elem)

        # 日本語ラベル
        ja = label_map.get(elem, "")
        if not ja:
            ja = short.replace("Abstract", "")

        # この要素が子を持つ場合（BSの取得原価→累計→純額パターン）
        has_children = label in children_map

        # 親として展開済みならリーフとしても再表示しない
        if not is_abstract and elem in visited_as_parent:
            return []

        if has_children and not is_abstract:
            visited_as_parent.add(elem)

        node = HierarchyNode(
            element_name=elem,
            csv_element_id=csv_id,
            label_ja=ja,
            is_abstract=is_abstract,
            depth=depth,
        )
        result = [node]

        if label in children_map:
            child_depth = depth + 1
            for child_label, _ in children_map[label]:
                result.extend(build_nodes(child_label, child_depth))

        return result

    all_nodes = []
    for r in roots:
        all_nodes.extend(build_nodes(r, 0))

    return all_nodes


def parse_hierarchy(xbrl_dir: str) -> dict[str, list[HierarchyNode]]:
    """
    XBRLディレクトリから財務三表の階層構造を解析。

    返却:
        {"bs": [...], "pl": [...], "cf": [...]} 各表のHierarchyNodeリスト
    """
    pre_path, lab_path = find_xbrl_files(xbrl_dir)
    pre_tree = etree.parse(pre_path)
    pre_root = pre_tree.getroot()
    label_map = _build_label_map(lab_path)

    result = {}
    for key, role_keyword in STATEMENT_ROLES.items():
        nodes = _parse_single_role(pre_root, role_keyword, label_map)
        result[key] = nodes

    return result
