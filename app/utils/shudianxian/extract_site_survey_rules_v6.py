# -*- coding: utf-8 -*-
"""
现场勘察记录提取器 v6.2（仅 Word，字段固定；未命中=空）
修正点：
1) 合并单元格感知的“取右侧单元格”
2) 被跨越线路名称=被跨越物名称(右侧)+清洗
3) 被跨越线路电压等级=±数字（无单位；支持把“士”视为±）
4) 工程名称=作业内容(右侧)
5) 跨越线路起/止=英文字母+数字
6) 跨越点施工位置：仅取表格右侧，不做正文兜底
用法：
    python extract_site_survey_rules_v6_2.py --doc "6.现场勘察记录（试验数据）.docx" --out "result.json"
"""
from __future__ import annotations
import argparse, json, re
from pathlib import Path
from typing import List, Tuple
from docx import Document

PARAMS = [
    "工程名称",
    "跨越线路起始桩号",
    "跨越线路终止桩号",
    # "跨越线路放线段终止桩号",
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
    "跨越线路与被跨越线路交叉点垂直距离",
    "被跨越物至邻近杆塔距离",
    "跨越档小号侧塔位中心桩至跨越点的水平距离",
    "被跨越线路海拔高度"
]

# ---------------- 基础工具 ----------------
def norm(s: str) -> str:
    if not isinstance(s, str): return ""
    # 规范全/半角与奇异符号
    s = s.replace("：", ":").replace("—", "-").replace("－", "-").replace("–", "-").replace("～", "~")
    s = s.replace("＋", "+").replace("－", "-").replace("士", "±")  # “士800”视为“±800”
    s = re.sub(r"[\u00A0\t ]+", " ", s)
    return s.strip()

def simp(s: str) -> str:
    # 用于表头匹配：去空格去冒号
    return re.sub(r"\s+", "", norm(s)).replace(":", "")

def read_doc(doc_path: str):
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
                if txt: lines.append(txt)  # 作为备用“行”
            grid.append(row_vals)
        tables.append(grid)
    return lines, tables

def cell_right_value_merge_aware(tables: List[List[List[str]]], label: str) -> str | None:
    """
    合并单元格感知：先在同一行向右找第一个非空且不等于label的单元格；
    若仍未取到，向下在同列寻找（应对竖向合并）。
    """
    key = simp(label)
    for grid in tables:
        R = len(grid)
        for r_idx, row in enumerate(grid):
            for c_idx, val in enumerate(row):
                if not val: continue
                if key in simp(val):  # 找到表头
                    # 1) 本行向右
                    for k in range(c_idx + 1, len(row)):
                        v = row[k]
                        if v and simp(v) != key:
                            return v
                    # 2) 同列向下（竖向合并场景）
                    for rr in range(r_idx + 1, R):
                        v = grid[rr][c_idx] if c_idx < len(grid[rr]) else ""
                        if v and simp(v) != key:
                            return v
    return None

# ---------------- 规则模式 ----------------
# 跨越桩起始桩号、跨月桩结束桩号
ALPHA_NUM_RANGE = re.compile(r"([A-Za-z]+\s*\d+)\s*[至到\-－~—]+\s*([A-Za-z]+\s*\d+)", re.I)
RANGE_HASH = re.compile(r"([A-Za-z]*\d+\s*#)\s*[至到\-－~—]+\s*([A-Za-z]*\d+\s*#)", re.I)
# 仅捕获“±数字”
KV_NUMBER_ONLY  = re.compile(r"([±+\-]?\s*\d+)\s*(?:kV|千伏)?", re.I)

NUM_M = r"(\d+(?:\.\d+)?)\s*(?:m|米)\b"  # 数值 + m/米（统一抓取）
# 距起/终塔位中心：距 N057 塔位中心 130m / 距N058塔位中心218m
DIST_BY_TOKEN_TMPL = r"距\s*{token}\s*(?:塔位中心|中心桩)?\s*" + NUM_M
# 旧样式：N005 中心桩距 … 距离 237 米
DIST_OLD_TMPL      = r"{token}\s*中心桩距[^\n，。]*?距离\s*" + NUM_M

