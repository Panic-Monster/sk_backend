# -*- coding: utf-8 -*-
"""
施工图设计说明书 提取器 v2.2
- 仅正文提取：设计风速、覆冰厚度、导线/地线/光缆型号
- 表格按“型号行”就近表头取：截面/外径/弹性模量/膨胀系数/计算重量/额定(最小)拉断力/安全系数
- 兼容：OPGW-36B1.3(G.652D)-150、JLB20A-150、JL1/G3A-1250/70 等写法
"""
from __future__ import annotations

import json
import re
from typing import List, Dict, Tuple, Any, Optional
import zipfile
from xml.etree import ElementTree as ET

from docx import Document
from flask import current_app

from app.config.prompt_engine import render_prompt, bind_canonical_after_merge
from app.utils.llm_client import LLMClient


#
# from app.utils.unit_normalization import remove_units_except_special_shapes


# ================= 基础 =================
def norm(s: str) -> str:
    if not isinstance(s, str):
        return ""
    s = (s.replace("：", "：")
           .replace(":", "：")
           .replace("—", "-").replace("－", "-").replace("–", "-").replace("−", "-")  # 新增
           .replace("～", "~")
           .replace("／", "/")
           .replace("×", "x"))
    s = re.sub(r"[\u00A0\t ]+", " ", s)
    return s.strip()

def simp(s: str) -> str:
    return re.sub(r"\s+", "", norm(s))

def read_docx_to_lines_and_tables(doc_path: str) -> tuple[list[str], list[list[list[str]]]]:
    doc = Document(doc_path)
    lines: List[str] = []
    tables: List[List[List[str]]] = []
    
    # 添加一个函数来判断一行数据是否可能是跨页表格的延续行
    def is_continuation_row(row: List[str]) -> bool:
        # 统计数字单元格的数量
        numeric_count = 0
        # 定义数字的正则表达式
        num_pattern = re.compile(r'^[0-9]+(?:\.[0-9]+)?(?:[a-zA-Z%°])?$')
        # 定义可能的型号或技术参数模式
        model_pattern = re.compile(r'^[A-Za-z0-9\-\/]+$')
        
        # 检查每个单元格
        for cell in row:
            cell_clean = cell.strip()
            if not cell_clean:
                continue
            # 如果单元格包含纯数字或带有单位的数字
            if num_pattern.match(cell_clean):
                numeric_count += 1
            # 如果单元格包含疑似型号的内容
            elif len(cell_clean) > 2 and model_pattern.match(cell_clean):
                numeric_count += 1
        
        # 如果超过1/3的非空单元格是数字或疑似型号，则可能是延续行
        non_empty_cells = sum(1 for cell in row if cell.strip())
        if non_empty_cells == 0:
            return False
        
        return numeric_count / non_empty_cells > 1/3

    # 读取段落
    for p in doc.paragraphs:
        t = p.text.strip()
        if t:
            lines.append(norm(t))
    
    # 读取表格并处理跨页情况
    for tb in doc.tables:
        grid = []
        for row in tb.rows:
            row_vals = []
            for cell in row.cells:
                txt = "\n".join(norm(p.text) for p in cell.paragraphs if p.text.strip())
                row_vals.append(txt)
            grid.append(row_vals)
        
        # 判断是否需要合并到前一个表格
        if tables and grid and len(grid) > 0 and is_continuation_row(grid[0]):
            # 获取前一个表格的列数（取非空行的最大列数）
            prev_valid_rows = [row for row in tables[-1] if any(cell.strip() for cell in row)]
            if prev_valid_rows:
                prev_max_cols = max(len(row) for row in prev_valid_rows)
                # 获取当前grid的列数
                current_cols = len(grid[0]) if grid else 0

                # 如果当前表格的列数少于前一个表格
                if current_cols < prev_max_cols:
                    # 计算需要添加的列数
                    cols_to_add = prev_max_cols - current_cols
                    # 调整当前grid的每一行
                    adjusted_grid = []
                    for row in grid:
                        adjusted_row = row.copy()
                        # 每少一列，就将第一列复制一次到（第一列+1）列
                        for i in range(cols_to_add):
                            # 确保第一列存在
                            if adjusted_row:
                                # 在第一列后插入第一列的副本
                                adjusted_row.insert(1, adjusted_row[0])
                        adjusted_grid.append(adjusted_row)
                    grid = adjusted_grid

            # 合并到前一个表格
            tables[-1].extend(grid)
        else:
            # 添加为新表格
            tables.append(grid)
    
    return lines, tables

def cleanup_value(v: str) -> str:
    if not v:
        return ""
    v = v.strip()
    v = re.sub(r"[，,。；;]+$", "", v)
    return v

def uniq_keep_order(items: List[str]) -> List[str]:
    seen = set()
    out = []
    for x in items:
        k = (x or "").strip()
        if not k:
            continue
        kk = k.lower()
        if kk in seen:
            continue
        seen.add(kk)
        out.append(k)
    return out

# ================= 正文提取（只文本） =================
NUM = r"[0-9]+(?:\.[0-9]+)?"

RE_WIND_LIST = re.compile(
    # 如：风速 27m/s 、29m/s 、31m/s   或  基本风速 27m/s/29m/s/31m/s
    r"(?:基本)?风速[^。\n\r]*?((?:" + NUM + r")\s*(?:m\s*/\s*s|m/?s|米/?秒)(?:\s*[、/,；;]\s*(?:" + NUM + r")\s*(?:m\s*/\s*s|m/?s|米/?秒))*)",
    re.I,
)

RE_WIND_SINGLE = re.compile(
    r"设计风速(?:(?:为|[:：]|取值为|取值|约)\s*|.{0,12}?)(" + NUM + r")\s*(?:m\s*/\s*s|m/?s|米/?秒)",
    re.I,
)

RE_ICE_LIST = re.compile(
    # 冰：10mm 或 覆冰 10mm（可枚举）
    r"(?:覆冰|冰)[^。\n\r]*?((?:" + NUM + r")\s*(?:mm|毫米)(?:\s*[、/,；;]\s*(?:" + NUM + r")\s*(?:mm|毫米))*)",
    re.I,
)

RE_ICE_SINGLE = re.compile(
    r"覆冰厚度(?:(?:为|[:：]|取值为|取值|约)\s*|.{0,12}?)(" + NUM + r")\s*(?:mm|毫米)",
    re.I,
)

# 更宽松的型号主体（允许空格）
PAT_CONDUCTOR_BASE_FLEX = r"JL\s*\d?\s*/\s*G\s*\d\s*A\s*-\s*\d+\s*/\s*\d+"

