# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import re
from typing import List, Tuple

from docx import Document
from pathlib import Path

from app.utils.fmtUtil import remove_units_except_special_shapes

# ========= 新增字段 =========
PARAMS = [
    "工程名称",
    "施工线路电压等级",
    "跨越档起始桩号距离高速边缘距离",
    "跨越档终止桩号距离高速边缘距离",
    "高速公路路面宽度",
    "70℃验算条件下导线距高速公路路基面距离",
    "跨越起始桩号",
    "跨越终止桩号",
    "被跨高速名称",
    "下跨高速公路位置",
    "跨越档档距",

    "跨越交叉角",
    "被跨高速公路高度",
    "跨越档小号侧塔位中心桩至跨越点的水平距离",
    "被跨越物高程",
    "被跨越高速海拔",

    # 2025-11-24 新增
    "跨越高速起始桩边导线距离",
    "跨越高速终止桩边导线距离",
    "接地线编号1",
    "接地线编号2",
]

def norm(s: str) -> str:
    if not isinstance(s, str): return ""
    s = s.replace("：", ":").replace("—", "-").replace("－", "-").replace("–", "-").replace("～", "~")
    s = s.replace("＋", "+").replace("－", "-").replace("士", "±")
    s = s.replace("º", "°")  # 统一角度符号
    s = re.sub(r"[\u00A0\t ]+", " ", s)
    return s.strip()

def simp(s: str) -> str:
    return re.sub(r"\s+", "", norm(s)).replace(":", "")

def read_doc(doc_path: Path):
    doc = Document(doc_path)
    lines, tables = [], []
    for p in doc.paragraphs:
        t = p.text.strip()
        if t: lines.append(norm(t))
    for tbl in doc.tables:
        grid = []
        for row in tbl.rows:
            row_vals = []
            for cell in row.cells:
                txt = "\n".join(norm(p.text) for p in cell.paragraphs if p.text.strip())
                row_vals.append(txt)
                if txt: lines.append(txt)
            grid.append(row_vals)
        tables.append(grid)
    return lines, tables

def cell_right_value_merge_aware(tables: List[List[List[str]]], label: str) -> str | None:
    key = simp(label)
    for grid in tables:
        R = len(grid)
        for r_idx, row in enumerate(grid):
            for c_idx, val in enumerate(row):
                if not val: continue
                if key in simp(val):
                    for k in range(c_idx + 1, len(row)):
                        v = row[k]
                        if v and simp(v) != key:
                            return v
                    for rr in range(r_idx + 1, R):
                        v = grid[rr][c_idx] if c_idx < len(grid[rr]) else ""
                        if v and simp(v) != key:
                            return v
    return None

# ========= 既有模式 =========
ALPHA_NUM_RANGE = re.compile(r"([A-Za-z]+\s*\d+)\s*[至到\-－~—]+\s*([A-Za-z]+\s*\d+)", re.I)
RANGE_HASH      = re.compile(r"(\d+\s*#)\s*[至到\-－~—]+\s*(\d+\s*#)", re.I)
KV_NUMBER_ONLY  = re.compile(r"([±+\-]?\s*\d+)\s*(?:kV|千伏)?", re.I)
NUM_M = r"(\d+(?:\.\d+)?)\s*(?:m|米)\b"

# ========= 新增/增强模式 =========
# 跨越交叉角
ANGLE_PAT = re.compile(r"跨越处线路与(?:公路|高速|高速公路|高速道路)夹角(?:为|[:：]?)\s*(\d+(?:\.\d+)?)\s*(?:°|度)", re.I)

# 70℃验算条件下导线距高速公路路基面距离
BASE_LEN_PAT = re.compile(r"70℃验算条件下导线距(?:公路|高速|高速公路|高速道路)(?:路基面|路面)距离(?:为|[:：]?)\s*(\d+(?:\.\d+)?)\s*(?:米|m|M)", re.I)

