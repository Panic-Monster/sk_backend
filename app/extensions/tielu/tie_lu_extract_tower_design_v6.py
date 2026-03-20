# -*- coding: utf-8 -*-
"""
统一抽取《杆塔/塔位明细表》 -> 只提取指定字段：塔号、杆塔型式、全高m、呼高m
"""

from __future__ import annotations
import re, zipfile, json
from typing import List, Dict, Optional, Tuple, Any
from xml.etree import ElementTree as ET
from dataclasses import dataclass

# ---------------- DOCX helpers ----------------
NS = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}

# ---------------- 塔形结构表相关定义 ----------------
# 塔形结构表表头正则
TOWER_STRUCTURE_HEADER_PATTERNS: Dict[str, List[re.Pattern]] = {
    "塔型": [ re.compile(r'(塔型|塔型号|塔型式)', re.I) ],
    "导线横担长度m": [ re.compile(r'(导线横担长度|导线横担)', re.I) ],
    "地线横担长度m": [ re.compile(r'(地线横担长度|地线横担)', re.I) ],
}

@dataclass
class TowerStructureRow:
    tower_model: str  # 塔型
    conductor_crossarm_length: Optional[str]  # 导线横担长度m
    ground_crossarm_length: Optional[str]  # 地线横担长度m

def _tc_text(tc) -> str:
    return "".join((t.text or "") for t in tc.findall(".//w:t", NS)).strip()

def _table_to_matrix(tbl) -> List[List[str]]:
    return [[_tc_text(tc) for tc in tr.findall(".//w:tc", NS)] for tr in tbl.findall(".//w:tr", NS)]