# 语义锚点：导线 + 采用/选用/为/型号为 …… + 型号  （跨行也行，用 [\s\S]）
RE_CONDUCTOR_CTX = [
    re.compile(r"导线[\s\S]{0,20}?(?:均?采用|采用|选用|为|型号为)[\s\S]{0,30}?"
               r"(?:\d+\s*[x×]\s*)?(" + PAT_CONDUCTOR_BASE_FLEX + r")", re.I),
    re.compile(r"(?:采用|选用)[\s\S]{0,15}?(?:\d+\s*[x×]\s*)?("
               + PAT_CONDUCTOR_BASE_FLEX + r")[\s\S]{0,15}?型?钢芯铝绞线", re.I),
    re.compile(r"导线[\s\S]{0,20}?型号[\s：:]*(" + PAT_CONDUCTOR_BASE_FLEX + r")", re.I),
]

# 裸型号（文中随处出现也能抓）——兼容 6× 前缀
RE_CONDUCTOR_ANY = re.compile(r"(?:\b(?:\d+\s*[x×]\s*)?)(" + PAT_CONDUCTOR_BASE_FLEX + r")\b", re.I)

def extract_conductor_models(text: str) -> list[str]:
    """先语义锚点，后裸型号；去重保序"""
    cands: list[str] = []
    for pat in RE_CONDUCTOR_CTX:
        cands += [m.group(1) for m in pat.finditer(text)]
    if not cands:
        cands += [m.group(1) for m in RE_CONDUCTOR_ANY.finditer(text)]
    # 规格化：去多余空格（保留分隔符）
    cands = [re.sub(r"\s+", "", x) for x in cands]
    return uniq_keep_order(cands)

# —— 基础模式（主体，不含前后断言）——
BASE_OPGW = r"OPGW[\-\s]*\d[0-9A-Za-z\.\(\)\/\-]*"
BASE_ADSS = r"ADSS[\-\s]*\d[0-9A-Za-z\.\(\)\/\-]*"
BASE_JLB  = r"JLB[0-9A-Z]*-?\d+(?:\.\d+)?"

# —— 带前后断言（避免把相邻英文拼进去）——
RE_OPGW = re.compile(rf"(?<![A-Za-z0-9])({BASE_OPGW})(?![A-Za-z0-9])", re.I)
RE_ADSS = re.compile(rf"(?<![A-Za-z0-9])({BASE_ADSS})(?![A-Za-z0-9])", re.I)
RE_GW_METAL = re.compile(rf"(?<![A-Za-z0-9])({BASE_JLB})(?![A-Za-z0-9])", re.I)

# —— 语义锚点（跨行容忍）——
RE_GW_CTX = [
    re.compile(rf"地线[\s\S]{{0,20}}?(?:均?采用|采用|选用|为|型号为)[\s\S]{{0,30}}?({BASE_JLB})", re.I),
    re.compile(rf"(?:采用|选用)[\s\S]{{0,15}}?({BASE_JLB})[\s\S]{{0,20}}?(?:铝包钢绞线|地线)", re.I),
]
RE_OPGW_CTX = [
    re.compile(rf"(?:光缆|地线)[\s\S]{{0,20}}?(?:均?采用|采用|选用|为|型号为)[\s\S]{{0,30}}?({BASE_OPGW})", re.I),
]
RE_ADSS_CTX = [
    re.compile(rf"(?:光缆|地线)[\s\S]{{0,20}}?(?:均?采用|采用|选用|为|型号为)[\s\S]{{0,30}}?({BASE_ADSS})", re.I),
]

def _uniq(seq):  # 简版去重保序
    seen = set(); out=[]
    for x in seq:
        k = (x or "").strip().lower()
        if k and k not in seen:
            seen.add(k); out.append(x.strip())
    return out

def extract_jlb_models(text: str) -> list[str]:
    cands = []
    for pat in RE_GW_CTX: cands += [m.group(1) for m in pat.finditer(text)]
    if not cands: cands += [m.group(1) for m in RE_GW_METAL.finditer(text)]
    return uniq_keep_order(cands)

def extract_cable_models_in_order(text: str) -> list[str]:
    # 按出现顺序抓 OPGW/ADSS
    union = re.compile(rf"({BASE_OPGW})|({BASE_ADSS})", re.I)
    items = []
    for m in union.finditer(text):
        items.append(m.group(1) or m.group(2))
    # 语义锚点补漏
    if not items:
        for pat in RE_OPGW_CTX: items += [m.group(1) for m in pat.finditer(text)]
        for pat in RE_ADSS_CTX: items += [m.group(1) for m in pat.finditer(text)]
    # 裸型号兜底
    if not items:
        items += [m.group(1) for m in RE_OPGW.finditer(text)]
        items += [m.group(1) for m in RE_ADSS.finditer(text)]
    return uniq_keep_order(items)

# ================= 表格口径 =================
# 列头关键词
COL_PATTERNS = {
    "总截面": re.compile(r"(?:截面积|总截面)", re.I),  # 后续对“计算截面积(铝/钢/总)”做二次处理
    "外径": re.compile(r"(?:外径|直径)", re.I),
    "弹性模量": re.compile(r"(?:综合)?弹性(?:模量|系数)", re.I),
    "膨胀系数": re.compile(r"(?:线|温度)?膨胀系(?:数)?|综合(?:线|温度)?膨胀系(?:数)?", re.I),
    "计算重量": re.compile(r"(?:单位质量|单位重量|计算质量|计算重量)", re.I),
    "额定拉断力": re.compile(r"(?:额定|最小)?(?:破断)?拉断?力", re.I),  # 兼容“最小拉断力/破断力”
    "安全系数": re.compile(r"(?:设计)?安全系数", re.I),
    "_型号列": re.compile(r"(?:型号|规格)", re.I),
    "_截面积块": re.compile(r"计算?\s*截面积", re.I),  # 识别“计算截面积(铝/钢/总)”
}

NUM_MM2 = re.compile(r"(" + NUM + r")\s*(?:mm2|mm²|mm\^?2)", re.I)

def _normalize_model_for_match(m: str) -> str:
    return re.sub(r"[\s\-]", "", (m or "")).lower()

def _row_contains_model(row: List[str], model_norm: str) -> bool:
    for cell in row:
        if not cell:
            continue
        if model_norm in _normalize_model_for_match(cell):
            return True
    return False

def _score_header_row(row: List[str]) -> int:
    hits = 0
    for c in row:
        s = c or ""
        for k, pat in COL_PATTERNS.items():
            if k.startswith("_"):
                # 型号列/截面积块命中也加分
                if pat.search(s):
                    hits += 1
            else:
                if pat.search(s):
                    hits += 1
    return hits

def _find_near_header(grid: List[List[str]], model_r: int, look_up: int = 6) -> Tuple[int | None, Dict[str, int]]:
    if not grid:
        return None, {}
    start = max(0, model_r - look_up)
    best_idx, best_hits, best_map = None, -1, {}
    for r_idx in range(start, model_r + 1):
        row = grid[r_idx]
        score = _score_header_row(row)
        if score > best_hits and score >= 2:
            colmap = {}
            for c_idx, cell in enumerate(row):
                s = cell or ""
                for key, pat in COL_PATTERNS.items():
                    if pat.search(s):
                        colmap.setdefault(key, c_idx)
            best_idx, best_hits, best_map = r_idx, score, colmap
    return best_idx, best_map