# 被跨越物高程
ELEVATION_PATS = re.compile(r"(?:高速|公路)?(?:路面)?高程[:：为]?\s*(\d+(?:\.\d+)?)\s*(?:m|米)", re.I)

# 被跨越高速海拔
ALTITUDE_PATS = re.compile(r"(?:高速|公路|跨越点)?(?:路面)?海拔(?:高度)[:：为]?\s*(\d+(?:\.\d+)?)\s*(?:m|米)", re.I)

# 被跨高速公路高度
HEIGHT_PATS = re.compile(r"(?:高速|公路)?(?:路面)?高度[:：为]?\s*(\d+(?:\.\d+)?)\s*(?:m|米)", re.I)

# 路面宽度
WIDTH_PATS = [
    re.compile(r"(?:被跨越高速|被跨高速|高速公路)?(?:路面)?(?:宽度)(?:为|:|：)?\s*" + NUM_M, re.I),
]

# 距离（更强兼容：有“距离”“距…中心桩”“…中心桩距…数值”都支持）
def _dist_patterns_for(token: str) -> List[re.Pattern]:
    t = re.escape(token)
    return [
        re.compile(r"距\s*" + t + r"\s*(?:塔位中心|中心桩)?\s*" + NUM_M, re.I),
        re.compile(t + r"\s*(?:中心桩)?距[^\n，。；;]*?" + NUM_M, re.I),            # N1669中心桩距…282m
        re.compile(t + r"\s*中心桩距[^\n，。；;]*?距离\s*" + NUM_M, re.I),          # 旧：…距离xxx米
    ]

def split_hash_range(tok: str) -> Tuple[str, str] | None:
    parts = re.split(r"\s*[至到\-－~—]+\s*", tok)
    return (parts[0].strip(), parts[1].strip()) if len(parts) >= 2 else None

def clean_crossed_name(s: str | None) -> str | None:
    if not s: return s
    s = s.strip().splitlines()[0]
    s = re.sub(r"^(被跨越物名称[:：]?)", "", s)
    s = s.strip()
    return s or None

# 强化版“被跨越线路名称”清洗：去掉电压、带#的塔号/区间（含括号内）
_VOLT_TOKEN = re.compile(r"(?:±?\s*\d+\s*(?:kV|千伏))", re.I)
_HASH_RANGE = re.compile(r"[A-Za-z]*\s*\d+\s*#\s*[至到\-－~—]\s*[A-Za-z]*\s*\d+\s*#")
_SINGLE_HASH = re.compile(r"[A-Za-z]*\s*\d+\s*#")
_HASH_IN_PAREN_CJK = re.compile(r"（[^）#]*#[^）]*）")
_HASH_IN_PAREN_ASC = re.compile(r"\([^)#]*#[^)]*\)")


def _tok_num(tok: str | None) -> int | None:
    """提取桩号中的数字部分用于比较（如 N1669 -> 1669；T005 -> 5）。"""
    if not tok:
        return None
    m = re.search(r"(\d+)", tok)
    return int(m.group(1)) if m else None

