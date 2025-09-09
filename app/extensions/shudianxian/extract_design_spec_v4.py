# -*- coding: utf-8 -*-
"""
施工图设计说明书提取（文本+表格+LLM仲裁，光缆双型号）
- 风速/覆冰：仅正文抽取
- 型号：正则候选 + LLM(models_v2) + 表证打分优先 + 地线金属优先
- 光缆最多两条，分配到 光缆1/光缆2
- 型号确认后，才回表按“型号列 + 行标签”取参数
"""

from __future__ import annotations
import re
import json
from typing import List, Dict, Tuple, Optional, Mapping

from docx import Document

from app.config.prompt_engine import render_prompt, reconcile_models
from app.utils.llm_client import LLMClient

try:
    from flask import current_app
except Exception:
    current_app = None

# ------------------------- 基础工具 -------------------------

def norm(s: str) -> str:
    if not isinstance(s, str):
        return ""
    s = (s.replace("—", "-").replace("－", "-").replace("–", "-").replace("−", "-")
           .replace("～", "~").replace("／", "/").replace("×", "x")
           .replace("\u00A0", " ").replace("\t", " "))
    s = re.sub(r"[ ]+", " ", s)
    return s.strip()

def read_docx_to_lines_and_tables(doc_path: str) -> tuple[list[str], list[list[list[str]]]]:
    doc = Document(doc_path)
    lines: List[str] = []
    tables: List[List[List[str]]] = []
    for p in doc.paragraphs:
        t = p.text.strip()
        if t:
            lines.append(norm(t))
    for tb in doc.tables:
        grid = []
        for row in tb.rows:
            row_vals = []
            for cell in row.cells:
                txt = "\n".join(norm(p.text) for p in cell.paragraphs if p.text.strip())
                row_vals.append(txt)
            grid.append(row_vals)
        tables.append(grid)
    return lines, tables

def uniq_keep_order(items: List[str]) -> List[str]:
    seen = set(); out=[]
    for x in items:
        k = (x or "").strip()
        if not k: continue
        kk = re.sub(r"[\s\-]", "", k.lower())
        if kk in seen: continue
        seen.add(kk); out.append(k.strip())
    return out

def cleanup_value(v: str) -> str:
    if not v: return ""
    v = v.strip()
    v = re.sub(r"[，,。；;、]+$", "", v)
    return v

# ------------------------- 文本：风速 / 覆冰 -------------------------

NUM = r"[0-9]+(?:\.[0-9]+)?"
RE_WIND_LIST = re.compile(
    r"(?:基本)?风速[^。\n\r]*?((?:" + NUM + r")\s*(?:m\s*/\s*s|m/?s|米/?秒)(?:\s*[、/,；;]\s*(?:" + NUM + r")\s*(?:m\s*/\s*s|m/?s|米/?秒))*)",
    re.I,
)
RE_WIND_SINGLE = re.compile(
    r"(?:设计)?风速(?:(?:为|[:：]|取值为|取值|约)\s*|.{0,12}?)(" + NUM + r")\s*(?:m\s*/\s*s|m/?s|米/?秒)",
    re.I,
)
RE_ICE_LIST = re.compile(
    r"(?:覆冰|冰)[^。\n\r]*?((?:" + NUM + r")\s*(?:mm|毫米)(?:\s*[、/,；;]\s*(?:" + NUM + r")\s*(?:mm|毫米))*)",
    re.I,
)
RE_ICE_SINGLE = re.compile(
    r"覆冰厚度(?:(?:为|[:：]|取值为|取值|约)\s*|.{0,12}?)(" + NUM + r")\s*(?:mm|毫米)",
    re.I,
)
def pick_wind(text: str) -> str:
    m = RE_WIND_LIST.search(text)
    if m:
        raw = m.group(1)
        items = re.findall(r"(" + NUM + r")\s*(?:m\s*/\s*s|m/?s|米/?秒)", raw, flags=re.I)
        items = uniq_keep_order(items)
        if items:
            return "、".join([f"{a}m/s" for a in items])
    m = RE_WIND_SINGLE.search(text)
    if m:
        return f"{m.group(1)}m/s"
    return ""