def _first_number_mm2(s: str) -> str | None:
    if not s:
        return None
    m = NUM_MM2.search(s.replace(" ", ""))
    return m.group(1) if m else None

def _prefer_total_in_block(grid: List[List[str]], start_r: int, col_idx: int, max_down: int = 4) -> str | None:
    """
    处理“计算截面积(铝/钢/总)”：从 start_r 向下找“总/合计”的 mm2；找不到就取附近出现的最后一个 mm2，或铝+钢求和
    """
    # 1) 优先：同列向下若出现“总/合计”所在行的 mm2
    C = len(grid[0]) if grid else 0
    for rr in range(start_r, min(start_r + max_down, len(grid))):
        row = grid[rr]
        left = ""
        if col_idx - 1 >= 0 and col_idx - 1 < len(row):
            left = row[col_idx - 1] or ""
        if re.search(r"(总|合计)", left):
            v = _first_number_mm2(row[col_idx] if col_idx < len(row) else "")
            if v:
                return v

    # 2) 次优：在块内向下扫描同列的所有 mm2，取“最后一个”视为总
    cand = []
    for rr in range(start_r, min(start_r + max_down, len(grid))):
        row = grid[rr]
        v = _first_number_mm2(row[col_idx] if col_idx < len(row) else "")
        if v:
            cand.append(v)
    if cand:
        return cand[-1]

    # 3) 兜底：若“铝/钢”在相邻列，尝试找“铝/钢”所在列并相加（结构复杂时略过）
    # ——该兜底为保守实现，避免误加。可按你后续样本再扩展。
    return None


def _find_model_cells(grid: list[list[str]], model_norm: str) -> list[tuple[int,int]]:
    hits = []
    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if not cell:
                continue
            if model_norm in _normalize_model_for_match(cell):
                hits.append((r, c))
    return hits

def _find_row_by_label(grid: list[list[str]], pat: re.Pattern, prefer_left=True) -> int | None:
    """返回匹配该行标签的行号；对左侧列命中给予优先"""
    best = None
    best_score = 10**9
    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if not cell:
                continue
            if pat.search(cell):
                score = c if prefer_left else 0
                if score < best_score:
                    best, best_score = r, score
    return best

# ================= 输出字段 =================
PARAMS = [
    "建设管理单位名称", "设计单位名称", "监理单位名称", "施工单位名称", "运行单位名称",

    # 文本-only
    "线路最大设计风速", "跨越地点覆冰厚度",

    # 导线
    "导线型号", "导线型号_全部",
    "导线总截面", "导线外径", "导线弹性模量", "导线膨胀系数",
    "导线计算重量",
    "导线计算重量_单位",
    "导线额定拉断力", "导线安全系数", "导线最大使用应力", "导线平均使用应力",

    # 地线
    "地线型号",
    "地线总截面", "地线外径", "地线弹性模量", "地线膨胀系数",
    "地线计算重量", "地线额定拉断力", "地线安全系数", "地线最大使用应力", "地线平均使用应力"

    # # 光缆1/2
    # "光缆1型号", "光缆1总截面", "光缆1外径", "光缆1弹性模量", "光缆1膨胀系数", "光缆1计算重量", "光缆1额定拉断力", "光缆1安全系数",
    # "光缆2型号", "光缆2总截面", "光缆2外径", "光缆2弹性模量", "光缆2膨胀系数", "光缆2计算重量", "光缆2额定拉断力", "光缆2安全系数",
]

ROW_PATTERNS = {
    "总截面": re.compile(r"(?:计算)?\s*(?:总)?截面(?:积)?|面积.*", re.I),
    "外径": re.compile(r"(?:外径|直径)", re.I),
    "弹性模量": re.compile(r"(?:综合)?\s*弹性(?:模量|系数)", re.I),             # 兼容 “弹性模量(GPa)”
    "膨胀系数": re.compile(r"(?:线|温度)?\s*膨胀系(?:数)?|综合(?:线|温度)?膨胀系(?:数)?", re.I),  # 兼容 “线膨胀系数(10^-6/℃)”
    "计算重量": re.compile(r"(?:单位质量|单位重量|计算质量|计算重量|单位长度重量)", re.I),      # 兼容 “单位质量(kg/km)”
    "额定拉断力": re.compile(r"(?:额定|最小)?(?:破断)?拉断?力", re.I),            # 兼容 “最小拉断力(kN)”
    "安全系数": re.compile(r"安全系数", re.I),
    "最大使用张力": re.compile(r"最大(?:使用|运行|设计)(?:张力|应力)", re.I),
    "平均使用张力": re.compile(r"平均(?:使用|运行|设计)(?:张力|应力)", re.I),
    "_截面积块": re.compile(r"计算?\s*截面积", re.I),
    "_总行": re.compile(r"(?:^|[^一-龥])(总|合计)(?:$|[^一-龥])", re.I),
}


# ================= 主流程 =================
def _pick_wind(text: str) -> str:
    # 优先抓“列举式”
    m = RE_WIND_LIST.search(text)
    if m:
        # 规范化形如 “27m/s、29m/s、31m/s” -> 保持原单位
        raw = m.group(1)
        items = re.findall(r"(" + NUM + r")\s*(?:m\s*/\s*s|m/?s|米/?秒)", raw, flags=re.I)
        items = uniq_keep_order(items)
        if items:
            return "、".join([f"{a}m/s" for a in items])
    # 其次抓“单值写法”
    m = RE_WIND_SINGLE.search(text)
    if m:
        return f"{m.group(1)}m/s"
    return ""

def _pick_ice(text: str) -> str:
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

