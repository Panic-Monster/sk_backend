# -*- coding: utf-8 -*-
"""
统一抽取《杆塔/塔位明细表》 -> “错位表”数据
- 兼容：旧表(两行一塔/档距与备注在次行)、新表(一行一塔)
- 表头识别：正则/别名（含“备   注/备　注/交叉跨越/跨越说明”等）
- 档距错位：以“当前塔的第二行档距(m) 单值”为 当前塔→下一塔 的跨档距离
- 区间选择：start~end（含端点），最后一行（end）不带档距/备注
"""

from __future__ import annotations
import re, zipfile, json
from collections import defaultdict
from typing import List, Dict, Optional, Tuple, Any
from xml.etree import ElementTree as ET
from dataclasses import dataclass

# ---------------- DOCX helpers ----------------
NS = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}

def _tc_text(tc) -> str:
    return "".join((t.text or "") for t in tc.findall(".//w:t", NS)).strip()

def _table_to_matrix(tbl) -> List[List[str]]:
    return [[_tc_text(tc) for tc in tr.findall(".//w:tc", NS)] for tr in tbl.findall(".//w:tr", NS)]

def load_tables(docx_path: str) -> List[List[List[str]]]:
    with zipfile.ZipFile(docx_path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    return [_table_to_matrix(tbl) for tbl in root.findall(".//w:tbl", NS)]

# ---------------- Rules & utils ----------------
# 杆塔型号正则
TOWER_NO_RE = re.compile(r'^([A-Za-z]{1,4})0*(\d{1,5})$', re.I)
SPAN_PAIR_RE  = re.compile(r'^\s*(\d+(?:\.\d+)?)\s*[\/\\]\s*(\d+(?:\.\d+)?)\s*$')
CN_RE         = re.compile(r'[\u4e00-\u9fff]')
WS_RE         = re.compile(r'[\s\u3000]+')  # 半角/全角空白

# ---- 表头正则：匹配列名到标准键 ----
HEADER_PATTERNS: Dict[str, List[re.Pattern]] = {
    "塔号": [
        re.compile(r'(塔号|塔位|杆号|桩号)', re.I),
    ],
    "塔型及呼高": [
        re.compile(r'(杆塔型式及呼高|塔型及呼高|塔型\s*及\s*呼高|塔型呼高)', re.I),
    ],
    "塔型": [
        re.compile(r'(^|[^及])塔型($|[^及])', re.I),
    ],
    "呼高": [
        re.compile(r'呼\s*高', re.I),
    ],
    "转角度数": [
        re.compile(r'(转角度数|线路.*?水平.*?转角|水平转角|线路转角|转角\s*[\(（]?\s*°)', re.I),
    ],
    # 注意：档距列可能写在顶层“档 距(m)”下并在下一行细分
    "档距": [
        re.compile(r'(档\s*距(\(m\))?|前后档距|代表档距|耐张段长/代表档距(\(m\))?)', re.I),
    ],
    # ★ 备注/交叉跨越
    "交叉跨越": [
        re.compile(r'备\s*注', re.I),                        # 备注 / 备 注 / 备  注 / 备　注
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
    # 任意一列能被任意正则匹配到就+1，用来筛出表头行
    return sum(1 for c in row if any(p.search(c or "") for ps in HEADER_PATTERNS.values() for p in ps))

# === 新增：从数据内容反推“交叉跨越”真实列 ===
def _guess_cross_col_from_data(mat: List[List[str]], first_row_idx: int) -> Optional[int]:
    """
    扫描数据区，给每一列打分：
      +1: 含中文
      +2*hits: 命中跨越关键词（跨越、钻越、档内、不得、预留、待建、线路、光缆、道路、国道、隧道、沟、河、桥、公路）
      0: 纯数字/数量（18X1/2.04/3*11 等）
    取分最高的列；分数相同则取“更靠右”的列（更符合备注列靠右的习惯）
    """
    max_cols = max((len(r) for r in mat), default=0)
    if max_cols == 0:
        return None

    # 只看后 1/3 的列（备注通常在右侧），减少误判
    start_col = max(0, max_cols - max(3, max_cols // 3))

    scores = defaultdict(int)
    for r in mat[first_row_idx:]:
        for j in range(start_col, len(r)):
            t = (r[j] or "").strip()
            if not t:
                continue
            # 过滤掉纯数字/数量
            if _only_number_or_qty(t):
                continue
            s = 0
            if CN_RE.search(t):
                s += 1
            kw_hits = sum(1 for k in CROSS_KWS if k in t)
            if kw_hits:
                s += 2 * kw_hits
            if s:
                scores[j] += s

    if not scores:
        return None
    # 分数优先，其次索引更靠右
    return max(scores.keys(), key=lambda c: (scores[c], c))


# === 替换原来的 _merge_headers（只在结尾多了“数据反推修正”）===
def _merge_headers(mat: List[List[str]]) -> Tuple[List[str], Dict[str,int], int]:
    """折叠多行表头→一行；用正则把列映射到标准键；返回(headers, colmap, first_data_row_index)"""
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
                    colmap[key] = j
                    break

    # 兜底：若没识别到“交叉跨越”，再看未去空白的文本
    if "交叉跨越" not in colmap:
        for j, h in enumerate(headers):
            if re.search(r'(备\s*注|交叉\s*跨越|跨越.*?说明|备注栏)', h or '', re.I):
                colmap["交叉跨越"] = j
                break

    # ★ 关键修正：用“数据区”反推真实的备注列（优先右侧列）
    guess_col = _guess_cross_col_from_data(mat, first)
    if guess_col is not None:
        # 如果表头映射的列更靠左，且数据推断列有明显信号，就采用右侧列
        if ("交叉跨越" not in colmap) or (guess_col > colmap["交叉跨越"]):
            colmap["交叉跨越"] = guess_col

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
    """
    返回 (前档距, 后档距, 单档距)
    你的文档里常见情况：第二行只有一个数值 -> 走“单档距”
    """
    t = _n(text)
    if not t:
        return None, None, None
    m = SPAN_PAIR_RE.match(t)
    if m:
        return float(m.group(1)), float(m.group(2)), None
    m2 = re.search(r'(\d+(?:\.\d+)?)', t)
    return (None, None, float(m2.group(1))) if m2 else (None, None, None)

def _only_number_or_qty(t: str) -> bool:
    return bool(re.fullmatch(r'\d+(?:\.\d+)?(?:\s*[xX×*]\s*\d+(?:\.\d+)?)?$', t.strip()))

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
    crossing: str  # 与“当前塔 → 下一塔”这跨档对应的备注（通常写在当前塔第二行）

    @property
    def model_with_call(self) -> str:
        return f"{self.model_base}-{self.call_height}" if self.call_height else self.model_base

# ---------------- Table -> TowerRow ----------------
def _table_to_towers(mat: List[List[str]]) -> Dict[str, TowerRow]:
    towers: Dict[str, TowerRow] = {}
    headers, idx, start = _merge_headers(mat)
    i, n = start, len(mat)

    cross_col_hint: Optional[int] = idx.get("交叉跨越")

    while i < n:
        row = mat[i]
        code = _find_tower_in_row(row, idx.get('塔号'))
        if not code:
            i += 1
            continue

        # === 型式/呼高（与原逻辑一致） ===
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

        # === 转角（仅 J 塔保留） ===
        angle = ""
        if "转角度数" in idx and len(row) > idx["转角度数"]:
            angle = _n(row[idx["转角度数"]])
        if "J" not in (model_base or ""):
            angle = ""

        # === 档距：确定“取值行” + 值 ===
        span_before = span_after = span_single = None
        span_line_offset: Optional[int] = None  # 0=当前行，1=下一行
        if "档距" in idx:
            # 先尝试当前行
            if len(row) > idx["档距"]:
                a, b, s = _parse_span_cell(row[idx["档距"]])
                if any(v is not None for v in (a, b, s)):
                    span_before, span_after, span_single = a, b, s
                    span_line_offset = 0
            # 再尝试下一行（两行一塔）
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
            # 1) 与档距同一行
            if span_line_offset is not None:
                rr = mat[i + span_line_offset] if (i + span_line_offset < n) else None
                if rr and cross_col_hint < len(rr) and rr[cross_col_hint]:
                    crossing = _sanitize_crossing(rr[cross_col_hint])
            # 2) 兜底：另一个行（0/1）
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

        # === 行推进：两行一塔 ===
        if i + 1 < n and _find_tower_in_row(mat[i + 1] or [], idx.get('塔号')):
            i += 1
        else:
            i += 2

    return towers


def parse_docx_to_towers(docx_path: str) -> Dict[str, 'TowerRow']:
    towers: Dict[str, TowerRow] = {}
    for mat in load_tables(docx_path):
        towers.update(_table_to_towers(mat))
    return towers

# ---------------- Misaligned selection ----------------
def tower_key(code: str) -> Tuple[str, int]:
    m = TOWER_NO_RE.match(code)
    return (m.group(1).upper(), int(m.group(2))) if m else (code, 0)

def next_tower(code: str, towers: Dict[str, 'TowerRow']) -> Optional[str]:
    pfx, num = tower_key(code)
    for k in range(num + 1, num + 5000):
        cand = f"{pfx}{k:03d}"
        if cand in towers:
            return cand
    return None

def _misaligned_span_for(cur: 'TowerRow', nxt: Optional['TowerRow']) -> Optional[float]:
    """
    你的表：以“当前塔第二行的单档距”为主（span_single）。
    次选前/后档距仅为兼容其他版本。
    """
    if cur.span_single is not None:
        return cur.span_single
    if cur.span_after is not None:
        return cur.span_after
    if nxt and nxt.span_before is not None:
        return nxt.span_before
    return None

def parse_docx_to_towers_with_order(docx_path: str) -> tuple[Dict[str, 'TowerRow'], List[str]]:
    """
    返回 (towers_dict, codes_in_document_order)
    - towers_dict 与 parse_docx_to_towers 相同
    - codes_in_document_order 保留第一次出现顺序（去重）
    """
    towers: Dict[str, TowerRow] = {}
    order: List[str] = []
    seen = set()
    for mat in load_tables(docx_path):
        # 复用已有的表解析
        t = _table_to_towers(mat)
        for code, row in t.items():
            if code not in seen:
                order.append(code)
                seen.add(code)
        towers.update(t)
    return towers, order

# 为了兼容旧调用，原函数保留不变
def parse_docx_to_towers(docx_path: str) -> Dict[str, 'TowerRow']:
    t, _ = parse_docx_to_towers_with_order(docx_path)
    return t


def build_misaligned_table(docx_path: str,
                           start_tower: Optional[str]=None,
                           end_tower: Optional[str]=None) -> Dict[str, Any]:
    # 用“文档顺序”
    towers, codes = parse_docx_to_towers_with_order(docx_path)
    if not towers or not codes:
        return {"headers": [], "rows": []}

    idx_map = {c: i for i, c in enumerate(codes)}

    def _find_start_idx(code: Optional[str]) -> int:
        if code and code in idx_map:
            return idx_map[code]
        if code:
            # 数值兜底：找第一个 >= code 的索引；否则 0
            target = tower_key(code)
            for i, c in enumerate(codes):
                if tower_key(c) >= target:
                    return i
        return 0

    def _find_end_idx(code: Optional[str]) -> int:
        if code and code in idx_map:
            return idx_map[code]
        if code:
            # 数值兜底：找最后一个 <= code 的索引；否则最后一个
            target = tower_key(code)
            cand = [i for i, c in enumerate(codes) if tower_key(c) <= target]
            if cand:
                return cand[-1]
        return len(codes) - 1

    s_idx = _find_start_idx(start_tower)
    e_idx = _find_end_idx(end_tower)
    if s_idx > e_idx:
        s_idx, e_idx = e_idx, s_idx  # 防御：颠倒就交换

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


# ---------------- quick shudianxian ----------------
if __name__ == "__main__":
    docx_path = r"E:\company\code\sk_backend\app\static\新版跨输电线路\杆塔明细\2、杆塔明细表.docx"
    data = build_misaligned_table(docx_path)
    print(json.dumps({"preview": data}, ensure_ascii=False, indent=2))
