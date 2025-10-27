import re
from typing import List

NUM = r"[0-9]+(?:\.[0-9]+)?"

# —— 基础模式（主体，不含前后断言）——
BASE_OPGW = r"OPGW[\-\s]*\d[0-9A-Za-z\.\(\)\/\-]*"
BASE_ADSS = r"ADSS[\-\s]*\d[0-9A-Za-z\.\(\)\/\-]*"
BASE_JLB = r"JLB[0-9A-Z]*-?\d+(?:\.\d+)?"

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

ROW_PATTERNS = {
    "总截面": re.compile(r"(?:计算)?\s*(?:总)?截面(?:积)?|面积.*", re.I),
    "外径": re.compile(r"(?:外径|直径)", re.I),
    "弹性模量": re.compile(r"(?:综合)?\s*弹性(?:模量|系数)", re.I),  # 兼容 “弹性模量(GPa)”
    "膨胀系数": re.compile(r"(?:线|温度)?\s*膨胀系(?:数)?|综合(?:线|温度)?膨胀系(?:数)?", re.I),  # 兼容 “线膨胀系数(10^-6/℃)”
    "计算重量": re.compile(r"(?:单位质量|单位重量|计算质量|计算重量|单位长度重量)", re.I),  # 兼容 “单位质量(kg/km)”
    "额定拉断力": re.compile(r"(?:额定|最小)?(?:破断)?拉断?力", re.I),  # 兼容 “最小拉断力(kN)”
    "安全系数": re.compile(r"安全系数", re.I),
    "最大使用张力": re.compile(r"最大(?:使用|运行|设计)(?:张力|应力)", re.I),
    "平均使用张力": re.compile(r"平均(?:使用|运行|设计)(?:张力|应力)", re.I),
    "_截面积块": re.compile(r"计算?\s*截面积", re.I),
    "_总行": re.compile(r"(?:^|[^一-龥])(总|合计)(?:$|[^一-龥])", re.I),
}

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


def cleanup_value(v: str) -> str:
    if not v:
        return ""
    v = v.strip()
    v = re.sub(r"[，,。；;]+$", "", v)
    return v


def _normalize_model_for_match(m: str) -> str:
    return re.sub(r"[\s\-]", "", (m or "")).lower()


def _row_contains_model(row: List[str], model_norm: str) -> bool:
    for cell in row:
        if not cell:
            continue
        if model_norm in _normalize_model_for_match(cell):
            return True
    return False


def _find_model_cells(grid: list[list[str]], model_norm: str) -> list[tuple[int, int]]:
    hits = []
    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if not cell:
                continue
            if model_norm in _normalize_model_for_match(cell):
                hits.append((r, c))
    return hits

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


# === Patch for extract_design_spec_v2.py (minimal changes) ===
# 1) 新增：单位提取工具 & 行+列查找
UNIT_IN_PARENS = re.compile(r"[（(]\s*([^()（）]+?)\s*[)）]")


def _extract_unit_from_label(label_text: str) -> str:
    # 从“标签单元格”中提取单位，如 '计算重量（kg/km）' -> 'kg/km'
    if not label_text:
        return ""
    m = UNIT_IN_PARENS.search(label_text)
    return (m.group(1) or "").strip() if m else ""


def _find_row_and_label_col(grid: list[list[str]], pat: re.Pattern, prefer_left=True) -> tuple[
    int | None, int | None, str]:
    # 返回匹配该行标签的 (行号, 列号, 标签文本)；对左侧列命中给予优先
    best = (None, None, "")
    best_score = 10 ** 9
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


def _find_row_and_label_col_strict(grid: list[list[str]], pats: list[re.Pattern], forbid: re.Pattern | None = None) -> \
tuple[int | None, int | None, str]:
    # Like _find_row_and_label_col, but tries patterns in order and forbids labels that match 'forbid'
    best = (None, None, "")
    best_score = 10 ** 9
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


def extract_by_model_from_tables(tables: list[list[list[str]]], model: str) -> dict[str, str]:
    if not model:
        return {}

    wanted_keys = ["总截面", "外径", "弹性模量", "膨胀系数", "计算重量", "额定拉断力", "安全系数", "最大使用张力",
                   "平均使用张力"]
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


def _is_gen_times_diameter_label(s: str) -> bool:
    # Match '根×直径' / '股×直径' / '根数×直径' / '根数/直径' / '股数×直径' etc.
    # Accept separators: × x * / ／
    return bool(re.search(r"(根|股|根数|股数)\s*(?:[×x*/／]|/)\s*直径", s or "", re.I))


def _is_gen_times_diameter_like(s: str) -> bool:
    # Also treat labels containing both '根|股' and '直径' with a non-word separator as 'like'
    return bool(re.search(r"(根|股|根数|股数).{0,6}直径", s or "", re.I))


def _prefer_outer_diameter_row(grid: list[list[str]], j: int) -> tuple[int | None, str]:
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