def pick_ice(text: str) -> str:
    m = RE_ICE_LIST.search(text)
    if m:
        raw = m.group(1)
        items = re.findall(r"(" + NUM + r")\s*(?:mm|毫米)", raw, flags=re.I)
        items = uniq_keep_order(items)
        if items:
            return "、".join([f"{a}mm" for a in items])
    m = RE_ICE_SINGLE.search(text)
    if m:
        return f"{m.group(1)}mm"
    return ""

# ------------------------- 文本：型号候选（导线/地线/光缆） -------------------------

# —— 导线 —— #
PAT_CONDUCTOR_BASE_FLEX = r"JL\s*\d?\s*/\s*G\s*\d\s*A\s*-\s*\d+\s*/\s*\d+"
RE_CONDUCTOR_CTX = [
    re.compile(r"导线[\s\S]{0,40}?(?:均?采用|采用|选用|为|型号为)[\s\S]{0,60}?(?:\d+\s*[x×]\s*)?(" + PAT_CONDUCTOR_BASE_FLEX + r")", re.I),
    re.compile(r"(?:采用|选用)[\s\S]{0,30}?(?:\d+\s*[x×]\s*)?(" + PAT_CONDUCTOR_BASE_FLEX + r")[\s\S]{0,20}?型?钢芯铝绞线", re.I),
    re.compile(r"(" + PAT_CONDUCTOR_BASE_FLEX + r")", re.I),
]
def extract_conductor_models(text: str) -> list[str]:
    cands: list[str] = []
    for pat in RE_CONDUCTOR_CTX:
        cands += [m.group(1) for m in pat.finditer(text)]
    cands = [re.sub(r"\s+", "", x) for x in cands]
    return uniq_keep_order(cands)

# —— 地线（金属）：前缀白名单 + 语义就近 —— #
try:
    from flask import current_app
    _METAL_PREFIXES = current_app.config.get("METAL_GROUND_PREFIXES", ["JLB"])
except Exception:
    _METAL_PREFIXES = ["JLB"]

_METAL_PREFIXES_RE = "|".join(re.escape(p) for p in _METAL_PREFIXES)

# 仅匹配类似 JLB20A-150、JLB-150 这种（必须有“-数字”）
RE_GW_METAL = re.compile(rf"((?:{_METAL_PREFIXES_RE})[A-Z0-9]*-\d{{2,4}}(?:\.\d+)?)", re.I)

# 语义就近：型号 + “型? 铝包钢绞线” 也作为地线（金属）
RE_GW_METAL_CTX = re.compile(r"([A-Z][A-Z0-9\-\.]{2,})\s*型?\s*铝包钢绞线", re.I)

# 反向过滤：像 JL1/G3A-1250/70 这种是导线，不允许进地线候选
RE_CONDUCTOR_LIKE = re.compile(r"JL\s*\d+\s*/\s*G", re.I)

def extract_metal_ground_models(text: str) -> list[str]:
    out = []
    out += [m.group(1) for m in RE_GW_METAL.finditer(text)]
    out += [m.group(1) for m in RE_GW_METAL_CTX.finditer(text)]
    # 过滤任何“类似导线”的命中（例如 JL1/G...）
    out = [x for x in out if not RE_CONDUCTOR_LIKE.search(x)]
    return uniq_keep_order(out)

# —— 光缆 —— #
BASE_OPGW = r"OPGW[\-\s]*\d[0-9A-Za-z\.\(\)\/\-]*"
BASE_ADSS = r"ADSS[\-\s]*\d[0-9A-Za-z\.\(\)\/\-]*"
RE_OPGW = re.compile(rf"({BASE_OPGW})", re.I)
RE_ADSS = re.compile(rf"({BASE_ADSS})", re.I)
def extract_cable_models_in_order(text: str) -> list[str]:
    items = []
    items += [m.group(1) for m in RE_OPGW.finditer(text)]
    items += [m.group(1) for m in RE_ADSS.finditer(text)]
    return uniq_keep_order(items)