def remove_units_except_special_shapes(data: dict) -> dict:
    """
    去除字典中所有字符串值的单位（如 米、m/s、kV、° 等），但保留含 Φ/□ 等规格描述的完整字符串。
    结果仍为字符串，不转数值类型。
    """
    # 直径/方形等标记
    SHAPE_PATTERN = r'[ΦφØø∅⌀□]'

    # 常见单位列表（可扩展）
    UNITS = [
        r'米',  # 中文
        r'm(?:\s*/\s*s)?',  # m, m/s
        r'kV',  # 千伏
        r'°',  # 度
        r'度',  # “角度”
        r's',  # 秒（配合 m/s）
        r'千伏',  # 全称
        r'秒',
        r'高程',  # 有时出现
        r'海拔',
    ]

    # 编译单位正则：匹配这些单位（独立出现或连写），但不破坏数字
    unit_regex = re.compile(r'|'.join(UNITS), re.I)

    def clean_value(s: str) -> str:
        s_trim = s.strip()

        # 规格描述：含 Φ/□ 等标记 → 不处理，原样返回
        if re.search(SHAPE_PATTERN, s_trim):
            return s_trim

        # 去除单位：在去除单位时，保留数字、点、×、-、# 等有效字符
        # 先替换掉所有匹配的单位为空
        cleaned = unit_regex.sub('', s_trim)

        # 可选：去除单位后可能留下多余空格或符号，可进一步清理
        # 例如： " 30 ° " → "30"，但保留 "N1669" 这类编号
        # 我们不去动结构，只删单位，所以直接返回
        return cleaned.strip()

    # 遍历字典
    result = {}
    for key, value in data.items():
        # 这个字段不格式化，保留原值
        if key == '导线计算重量_单位':
            result[key] = value
            continue
        if value is None:
            result[key] = None
        elif isinstance(value, str):
            result[key] = clean_value(value)
        else:
            # 非字符串、非 None，转成字符串再处理（可选）
            # 如果你希望跳过非字符串，可以直接赋原值
            result[key] = str(value)  # 或保留原值：value

    return result


# —— 轻量清洗 —— #
_ORG_LIKE = re.compile(r"(公司|集团|设计院|研究院|监理|咨询|送变电|供电|电力|工程|局|院|所|中心)")
_TBD = re.compile(r"(招标|另行|统筹|暂|待).{0,4}确定")
_SPLIT = re.compile(r"[、，,；;／/和与及]+")

# 各字段的“别名键” (大小写/中英文都兜住)
_FIELD_ALIASES = {
    "build":     ["build","建设单位","建设单位名称","建设管理单位","建设管理单位名称","业主单位","业主单位名称"],
    "design":    ["design","设计单位","设计单位名称","勘测设计单位","勘测设计研究院"],
    "supervise": ["supervise","监理单位","监理单位名称","工程监理单位","监理方"],
    "construct": ["construct","施工单位","施工单位名称","承建单位","承包单位","安装单位","送变电工程公司"],
    "operate":   ["operate","运行单位","运行单位名称","运维单位","运检单位","运行维护单位"]
}


def _clean_orgs(line: str) -> List[str]:
    """把一行里的机构名拆分、过滤叙述性短语，归一出多家机构；含“确定/待定”→ 待定"""
    line = (line or "").strip()
    if not line:
        return []
    # 截到句末，避免吃进后续说明
    line = re.split(r"[。；;]", line, maxsplit=1)[0].strip()
    parts = [p.strip() for p in _SPLIT.split(line) if p.strip()]
    out = []
    for p in parts:
        if _TBD.search(p):
            out.append("待定")
            continue
        # 只保留含机构特征的片段，去掉“严格遵照执行/运行阶段应…”等叙述
        if _ORG_LIKE.search(p):
            out.append(p)
    # 去重保序
    seen = set(); uniq = []
    for x in out:
        k = re.sub(r"\s+", "", x).lower()
        if not k or k in seen: continue
        seen.add(k); uniq.append(re.sub(r"\s+", "", x))
    return uniq

def collect_org_candidates(text: str) -> Tuple[str, Dict[str, List[str]]]:
    """
    返回：window_text（喂给 LLM 的片段） + candidates（给 prompt 的候选）
    规则：优先抓“参建单位/参建单位及建设期限”等标题下 20 行；否则全局扫行。
    """
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    window_lines: List[str] = []
    cands: Dict[str, List[str]] = {
        "建设单位_candidates": [], "设计单位_candidates": [],
        "监理单位_candidates": [], "施工单位_candidates": [], "运行单位_candidates": []
    }

    # ① 锚点块（优先）
    anchor = re.compile(r"(参建单位|参建单位及建设期限|建设单位、施工单位及建设年限|建设单位、施工单位及建设期限)")
    roles = {"建设单位":"建设单位", "设计单位":"设计单位", "监理单位":"监理单位", "施工单位":"施工单位", "运行单位":"运行单位"}
    block_found = False
    for i, ln in enumerate(lines):
        if anchor.search(ln):
            block_found = True
            window_lines.append(ln)
            for j in range(i+1, min(i+20, len(lines))):
                row = lines[j]
                window_lines.append(row)
                m = re.match(r"^(建设单位|设计单位|监理单位|施工单位|运行单位)\s*[:：]\s*(.+)$", row)
                if m:
                    role, val = m.group(1), m.group(2)
                    cs = _clean_orgs(val)
                    if cs:
                        cands[f"{roles[role]}_candidates"].extend(cs)
            break

    # ② 全局兜底：任意位置出现“X单位：……”
    if not block_found:
        for ln in lines:
            window_lines.append(ln)
            m = re.match(r"^(建设单位|设计单位|监理单位|施工单位|运行单位)\s*[:：]\s*(.+)$", ln)
            if m:
                role, val = m.group(1), m.group(2)
                cs = _clean_orgs(val)
                if cs:
                    cands[f"{roles[role]}_candidates"].extend(cs)

    # 候选去重
    for k, v in cands.items():
        seen=set(); tmp=[]
        for x in v:
            kk=x.lower()
            if kk in seen: continue
            seen.add(kk); tmp.append(x)
        cands[k]=tmp

    window_text = "\n".join(window_lines[:80])  # 控制窗口大小
    return window_text, cands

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

def extract_orgs_via_llm(text: str, app_config: dict) -> dict:
    """
    只抽取五个字段：建设/设计/监理/施工/运行单位（字符串，若多家以“、”连接）
    """
    window, candidates = collect_org_candidates(text)
    # 生成 system + prompt（见 render_prompt 定义）:contentReference[oaicite:2]{index=2}
    system, prompt = render_prompt(
        "design_spec", "orgs_v1",
        window=window, candidates=candidates
    )
    client = LLMClient.from_app_config(app_config)
    # 这里使用异步处理,避免等待
    f1 = client.ask_json_async(prompt, text="", system=system)
    llm_obj = f1.result(timeout=45)
    # 把 LLM JSON 映射成最终结果（数组→“、”拼接好的字符串）:contentReference[oaicite:4]{index=4}
    out = bind_canonical_after_merge("design_spec", "orgs_v1", llm_obj)
    return {
        "建设管理单位名称": out.get("建设单位", ""),
        "设计单位名称": out.get("设计单位", ""),
        "监理单位名称": out.get("监理单位", ""),
        "施工单位名称": out.get("施工单位", ""),
        "运行单位名称": out.get("运行单位", "")
    }

