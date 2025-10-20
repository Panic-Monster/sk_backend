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

def _tc_text(tc) -> str:
    return "".join((t.text or "") for t in tc.findall(".//w:t", NS)).strip()

def _table_to_matrix(tbl) -> List[List[str]]:
    return [[_tc_text(tc) for tc in tr.findall(".//w:tc", NS)] for tr in tbl.findall(".//w:tr", NS)]

def load_tables(docx_path: str) -> List[List[List[str]]]:
    with zipfile.ZipFile(docx_path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    return [_table_to_matrix(tbl) for tbl in root.findall(".//w:tbl", NS)]

# ---------------- Rules & utils ----------------
# 杆塔号：仅接受1~4字母 + 数字
TOWER_NO_RE = re.compile(r'^([A-Za-z]{1,4})0*(\d{1,5})$', re.I)
WS_RE = re.compile(r'[\s\u3000]+')  # 半角/全角空白

# 角度宽松匹配（分符号很多样：′ ' ’ `）
_PRIME = r"[′'’`]"
ANGLE_RE = re.compile(rf"(?:左|右)?\s*\d{{1,3}}°\s*\d{{1,2}}{_PRIME}")

# ---- 表头正则：只保留需要的字段 ----
HEADER_PATTERNS: Dict[str, List[re.Pattern]] = {
    "塔号": [ re.compile(r'(塔号|塔位|杆号|桩号)', re.I) ],
    "杆塔型式": [ re.compile(r'(杆塔型式|塔型|塔型名称)', re.I) ],
    "全高": [ re.compile(r'全高(?:\(m\))?', re.I) ],
    "呼高": [ re.compile(r'呼\s*高(?:\(m\))?', re.I) ],
}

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
                    colmap[key] = j
                    break

    return headers, colmap, first

# ---------------- Data types ----------------
@dataclass
class TowerRow:
    tower_no: str
    tower_model: str  # 杆塔型式
    total_height: Optional[str]  # 全高m
    call_height: Optional[str]   # 呼高m

# ---------------- Table -> TowerRow ----------------
def _table_to_towers(mat: List[List[str]]) -> Dict[str, TowerRow]:
    towers: Dict[str, TowerRow] = {}
    headers, idx, start = _merge_headers(mat)
    i, n = start, len(mat)

    while i < n:
        row = mat[i]
        code = _find_tower_in_row(row, idx.get('塔号'))
        if not code:
            i += 1
            continue

        # === 提取所需字段 ===
        # 杆塔型式
        tower_model = ""
        if "杆塔型式" in idx and len(row) > idx["杆塔型式"]:
            tower_model = _n(row[idx["杆塔型式"]])
        
        # 全高m
        total_height = None
        if "全高" in idx and len(row) > idx["全高"]:
            h = _n(row[idx["全高"]])
            m = re.search(r'(\d+(?:\.\d+)?)', h)
            if m:
                total_height = m.group(1)
        
        # 呼高m
        call_height = None
        if "呼高" in idx and len(row) > idx["呼高"]:
            h = _n(row[idx["呼高"]])
            m = re.search(r'(\d+(?:\.\d+)?)', h)
            if m:
                call_height = m.group(1)
        
        # 验证所有字段是否都有值
        if code and tower_model and total_height and call_height:
            # 创建TowerRow对象
            towers[code] = TowerRow(
                tower_no=code,
                tower_model=tower_model,
                total_height=total_height,
                call_height=call_height
            )

        # 行推进：默认下一行继续检查
        i += 1

    return towers

# ---------------- Public APIs ----------------
def parse_docx_to_towers_with_order(docx_path: str) -> tuple[Dict[str, TowerRow], List[str]]:
    """返回 (towers_dict, codes_in_document_order)"""
    towers: Dict[str, TowerRow] = {}
    order: List[str] = []
    seen = set()
    
    # 用于存储当前正在处理的表格数据
    current_table_data = None
    is_processing_target_table = False
    
    # 定义一个函数来判断表格是否为新的表头表格
    def is_new_header_table(mat):
        if not mat or len(mat) == 0:
            return False
        # 检查是否有表头行特征
        header_score = _header_row_score(mat[0])
        # 表头表格通常在第一行有较高的表头得分
        return header_score > 1  # 至少匹配到2个表头字段
    
    # 遍历所有表格
    for mat in load_tables(docx_path):
        # 判断当前表格是否是目标表格的表头
        if is_new_header_table(mat):
            # 这是一个新的表头表格，开始处理
            is_processing_target_table = True
            current_table_data = mat
            t = _table_to_towers(mat)
            for code in t.keys():
                if code not in seen:
                    order.append(code); seen.add(code)
            towers.update(t)
        else:
            # 判断是否为当前目标表格的数据延续（非表头表格）
            if is_processing_target_table:
                # 检查是否包含塔号数据（判断是否为表格的数据部分）
                has_tower_data = False
                if mat and len(mat) > 0:
                    first_row = mat[0]
                    for cell in first_row:
                        if re.search(r'^[A-Za-z0-9-]+$', _n(cell)) and len(_n(cell)) > 2:
                            has_tower_data = True
                            break

                if has_tower_data:
                    # 这是当前目标表格的数据延续，合并到当前表格数据中
                    current_table_data.extend(mat)
                    # 使用合并后的数据重新处理
                    t = _table_to_towers(current_table_data)
                    for code in t.keys():
                        if code not in seen:
                            order.append(code); seen.add(code)
                    towers.update(t)
                else:
                    # 不是目标表格的数据部分，可能是其他类型的表格
                    # 重置状态，等待下一个目标表格
                    is_processing_target_table = False
                    current_table_data = None
            else:
                # 还没找到目标表格，继续检查
                # 尝试用当前表格进行处理，看是否能提取到有效数据
                t = _table_to_towers(mat)
                if t:  # 如果能提取到数据，说明可能是目标表格的一部分
                    is_processing_target_table = True
                    current_table_data = mat
                    for code in t.keys():
                        if code not in seen:
                            order.append(code); seen.add(code)
                    towers.update(t)
    
    return towers, order

def parse_docx_to_towers(docx_path: str) -> Dict[str, TowerRow]:
    t, _ = parse_docx_to_towers_with_order(docx_path)
    return t

# ---------------- 构建提取结果表 ----------------
def build_extracted_table(docx_path: str) -> Dict[str, Any]:
    """构建只包含所需字段的表格数据"""
    towers, codes = parse_docx_to_towers_with_order(docx_path)
    if not towers or not codes:
        return {"headers": [], "rows": []}

    # 表头固定为所需的五个字段
    headers = ["塔号", "杆塔型式", "全高m", "呼高m"]
    rows = []

    for code in codes:
        t = towers.get(code)
        if t:
            rows.append([
                t.tower_no,
                t.tower_model,
                t.total_height or "",
                t.call_height or ""
            ])

    return {"headers": headers, "rows": rows}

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

# ---------------- 塔形结构表表头匹配和合并 ----------------
def _structure_header_row_score(row: List[str]) -> int:
    return sum(1 for c in row if any(p.search(c or "") for ps in TOWER_STRUCTURE_HEADER_PATTERNS.values() for p in ps))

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
                    order.append(model); seen.add(model)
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
                            order.append(model); seen.add(model)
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
                            order.append(model); seen.add(model)
                    structures.update(s)
    
    return structures, order

def parse_docx_to_tower_structures(docx_path: str) -> Dict[str, TowerStructureRow]:
    s, _ = parse_docx_to_tower_structures_with_order(docx_path)
    return s

# ---------------- 构建塔形结构提取结果表 ----------------
def build_extracted_structure_table(docx_path: str) -> Dict[str, Any]:
    """构建只包含塔形结构所需字段的表格数据"""
    structures, models = parse_docx_to_tower_structures_with_order(docx_path)
    if not structures or not models:
        return {"headers": [], "rows": []}

    # 表头固定为所需的字段
    headers = ["塔型", "导线横担长度m", "地线横担长度m"]
    rows = []

    for model in models:
        s = structures.get(model)
        if s:
            rows.append([
                s.tower_model,
                s.conductor_crossarm_length or "",
                s.ground_crossarm_length or ""
            ])

    return {"headers": headers, "rows": rows}

if __name__ == "__main__":
    # 示例使用
    docx_path = r"E:\company\code\sk_backend\app\static\新版跨输电线路\杆塔明细\2、塔位明细表.docx"
    data = build_extracted_table(docx_path)
    print(json.dumps({"preview": data}, ensure_ascii=False, indent=2))