# ------------------------- 表格：按“型号列 + 行标签”取值 -------------------------
ROW_PATTERNS = {
    "总截面": re.compile(r"(?:计算\s*)?(?:总\s*)?截面(?:面积)?", re.I),
    "外径": re.compile(r"(?:外径|直径)", re.I),
    "弹性模量": re.compile(r"(?:综合)?\s*弹性(?:模量|系数)", re.I),
    "膨胀系数": re.compile(r"(?:线|温度)?\s*膨胀系(?:数)?|综合(?:线|温度)?膨胀系(?:数)?", re.I),
    "计算重量": re.compile(r"(?:单位质量|单位重量|计算质量|计算重量)", re.I),
    "额定拉断力": re.compile(r"(?:额定|最小)?(?:破断)?拉断?力", re.I),
    "安全系数": re.compile(r"安全系数", re.I),
    "_截面积块": re.compile(r"计算?\s*截面积", re.I),
    "_总行": re.compile(r"(?:^|[^一-龥])(总|合计)(?:$|[^一-龥])", re.I),
}
NUM_MM2 = re.compile(r"(" + NUM + r")\s*(?:mm2|mm²|mm\^?2)", re.I)

def _normalize_model_for_match(m: str) -> str:
    return re.sub(r"[\s\-]", "", (m or "")).lower()

def _find_model_cells(grid: list[list[str]], model_norm: str) -> list[tuple[int,int]]:
    hits = []
    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if not cell: continue
            if model_norm in _normalize_model_for_match(cell):
                hits.append((r, c))
    return hits

def _find_row_by_label(grid: list[list[str]], pat: re.Pattern, prefer_left=True) -> int | None:
    best = None; best_score = 10**9
    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if not cell: continue
            if pat.search(cell):
                score = c if prefer_left else 0
                if score < best_score:
                    best, best_score = r, score
    return best

def _find_total_in_block(grid, start_r: int, col_j: int, max_down: int = 8) -> str | None:
    """
    在以 start_r 为起点的几行里，找到“总截面”的值：
    1) 优先：任意单元格包含“总截面”的行 -> 取该行本型号列的值；
    2) 次选：行首两列包含“总/合计”的行 -> 取该行本型号列的值；
    3) 兜底：从该列向下扫描，挑最后一个“单值（不含 / ）”的数。
    """
    lo = start_r
    hi = min(start_r + max_down, len(grid))

    # 1) 直接命中“总截面”
    for rr in range(lo, hi):
        row = grid[rr]
        if any(("总截面" in (cell or "")) for cell in row):
            v = row[col_j] if col_j < len(row) else ""
            v = cleanup_value(v or "")
            if v:
                return v

    # 2) “总/合计”在左侧两列
    for rr in range(lo, hi):
        row = grid[rr]
        left = " ".join((row[0] or "", row[1] or "")) if len(row) >= 2 else (row[0] if row else "")
        if ROW_PATTERNS["_总行"].search(left or ""):
            v = row[col_j] if col_j < len(row) else ""
            v = cleanup_value(v or "")
            if v:
                return v

    # 3) 兜底：取该列里最后一个“单值”（不含 / ）
    cand = []
    for rr in range(lo, hi):
        row = grid[rr]
        raw = row[col_j] if col_j < len(row) else ""
        if raw and "/" not in raw and re.search(NUM, raw):
            cand.append(cleanup_value(raw))
    if cand:
        return cand[-1]
    return None