def _ensure_list(v: Any) -> List[str]:
    """把 v 变成字符串列表（支持 str/ list[ str | dict ]）"""
    if v is None: return []
    if isinstance(v, str):
        parts = [x.strip() for x in _SPLIT.split(v) if x.strip()]
        return parts or ([v.strip()] if v.strip() else [])
    if isinstance(v, list):
        out=[]
        for it in v:
            if isinstance(it, str):
                out.extend(_ensure_list(it))
            elif isinstance(it, dict):
                # 偶尔模型会给 {"name":"xxx"} 这种
                out.extend(_ensure_list(it.get("name") or it.get("value") or ""))
        return out
    return []

def _clean_org_names(items: List[str]) -> List[str]:
    """归一“待定”、滤掉叙述性片段、去重"""
    out=[]
    seen=set()
    for p in items:
        p=p.strip()
        if not p:
            continue
        if _TBD.search(p):
            val="待定"
        else:
            # 只保留像机构名的内容，丢掉“严格遵照执行/运行阶段应…”这类叙述
            if not _ORG_LIKE.search(p):
                continue
            val=re.sub(r"\s+", "", p)   # 去内部多余空格，便于去重
        key=val.lower()
        if key not in seen:
            seen.add(key); out.append(val)
    # 如果同时有“待定”和真实机构，只保留真实机构
    real=[x for x in out if x not in ("待定","暂定")]
    return real or out

def coerce_orgs_schema(llm_json_obj: Any) -> Dict[str, List[str]]:
    """
    把任意形态（英文键/中文键/字符串/数组/嵌套）统一成：
      {"build":[], "design":[], "supervise":[], "construct":[], "operate":[]}
    """
    # 1) 字符串 -> 尝试解析 JSON 或抽取最外层 {...}
    if isinstance(llm_json_obj, str):
        s = llm_json_obj.strip()
        try:
            llm_json_obj = json.loads(s)
        except Exception:
            m = re.search(r"\{.*\}", s, flags=re.S)
            if m:
                try: llm_json_obj = json.loads(m.group(0))
                except Exception: llm_json_obj = {}
            else:
                llm_json_obj = {}

    data = llm_json_obj or {}
    result = {k: [] for k in _FIELD_ALIASES.keys()}

    # 2) 遍历别名，尽量取到值
    for std_key, aliases in _FIELD_ALIASES.items():
        vals: List[str] = []
        for name in aliases:
            # 支持一级与常见的二级嵌套
            v = data.get(name)
            if v is None and isinstance(data, dict):
                # 有些模型会包在 data / result / output 等字段里
                for box in ("data","result","output","response"):
                    if isinstance(data.get(box), dict):
                        v = data[box].get(name)
                        if v is not None: break
            vals.extend(_ensure_list(v))
        result[std_key] = _clean_org_names(vals)

    return result

def extract_org_fields_for_doc(text: str) -> dict:
    app_config = current_app.config.copy()
    return extract_orgs_via_llm(text, app_config)

def extract(doc_path: str) -> Dict[str, str]:
    lines, tables = read_docx_to_lines_and_tables(doc_path)
    text = "\n".join(lines)
    out: Dict[str, str] = {k: "" for k in PARAMS}

    # 1) 文本-only：风速/覆冰
    out["线路最大设计风速"] = _pick_wind(text)
    out["跨越地点覆冰厚度"] = _pick_ice(text)

    # 2) 文本-only：导线/地线/光缆型号
    conductors = extract_conductor_models(text)
    if conductors:
        out["导线型号_全部"] = "、".join(conductors)

        # 遍历所有导线型号，找到第一个能提取到有效参数值的型号
        found_valid_model = False
        for conductor in conductors:
            # 导线参数
            temp_vals = extract_by_model_from_tables(tables, conductor)

            if temp_vals:
                # 检查是否有有效参数值（至少有一个关键参数不为空）
                if any(temp_vals.get(k) for k in ["总截面", "外径", "弹性模量", "膨胀系数", "计算重量", "额定拉断力", "安全系数"]):
                    out["导线型号"] = conductor
                    out["导线总截面"] = temp_vals.get("总截面", "")
                    out["导线外径"] = temp_vals.get("外径", "")
                    out["导线弹性模量"] = temp_vals.get("弹性模量", "")
                    out["导线膨胀系数"] = temp_vals.get("膨胀系数", "")
                    out["导线计算重量"] = temp_vals.get("计算重量", "")
                    out["导线计算重量_单位"] = temp_vals.get("计算重量_单位", "")
                    print(f"计算重量_单位：{temp_vals.get("计算重量_单位", "")}")
                    out["导线额定拉断力"] = temp_vals.get("额定拉断力", "")
                    out["导线安全系数"] = temp_vals.get("安全系数", "")
                    out["导线最大使用应力"] = temp_vals.get("最大使用张力", "")
                    out["导线平均使用应力"] = temp_vals.get("平均使用张力", "")
                    found_valid_model = True
                    break

        if not found_valid_model and conductors:
            # 如果遍历完所有型号都没有找到有效参数，使用第一个导线型号作为默认
            out["导线型号"] = conductors[0]


    # 地线：优先 JLB…，否则退 OPGW/ADSS
    jlbs = extract_jlb_models(text)
    cables = extract_cable_models_in_order(text)

    picked_gw = jlbs[0] if jlbs else (cables[0] if cables else "")
    if picked_gw:
        out["地线型号"] = picked_gw

    # # 光缆：按出现顺序分配
    # if cables:
    #     out["光缆1型号"] = cables[0]
    #     if len(cables) >= 2:
    #         out["光缆2型号"] = cables[1]


    # 地线参数
    if out["地线型号"]:
        vals = extract_by_model_from_tables(tables, out["地线型号"])
        if vals:
            out["地线总截面"] = vals.get("总截面", "")
            out["地线外径"] = vals.get("外径", "")
            out["地线弹性模量"] = vals.get("弹性模量", "")
            out["地线膨胀系数"] = vals.get("膨胀系数", "")
            out["地线计算重量"] = vals.get("计算重量", "")
            out["地线额定拉断力"] = vals.get("额定拉断力", "")
            out["地线安全系数"] = vals.get("安全系数", "")
            out["地线最大使用应力"] = vals.get("最大使用张力", "")
            out["地线平均使用应力"] = vals.get("平均使用张力", "")

    # # 光缆1参数
    # if out["光缆1型号"]:
    #     vals = extract_by_model_from_tables(tables, out["光缆1型号"])
    #     if vals:
    #         out["光缆1总截面"] = vals.get("总截面", "")
    #         out["光缆1外径"] = vals.get("外径", "")
    #         out["光缆1弹性模量"] = vals.get("弹性模量", "")
    #         out["光缆1膨胀系数"] = vals.get("膨胀系数", "")
    #         out["光缆1计算重量"] = vals.get("计算重量", "")
    #         out["光缆1额定拉断力"] = vals.get("额定拉断力", "")
    #         out["光缆1安全系数"] = vals.get("安全系数", "")
    #
    # # 光缆2参数
    # if out["光缆2型号"]:
    #     vals = extract_by_model_from_tables(tables, out["光缆2型号"])
    #     if vals:
    #         out["光缆2总截面"] = vals.get("总截面", "")
    #         out["光缆2外径"] = vals.get("外径", "")
    #         out["光缆2弹性模量"] = vals.get("弹性模量", "")
    #         out["光缆2膨胀系数"] = vals.get("膨胀系数", "")
    #         out["光缆2计算重量"] = vals.get("计算重量", "")
    #         out["光缆2额定拉断力"] = vals.get("额定拉断力", "")
    #         out["光缆2安全系数"] = vals.get("安全系数", "")

    # 施工单位名称、建设管理单位名称、 设计单位名称、监理单位名称
    org_str =  extract_org_fields_for_doc(text)
    out.update(org_str)
    # 去除单位
    out = remove_units_except_special_shapes(out)
    # 这里统一计算书单位，主要是根据 导线计算重量_单位 kg/km  反算 导线计算重量
    _weight =  normalize_conductor_weight(out)
    return out


