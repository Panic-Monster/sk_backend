# -*- coding: utf-8 -*-
from __future__ import annotations
import re, json, argparse
from pathlib import Path
from typing import List, Tuple
from docx import Document

# ========= 新增字段 =========
PARAMS = [
    "跨越线路起始桩号",
    "跨越线路终止桩号",
    "被跨越线路电压等级",
    "被跨越线路名称",
    "被跨越线路起始桩号",
    "被跨越线路终止桩号",
    "跨越点施工位置",
    "跨越地点地貌类型",
    "被跨越线路距跨越线路起始桩塔位中心点距离",
    "被跨越线路距跨越线路终止桩塔位中心点距离",
    "被跨越线路导线线高",
    "被跨越线路导线线宽",
    "现场勘察记录",
    # "跨越线路与被跨越线路交叉点垂直距离",
    "被跨越物至邻近杆塔距离",
    "跨越档小号侧塔位中心桩至跨越点的水平距离",
    "工程名称",
    # --- 新增 ---
    "被跨越线路海拔高度",
    "跨越交叉角",
    "跨越地点设计风速",
    "跨越地点海拔高度",
    "起始桩海拔高度",
    "终止桩海拔高度",
    "跨越线路电压等级",  # 2025-09-03 新增
    "跨越档档距"  # 2025-09-04 新增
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
RANGE_HASH = re.compile(r"(\d+\s*#)\s*[至到\-－~—]+\s*(\d+\s*#)", re.I)
KV_NUMBER_ONLY = re.compile(r"([±+\-]?\s*\d+)\s*(?:kV|千伏)?", re.I)
NUM_M = r"(\d+(?:\.\d+)?)\s*(?:m|米)\b"

# ========= 新增/增强模式 =========
# 交叉角
ANGLE_PAT = re.compile(r"交叉角(?:为|[:：]?)\s*(\d+(?:\.\d+)?)\s*(?:°|度)", re.I)

# 海拔高度（严格命名）
ALT_START_PAT = re.compile(r"(?:跨越)?起始桩海拔高度[:：]?\s*(\d+(?:\.\d+)?)\s*(?:m|米)", re.I)
ALT_END_PAT = re.compile(r"(?:跨越)?终止桩海拔高度[:：]?\s*(\d+(?:\.\d+)?)\s*(?:m|米)", re.I)
ALT_CROSSED_PAT = re.compile(r"被跨越(?:线路|处)?海拔高度[:：]?\s*(\d+(?:\.\d+)?)\s*(?:m|米)", re.I)
ALT_SITE_PAT = re.compile(r"(?:跨越地点|跨越点|现场跨越点)[的地]*海拔高度[:：]?\s*(\d+(?:\.\d+)?)\s*(?:m|米)", re.I)

# 设计风速（只认“设计风速”）
# WIND_DESIGN_PAT = re.compile(r"设计风速[:：]?\s*(\d+(?:\.\d+)?)\s*(?:m\s*/\s*s|米/秒|m/s)", re.I)

WIND_DESIGN_PAT = re.compile(
    r"(?:设计|最大|基准|基本)?\s*风速\s*(?:[:：为是达到约]|\b)?\s*(\d+(?:\.\d+)?)\s*(?:m\s*/\s*s|米\s*/\s*秒|m/s)",
    re.I
)

# 线高/线宽（补充“地线最高点”）
HEIGHT_PATS = [
    re.compile(r"(?:被跨越线路|被跨越处)?(?:导线|地线)?(?:线)?(?:最高点|线高)[:：]?\s*" + NUM_M, re.I),
]
WIDTH_PATS = [
    re.compile(r"(?:被跨越线路)?(?:导线)?线?宽[:：]?\s*" + NUM_M, re.I),
]


# 距离（更强兼容：有“距离”“距…中心桩”“…中心桩距…数值”都支持）
def _dist_patterns_for(token: str) -> List[re.Pattern]:
    t = re.escape(token)
    return [
        re.compile(r"距\s*" + t + r"\s*(?:塔位中心|中心桩)?\s*" + NUM_M, re.I),
        re.compile(t + r"\s*(?:中心桩)?距[^\n，。；;]*?" + NUM_M, re.I),  # N1669中心桩距…282m
        re.compile(t + r"\s*中心桩距[^\n，。；;]*?距离\s*" + NUM_M, re.I),  # 旧：…距离xxx米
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
        r"([A-Za-z]+[\s\-]?\d+)\s*(?:中心桩)?距[^\n，。；;]*?(\d+(?:\.\d+)?)\s*(?:m|米)",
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
    s = clean_crossed_name(raw) or ""  # 先用你旧的去“被跨越物名称：”前缀
    s = _VOLT_TOKEN.sub("", s)  # 去 110kV / 千伏
    s = _HASH_IN_PAREN_CJK.sub("", s)  # 去（…#…）
    s = _HASH_IN_PAREN_ASC.sub("", s)  # 去(...#...)
    s = _HASH_RANGE.sub("", s)  # 去 N029#-N030# / 13#-14#
    s = _SINGLE_HASH.sub("", s)  # 去单个塔号 13# / N029#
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
    # res["跨越线路电压等级"] =

    # 跨越线路电压等级：从工程名称里提；800 → ±800，其余只返回数字
    res["跨越线路电压等级"] = extract_voltage_from_project(res.get("工程名称"))

    # 跨越线路 起/止（字母+数字）
    loc_val = cell_right_value_merge_aware(tables, "作业地点") or next((ln for ln in lines if "作业地点" in ln), None)
    if loc_val:
        m = ALPHA_NUM_RANGE.search(loc_val) or ALPHA_NUM_RANGE.search(text)
        if m:
            start_code = re.sub(r"\s+", "", m.group(1))
            # res["跨越线路终止桩号"] = re.sub(r"\s+", "", m.group(2))
            res["跨越线路起始桩号"] = start_code
            # 终止桩号不再取正则的第二组，强制=起始桩号+1（只加数字）
            res["跨越线路终止桩号"] = _inc_tower_code(start_code)

    # 被跨越线路名称 = 被跨越物名称右侧
    res["被跨越线路名称_完整"] = clean_crossed_name(cell_right_value_merge_aware(tables, "被跨越物名称"))
    res["被跨越线路名称"] = clean_crossed_name_v2(
        cell_right_value_merge_aware(tables, "被跨越物名称"))

    # 被跨越线路 起/止（17#-89#）
    for ln in lines:
        m = RANGE_HASH.search(ln)
        if m:
            a, b = split_hash_range(m.group(0)) or (None, None)
            if a and b:
                res["被跨越线路起始桩号"] = re.sub(r"\s+", "", a)
                res["被跨越线路终止桩号"] = re.sub(r"\s+", "", b)
                break

    # 被跨越线路电压等级（无单位）：优先“作业项目”右侧，其次全文包含“跨/被跨越/线路”等的行
    proj = cell_right_value_merge_aware(tables, "作业项目") or ""
    m = KV_NUMBER_ONLY.search(proj)
    if not m:
        for ln in lines:
            if re.search(r"(作业项目|被跨越|跨|线路)", ln):
                m = KV_NUMBER_ONLY.search(ln)
                if m and m.group(1): break
    res["被跨越线路电压等级"] = re.sub(r"\s+", "", m.group(1)) if m else None

    # 跨越点施工位置：表格优先，兜底“跨越点位于/位置为/在 …”
    res["跨越点施工位置"] = cell_right_value_merge_aware(tables, "跨越点施工位置")
    if not res["跨越点施工位置"]:
        mpos = re.search(r"跨越点(?:位于|位置为|在)\s*([^\n。；;]+)", text)
        if mpos:
            res["跨越点施工位置"] = mpos.group(1).strip()

    # 地貌类型
    land = None
    m = re.search(r"地形地貌(?:为|:)?\s*([^\s、，。,；;]+)", text)
    if m: land = m.group(1)
    if not land:
        m2 = re.search(r"地形[^\n，。；;]*?(?:为|:)?\s*([^\s、，。,；;]+)", text)
        if m2: land = m2.group(1)
    res["跨越地点地貌类型"] = land

    # ===== 起/终塔位中心点距离（增强版） =====
    # 语义：小号=起始，大号=终止；但文中可能出现“非本跨越档塔号”的距离（如 N1670 与 N1699）
    start_tok_raw = res.get("跨越线路起始桩号")
    end_tok_raw = res.get("跨越线路终止桩号")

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
            return n if n is not None else 10 ** 12

        # 距起始桩号数字最近的那条给 start；距终止桩号最近的那条给 end（避免同一条被复用）
        pairs_sorted_by_s = sorted(pairs, key=lambda p: abs(_num_of_tok(p[0]) - s_num))
        pairs_sorted_by_e = sorted(pairs, key=lambda p: abs(_num_of_tok(p[0]) - e_num))

        chosen_s = pairs_sorted_by_s[0]
        chosen_e = pairs_sorted_by_e[0]
        if chosen_s[0] == chosen_e[0] and len(pairs) > 1:
            # 若撞车，就给 end 选次近的
            chosen_e = pairs_sorted_by_e[1]

        d_start_v = chosen_s[1] if d_start_v is None else d_start_v
        d_end_v = chosen_e[1] if d_end_v is None else d_end_v

    # 4) 最后兜底：若仍然缺，并且只有两个数值，就按“小值→起始，大值→终止”
    if (d_start_v is None or d_end_v is None) and len(pairs) == 2:
        a, b = pairs[0][1], pairs[1][1]
        d_start_v = min(a, b)
        d_end_v = max(a, b)

    # 写回（保持和你们格式化一致：先写带单位，后续 fmt 会统一）
    res["被跨越线路距跨越线路起始桩塔位中心点距离"] = (f"{d_start_v:g}" if d_start_v is not None else None)
    res["被跨越线路距跨越线路终止桩塔位中心点距离"] = (f"{d_end_v:g}" if d_end_v is not None else None)

    # ===== 跨越档档距 = 两距离之和 =====
    if d_start_v is not None and d_end_v is not None:
        total_v = d_start_v + d_end_v
        res["跨越档档距"] = f"{total_v:g}"
    else:
        res["跨越档档距"] = None

    # 线高 / 线宽
    def _find_first(pats: List[re.Pattern]) -> str | None:
        for p in pats:
            m = p.search(text)
            if m: return f"{m.group(1)}米"
        return None

    res["被跨越线路导线线高"] = _find_first(HEIGHT_PATS)
    res["被跨越线路导线线宽"] = _find_first(WIDTH_PATS)

    # ===== 新增：交叉角 / 海拔 / 设计风速（严格字段名） =====
    m = ANGLE_PAT.search(text)
    res["跨越交叉角"] = (m.group(1) + "°") if m else None

    def _grab(p: re.Pattern) -> str | None:
        m = p.search(text)
        return (m.group(1) + "米") if m else None

    res["起始桩海拔高度"] = _grab(ALT_START_PAT)
    res["终止桩海拔高度"] = _grab(ALT_END_PAT)
    res["被跨越线路海拔高度"] = _grab(ALT_CROSSED_PAT)
    # 跨越地点海拔高度 如果没有描述跨越地点海拔高度，直接取 起始桩海拔高度
    res["跨越地点海拔高度"] = _grab(ALT_SITE_PAT) or res.get("起始桩海拔高度")

    mw = WIND_DESIGN_PAT.search(text)
    res["跨越地点设计风速"] = (mw.group(1) + "m/s") if mw else None

    # 未明确给规则的字段保持 None
    # res["跨越线路与被跨越线路交叉点垂直距离"] = None
    # res["被跨越物至邻近杆塔距离"] = None
    # 补充逻辑：跨越档小号侧塔位中心桩至跨越点的水平距离 == 被跨越线路距跨越线路起始桩塔位中心点距离 2025-09-04
    res["跨越档小号侧塔位中心桩至跨越点的水平距离"] = res["被跨越线路距跨越线路起始桩塔位中心点距离"]

    try:
        res["被跨越物至邻近杆塔距离"] = res["被跨越线路距跨越线路起始桩塔位中心点距离"] if float(
            res["被跨越线路距跨越线路起始桩塔位中心点距离"]) < float(
            res["被跨越线路距跨越线路终止桩塔位中心点距离"]) else res["被跨越线路距跨越线路终止桩塔位中心点距离"]
    except (ValueError, TypeError, AttributeError):
        res["被跨越物至邻近杆塔距离"] = None

    # 单位归一
    return remove_units_except_special_shapes(res)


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
        if value is None:
            result[key] = None
        elif isinstance(value, str):
            result[key] = clean_value(value)
        else:
            # 非字符串、非 None，转成字符串再处理（可选）
            # 如果你希望跳过非字符串，可以直接赋原值
            result[key] = str(value)  # 或保留原值：value

    return result


def main():
    # doc_path = str(r"E:\company\code\sk_backend\app\static\新版跨输电线路\现场勘察记录\1.现场勘察记录（330跨35kV）.docx")
    doc_path = r"E:\company\兰州\日常测试\客户测试资料\0908外省文件\初勘-现场勘察记录.docx"
    # doc_path = str(r"E:\company\code\sk_backend\app\static\新版跨输电线路\现场勘察记录\6.现场勘察记录模板及填写说明(跨越电力线模板).docx")
    # doc_path = r"E:\company\code\sk_backend\app\static\新版跨输电线路\现场勘察记录\1.现场勘察记录（青豫跨110）.docx"
    # out_path = Path(r"/app/static/新版跨输电线路/现场勘察记录/6.现场勘察记录模板及填写说明(跨越电力线模板).json")
    data = extract(doc_path)
    # out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
