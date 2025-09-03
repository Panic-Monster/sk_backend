# -*- coding: utf-8 -*-
"""
extract_line_sections.py
从《架线施工方案》.docx 抽取：序号、放线区段、开始、结束、长度(米)
支持多表头写法；优先“放线区段/放线长度(放线段长度)”，否则回退“区段/长度”。
"""

from __future__ import annotations
import re
from typing import List, Dict, Optional
from docx import Document

# ---------- 表头识别（可按需增减同义词/正则） ----------
ALIAS_PATTERNS = {
    "seq":  [r"^序号$", r"^No\.?$", r"^编号$"],
    # section：优先含“放线”的；否则退而求其次“区段”
    "section_strong": [r"放线.?区段"],             # 更优先
    "section_weak":   [r"(^|[^地])区段$"],         # 避开“地线.*区段”
    # length：优先“放线长度/放线段长度”，否则回退“长度”
    # "length_strong":  [r"放线(段)?长度", r"放线长度", r"放线段长度"],
    "length_strong": [
        r"长度\s*[\(（]?\s*m\s*[\)）]?",  # 匹配：长度(m)、长度（m）、长度 m
        r"放线(段)?长度",
        r"放线长度",
        r"放线段长度"
    ],
    "length_weak":    [r"^长度($|[（(]m?米?km?千米?公里?[)）]$)"],
}

PILE_PAIR_RE = re.compile(
    r"([A-Z]+?\d{1,5}[A-Z]?)\s*[-—–~～至到－]+?\s*([A-Z]+?\d{1,5}[A-Z]?)",
    re.IGNORECASE
)

NUM_UNIT_RE = re.compile(
    r"([0-9]+(?:[.,][0-9]+)?)\s*(km|公里|千米|m|米)?",
    re.IGNORECASE
)

def norm(s: str) -> str:
    return re.sub(r"\s+", "", (s or "")).strip()

def flat(cell) -> str:
    return re.sub(r"[ \t\r\n]+", " ", (cell.text or "")).strip()

def match_any(text: str, patterns: List[str]) -> bool:
    t = norm(text)
    return any(re.search(p, t, re.IGNORECASE) for p in patterns)

def find_header_indices(header_cells: List[str]) -> Dict[str, Optional[int]]:
    """
    返回列索引：seq, section, length
    先强匹配；不命中再弱匹配；一个表头里可能同时出现“放线区段”和“区段”，取强匹配
    """
    idx = {"seq": None, "section": None, "length": None}

    # 强匹配 section/length
    for i, h in enumerate(header_cells):
        if idx["section"] is None and match_any(h, ALIAS_PATTERNS["section_strong"]):
            idx["section"] = i
        if idx["length"] is None and match_any(h, ALIAS_PATTERNS["length_strong"]):
            idx["length"] = i
        if idx["seq"] is None and match_any(h, ALIAS_PATTERNS["seq"]):
            idx["seq"] = i

    # 弱匹配回补
    if idx["section"] is None:
        # 避开“地线展放区段”等含“地线”的
        for i, h in enumerate(header_cells):
            if "地线" in h:
                continue
            if match_any(h, ALIAS_PATTERNS["section_weak"]):
                idx["section"] = i
                break

    if idx["length"] is None:
        for i, h in enumerate(header_cells):
            if match_any(h, ALIAS_PATTERNS["length_weak"]):
                idx["length"] = i
                break

    return idx

def pick_header_row(table) -> Optional[Dict[str, int]]:
    """
    在表前 3 行里找最可能的表头；返回列索引映射或 None
    """
    top = min(3, len(table.rows))
    best = None
    best_score = -1
    for r in range(top):
        cells = [flat(c) for c in table.rows[r].cells]
        idx = find_header_indices(cells)
        score = sum(v is not None for v in idx.values()) + \
                (1 if idx["section"] is not None and match_any(cells[idx["section"]], ALIAS_PATTERNS["section_strong"]) else 0) + \
                (1 if idx["length"]  is not None and match_any(cells[idx["length"]],  ALIAS_PATTERNS["length_strong"])  else 0)
        if (idx["section"] is not None and idx["length"] is not None) and score > best_score:
            best, best_score = {"row": r, **idx}, score
    return best

def parse_section(s: str) -> tuple[str | None, str | None]:
    if not s:
        return None, None
    s = s.replace("—", "-").replace("–", "-").replace("－", "-").replace("～", "~")
    m = PILE_PAIR_RE.search(s)
    if not m:
        return None, None
    return m.group(1), m.group(2)

def parse_length_to_m(s: str) -> Optional[float]:
    """
    解析“2.074km / 2074 m / 2,074m / 2.074 公里 / 1723.5 m”等，统一返回米
    非数字（如“利旧”）返回 None
    """
    if not s:
        return None
    s_clean = s.replace(",", "")
    m = NUM_UNIT_RE.search(s_clean)
    if not m:
        return None
    val = float(m.group(1).replace(",", "."))
    unit = (m.group(2) or "").lower()
    if unit in ("KM","km", "公里", "千米"):
        return val * 1000.0
    # 默认为米
    return val