_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")

def _parse_number(val: Any) -> Optional[float]:
    """从字符串/数字中提取数值（去除逗号、空格、中文逗号等）。"""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace(",", "").replace("，", "").replace(" ", "")
    m = _NUM_RE.search(s)
    return float(m.group(0)) if m else None

def _norm_unit_tokens(u: str) -> tuple[Optional[str], Optional[str]]:
    """
    将单位字符串规范为 (mass_unit, length_unit) 形式。
    mass ∈ {kg, g, mg, t}；length ∈ {km, m}
    兼容：'kg/km'、'kg／km'、'kg·km^-1'、'每米kg'（极少见）等宽字符/变体。
    """
    if not u:
        return None, None
    s = str(u).lower()
    s = s.replace("／", "/").replace("·", "/").replace("per", "/").replace("每", "/")
    # 允许出现 'km^-1' / 'm^-1'
    s = s.replace("km^-1", "/km").replace("m^-1", "/m")

    # 质量单位映射
    mass_map = {
        "kg": "kg", "千克": "kg",
        "g": "g", "克": "g",
        "mg": "mg",
        "t": "t", "吨": "t",
    }
    # 长度单位映射
    len_map = {
        "km": "km", "千米": "km", "公里": "km",
        "m": "m", "米": "m",
    }

    mass = None
    length = None
    for k, v in mass_map.items():
        if k in s:
            mass = v
            break
    for k, v in len_map.items():
        if re.search(rf"(?:/|^|\b){re.escape(k)}(?:$|\b)", s):
            length = v
            break
    # 如果没有找到分母长度单位，但字符串里只出现一个长度词，也接受
    if not length:
        for k, v in len_map.items():
            if k in s:
                length = v
                break
    return mass, length

def normalize_conductor_weight(
    out: Dict[str, Any],
    weight_key: str = "导线计算重量",
    unit_key: str = "导线计算重量_单位",
    target_unit: str = "kg/km",
    decimals: Optional[int] = 2,
) -> Dict[str, Any]:
    """
    将 out[weight_key] 按 out[unit_key] 统一换算为 kg/km，并把 out[unit_key] 设为 'kg/km'。
    - 支持：kg/m、kg/km、g/m、t/km、t/m、mg/m 等。
    - 若 unit 缺失或无法识别，则不改动（安全回退）。
    """
    if not isinstance(out, dict):
        return out

    val = _parse_number(out.get(weight_key))
    unit = out.get(unit_key)
    if val is None or not unit:
        return out  # 没值或没单位，保持原样

    mass_u, len_u = _norm_unit_tokens(str(unit))
    if not mass_u or not len_u:
        return out  # 单位无法识别，保持原样

    # 质量 -> kg
    mass_factor = {
        "kg": 1.0,
        "g": 1e-3,
        "mg": 1e-6,
        "t": 1000.0,
    }[mass_u]

    # “每长度”从 /m 或 /km 转到 /km
    length_factor = {
        "km": 1.0,
        "m": 1000.0,   # x per m -> x * 1000 per km
    }[len_u]

    v_kg_per_km = val * mass_factor * length_factor

    if decimals is not None:
        v_kg_per_km = round(v_kg_per_km, decimals)

    out[weight_key] = v_kg_per_km
    out[unit_key] = target_unit
    return out


# === Patch for extract_design_spec_v2.py (minimal changes) ===
# 1) 新增：单位提取工具 & 行+列查找
UNIT_IN_PARENS = re.compile(r"[（(]\s*([^()（）]+?)\s*[)）]")

def _extract_unit_from_label(label_text: str) -> str:
    # 从“标签单元格”中提取单位，如 '计算重量（kg/km）' -> 'kg/km'
    if not label_text:
        return ""
    m = UNIT_IN_PARENS.search(label_text)
    return (m.group(1) or "").strip() if m else ""

def _find_row_and_label_col(grid: list[list[str]], pat: re.Pattern, prefer_left=True) -> tuple[int|None, int|None, str]:
    # 返回匹配该行标签的 (行号, 列号, 标签文本)；对左侧列命中给予优先
    best = (None, None, "")
    best_score = 10**9
    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if not cell:
                continue
            if pat.search(cell):
                score = c if prefer_left else 0
                if score < best_score:
                    best = (r, c, cell)
                    best_score = score
    return best

# 2) 小改：支持“计算截面(无‘面积’字样)”；其余保持不变
ROW_PATTERNS.update({
    # "总截面": re.compile(r"(?:计算)?\s*截面(?:积)?|总截面", re.I),
    "_截面积块": re.compile(r"计算?\s*截面(?:积)?", re.I),
})

# 3) 小改：截面积块取值逻辑更稳健（优先“总/合计”，否则块内最后一个数字；不再强依赖 mm² 出现在单元格里）
def _first_number_any(s: str) -> str | None:
    if not s:
        return None
    m = re.search(NUM, (s or "").replace(" ", ""))
    return m.group(0) if m else None

_STOP_AFTER_BLOCK = re.compile(r"(外径|直径|弹性模量|膨胀|最大使用应力|平均运行应力|计算重量|拉断力|安全系数)", re.I)
def _find_total_in_block(grid: list[list[str]], start_r: int, col_j: int, max_down: int = 4) -> str | None:
    # 仅在 '计算截面(积)' 块内部扫描；优先“总/合计”，否则取块内该列最后一个数字
    # 1) 找“总/合计”
    for rr in range(start_r, min(start_r + max_down, len(grid))):
        row = grid[rr]
        left = " ".join((row[0] or "", row[1] or "")) if len(row) >= 2 else (row[0] if row else "")
        if _STOP_AFTER_BLOCK.search(left or ""):
            break
        if ROW_PATTERNS["_总行"].search((left or "").strip()):
            raw = row[col_j] if col_j < len(row) else ""
            v = _first_number_any(raw)
            if v:
                return v

    # 2) 次优：块内同列的“数字”，直到遇到下一参数行为止；取最后一个视为合计
    cand = []
    for rr in range(start_r, min(start_r + max_down, len(grid))):
        row = grid[rr]
        left = " ".join((row[0] or "", row[1] or "")) if len(row) >= 2 else (row[0] if row else "")
        if _STOP_AFTER_BLOCK.search(left or ""):
            break
        raw = row[col_j] if col_j < len(row) else ""
        v = _first_number_any(raw)
        if v:
            cand.append(v)
    if cand:
        return cand[-1]
    return None