def load_tables(docx_path: str) -> List[List[List[str]]]:
    with zipfile.ZipFile(docx_path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    return [_table_to_matrix(tbl) for tbl in root.findall(".//w:tbl", NS)]

# ---------------- Rules & utils ----------------
# 杆塔号：仅接受1~4字母 + 数字，避免把“G1A-400/50”误判为塔号
TOWER_NO_RE = re.compile(r'^([A-Za-z]{1,4})0*(\d{1,5})$', re.I)
SPAN_PAIR_RE  = re.compile(r'^\s*(\d+(?:\.\d+)?)\s*[\/\\]\s*(\d+(?:\.\d+)?)\s*$')
CN_RE         = re.compile(r'[\u4e00-\u9fff]')
WS_RE         = re.compile(r'[\s\u3000]+')  # 半角/全角空白

# 角度宽松匹配（分符号很多样：′ ' ’ `）
_PRIME = r"[′'’`]"
ANGLE_RE = re.compile(rf"(?:左|右)?\s*\d{{1,3}}°\s*\d{{1,2}}{_PRIME}")

# ---- 表头正则：匹配列名到标准键 ----
HEADER_PATTERNS: Dict[str, List[re.Pattern]] = {
    "塔号": [ re.compile(r'(塔号|塔位|杆号|桩号)', re.I) ],
    "塔型及呼高": [ re.compile(r'(杆塔型式及呼高|塔型及呼高|塔型\s*及\s*呼高|塔型呼高)', re.I) ],
    "塔型": [ re.compile(r'(^|[^及])塔型($|[^及])', re.I) ],
    "呼高": [ re.compile(r'呼\s*高', re.I) ],
    "转角度数": [ re.compile(r'(转角度数|线路.*?水平.*?转角|水平转角|线路转角|转角\s*[\(（]?\s*°)', re.I) ],
    # 拆分“档距”，“档距”及“耐张段长/代表档距”同时存在时优先匹配“档距”列
    "档距": [
        re.compile(r'档\s*距(\(m\))?', re.I),
        re.compile(r'前后档距', re.I),
        re.compile(r'代表档距', re.I)
    ],
    "耐张段/代表档距": [
        re.compile(r'耐张段/代表档距(\(m\))?', re.I)
    ],
    "交叉跨越": [
        re.compile(r'备\s*注', re.I),
        re.compile(r'交叉\s*跨越', re.I),
        re.compile(r'跨越.*?说明', re.I),
        re.compile(r'备注栏', re.I),
    ],
}

CROSS_KWS = ("跨越", "钻越", "档内", "不得", "预留", "待建", "线路", "光缆", "道路", "国道", "隧道", "沟", "河", "桥", "公路")

def _n(s: str) -> str:
    return (s or "").strip()

def _nows(s: str) -> str:
    return WS_RE.sub("", _n(s))

def _find_tower_in_row(row: List[str], tower_col: Optional[int]=None) -> Optional[str]:
    def norm(tok: str) -> Optional[str]:
        m = TOWER_NO_RE.match(tok)
        return f"{m.group(1).upper()}{int(m.group(2)):03d}" if m else None
    if tower_col is not None and tower_col < len(row):
        for tok in re.split(r'[^A-Za-z0-9]+', row[tower_col] or ''):
            hit = norm(tok)
            if hit: return hit
        return None
    for c in row:
        for tok in re.split(r'[^A-Za-z0-9]+', c or ''):
            hit = norm(tok)
            if hit: return hit
    return None

def _header_row_score(row: List[str]) -> int:
    return sum(1 for c in row if any(p.search(c or "") for ps in HEADER_PATTERNS.values() for p in ps))

def _only_number_or_qty(t: str) -> bool:
    return bool(re.fullmatch(r'\d+(?:\.\d+)?(?:\s*[xX×*]\s*\d+(?:\.\d+)?)?$', t.strip()))

# === 备注列：从数据内容投票（靠右优先） ===
from collections import defaultdict
def _guess_cross_col_from_data(mat: List[List[str]], first_row_idx: int) -> Optional[int]:
    max_cols = max((len(r) for r in mat), default=0)
    if max_cols == 0:
        return None
    start_col = max(0, max_cols - max(3, max_cols // 3))
    scores = defaultdict(int)
    for r in mat[first_row_idx:]:
        for j in range(start_col, len(r)):
            t = (r[j] or "").strip()
            if not t or _only_number_or_qty(t):
                continue
            s = 0
            if CN_RE.search(t): s += 1
            kw_hits = sum(1 for k in CROSS_KWS if k in t)
            if kw_hits: s += 2 * kw_hits
            if s: scores[j] += s
    if not scores:
        return None
    return max(scores.keys(), key=lambda c: (scores[c], c))

# === 角度列：从数据内容投票（表头缺失时启用） ===
def _infer_angle_col(mat: List[List[str]], first_row_idx: int, max_scan: int = 30) -> Optional[int]:
    votes: Dict[int, int] = {}
    end = min(len(mat), first_row_idx + max_scan)
    for i in range(first_row_idx, end):
        row = mat[i]
        for j, cell in enumerate(row):
            if ANGLE_RE.search(cell or ""):
                votes[j] = votes.get(j, 0) + 1
    if not votes:
        return None
    return max(sorted(votes), key=lambda c: (votes[c], -c))

# === 表头合并 ===
def _merge_headers(mat: List[List[str]]) -> Tuple[List[str], Dict[str,int], int]:
    first = 0
    for i, r in enumerate(mat):
        if _find_tower_in_row(r) is not None:
            first = i
            break

    header_rows = [r for r in mat[:first] if _header_row_score(r) > 0]
    maxcols = max((len(r) for r in header_rows), default=0)
    headers = [""] * maxcols
    for r in header_rows:
        r = r + [""] * (maxcols - len(r))
        for j, v in enumerate(r):
            v = _n(v)
            if not v:
                continue
            prev = headers[j]
            if v not in prev:
                headers[j] = (prev + " " + v).strip() if prev else v

    # 用正则映射
    colmap: Dict[str, int] = {}
    for j, hraw in enumerate(headers):
        comp = _nows(hraw)
        if not comp:
            continue
        for key, pats in HEADER_PATTERNS.items():
            if key in colmap:
                continue
            for pat in pats:
                if pat.search(comp):
                    # 额外检查：如果是"档距"但包含"耐张段长"，则不匹配
                    if key == "档距" and "耐张段" in comp:
                        continue
                    colmap[key] = j
                    break

    # 优先级处理：如果同时匹配了"档距"和"耐张段长/代表档距"
    if "档距" in colmap and "耐张段/代表档距" in colmap:
        # 移除"耐张段长/代表档距"，以"档距"为准
        del colmap["耐张段/代表档距"]

    # 表头兜底：备注
    if "交叉跨越" not in colmap:
        for j, h in enumerate(headers):
            if re.search(r'(备\s*注|交叉\s*跨越|跨越.*?说明|备注栏)', h or '', re.I):
                colmap["交叉跨越"] = j
                break

    # 数据反推：备注列 & 转角列
    guess_cross = _guess_cross_col_from_data(mat, first)
    if guess_cross is not None:
        if ("交叉跨越" not in colmap) or (guess_cross > colmap["交叉跨越"]):
            colmap["交叉跨越"] = guess_cross

    if "转角度数" not in colmap:
        ang_col = _infer_angle_col(mat, first)
        if ang_col is not None:
            colmap["转角度数"] = ang_col

    return headers, colmap, first

def _split_model_and_call(text: str) -> Tuple[str, Optional[str]]:
    t = _n(text)
    m = re.search(r'^(.*?)-(?:H)?(\d+(?:\.\d+)?)$', t)
    if m:
        return _n(m.group(1)), _n(m.group(2))
    return t, None

def _fallback_model_from_row(row: List[str]) -> Tuple[str, Optional[str]]:
    pat = re.compile(r'^\s*\d{3,4}-[A-Za-z0-9]+(?:-[A-Za-z0-9]+){1,4}-\d+(?:\.\d+)?\s*$')
    for c in row:
        t = (c or '').strip()
        if pat.match(t):
            parts = t.split('-')
            if len(parts) >= 2 and re.search(r'\d', parts[-1]):
                call = parts[-1]
                base = '-'.join(parts[:-1])
                return base, call
    return '', None

def _parse_span_cell(text: str) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    t = _n(text)
    if not t:
        return None, None, None
    m = SPAN_PAIR_RE.match(t)
    if m:
        return float(m.group(1)), float(m.group(2)), None
    m2 = re.search(r'(\d+(?:\.\d+)?)', t)
    return (None, None, float(m2.group(1))) if m2 else (None, None, None)

def _sanitize_crossing(text: str) -> str:
    t = _n(text)
    if not t:
        return ""
    if _only_number_or_qty(t):
        return ""
    if not (CN_RE.search(t) or any(k in t for k in CROSS_KWS)):
        return ""
    return t

# ---------------- Data types ----------------
@dataclass
class TowerRow:
    tower_no: str
    model_base: str
    call_height: Optional[str]
    angle_text: str
    span_before: Optional[float]
    span_after: Optional[float]
    span_single: Optional[float]
    crossing: str  # 与“当前塔 → 下一塔”这跨档对应的备注

    @property
    def model_with_call(self) -> str:
        return f"{self.model_base}-{self.call_height}" if self.call_height else self.model_base

# ---------------- Table -> TowerRow ----------------
def _table_to_towers(mat: List[List[str]]) -> Dict[str, TowerRow]:
    towers: Dict[str, TowerRow] = {}
    headers, idx, start = _merge_headers(mat)
    i, n = start, len(mat)

    cross_col_hint: Optional[int] = idx.get("交叉跨越")
    angle_col_hint: Optional[int] = idx.get("转角度数")

    while i < n:
        row = mat[i]
        code = _find_tower_in_row(row, idx.get('塔号'))
        if not code:
            i += 1
            continue

        # === 型式/呼高 ===
        model_base, call = "", None
        if "塔型及呼高" in idx and len(row) > idx["塔型及呼高"] and row[idx["塔型及呼高"]]:
            model_base, call = _split_model_and_call(row[idx["塔型及呼高"]])
        else:
            if "塔型" in idx and len(row) > idx["塔型"]:
                model_base = _n(row[idx["塔型"]])
            if "呼高" in idx and len(row) > idx["呼高"]:
                ch = _n(row[idx["呼高"]])
                m = re.search(r'(\d+(?:\.\d+)?)', ch)
                call = m.group(1) if m else None
        if not model_base:
            fb_base, fb_call = _fallback_model_from_row(row)
            if fb_base:
                model_base, call = fb_base, (call or fb_call)

        # === 转角提取（列 -> 行内兜底 -> 特殊：上一行） ===
        angle = ""
        if angle_col_hint is not None and angle_col_hint < len(row):
            angle = _n(row[angle_col_hint])
        if not angle:
            for cell in row:
                m = ANGLE_RE.search(cell or "")
                if m:
                    angle = m.group(0).strip()
                    break
        if "J" in (model_base or "") and not angle and i-1 >= start:
            prev = mat[i-1]
            if angle_col_hint is not None and angle_col_hint < len(prev):
                cand = _n(prev[angle_col_hint])
                if cand:
                    m = ANGLE_RE.search(cand)
                    angle = m.group(0).strip() if m else cand
            if not angle:
                for cell in prev:
                    m = ANGLE_RE.search(cell or "")
                    if m:
                        angle = m.group(0).strip()
                        break
        if "J" not in (model_base or ""):
            angle = ""

        # === 档距 ===
        span_before = span_after = span_single = None
        span_line_offset: Optional[int] = None  # 0=当前行，1=下一行
        if "档距" in idx:
            if len(row) > idx["档距"]:
                a, b, s = _parse_span_cell(row[idx["档距"]])
                if any(v is not None for v in (a, b, s)):
                    span_before, span_after, span_single = a, b, s
                    span_line_offset = 0
            if span_line_offset is None and i + 1 < n:
                nr = mat[i + 1]
                if len(nr) > idx["档距"]:
                    a, b, s = _parse_span_cell(nr[idx["档距"]])
                    if any(v is not None for v in (a, b, s)):
                        span_before, span_after, span_single = a, b, s
                        span_line_offset = 1

        # === 备注/交叉跨越：优先取与档距同一行；再兜底另一行 ===
        crossing = ""
        if cross_col_hint is not None:
            if span_line_offset is not None:
                rr = mat[i + span_line_offset] if (i + span_line_offset < n) else None
                if rr and cross_col_hint < len(rr) and rr[cross_col_hint]:
                    crossing = _sanitize_crossing(rr[cross_col_hint])
            if not crossing:
                for off in (0, 1):
                    if off == span_line_offset:
                        continue
                    rr = mat[i + off] if (i + off < n) else None
                    if rr and cross_col_hint < len(rr) and rr[cross_col_hint]:
                        crossing = _sanitize_crossing(rr[cross_col_hint])
                        if crossing:
                            break

        towers[code] = TowerRow(
            tower_no=code,
            model_base=model_base,
            call_height=call,
            angle_text=angle,
            span_before=span_before,
            span_after=span_after,
            span_single=span_single,
            crossing=crossing
        )

        # 行推进：两行一塔（下一行若仍是塔号则 +1，否则 +2）
        if i + 1 < n and _find_tower_in_row(mat[i + 1] or [], idx.get('塔号')):
            i += 1
        else:
            i += 2

    return towers


# ---------------- 塔形结构表公共API ----------------
def parse_docx_to_tower_structures_with_order(docx_path: str) -> tuple[Dict[str, TowerStructureRow], List[str]]:
    """返回 (structures_dict, models_in_document_order)"""
    structures: Dict[str, TowerStructureRow] = {}
    order: List[str] = []
    seen = set()

    # 用于存储当前正在处理的表格数据
    current_table_data = None
    is_processing_target_table = False

    # 定义一个函数来判断表格是否为塔形结构表的表头表格
    def is_structure_header_table(mat):
        if not mat or len(mat) == 0:
            return False

        # 首先检查是否有表头行特征
        header_score = _structure_header_row_score(mat[0])
        return header_score > 1

    # 遍历所有表格
    for mat in load_tables(docx_path):
        # 判断当前表格是否是目标表格的表头
        if is_structure_header_table(mat):
            # 这是一个新的表头表格，开始处理
            is_processing_target_table = True
            current_table_data = mat
            s = _table_to_tower_structures(mat)
            for model in s.keys():
                if model not in seen:
                    order.append(model);
                    seen.add(model)
            structures.update(s)
        else:
            # 判断是否为当前目标表格的数据延续（非表头表格）
            if is_processing_target_table:
                # 检查是否包含塔型数据（判断是否为表格的数据部分）
                has_model_data = False
                if mat and len(mat) > 0:
                    first_row = mat[0]
                    for cell in first_row:
                        if re.search(r'^[A-Za-z0-9-]+$', _n(cell)) and len(_n(cell)) > 2:
                            has_model_data = True
                            break

                if has_model_data:
                    # 这是当前目标表格的数据延续，合并到当前表格数据中
                    current_table_data.extend(mat)
                    # 使用合并后的数据重新处理
                    s = _table_to_tower_structures(current_table_data)
                    for model in s.keys():
                        if model not in seen:
                            order.append(model);
                            seen.add(model)
                    structures.update(s)
                else:
                    # 不是目标表格的数据部分，可能是其他类型的表格
                    # 重置状态，等待下一个目标表格
                    is_processing_target_table = False
                    current_table_data = None
            else:
                # 还没找到目标表格，继续检查
                # 尝试用当前表格进行处理，看是否能提取到有效数据
                s = _table_to_tower_structures(mat)
                if s:  # 如果能提取到数据，说明可能是目标表格的一部分
                    is_processing_target_table = True
                    current_table_data = mat
                    for model in s.keys():
                        if model not in seen:
                            order.append(model);
                            seen.add(model)
                    structures.update(s)

    return structures, order

# ---------------- 塔形结构表表头匹配和合并 ----------------
def _structure_header_row_score(row: List[str]) -> int:
    return sum(1 for c in row if any(p.search(c or "") for ps in TOWER_STRUCTURE_HEADER_PATTERNS.values() for p in ps))


# ---------------- 表格转塔形结构数据 ----------------
def _table_to_tower_structures(mat: List[List[str]]) -> Dict[str, TowerStructureRow]:
    structures: Dict[str, TowerStructureRow] = {}
    headers, idx, start = _merge_structure_headers(mat)

    # 确保表格包含所有必需的字段：塔型、导线横担长度m、地线横担长度m
    required_fields = ["塔型", "导线横担长度m", "地线横担长度m"]
    if not all(field in idx for field in required_fields):
        return {}  # 如果缺少必需字段，直接返回空字典

    i, n = start, len(mat)

    while i < n:
        row = mat[i]
        # 提取塔型
        tower_model = ""
        if "塔型" in idx and len(row) > idx["塔型"]:
            tower_model = _n(row[idx["塔型"]])

        # 如果没有通过列索引找到塔型，尝试在整行中查找
        if not tower_model:
            for cell in row:
                cell_text = _n(cell)
                # 假设塔型是字母数字组合，可能包含连字符
                if re.search(r'^[A-Za-z0-9-]+$', cell_text) and len(cell_text) > 2:
                    tower_model = cell_text
                    break

        if not tower_model:
            i += 1
            continue

        # 提取导线横担长度
        conductor_crossarm_length = None
        if "导线横担长度m" in idx and len(row) > idx["导线横担长度m"]:
            h = _n(row[idx["导线横担长度m"]])
            m = re.search(r'(\d+(?:\.\d+)?)', h)
            if m:
                conductor_crossarm_length = m.group(1)

        # 提取地线横担长度
        ground_crossarm_length = None
        if "地线横担长度m" in idx and len(row) > idx["地线横担长度m"]:
            h = _n(row[idx["地线横担长度m"]])
            m = re.search(r'(\d+(?:\.\d+)?)', h)
            if m:
                ground_crossarm_length = m.group(1)

        # 只保留'-'前面的部分作为键，与杆塔明细表保持一致
        model_key = tower_model.split('-')[0] if '-' in tower_model else tower_model

        # 创建TowerStructureRow对象
        if tower_model and conductor_crossarm_length and ground_crossarm_length:
            structures[model_key] = TowerStructureRow(
                tower_model=tower_model,
                conductor_crossarm_length=conductor_crossarm_length,
                ground_crossarm_length=ground_crossarm_length
            )

        i += 1

    return structures


def _merge_structure_headers(mat: List[List[str]]) -> Tuple[List[str], Dict[str,int], int]:
    first = 0
    # 找到第一个可能包含数据的行（跳过表头行）
    for i, r in enumerate(mat):
        # 检查是否为表头行
        if _structure_header_row_score(r) > 0:
            continue  # 跳过表头行
        # 如果行中有看起来像塔型的数据（假设塔型是字母数字组合）
        for cell in r:
            if re.search(r'^[A-Za-z0-9]+', _n(cell)):
                first = i
                break
        if first > 0:
            break

    # 只收集符合TOWER_STRUCTURE_HEADER_PATTERNS正则的表头行
    header_rows = []
    for r in mat[:first]:
        # 确保行中至少有一个单元格匹配到TOWER_STRUCTURE_HEADER_PATTERNS中的正则
        has_header_match = False
        for cell in r:
            if any(p.search(cell or "") for patterns in TOWER_STRUCTURE_HEADER_PATTERNS.values() for p in patterns):
                has_header_match = True
                break
        if has_header_match:
            header_rows.append(r)

    maxcols = max((len(r) for r in header_rows), default=0)
    headers = [""] * maxcols
    for r in header_rows:
        r = r + [""] * (maxcols - len(r))
        for j, v in enumerate(r):
            v = _n(v)
            if not v:
                continue
            prev = headers[j]
            if v not in prev:
                headers[j] = (prev + " " + v).strip() if prev else v

    # 用正则映射
    colmap: Dict[str, int] = {}
    for j, hraw in enumerate(headers):
        comp = _nows(hraw)
        if not comp:
            continue
        for key, pats in TOWER_STRUCTURE_HEADER_PATTERNS.items():
            if key in colmap:
                continue
            for pat in pats:
                if pat.search(comp):
                    colmap[key] = j
                    break

    return headers, colmap, first

# ---------------- Public APIs ----------------
def parse_docx_to_towers_with_order(docx_path: str) -> tuple[Dict[str, TowerRow], List[str]]:
    """返回 (towers_dict, codes_in_document_order)"""
    towers: Dict[str, TowerRow] = {}
    order: List[str] = []
    seen = set()
    for mat in load_tables(docx_path):
        t = _table_to_towers(mat)
        for code in t.keys():
            if code not in seen:
                order.append(code); seen.add(code)
        towers.update(t)
    return towers, order

def parse_docx_to_towers(docx_path: str) -> Dict[str, TowerRow]:
    t, _ = parse_docx_to_towers_with_order(docx_path)
    return t

# ---------------- Misaligned table (by doc order) ----------------
def tower_key(code: str) -> Tuple[str, int]:
    m = TOWER_NO_RE.match(code)
    return (m.group(1).upper(), int(m.group(2))) if m else (code, 0)

def _misaligned_span_for(cur: TowerRow, nxt: Optional[TowerRow]) -> Optional[float]:
    # 1) 当前“单档距” 2) 当前“后档距” 3) 下一塔“前档距”
    if cur.span_single is not None: return cur.span_single
    if cur.span_after is not None:  return cur.span_after
    if nxt and nxt.span_before is not None: return nxt.span_before
    return None

def build_misaligned_table(docx_path: str,
                           start_tower: Optional[str]=None,
                           end_tower: Optional[str]=None) -> Dict[str, Any]:
    towers, codes = parse_docx_to_towers_with_order(docx_path)
    if not towers or not codes:
        return {"headers": [], "rows": []}

    idx_map = {c: i for i, c in enumerate(codes)}

    def _find_start_idx(code: Optional[str]) -> int:
        if code and code in idx_map: return idx_map[code]
        if code:
            target = tower_key(code)
            for i, c in enumerate(codes):
                if tower_key(c) >= target:
                    return i
        return 0

    def _find_end_idx(code: Optional[str]) -> int:
        if code and code in idx_map: return idx_map[code]
        if code:
            target = tower_key(code)
            cand = [i for i, c in enumerate(codes) if tower_key(c) <= target]
            if cand:
                return cand[-1]
        return len(codes) - 1

    s_idx = _find_start_idx(start_tower)
    e_idx = _find_end_idx(end_tower)
    if s_idx > e_idx: s_idx, e_idx = e_idx, s_idx

    headers = ["塔号","杆塔型式及呼高","转角度数","档距(m)","交叉跨越"]
    rows = []

    for i in range(s_idx, e_idx + 1):
        cur = codes[i]
        t = towers.get(cur)
        # 末塔（end）不跨下一档：不取档距/备注
        if i == e_idx:
            span = None
            crossing = ""
        else:
            nxt = towers.get(codes[i + 1])
            span = _misaligned_span_for(t, nxt) if t else None
            crossing = (t.crossing or "") if t else ""

        rows.append([
            cur,
            t.model_with_call if t else "",
            t.angle_text if t else "",
            span if span is not None else "",
            crossing
        ])

    return {"headers": headers, "rows": rows}

if __name__ == "__main__":
    # 示例使用
    docx_path = r"E:\company\code\sk_backend\app\static\新版跨输电线路\杆塔明细\2、塔位明细表.docx"
    data = build_extracted_table(docx_path)
    print(json.dumps({"preview": data}, ensure_ascii=False, indent=2))