def extract_line_sections(docx_path: str) -> List[Dict]:
    doc = Document(docx_path)
    rows_out: List[Dict] = []

    for t in doc.tables:
        header = pick_header_row(t)
        if not header:
            continue
        r0 = header["row"]
        ci_seq = header["seq"]
        ci_sec = header["section"]
        ci_len = header["length"]

        # 遍历数据行
        for r in range(r0 + 1, len(t.rows)):
            cells = [flat(c) for c in t.rows[r].cells]
            joined = "".join(cells)
            # 空行/合计/标题行跳过
            if not joined or "合计" in joined or "表头" in joined:
                continue

            def cell(i):  # 安全取单元格
                return cells[i].strip() if (i is not None and i < len(cells)) else ""

            seq = cell(ci_seq) or None
            section = cell(ci_sec)
            length_m = parse_length_to_m(cell(ci_len))
            start, end = parse_section(section)

            # 至少要有区段或能解析到起止桩
            if not (section or (start and end)):
                continue

            rows_out.append({
                "序号": seq,
                "放线区段": section,
                "开始": start,
                "结束": end,
                "长度": length_m  # 单位：米（m）
            })

    return rows_out

# 4.1/4.2 这种二级标题
_RE_L2 = re.compile(r'^\s*\d+\s*[\.．]\s*\d+\s*')
# 一级标题（“五、”“第5章”“5.” 但不是 5.1）
_RE_L1 = re.compile(
    r'^\s*(?:[一二三四五六七八九十百千]+[、\.．]\s*|第[一二三四五六七八九十百千]+章\s*|\d+\s*[、\.．](?!\s*\d)\s*)\S'
)
# “工程概况/工程概述/工程简介/标段工程概况/标段概况”
_RE_OV_KEYS = re.compile(r'(?:标段)?工程(?:概况|概述|简介)|标段工程概况|标段概况')
# 专指 “4.1 标段概况 / 4.1 工程概况 …” 这类二级标题
_RE_L2_OV = re.compile(r'^\s*\d+\s*[\.．]\s*1\s*.*?(?:概况|概述|简介)\s*$')

def extract_line_overview_v2(docx_path: str, include_heading: bool = False) -> Optional[str]:
    """
    只提“工程概况”正文（本例即 4.1 的两段）：
    - 优先从匹配“4.1 …(概况|概述|简介)”开始；
    - 若没有4.1，但有“工程概况/标段工程概况”等上级标题，则从该标题后的第一段开始；
    - 截止到下一条二级标题(4.2 …)；若没有，则到下一章的一级标题；再没有则到文末；
    - 默认不包含标题行（include_heading=False）。
    """
    paras = [ (p.text or '').strip() for p in Document(docx_path).paragraphs ]
    # 去空
    idx_map = [i for i,t in enumerate(paras) if t]
    paras = [paras[i] for i in idx_map]
    if not paras:
        return None

    n = len(paras)
    start = -1

    # A) 直接找“4.1 … 概况”
    for i, t in enumerate(paras):
        if _RE_L2_OV.match(t):
            start = i
            break

    # B) 没有 4.1：找“工程概况/标段工程概况”等上级标题，起点设为其后一行
    if start < 0:
        for i, t in enumerate(paras[: max(1, int(n*0.5)) ]):  # 偏向前半部分
            if _RE_OV_KEYS.search(t):
                start = min(i+1, n-1)  # 从标题后的首段开始
                break

    if start < 0:
        return None

    # 终点：下一条二级标题（比如 4.2 …）
    end = n
    for j in range(start + 1, n):
        if _RE_L2.match(paras[j]):
            end = j
            break
    # 若未命中二级标题，兜底到下一章一级标题
    if end == n:
        for j in range(start + 1, n):
            if _RE_L1.match(paras[j]):
                end = j
                break

    # 根据是否包含标题行进行裁切
    slice_start = start if include_heading else min(start + 1, end)
    if slice_start >= end:
        return None

    text = "\n".join(paras[slice_start:end]).strip()
    return text or None



if __name__ == "__main__":
    # path2 = r"E:\company\code\sk_backend\app\static\新版跨输电线路\架线施工方案\6、一般段架线施工方案.docx"
    path2 = r"E:\company\code\sk_backend\app\static\新版跨输电线路\架线施工方案\6、张力架线施工方案.docx"
    # path2 = r"E:\company\code\sk_backend\app\static\青豫线\架线施工方案\3.青豫甘1标架线施工方案9月15日.docx"
    data = extract_line_sections(path2)
    overview = extract_line_overview_v2(path2)
    import json
    print(json.dumps(overview, ensure_ascii=False, indent=2))




