# === Delta Patch for extract_design_spec_v3.py (safe, minimal) ===
# Place this block **after** your previous patch helpers (UNIT_IN_PARENS, _find_row_and_label_col, etc.)

# 0) Strengthen '_总行' to recognize '总截面/总截面积'
ROW_PATTERNS["_总行"] = re.compile(r"(总截面|总截面积|合计|\b总\b)", re.I)
def _find_row_and_label_col_strict(grid: list[list[str]], pats: list[re.Pattern], forbid: re.Pattern|None=None) -> tuple[int|None, int|None, str]:
    # Like _find_row_and_label_col, but tries patterns in order and forbids labels that match 'forbid'
    best = (None, None, "")
    best_score = 10**9
    for pat in pats:
        for r, row in enumerate(grid):
            for c, cell in enumerate(row):
                if not cell:
                    continue
                if pat.search(cell) and (forbid is None or not forbid.search(cell)):
                    score = c
                    if score < best_score:
                        best = (r, c, cell)
                        best_score = score
        if best[0] is not None:
            break
    return best

def _is_gen_times_diameter_label(s: str) -> bool:
    # Match '根×直径' / '股×直径' / '根数×直径' / '根数/直径' / '股数×直径' etc.
    # Accept separators: × x * / ／
    return bool(re.search(r"(根|股|根数|股数)\s*(?:[×x*/／]|/)\s*直径", s or "", re.I))

def _is_gen_times_diameter_like(s: str) -> bool:
    # Also treat labels containing both '根|股' and '直径' with a non-word separator as 'like'
    return bool(re.search(r"(根|股|根数|股数).{0,6}直径", s or "", re.I))

def _prefer_outer_diameter_row(grid: list[list[str]], j: int) -> tuple[int|None, str]:
    # Prefer rows whose labels are (计算外径|外径|^直径\(mm\)$), but exclude any '根/股×直径' like labels.
    candidates: list[tuple[int, str, int]] = []
    pri_patterns = [
        (re.compile(r"计算?\s*外径", re.I), 1),
        # 使用单词边界和负向条件
        (re.compile(r"\b(?!根|股|根数|股数)\w*外径\b", re.I), 2),
        (re.compile(r"^\s*直径\s*[(（]?\s*mm\s*[)）]?\s*$", re.I), 3),
        (ROW_PATTERNS["外径"], 9),
    ]
    for r, row in enumerate(grid):
        label = " ".join((row[0] or "", row[1] or "")) if len(row) >= 2 else (row[0] if row else "")
        if not label:
            continue
        if _is_gen_times_diameter_label(label) or _is_gen_times_diameter_like(label):
            continue  # skip '根/股×直径'
        for pat, rank in pri_patterns:
            if pat.search(label):
                candidates.append((r, label, rank))
                break
    if not candidates:
        return (None, "")
    candidates.sort(key=lambda x: x[2])
    rpick, lbl, _ = candidates[0]
    return (rpick, lbl)

def _value_looks_like_outer_diameter_scalar(v: str) -> bool:
    s = (v or "").strip()
    if not s:
        return False
    # 出现“× x * ／ /”这类分隔符 → 不是外径（通常是“股/根×直径”或“24/3.60”）
    if re.search(r"[×x*/／/]", s):
        return False
    # 如果字符串里包含不止一个数字段，也视为非外径（如 24/3.60、19×3.15）
    nums = re.findall(r"\d+(?:\.\d+)?", s)
    if len(nums) != 1:
        return False
    return True