def extract_by_model_from_tables(
    tables: list[list[list[str]]],
    model: str,
    header_hint: str | None = None
) -> dict[str, str]:
    """
    按“型号列”回表取参数（更稳的新实现）
    - 更稳的列定位：表头下一行 -> 表头本行 -> 全表计数最多列
    - “总截面”严格模式：只在“总截面行/截面积块附近”取值，命不到就空，不兜底到随意数字
    - header_hint: "导线" / "地线" / None，用于预筛表（只看前5行含关键词的表）
    """
    import re

    if not model:
        return {}

    # ---------- 本函数自带的工具 ----------
    def _norm_cell(s: str) -> str:
        s = (s or "")
        s = s.replace("—", "-").replace("－", "-").replace("–", "-")
        return re.sub(r"\s*-\s*", "-", s)

    SPLIT_PREFIX = re.compile(r"^\s*\d+\s*[x×X]\s*", re.I)  # 2x/6×
    def _base_model(s: str) -> str:
        return SPLIT_PREFIX.sub("", _norm_cell(s).strip())

    def _normalize_model_for_match(s: str) -> str:
        # 用于全表粗包含匹配的key
        return re.sub(r"[\s\-]", "", _base_model(s)).lower()

    NUM = r"[0-9]+(?:\.[0-9]+)?"

    # 行标签正则（若外部已有 ROW_PATTERNS，会优先用外部）
    _ROW_PATS = globals().get("ROW_PATTERNS") or {
        "外径": re.compile(r"(?:外径|直径)", re.I),
        "弹性模量": re.compile(r"(?:综合)?\s*弹性(?:模量|系数)", re.I),
        "膨胀系数": re.compile(r"(?:线|温度)?\s*膨胀系(?:数)?|综合(?:线|温度)?膨胀系(?:数)?", re.I),
        "计算重量": re.compile(r"(?:单位质量|单位重量|计算质量|计算重量)", re.I),
        "额定拉断力": re.compile(r"(?:额定|最小)?(?:破断)?拉断?力|计算拉断力", re.I),
        "安全系数": re.compile(r"安全系数", re.I),
        "_截面积块": re.compile(r"截面积", re.I),
        "_总行": re.compile(r"(?:^|[^一-龥])(总|合计)(?:$|[^一-龥])", re.I),
    }

    def _grid_has_header(grid: list[list[str]], hint: str) -> bool:
        if not hint:
            return True
        head = grid[:5]
        kws = [hint, f"{hint}型号", "型号"]
        for row in head:
            for cell in row:
                c = cell or ""
                if any(k in c for k in kws):
                    return True
        return False

    def _find_row_by_label(grid: list[list[str]], pat: re.Pattern) -> int | None:
        best, best_c = None, 10**9
        for r, row in enumerate(grid):
            for c, cell in enumerate(row):
                if cell and pat.search(cell):
                    if c < best_c:
                        best, best_c = r, c
        return best

    def _find_model_cells(grid: list[list[str]], model_norm_key: str) -> list[tuple[int, int]]:
        hits = []
        for r, row in enumerate(grid):
            for c, cell in enumerate(row):
                key = re.sub(r"[\s\-]", "", _base_model(cell or "")).lower()
                if model_norm_key and model_norm_key in key:
                    hits.append((r, c))
        return hits

    def _find_column_index(rows: list[list[str]], header_label: str, target_text: str) -> int | None:
        """
        列定位顺序：
          1) 含 header_label 的表头行的“下一行”
          2) 表头本行
          3) 全表统计，命中最多的列
        """
        if not rows or not target_text:
            return None
        tgt = _base_model(target_text)

        # 1) 表头行
        hdr_idx = None
        for i, r in enumerate(rows[:8]):  # 头8行足够
            if any(header_label in (c or "") for c in r):
                hdr_idx = i
                break

        # 2) 表头下一行
        if hdr_idx is not None and hdr_idx + 1 < len(rows):
            for j, cell in enumerate(rows[hdr_idx + 1]):
                if tgt and tgt in _base_model(cell):
                    return j

        # 3) 表头本行
        if hdr_idx is not None:
            for j, cell in enumerate(rows[hdr_idx]):
                if tgt and tgt in _base_model(cell):
                    return j

        # 4) 全表计数
        col_hits: dict[int, int] = {}
        for r in rows:
            for j, cell in enumerate(r):
                if tgt and tgt in _base_model(cell):
                    col_hits[j] = col_hits.get(j, 0) + 1
        if col_hits:
            return max(col_hits.items(), key=lambda kv: kv[1])[0]
        return None



    # ---------- 开始回表 ----------
    wanted = ["总截面", "外径", "弹性模量", "膨胀系数", "计算重量", "额定拉断力", "安全系数"]
    filled = {k: False for k in wanted}
    result: dict[str, str] = {}
    model_norm_key = _normalize_model_for_match(model)

    for grid in tables or []:
        if not grid:
            continue

        # 按 hint 预筛表
        if header_hint:
            if header_hint == "导线" and not _grid_has_header(grid, "导线"):
                continue
            if header_hint == "地线" and not _grid_has_header(grid, "地线"):
                continue

        # —— 列定位（先表头，再兜底）——
        header_for_find = "型号"
        if header_hint == "导线":
            header_for_find = "导线型号"
        elif header_hint == "地线":
            header_for_find = "地线型号"

        j = _find_column_index(grid, header_for_find, model)
        if j is None:
            # 兜底：用命中单元格投票列
            cells = _find_model_cells(grid, model_norm_key)
            if cells:
                from collections import Counter
                j = Counter(c for _, c in cells).most_common(1)[0][0]
        if j is None:
            continue  # 这一张表找不到该型号列

        # —— 按行标签取值 —— #
        def _take_by_pat(logical_key: str, pat: re.Pattern):
            if filled[logical_key]:
                return
            ridx = _find_row_by_label(grid, pat)
            if ridx is None:
                return
            row = grid[ridx]
            if j < len(row):
                v = (row[j] or "").strip()
                if v:
                    result[logical_key] = v
                    filled[logical_key] = True

        _take_by_pat("外径", _ROW_PATS["外径"])
        _take_by_pat("弹性模量", _ROW_PATS["弹性模量"])
        _take_by_pat("膨胀系数", _ROW_PATS["膨胀系数"])
        _take_by_pat("计算重量", _ROW_PATS["计算重量"])
        _take_by_pat("额定拉断力", _ROW_PATS["额定拉断力"])
        _take_by_pat("安全系数", _ROW_PATS["安全系数"])

        # —— 总截面（严格） —— #
        if not filled["总截面"]:
            v = find_total_area_value_strict(grid, j)
            if v:
                result["总截面"] = v
                filled["总截面"] = True

        if all(filled.values()):
            break

    return result