def split_hash_range(tok: str) -> Tuple[str, str] | None:
    parts = re.split(r"\s*[至到\-－~—]+\s*", tok)
    return (parts[0].strip(), parts[1].strip()) if len(parts) >= 2 else None

def clean_crossed_name(s: str | None) -> str | None:
    if not s: return s
    s = s.strip().splitlines()[0]
    # s = re.sub(r"^(被跨越物名称[:：]?)", "", s)               # 去前缀
    # s = re.sub(r"(的?施工项目|工程项目|项目|工程)$", "", s)     # 去尾缀
    # # 常见口径：若包含“高速”，截到“高速”为止
    # m = re.search(r"(.+?高速)", s)
    # if m: s = m.group(1)
    return s.strip() or None

# ---------------- 主提取 ----------------
def extract(doc_path: str) -> dict:
    lines, tables = read_doc(doc_path)
    text = "\n".join(lines)
    res = {k: None for k in PARAMS}

    # 标题
    # res["现场勘察记录"] = "现场勘察记录" if any("现场勘察记录" in ln for ln in lines[:10]) else None

    # 工程名称 = 作业项目(右侧)
    res["工程名称"] = cell_right_value_merge_aware(tables, "作业项目")

    # 跨越线路 起/止（英文字母+数字），优先“作业地点”(右侧)，再全文兜底
    loc_val = cell_right_value_merge_aware(tables, "作业地点") or next((ln for ln in lines if "作业地点" in ln), None)
    if loc_val:
        m = ALPHA_NUM_RANGE.search(loc_val) or ALPHA_NUM_RANGE.search(text)
        if m:
            res["跨越线路起始桩号"] = re.sub(r"\s+", "", m.group(1))

            # 计算终止桩号（起始桩号+1）
            # 假设桩号格式为：字母+数字，如 N2598, 2599, A123 等
            def increment_pile_number(pile):
                """桩号加1的函数"""
                # 分离字母和数字部分
                match = re.match(r"([A-Za-z]*)(\d+)", pile)
                if match:
                    letters = match.group(1) or ""
                    numbers = match.group(2)
                    # 数字部分转换为整数并加1，然后格式化为相同位数
                    incremented = str(int(numbers) + 1)
                    # 保持数字位数相同（如果需要）
                    if len(incremented) < len(numbers):
                        incremented = incremented.zfill(len(numbers))
                    return letters + incremented
                return pile  # 如果格式不符合预期，返回原值

            res["跨越线路终止桩号"] = increment_pile_number(res["跨越线路起始桩号"])
            # res["跨越线路放线段终止桩号"] = re.sub(r"\s+", "", m.group(2))

    # 被跨越线路名称 = 被跨越物名称(右侧)+清洗
    bk_raw = cell_right_value_merge_aware(tables, "被跨越物名称")
    res["被跨越线路名称"] = clean_crossed_name(bk_raw)

    # 被跨越线路 起/止（例如 17#-89#）
    for ln in lines:
        m = RANGE_HASH.search(ln)
        if m:
            a, b = split_hash_range(m.group(0))
            if a and b:
                res["被跨越线路起始桩号"] = re.sub(r"\s+", "", a)
                res["被跨越线路终止桩号"] = re.sub(r"\s+", "", b)
                break

    # 被跨越线路电压等级：±数字（无单位）。优先“作业项目”(右侧)；全文兜底
    proj = cell_right_value_merge_aware(tables, "被跨越物名称") or ""
    m = KV_NUMBER_ONLY.search(proj)
    if not m:
        for ln in lines:
            if re.search(r"(作业项目|被跨越|跨|线路|工程)", ln):
                m = KV_NUMBER_ONLY.search(ln)
                if m: break
    res["被跨越线路电压等级"] = re.sub(r"\s+", "", m.group(1)) if m else None

    # 跨越点施工位置：只从表格“跨越点施工位置”(右侧)取；没有就空
    res["跨越点施工位置"] = extract_construction_location_precise(text)

    # 地貌类型：地形地貌为 XXX
    res["跨越地点地貌类型"] = extract_landform(text)

    # ---- 强化1：起/终塔位中心点距离（统一输出：数值+米） ----
    start_tok = res["跨越线路起始桩号"]
    end_tok = res["跨越线路终止桩号"]

    def find_dist(token: str | None) -> str | None:
        if not token: return None
        # 新样式：距 Token 塔位中心 XXXm/米
        pat_new = re.compile(DIST_BY_TOKEN_TMPL.format(token=re.escape(token)))
        m1 = pat_new.search(text)
        if m1:
            return f"{m1.group(1)}米"
        # 旧样式：Token 中心桩距 … 距离 XXX m/米
        pat_old = re.compile(DIST_OLD_TMPL.format(token=re.escape(token)))
        m2 = pat_old.search(text)
        if m2:
            return f"{m2.group(1)}米"
        return None

    # 主逻辑：按 token 精确找
    dist_start = find_dist(start_tok)
    dist_end = find_dist(end_tok)

    # 兜底：若 token 缺失或找不到，按出现顺序抓两个“距X塔位中心Y米”
    if not (dist_start and dist_end):
        pairs = re.findall(r"距\s*([A-Za-z]+\d+)\s*(?:塔位中心|中心桩)?\s*" + NUM_M, text)
        # pairs: [ (token, value), ... ] 其中 value 是 group(1)
        if pairs:
            mapp = {}
            for tok, val in pairs:
                mapp[re.sub(r"\s+", "", tok)] = f"{val}米"
            if not dist_start and start_tok and start_tok in mapp:
                dist_start = mapp[start_tok]
            if not dist_end and end_tok and end_tok in mapp:
                dist_end = mapp[end_tok]
            # 如果仍为空，按出现顺序给起/终
            if not dist_start and len(pairs) >= 1:
                dist_start = f"{pairs[0][1]}米"
            if not dist_end and len(pairs) >= 2:
                dist_end = f"{pairs[1][1]}米"

    res["被跨越线路距跨越线路起始桩塔位中心点距离"] = dist_start
    res["被跨越线路距跨越线路终止桩塔位中心点距离"] = dist_end

    # ---- 强化2：导线线高 / 线宽（m/米 兼容；统一输出：数值+米） ----
    # 优先精确短语，再泛化到“线高/线宽”
    def find_height() -> str | None:
        # “地线线高/导线线高/线高”
        pats = [
            r"(?:被跨越线路)?地线?线?高[:：]?\s*" + NUM_M,
            r"(?:被跨越线路)?导线?线?高[:：]?\s*" + NUM_M,
            r"(?:被跨越线路)?线?高[:：]?\s*" + NUM_M,
        ]
        for p in pats:
            m = re.search(p, text)
            if m: return f"{m.group(1)}米"
        return None

    def find_width() -> str | None:
        pats = [
            r"(?:被跨越线路)?导线?线?宽[:：]?\s*" + NUM_M,
            r"(?:被跨越线路)?线?宽[:：]?\s*" + NUM_M,
        ]
        for p in pats:
            m = re.search(p, text)
            if m: return f"{m.group(1)}米"
        return None

    res["被跨越线路导线线高"] = find_height()
    res["被跨越线路导线线宽"] = find_width()

    altitude = extract_and_normalize_altitude(text)
    if altitude is not None:
        res["被跨越线路海拔高度"] = altitude

    # 其余置空（本轮未改动）
    res["跨越线路与被跨越线路交叉点垂直距离"] = None
    res["被跨越物至邻近杆塔距离"] = None
    res["跨越档小号侧塔位中心桩至跨越点的水平距离"] = None

    return res