def _to_float(s: str | None) -> float | None:
    if not s:
        return None
    m = re.search(r"\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else None

def _find_dist_pairs(text: str) -> list[tuple[str, float]]:
    """
    抓取文中所有“<塔号>中心桩距…<数值>(m|米)”的对儿，返回[(token, value_float)]。
    """
    pairs = re.findall(
        r"([A-Za-z]+[\s\-]?\d+)\s*(?:塔位)?(?:中心桩)?距[^\n，。；;]*?(\d+(?:\.\d+)?)\s*(?:m|米)",
        text, flags=re.I
    )
    out = []
    for t, v in pairs:
        tok = re.sub(r"\s+", "", t)
        try:
            out.append((tok, float(v)))
        except Exception:
            pass
    return out



def clean_crossed_name_v2(raw: str | None) -> str | None:
    if not raw:
        return None
    s = clean_crossed_name(raw) or ""     # 先用你旧的去“被跨越物名称：”前缀
    s = _VOLT_TOKEN.sub("", s)            # 去 110kV / 千伏
    s = _HASH_IN_PAREN_CJK.sub("", s)     # 去（…#…）
    s = _HASH_IN_PAREN_ASC.sub("", s)     # 去(...#...)
    s = _HASH_RANGE.sub("", s)            # 去 N029#-N030# / 13#-14#
    s = _SINGLE_HASH.sub("", s)           # 去单个塔号 13# / N029#
    s = norm(s)
    s = re.sub(r"\s+", "", s)
    return s or None

# 从“工程名称”里提取电压等级（数字）；若命中 800 → 输出“±800”
_VOLT_RE = re.compile(r"(?:±\s*)?(\d{2,4})\s*(?:kV|千伏)", re.I)

def extract_voltage_from_project(project_name: str | None) -> str | None:
    if not project_name:
        return None
    s = norm(project_name)
    m = _VOLT_RE.search(s)
    if not m:
        return None
    num = re.sub(r"\s+", "", m.group(1))
    return "±800" if num == "800" else num

_TOWER_CODE_RE = re.compile(r'([A-Za-z]+)\s*(\d+)')

def _inc_tower_code(code: str) -> str:
    """
    将塔号（字母+数字，如 N13、AB009）按“只对数字部分 +1”规则递增。
    保留字母前缀与数字的零填充宽度（如 N009 -> N010）。
    """
    if not code:
        return code
    m = _TOWER_CODE_RE.search(code)
    if not m:
        return code  # 解析失败就原样返回，避免破坏原数据
    prefix, num = m.groups()
    width = len(num)
    nxt = str(int(num) + 1).zfill(width)
    return f"{prefix}{nxt}"

def extract(doc_path: str | Path) -> dict:
    doc_path = Path(doc_path)
    lines, tables = read_doc(doc_path)
    text = "\n".join(lines)
    res = {k: None for k in PARAMS}

    # 标题
    # res["现场勘察记录"] = "现场勘察记录" if any("现场勘察记录" in ln for ln in lines[:10]) else None

    # 工程名称
    res["工程名称"] = cell_right_value_merge_aware(tables, "工程名称")

    # 施工线路电压等级：从工程名称里提；800 → ±800，其余只返回数字
    res["施工线路电压等级"] = extract_voltage_from_project(res.get("工程名称"))

    # 跨越线路 起/止（字母+数字）
    loc_val = cell_right_value_merge_aware(tables, "作业地点") or next((ln for ln in lines if "作业地点" in ln), None)
    if loc_val:
        m = ALPHA_NUM_RANGE.search(loc_val) or ALPHA_NUM_RANGE.search(text)
        if m:
            start_code  = re.sub(r"\s+", "", m.group(1))
            # res["跨越线路终止桩号"] = re.sub(r"\s+", "", m.group(2))
            res["跨越起始桩号"] = start_code
            # 终止桩号不再取正则的第二组，强制=起始桩号+1（只加数字）
            res["跨越终止桩号"] = _inc_tower_code(start_code)

    # 被跨越线路名称 = 被跨越物名称右侧
    res["被跨高速名称_完整"] = clean_crossed_name(cell_right_value_merge_aware(tables, "被跨越物名称"))
    res["被跨高速名称"] = clean_crossed_name(cell_right_value_merge_aware(tables, "被跨越物名称"))
    # res["被跨高速名称"] = clean_crossed_name_v2(
    #     cell_right_value_merge_aware(tables, "被跨越物名称"))

    # 被跨越线路 起/止（17#-89#）
    for ln in lines:
        m = RANGE_HASH.search(ln)
        if m:
            a, b = split_hash_range(m.group(0)) or (None, None)
            if a and b:
                res["被跨越线路起始桩号"] = re.sub(r"\s+", "", a)
                res["被跨越线路终止桩号"] = re.sub(r"\s+", "", b)
                break

    # 下跨高速公路位置：表格优先，兜底“跨越处位于/位置为/在 …”
    res["下跨高速公路位置"] = cell_right_value_merge_aware(tables, "下跨高速公路位置")
    if not res["下跨高速公路位置"]:
        mpos = re.search(r"跨越[点处](?:公路|高速|高速公路|高速道路)(?:位于|位置为|在)\s*([^\n。；;]+)", text)
        if mpos:
            res["下跨高速公路位置"] = mpos.group(1).strip()

    # ===== 起/终塔位中心点距离（增强版） =====
    # 语义：小号=起始，大号=终止；但文中可能出现“非本跨越档塔号”的距离（如 N1670 与 N1699）
    start_tok_raw = res.get("跨越起始桩号")
    end_tok_raw   = res.get("跨越终止桩号")

    # 规范起止，让数字小的一定作为起始
    s_num = _tok_num(start_tok_raw)
    e_num = _tok_num(end_tok_raw)
    if s_num is not None and e_num is not None and s_num > e_num:
        start_tok_raw, end_tok_raw = end_tok_raw, start_tok_raw
        s_num, e_num = e_num, s_num

    # 收集全文中所有 "<塔号> … 距 … <数值>(m|米)" 的对儿
    pairs = _find_dist_pairs(text)

    # 1) 按 token 去重（保留首次出现的值）
    uniq_map: dict[str, float] = {}
    for t, v in pairs:
        if t not in uniq_map:
            uniq_map[t] = v

    d_start_v = uniq_map.get(start_tok_raw)
    d_end_v = uniq_map.get(end_tok_raw)

    # 2) 若缺一侧，且句中正好只有两处距离：用“另一处距离”补全缺失侧
    if (d_start_v is None or d_end_v is None) and len(pairs) == 2:
        # 两个数值一对一配：若命中了 end，就把另一数给 start；反之亦然
        toks = [pairs[0][0], pairs[1][0]]
        vals = [pairs[0][1], pairs[1][1]]
        if d_start_v is None and d_end_v is not None:
            # 找到“不是 end”的那一个值当 start
            idx = 0 if toks[1] == end_tok_raw else 1 if toks[0] == end_tok_raw else None
            if idx is not None:
                d_start_v = vals[1 - idx]
            else:
                d_start_v = min(vals)  # 保底：小值给起始
        elif d_end_v is None and d_start_v is not None:
            idx = 0 if toks[1] == start_tok_raw else 1 if toks[0] == start_tok_raw else None
            if idx is not None:
                d_end_v = vals[1 - idx]
            else:
                d_end_v = max(vals)  # 保底：大值给终止

    # 3) 若两侧仍缺，按“和起/终桩号数字最近”的两处塔号来配对
    if (d_start_v is None or d_end_v is None) and len(pairs) >= 2 and (s_num is not None and e_num is not None):
        def _num_of_tok(tok: str) -> int:
            n = _tok_num(tok)
            return n if n is not None else 10**12

        # 距起始桩号数字最近的那条给 start；距终止桩号最近的那条给 end（避免同一条被复用）
        pairs_sorted_by_s = sorted(pairs, key=lambda p: abs(_num_of_tok(p[0]) - s_num))
        pairs_sorted_by_e = sorted(pairs, key=lambda p: abs(_num_of_tok(p[0]) - e_num))

        chosen_s = pairs_sorted_by_s[0]
        chosen_e = pairs_sorted_by_e[0]
        if chosen_s[0] == chosen_e[0] and len(pairs) > 1:
            # 若撞车，就给 end 选次近的
            chosen_e = pairs_sorted_by_e[1]

        d_start_v = chosen_s[1] if d_start_v is None else d_start_v
        d_end_v   = chosen_e[1] if d_end_v   is None else d_end_v

    # 4) 最后兜底：若仍然缺，并且只有两个数值，就按“小值→起始，大值→终止”
    if (d_start_v is None or d_end_v is None) and len(pairs) == 2:
        a, b = pairs[0][1], pairs[1][1]
        d_start_v = min(a, b)
        d_end_v   = max(a, b)

    # 写回（保持和你们格式化一致：先写带单位，后续 fmt 会统一）
    res["跨越档起始桩号距离高速边缘距离"] = (f"{d_start_v:g}" if d_start_v is not None else None)
    res["跨越档终止桩号距离高速边缘距离"] = (f"{d_end_v:g}"   if d_end_v   is not None else None)

    # ===== 跨越档档距 = 两距离之和 =====
    if d_start_v is not None and d_end_v is not None:
        total_v = d_start_v + d_end_v
        res["跨越档档距"] = f"{total_v:g}"
    else:
        res["跨越档档距"] = None

    # 路面宽度
    def _find_first(pats: List[re.Pattern]) -> str | None:
        for p in pats:
            m = p.search(text)
            if m: return f"{m.group(1)}米"
        return None
    res["高速公路路面宽度"] = _find_first(WIDTH_PATS)

    # ===== 跨越交叉角 =====
    m = ANGLE_PAT.search(text)
    res["跨越交叉角"] = (m.group(1) + "°") if m else None

    def _grab(p: re.Pattern) -> str | None:
        m = p.search(text)
        return (m.group(1) + "米") if m else None

    res["被跨高速公路高度"] = _grab(HEIGHT_PATS)
    res["被跨越物高程"] = _grab(ELEVATION_PATS)
    res["被跨越高速海拔"] = _grab(ALTITUDE_PATS)

    # ===== 70℃验算条件下导线距高速公路路基面距离 =====
    m = BASE_LEN_PAT.search(text)
    res["70℃验算条件下导线距高速公路路基面距离"] = (m.group(1) + "°") if m else None

    distance_and_number = extract_distance_and_number(text)
    if distance_and_number:
        res.update(distance_and_number)

    res["跨越档小号侧塔位中心桩至跨越点的水平距离"] = res["跨越档起始桩号距离高速边缘距离"]
    # 单位归一
    return remove_units_except_special_shapes(res)


def extract_distance_and_number(text: object) -> dict[str, str] | None:
    patterns = [
        # 模式1：标准格式
        r'跨越高速起始桩边导线距离\s*([^，米]+)[米]?[，,]\s*跨越高速终止桩边导线距离\s*([^，米]+)[米]?[，,]\s*接地线编号分别为\s*([^和]+)\s*和\s*([^。]+)',
        # 模式2：字段名可能简化的格式
        r'起始桩距离\s*([^，米]+)[米]?[，,]\s*终止桩距离\s*([^，米]+)[米]?[，,]\s*接地线\s*([^和]+)\s*和\s*([^。]+)',
        # 模式3：更通用的格式
        r'起始[桩边导线]*距离\s*([^，米]+)[米]?[，,]\s*终止[桩边导线]*距离\s*([^，米]+)[米]?[，,]\s*[接地线]*编号?\s*([^和]+)\s*和\s*([^。]+)',
        # 模式4：使用分句分隔
        r'起始[^，]{0,10}距离\s*([^，米]+)[米]?[。，,]\s*终止[^，]{0,10}距离\s*([^，米]+)[米]?[。，,]\s*接地线[^和]{0,10}([^和]+)\s*和\s*([^。]+)'
    ]

    for pattern in patterns:
        try:
            match = re.search(pattern, text)
            if match and len(match.groups()) >= 4:
                return {
                    "跨越高速起始桩边导线距离": match.group(1).strip(),
                    "跨越高速终止桩边导线距离": match.group(2).strip(),
                    "接地线编号1": match.group(3).strip(),
                    "接地线编号2": match.group(4).strip()
                }
        except (IndexError, AttributeError) as e:
            # 静默处理，继续尝试下一个模式
            continue
        except Exception as e:
            print(f"提取参数时发生错误: {e}")
            continue

    return None

def main():
    doc_path = r"/Users/aid/Documents/政务云/电网/业务/跨高速/验证文件-高速/6.现场勘察记录（二广高速）.docx"
    data = extract(doc_path)
    # out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(data, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