# == NEW: 严格模式的“总截面”获取 ==
def find_total_area_value_strict(grid: List[List[str]], col_j: int) -> Optional[str]:
    """
    只在“总截面行 / 截面积块附近”取值；无则返回空串。
    不使用“整列最后一个数字”的兜底，避免取到 100 这类误值。
    """
    def _val(r: int) -> str:
        return cleanup_value(grid[r][col_j]) if (0 <= r < len(grid) and col_j < len(grid[r])) else ""

    # 1) 直接找含“总截面”的行
    for rr, row in enumerate(grid):
        if any("总截面" in (cell or "") for cell in row):
            v = _val(rr)
            if v:
                return v

    # 2) 若存在“截面积块”，在其下方 8 行内找“总/合计”
    start_r = _find_row_by_label(grid, ROW_PATTERNS["_截面积块"])
    if start_r is not None:
        lo, hi = start_r + 1, min(start_r + 9, len(grid))
        for rr in range(lo, hi):
            row = grid[rr]
            left = " ".join((row[0] or "", row[1] or "")) if len(row) >= 2 else (row[0] if row else "")
            if ROW_PATTERNS["_总行"].search(left or ""):
                v = _val(rr)
                if v:
                    return v
    # 没有就返回空
    return None

# --- INSERT after _find_total_in_block(...): helper for robust "总截面" ---
def find_total_area_value(grid: List[List[str]], col_j: int) -> Optional[str]:
    """
    稳妥获取“总截面”：
      A) 找到“截面积块”起始行（含“截面积”/“截面积(mm2)”等）
      B) 仅在该块下方 8 行内搜索：
         1. 含“总截面”的行 -> 取该列
         2. 左两列含“总/合计”的行 -> 取该列
         3. 兜底：该列内最后一个“不含 / 的数字”
      C) 若整表都找不到“截面积块”，再做全表宽松搜索（顺序同 B）
    """
    if not grid or col_j is None:
        return None

    def _cleanup(v: str) -> str:
        return cleanup_value(v or "")

    # A) 找“截面积块”行
    start_r = _find_row_by_label(grid, ROW_PATTERNS["_截面积块"])
    search_ranges = []
    if start_r is not None:
        search_ranges.append((start_r + 1, min(start_r + 9, len(grid))))  # 块内
    # 兜底：全表
    search_ranges.append((0, len(grid)))

    for lo, hi in search_ranges:
        # 1) 含“总截面”的行
        for rr in range(lo, hi):
            row = grid[rr]
            if any("总截面" in (cell or "") for cell in row):
                if col_j < len(row):
                    v = _cleanup(row[col_j])
                    if v:
                        return v
        # 2) 左两列“总/合计”
        for rr in range(lo, hi):
            row = grid[rr]
            left = " ".join((row[0] or "", row[1] or "")) if len(row) >= 2 else (row[0] if row else "")
            if ROW_PATTERNS["_总行"].search(left or ""):
                if col_j < len(row):
                    v = _cleanup(row[col_j])
                    if v:
                        return v
        # 3) 兜底：该段内该列最后一个不含“/”的数字
        cand = []
        for rr in range(lo, hi):
            row = grid[rr]
            if col_j < len(row):
                raw = row[col_j] or ""
                if raw and ("/" not in raw) and re.search(NUM, raw):
                    cand.append(_cleanup(raw))
        if cand:
            return cand[-1]
    return None