def extract_by_model_from_tables(tables: list[list[list[str]]], model: str) -> dict[str, str]:
    if not model:
        return {}

    wanted_keys = ["总截面", "外径", "弹性模量", "膨胀系数", "计算重量", "额定拉断力", "安全系数", "最大使用张力", "平均使用张力"]
    filled = {k: False for k in wanted_keys}
    result: dict[str, str] = {}

    model_norm = _normalize_model_for_match(model)

    for grid in tables:
        if not grid:
            continue

        model_cells = _find_model_cells(grid, model_norm)
        if not model_cells:
            continue

        for (r_model, c_model) in model_cells:
            j = c_model  # value column is the model column

            def take_row_val(row_idx: int | None) -> str:
                if row_idx is None:
                    return ""
                row = grid[row_idx]
                if j < len(row):
                    return cleanup_value(row[j] or "")
                return ""

            # 外径（排除根/股×直径）
            if not filled["外径"]:
                ridx, cidx, label_text = _find_row_and_label_col(grid, ROW_PATTERNS["外径"])
                pick = take_row_val(ridx)
                if pick and label_text and (
                        _is_gen_times_diameter_label(label_text) or _is_gen_times_diameter_like(label_text)):
                    ridx2, label2 = _prefer_outer_diameter_row(grid, j)
                    pick2 = take_row_val(ridx2)
                    if pick2:
                        pick, label_text = pick2, label2
                if not pick:
                    ridx2, label2 = _prefer_outer_diameter_row(grid, j)
                    pick2 = take_row_val(ridx2)
                    if pick2:
                        pick, label_text = pick2, label2

                # NEW：值级别过滤，防止 '19×3.15' / '24/3.60' 这种被当作外径
                if pick and not _value_looks_like_outer_diameter_scalar(pick):
                    pick = ""

                if pick:
                    result["外径"] = pick
                    unit = _extract_unit_from_label(label_text)
                    if unit: result["外径_单位"] = unit
                    filled["外径"] = True

            # ---- 其余通用字段 ----
            def fill_one(logical_key: str, pat: re.Pattern):
                if filled[logical_key]:
                    return
                ridx, cidx, label_text = _find_row_and_label_col(grid, pat)
                v = take_row_val(ridx)
                if v:
                    result[logical_key] = v
                    unit = _extract_unit_from_label(label_text)
                    if unit:
                        result[f"{logical_key}_单位"] = unit
                    filled[logical_key] = True

            # 先匹配，如果没取到值再按截面积块计算
            fill_one("弹性模量", ROW_PATTERNS["弹性模量"])
            fill_one("膨胀系数", ROW_PATTERNS["膨胀系数"])
            fill_one("计算重量", ROW_PATTERNS["计算重量"])
            fill_one("额定拉断力", ROW_PATTERNS["额定拉断力"])
            fill_one("安全系数", ROW_PATTERNS["安全系数"])

            # 先调用fill_one，它会覆盖已有值
            fill_one("最大使用张力", ROW_PATTERNS["最大使用张力"])
            # 检查新填充的值是否为百分比
            new_max_tension = result.get("最大使用张力", "").strip()
            if '%' in new_max_tension:
                # 如果是百分比，存储到临时键中
                result["最大使用张力_percentage"] = new_max_tension
                filled["最大使用张力"] = False
                ridx, cidx, label_text = _find_row_and_label_col(grid, ROW_PATTERNS["最大使用张力"])
                del grid[ridx]
                fill_one("最大使用张力", ROW_PATTERNS["最大使用张力"])
                # 以防未找到具体张力值
                filled["最大使用张力"] = True

            # 同样处理平均使用张力
            fill_one("平均使用张力", ROW_PATTERNS["平均使用张力"])
            new_avg_tension = result.get("平均使用张力", "").strip()
            if '%' in new_avg_tension:
                result["平均使用张力_percentage"] = new_avg_tension
                filled["平均使用张力"] = False
                ridx, cidx, label_text = _find_row_and_label_col(grid, ROW_PATTERNS["平均使用张力"])
                del grid[ridx]
                fill_one("平均使用张力", ROW_PATTERNS["平均使用张力"])
                # 以防未找到具体张力值
                filled["最大使用张力"] = True

            # 最后使用统一函数处理张力值
            process_tension_values(result, "额定拉断力", ["最大使用张力", "平均使用张力"])

            if not filled["总截面"]:
                # 增加逻辑：检查是否只有一行截面积数据：快速查找是否存在明确的总截面行
                # 方法是直接查找是否有包含总截面关键词的行，且该行有有效值
                simple_total_section = False
                ridx_single, _, label_single = _find_row_and_label_col(grid, ROW_PATTERNS["总截面"])
                if ridx_single is not None:
                    val_single = take_row_val(ridx_single)
                    if val_single:
                        # 确认这是单行数据：检查该标签行附近是否没有其他截面积相关行
                        # 在标签行上下各2行范围内查找是否有其他截面积相关行
                        has_multiple_rows = False
                        for r_check in range(max(0, ridx_single - 2), min(len(grid), ridx_single + 3)):
                            if r_check == ridx_single:
                                continue
                            row_check = grid[r_check]
                            # 检查是否包含截面积相关关键词
                            if any(re.search(r"截面|面积", (cell or "")) for cell in row_check):
                                has_multiple_rows = True
                                break
                        if not has_multiple_rows:
                            # 确认为单行数据，直接使用fill_one的逻辑赋值
                            result["总截面"] = val_single
                            unit = _extract_unit_from_label(label_single)
                            if unit:
                                result["总截面_单位"] = unit
                            filled["总截面"] = True
                            simple_total_section = True
                # 如果不是单行数据
                # ---- 截面积块：优先“总/合计”行；否则块内同列最后一个数字；
                # 当匹配到的是“截面积(块标题)”而非“总/合计”时，从下一行开始扫描块内求值
                if not filled["总截面"] and not simple_total_section:
                    ridx_blk, cidx_blk, label_txt = _find_row_and_label_col(grid, ROW_PATTERNS["_截面积块"])
                    if ridx_blk is not None:
                        v = _find_total_in_block(grid, ridx_blk + 1, j, max_down=8)
                        if v:
                            result["总截面"] = v
                            unit = _extract_unit_from_label(label_txt)
                            if unit:
                                result["总截面_单位"] = unit
                            filled["总截面"] = True
                    if not filled["总截面"]:
                        ridx2, cidx2, label2 = _find_row_and_label_col(grid, ROW_PATTERNS["总截面"])
                        if ridx2 is not None:
                            if label2 and "截面" in label2 and not re.search(r"(总|合计)", label2):
                                v = _find_total_in_block(grid, ridx2 + 1, j, max_down=8)
                            else:
                                v = take_row_val(ridx2)
                            if v:
                                result["总截面"] = v
                                unit = _extract_unit_from_label(label2)
                                if unit:
                                    result["总截面_单位"] = unit
                                filled["总截面"] = True

            if all(filled.values()):
                return result

        if all(filled.values()):
            break

    return result
# === End of Delta Patch ===




def process_tension_values(result, rated_force_field, target_fields):
    """
    处理张力值，优先使用具体数值，仅在没有具体数值时才使用百分比计算
    
    Args:
        result: 结果字典
        rated_force_field: 额定拉断力字段名
        target_fields: 需要处理的张力字段名列表
    """
    # 提取额定拉断力值
    rated_breaking_force_str = result.get(rated_force_field, "").strip()
    rated_breaking_force = None
    import re
    
    # 尝试提取额定拉断力的数字部分
    match = re.search(r'([0-9.]+)', rated_breaking_force_str)
    if match:
        try:
            rated_breaking_force = float(match.group(1))
        except ValueError:
            pass
    
    # 处理每个目标字段
    for field in target_fields:
        # 获取字段值（可能是具体数值或百分比）
        field_value = result.get(field, "").strip()
        
        # 如果已经有不含百分号的具体数值，则保持不变
        if field_value and '%' not in field_value:
            # 检查是否包含数字
            if re.search(r'[0-9]', field_value):
                continue  # 已有具体数值，跳过处理
        
        # 如果是百分比或者没有值，尝试在内部临时存储中查找
        # 使用特殊键存储临时找到的百分比值
        percentage_key = f"{field}_percentage"
        percentage_value = result.get(percentage_key, "").strip()
        
        # 如果有百分比值且有额定拉断力，则计算实际力值
        if percentage_value and '%' in percentage_value and rated_breaking_force is not None:
            # 提取百分比数字
            pct_match = re.search(r'([0-9.]+)', percentage_value)
            if pct_match:
                try:
                    percentage = float(pct_match.group(1)) / 100
                    # 计算实际力值
                    actual_force = rated_breaking_force * percentage
                    # 保留两位小数
                    actual_force_str = f"{actual_force:.2f}"
                    # 保留原始单位（如果有）
                    unit_match = re.search(r'[A-Za-z]+', rated_breaking_force_str)
                    if unit_match:
                        actual_force_str += unit_match.group(0)
                    result[field] = actual_force_str
                except ValueError:
                    pass


if __name__ == "__main__":
    # 自测：替换本地路径
    sample = r"E:\company\code\sk_backend\app\static\新版跨输电线路\施工图设计说明书\5.施工图设计说明书.docx"
    print(json.dumps(extract(sample), ensure_ascii=False, indent=2))
    # sample1 = r"E:\company\code\sk_backend\app\static\青豫线\架线施工方案\3.青豫甘1标架线施工方案9月15日.docx"
    # print(json.dumps(extract(sample1), ensure_ascii=False, indent=2))



