# 匹配海拔高度，并归一化为米
def extract_and_normalize_altitude(text):
    # Match patterns like "海拔 3000 m", "海拔 3.5 km", "海拔 3千米", etc.
    pattern = r'海拔\s*(\d+(?:\.\d+)?)\s*(m|米|km|千米)'
    match = re.search(pattern, text)

    if match:
        value = float(match.group(1))  # Convert to float to handle decimals
        unit = match.group(2)  # Get the unit (m, 米, km, 千米)

        # Normalize to meters
        if unit in ['km', '千米']:
            altitude_value = value * 1000  # Convert km to meters
        else:  # unit is 'm' or '米'
            altitude_value = value

        return f'{altitude_value}米'
    return ""

# 匹配地貌
def extract_landform(text):
    """智能提取地貌类型"""
    # 多种可能的关键词模式
    patterns = [
        r"(?:地形|地貌)[：:为]?\s*([^，。,；;\n]+)",  # 地形:xxx 或 地貌:xxx
        r"位于\s*([^，。,；;\n]+?(?:高原|盆地|丘陵|平原|山地))",  # 位于xxx高原
        r"地处\s*([^，。,；;\n]+?(?:高原|盆地|丘陵|平原|山地))",  # 地处xxx盆地
        r"(?:属于|为)\s*([^，。,；;\n]+?(?:高原|盆地|丘陵|平原|山地))",  # 属于xxx丘陵
        r"(?:高原|盆地|丘陵|平原|山地|沙漠|河谷)[地区]*[，。;；]",  # 直接匹配地貌类型词
    ]

    for pattern in patterns:
        m = re.search(pattern, text)
        if m:
            # 提取匹配内容并清理
            result = m.group(1) if m.groups() else m.group(0)
            result = re.sub(r'[：:为属于位于地处]', '', result).strip()
            result = re.sub(r'[，。;；]$', '', result).strip()
            return result

    return None