# --- END INSERT ---


# ------------------------- 上模窗口：触发词 + 正则邻近 -------------------------

def build_window(lines: list[str],
                 triggers: list[str],
                 regexes: list[re.Pattern] | None = None,
                 before: int = 1, after: int = 2,
                 max_chars: int = 4000) -> str:
    try:
        if current_app:
            max_chars = int(current_app.config.get("LLM_MAX_CHARS", max_chars))
    except Exception:
        pass

    hit_idx = set()
    # A) 触发词邻近
    for i, ln in enumerate(lines):
        if any(t in ln for t in triggers):
            for j in range(max(0, i-before), min(len(lines), i+after+1)):
                hit_idx.add(j)
    # B) 正则邻近
    if regexes:
        for i, ln in enumerate(lines):
            if any((p.search(ln) if hasattr(p, "search") else False) for p in regexes):
                for j in range(max(0, i-before), min(len(lines), i+after+1)):
                    hit_idx.add(j)

    if not hit_idx:
        text = "\n".join(lines)
    else:
        text = "\n".join(lines[i] for i in sorted(hit_idx))
    return text[:max_chars]

# ------------------------- 主流程 -------------------------

PARAMS = [
    "跨越地点设计风速", "跨越地点覆冰厚度",
    "导线型号", "导线型号_全部",
    "导线总截面", "导线外径", "导线弹性模量", "导线膨胀系数",
    "导线计算重量", "导线额定拉断力", "导线安全系数",
    "地线型号",
    "地线总截面", "地线外径", "地线弹性模量", "地线膨胀系数",
    "地线计算重量", "地线额定拉断力", "地线安全系数",
    "光缆1型号", "光缆1总截面", "光缆1外径", "光缆1弹性模量", "光缆1膨胀系数", "光缆1计算重量", "光缆1额定拉断力", "光缆1安全系数",
    "光缆2型号", "光缆2总截面", "光缆2外径", "光缆2弹性模量", "光缆2膨胀系数", "光缆2计算重量", "光缆2额定拉断力", "光缆2安全系数",
]

def extract(doc_path: str, use_llm: bool = True) -> Dict[str, str]:
    lines, tables = read_docx_to_lines_and_tables(doc_path)
    text = "\n".join(lines)
    out: Dict[str, str] = {k: "" for k in PARAMS}

    # 1) 文本-only：风速/覆冰
    out["跨越地点设计风速"] = pick_wind(text)
    out["跨越地点覆冰厚度"] = pick_ice(text)

    # 2) 文本：规则候选
    cond_regex = extract_conductor_models(text)
    gw_regex   = extract_metal_ground_models(text)
    cab_regex  = extract_cable_models_in_order(text)
    regex_candidates: Mapping[str, List[str]] = {
        "conductor_candidates": cond_regex,
        "ground_candidates": gw_regex,
        "cable_candidates": cab_regex
    }

    # 3) LLM（models_v2 schema）+ 仲裁
    llm_obj: dict = {}
    if use_llm:
        win_text = "\n".join([
            build_window(lines, ["导线","采用","型号"], RE_CONDUCTOR_CTX, max_chars=4000),
            build_window(lines, ["地线","铝包钢","OPGW","ADSS","光缆","采用"], [RE_GW_METAL, RE_GW_METAL_CTX, RE_OPGW, RE_ADSS], max_chars=4000),
        ])[:4000]

        system_prompt, user_prompt = render_prompt(
            ns="design_spec", schema_key="models_v2",
            window=win_text, candidates=regex_candidates
        )

        try:
            llm = (LLMClient.from_app_config(current_app.config.copy()) if current_app else LLMClient.from_env())
        except Exception:
            llm = LLMClient.from_env()

        if llm and llm.ready:
            # 关键：prompt="{text}"，text=user_prompt
            llm_obj = llm.ask_json("{text}", user_prompt, system=system_prompt) or {}
        else:
            llm_obj = {}
    # 这种情况需要针对在表格中提取参数的情况
    picked = reconcile_models(
        tables=tables,
        regex_candidates=regex_candidates,
        llm_obj=llm_obj or {},
        prefer_table=True,
        prefer_ground_metal=True,
        allow_optical_as_ground=False,
        cable_limit=2
    )
    out.update({k: v for k, v in picked.items() if v})

    # 4) 型号确认后 → 回表取参数
    def backfill(prefix: str, model_key: str, header_hint: str | None = None):
        model = out.get(model_key, "")
        if not model:
            return
        vals = extract_by_model_from_tables(tables, model, header_hint=header_hint)
        if not vals:
            return
        mapping = {
            f"{prefix}总截面": "总截面",
            f"{prefix}外径": "外径",
            f"{prefix}弹性模量": "弹性模量",
            f"{prefix}膨胀系数": "膨胀系数",
            f"{prefix}计算重量": "计算重量",
            f"{prefix}额定拉断力": "额定拉断力",
            f"{prefix}安全系数": "安全系数",
        }
        for k, v in mapping.items():
            out[k] = vals.get(v, "") or out.get(k, "")

    # 注意：这里分别限表
    backfill("导线", "导线型号", header_hint="导线")
    backfill("地线", "地线型号", header_hint="地线")
    # 光缆参数通常不在总说明书里，这里不强行限表（留空即可）
    backfill("光缆1", "光缆1型号", header_hint=None)
    backfill("光缆2", "光缆2型号", header_hint=None)

    return out

# 命令行快速测试：python extract_design_spec_v2.py <docx_path>
if __name__ == "__main__":
    import sys
    p = sys.argv[1] if len(sys.argv) > 1 else ""
    if not p:
        print("用法: python extract_design_spec_v2.py <docx_path>")
        raise SystemExit(1)
    print(json.dumps(extract(p, use_llm=True), ensure_ascii=False, indent=2))