# 匹配施工地点位置
def extract_construction_location_precise(text):
    """精确提取施工位置，避免匹配公司名称"""
    # 先排除包含"公司"、"有限公司"、"有限责任公司"的句子
    company_keywords = ["公司", "有限公司", "有限责任公司", "股份公司", "集团"]

    # 分割文本为句子
    sentences = re.split(r"[。；;]", text)

    for sentence in sentences:
        # 跳过包含公司关键词的句子
        if any(keyword in sentence for keyword in company_keywords):
            continue

        # 匹配施工位置描述
        patterns = [
            r"本施工作业点行政区域为[：:]\s*([^。，；;\n]+)",
            r"施工位置[：:]\s*([^。，；;\n]+)",
            r"位于\s*([^。，；;\n]+?(?:省|市|县|区|村|镇|乡|街道))",
            r"地点[：:]\s*([^。，；;\n]+)",
            r"位置[：:]\s*([^。，；;\n]+)"
        ]

        for pattern in patterns:
            m = re.search(pattern, sentence)
            if m:
                location = m.group(1).strip()
                # 再次检查是否包含公司关键词（双重保险）
                if not any(keyword in location for keyword in company_keywords):
                    return location

    return None

def main():
    # ap = argparse.ArgumentParser()
    # ap.add_argument("--doc", required=True, help="现场勘察记录 Word 路径")
    # ap.add_argument("--out", default="result.json", help="输出 JSON 路径")
    # args = ap.parse_args()

    doc_path = str(r"E:\company\code\sk_backend\app\static\新版跨输电线路\现场勘察记录\6.现场勘察记录模板及填写说明(跨越电力线模板).docx")
    out_path = Path(r"E:\company\code\sk_backend\app\static\新版跨输电线路\现场勘察记录\6.现场勘察记录模板及填写说明(跨越电力线模板).json")

    data = extract(doc_path)
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(data, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
