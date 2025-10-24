# -*- coding: utf-8 -*-
"""
extract_line_construction_v1_full

一次读取 DOCX，同时抽取：
1) 放线分段表（区段、开始/结束、长度等）
2) 工程概况（仅取 4.1 概况正文，或“工程概况/标段工程概况”标题后的正文）
3) 落网分裂导线数量（常见 6/4，若多处命中取最大）

并提供 run_line_sections(file_info, ctx) 入口，保持与现有系统对齐：
- ctx 需提供 "跨越线路起始桩号"、"跨越线路终止桩号"
- 可选 ctx["_line_sections_api"]：外部接口已给分段明细时优先使用

依赖：python-docx
环境依赖（若在你的框架内）：
- app.extensions.registry_plugin.register_plugin, resolve_local_docx_path （若不存在则自动降级为无装饰器、file_info['path'] 兼容）
"""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

try:
    # 你的框架内可用
    from app.extensions.registry_plugin import register_plugin, resolve_local_docx_path
except Exception:  # 降级：无装饰器/辅助函数也能运行
    def register_plugin(*args, **kwargs):
        def _d(f):
            return f
        return _d
    def resolve_local_docx_path(file_info: dict) -> Optional[str]:
        return file_info.get("path") or file_info.get("local_path")

from docx import Document

logger = logging.getLogger(__name__)

# ======================== 正则与工具 ========================
_FULL2HALF = str.maketrans("０１２３４５６７８９", "0123456789")
_ZH2AR = {"一":1,"二":2,"三":3,"四":4,"五":5,"六":6,"七":7,"八":8,"九":9,"十":10}

# 分裂描述：六分裂/四分裂/6分裂/用6分裂/采用6分裂...
_RE_SPLIT_WORD = re.compile(
    r"(?:采用|均采用|用|采用为|为|均为|呈)?\s*(?:(?P<zh>[一二三四五六七八九十])|(?P<ar>[0-9０-９]))\s*分裂",
    re.IGNORECASE
)
# 型号兜底：6×JL... / 4x JL...
_RE_TIMES_JL = re.compile(r"(?P<ar>[0-9０-９])\s*[*×xX＊]\s*J[Ll]", re.IGNORECASE)

# 二级标题：4.1 / 3.2 / 10.5 ...
_RE_L2 = re.compile(r"^\s*\d+\s*[\.．]\s*\d+\s*")
# 一级标题（“五、”“第5章”“5.”但不是5.1）
_RE_L1 = re.compile(
    r"^\s*(?:[一二三四五六七八九十百千]+[、\.．]\s*|第[一二三四五六七八九十百千]+章\s*|\d+\s*[、\.．](?!\s*\d)\s*)\S"
)
# 起始标题关键字（工程概况/概述/简介/标段工程概况/标段概况）
_RE_OV_KEYS = re.compile(r"(?:标段)?工程(?:概况|概述|简介)|标段工程概况|标段概况")
# 专指“4.1 … 概况/概述/简介”
_RE_L2_OV = re.compile(r"^\s*\d+(?:\s*[\.．]\s*\d+)*.*?(?:概况|概述|简介)\s*$")

# 放线表头候选
_HEADER_CAND_SEC = {"放线区段","区段","线路区段","段","放线段","放线段区段","段长","起止桩号"}
_HEADER_CAND_LEN = {"长度(m)","长度(米)","长度","放线长度(m)","放线段长度","放线长度","长度（m）","放线长度（m）","放线段长度（km）", "区段长度（m）", "区段长度"}
_HEADER_CAND_SEQ = {"序号","编号","No.","no","序"}

# 分段“开始-结束”提取
_CODE_RANGE = re.compile(r"([A-Za-z]*\d+[A-Za-z]*#?)\s*(?:-|—|–|～|至|到)\s*([A-Za-z]*\d+[A-Za-z]*#?)")

def smart_clean(text):
    # 如果文本中包含中文字符
    if any('\u4e00' <= char <= '\u9fff' for char in text):
        text = text.replace('\u3000', ' ')

        # 核心思路：识别所有中文字符序列，删除它们内部的所有空格
        def remove_chinese_spaces(match):
            chinese_text = match.group(0)
            # 删除中文字符序列中的所有空格
            return chinese_text.replace(' ', '')

        # 匹配连续的中文字符（可能包含空格）
        # 这个模式会匹配包含中文字符的序列，包括中间的空格
        text = re.sub(r'[\u4e00-\u9fff ]+', remove_chinese_spaces, text)

        return text

    return text

def _norm(s: str) -> str:
    return (s or "").translate(_FULL2HALF).strip()


def _flat_cell_txt(cell) -> str:
    return (cell.text or "").replace("\n", " ").strip()


def _normalize_code(code: Optional[str]) -> Optional[str]:
    if not code:
        return None
    c = _norm(code)
    c = c.upper().replace("号", "").replace("#", "")
    return c or None


def _digits(code: Optional[str]) -> Optional[int]:
    if not code:
        return None
    m = re.search(r"(\d+)", code)
    return int(m.group(1)) if m else None


def _as_km(length_m) -> Optional[float]:
    if length_m is None:
        return None
    try:
        km = float(length_m) / 1000.0
        return round(km, 3)
    except Exception:
        return None


# ======================== 表格解析 ========================

def pick_header_row(table) -> Optional[Dict[str, Any]]:
    """自动定位表头行，并返回关键列索引。"""
    rows = table.rows
    for r_idx, row in enumerate(rows):
        cells = [ _flat_cell_txt(c) for c in row.cells ]
        # 建立列名 -> 下标候选
        idx_seq = idx_sec = idx_len = None
        for i, t in enumerate(cells):
            t0 = t.replace(" ", "")
            if t0 in _HEADER_CAND_SEC and idx_sec is None:
                idx_sec = i
            if t0 in _HEADER_CAND_LEN and idx_len is None:
                idx_len = i
            if t0 in _HEADER_CAND_SEQ and idx_seq is None:
                idx_seq = i
        # 最少要有 区段 + 长度
        if idx_sec is not None and idx_len is not None:
            return {"row": r_idx, "seq": idx_seq, "section": idx_sec, "length": idx_len, "total_length": len(cells)}
    return None


def parse_length_to_m(text: str) -> Optional[float]:
    if not text:
        return None
    s = _norm(text)
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(km|千米|公里|m|米)?", s, re.IGNORECASE)
    if not m:
        return None
    val = float(m.group(1))
    unit = (m.group(2) or "m").lower()
    if unit in ("km", "千米", "公里"):
        return val * 1000.0
    return val


def parse_section(text: str) -> Tuple[Optional[str], Optional[str]]:
    if not text:
        return None, None
    s = _norm(text)
    m = _CODE_RANGE.search(s)
    if not m:
        return None, None
    a, b = m.group(1), m.group(2)
    return a, b


# ======================== 概况/分裂数检测（同次读取） ========================

def _detect_split_count_from_texts(texts: List[str]) -> Optional[int]:
    cands: List[int] = []
    for t in texts:
        if not t:
            continue
        t = _norm(t)
        for m in _RE_SPLIT_WORD.finditer(t):
            if m.group("ar"):
                cands.append(int(m.group("ar")))
            elif m.group("zh"):
                n = _ZH2AR.get(m.group("zh"))
                if n:
                    cands.append(n)
        for m in _RE_TIMES_JL.finditer(t):
            cands.append(int(m.group("ar")))
    if not cands:
        return None
    preferred = [n for n in cands if n in (6, 4)]
    return max(preferred) if preferred else max(cands)


def _detect_overview_from_paras(paras: List[str], include_heading: bool = False) -> Optional[str]:
    n = len(paras)
    if n == 0:
        return None
    start = -1
    # 先找“4.1 … 概况/概述/简介”
    for i, t in enumerate(paras):
        if _RE_L2_OV.match(t):
            start = i
            break
    # 否则在前半段找“工程概况/概述/简介/标段工程概况/标段概况”标题，从其后的第一段开始
    if start < 0:
        for i, t in enumerate(paras[: max(1, int(n*0.5)) ]):
            # 目录页含有制表符，通过判断字符串是否包含\t排除目录
            if _RE_OV_KEYS.search(t) and '\t' not in t:
                start = min(i+1, n-1)  # 标题后的第一段
                break
    if start < 0:
        return None
    # 终点：先按与起始标题相同格式匹配下一标题，再兜底到其他格式
    end = n

    # 检查起始位置的标题格式
    start_title = paras[start] if start < len(paras) else ""

    # 定义不同类型标题的正则表达式模式
    title_patterns = {
        # 数字+点+数字格式 (如: 1.1, 2.3)
        'decimal': (r'^\s*(\d+)\s*[\.．]\s*(\d+)\s*', _RE_L2),
        # 数字+点格式 (如: 1., 2.)
        'number_dot': (r'^\s*(\d+)\s*[\.．]\s*[^\d\.．]', None),
        # 中文数字格式 (如: 一、, 二.)
        'chinese': (r'^\s*[一二三四五六七八九十百千]+[、\.．]\s*', None),
        # 第X章格式
        'chapter': (r'^\s*第[一二三四五六七八九十百千]+章\s*', None)
    }

    # 识别起始标题的格式类型
    title_type = None
    for t_type, (pattern, _) in title_patterns.items():
        if re.match(pattern, start_title):
            title_type = t_type
            break

    # 如果识别到标题类型，先按相同格式查找下一个标题
    if title_type:
        if title_type == 'decimal':
            # 对于数字+点+数字格式，使用_RE_L2进行匹配
            for j in range(start + 1, n):
                if _RE_L2.match(paras[j]):
                    end = j
                    break
        elif title_type == 'number_dot':
            # 对于数字+点格式，创建相应的正则表达式进行匹配
            num_match = re.match(r'^\s*(\d+)\s*[\.．]', start_title)
            if num_match:
                # 先尝试找到同一级别的下一个标题（数字相同）
                current_num = num_match.group(1)
                for j in range(start + 1, n):
                    if re.match(rf'^\s*{current_num}\s*[\.．]\s*\d+\s*', paras[j]):
                        end = j
                        break
                # 如果没找到，尝试找到下一级别的标题（数字更大）
                if end == n:
                    for j in range(start + 1, n):
                        if re.match(rf'^\s*(\d+)\s*[\.．]\s*[^\d\.．]', paras[j]):
                            next_num_match = re.match(r'^\s*(\d+)\s*[\.．]', paras[j])
                            if next_num_match and int(next_num_match.group(1)) > int(current_num):
                                end = j
                                break
        else:  # chinese 或 chapter 格式
            # 对于中文数字格式，直接匹配相同模式
            pattern = title_patterns[title_type][0]
            for j in range(start + 1, n):
                if re.match(pattern, paras[j]):
                    end = j
                    break

    # 如果按相同格式没有找到，使用原有的兜底逻辑
    if end == n:
        for j in range(start + 1, n):
            if _RE_L2.match(paras[j]):
                end = j
                break
    if end == n:
        for j in range(start + 1, n):
            if _RE_L1.match(paras[j]):
                end = j
                break

    # 保存初始提取的结果，作为备用
    # 定义需要排除的关键词列表
    exclude_keywords = ["如图所示", "如下表所示", "见下表", "如图", "见下图", "见下表"]
    # 提取文本
    def extract_text(s, e):
        slice_s = s if include_heading else min(s + 1, e)
        if slice_s >= e:
            return ""
        return "\n".join([
            f"<p>{para}</p>" for para in paras[slice_s:e]
            if not (len(para) <= 20 and any(keyword in para for keyword in exclude_keywords))
        ]).strip()
    
    # 获取初始文本
    text = extract_text(start, end)
    best_text = text  # 保存当前找到的最佳文本
    
    # 如果初始文本长度小于100，可能不是所需的工程概况内容，尝试从当前位置之后继续寻找
    if len(text) < 100:
        # 从当前end位置开始寻找下一个可能的起始点
        current_pos = end
        while current_pos < n:
            # 在剩余段落中寻找可能的起始点
            next_start = -1
            for i in range(current_pos, n):
                # 可以基于一些关键词或模式来寻找新的起始点
                if _RE_OV_KEYS.search(paras[i]) and '\t' not in paras[i]:
                    next_start = i
                    break
            
            if next_start < 0:
                break  # 没有找到更多可能的起始点
            
            # 计算新的结束点
            next_end = n
            for j in range(next_start + 1, n):
                if _RE_L2.match(paras[j]) or _RE_L1.match(paras[j]):
                    next_end = j
                    break
            
            # 提取新文本并检查长度
            new_text = extract_text(next_start, next_end)
            if len(new_text) > len(best_text):
                best_text = new_text
                # 如果找到长度大于100的文本，就可以返回了
                if len(best_text) >= 100:
                    break
            
            current_pos = next_end + 1
        
        # 使用找到的最佳文本（可能还是原来的）
        text = best_text
    return text or None


# ======================== 一次读取：返回表格与补充字段 ========================

def extract_line_sections_and_meta(docx_path: str) -> Tuple[List[Dict], Dict[str, Any]]:
    """单次读取 DOCX，同时返回：
      - rows: 放线分段明细
      - extras: 可能包含 {"工程概况": str, "落网分裂导线数量": int}
    """
    doc = Document(docx_path)
    rows_out: List[Dict] = []

    # 添加变量来保存已找到的表头信息，用于处理跨页表格
    saved_header = None
    had_table = False

    # 1) 表格解析（保持简单通用，兼容不同表头叫法）
    for t in doc.tables:
        header = pick_header_row(t)
        # 如果当前表格是放线分段表（header不为None），更新保存的表头
        if header is not None:
            saved_header = header
            had_table = True
        # 如果当前表格不是放线分段表，但有保存的表头信息，且表格列数一致
        # 则认为这是跨页的放线分段表，使用保存的表头
        elif saved_header is not None and len(t.rows) > 0 and len(t.rows[0].cells) == saved_header['total_length']:
            header = saved_header
        # 如果既不是放线分段表，也没有可用的保存表头，则跳过该表格
        else:
            if had_table:
                # 如果已找到表格，并且已经遍历到跟已找到表格列数不一致的表格，可认定非放线段区间表格，直接结束遍历
                break
            continue

        r0 = header["row"]
        ci_seq = header["seq"]
        ci_sec = header["section"]
        ci_len = header["length"]

        for r in range(r0 + 1, len(t.rows)):
            cells = [ _flat_cell_txt(c) for c in t.rows[r].cells ]
            def cell(i):
                return (cells[i].strip() if i is not None and i < len(cells) else "")

            seq = cell(ci_seq) or None
            section = cell(ci_sec)
            length_m = parse_length_to_m(cell(ci_len))
            start, end = parse_section(section)
            # 至少要有区段文本，或能解析出 起止塔号
            if not (section or (start and end)):
                continue

            rows_out.append({
                "序号": seq,
                "放线区段": section,
                "开始": start,
                "结束": end,
                "长度": length_m
            })

    # 2) 同次解析里顺带提取“分裂数”和“工程概况”
    paras = [smart_clean(_norm(p.text)) for p in doc.paragraphs if smart_clean(_norm(p.text))]

    table_texts: List[str] = []
    for tb in doc.tables:
        for row in tb.rows:
            for cell in row.cells:
                s = _norm(cell.text)
                if s:
                    table_texts.append(s)

    split_cnt = _detect_split_count_from_texts(paras + table_texts)
    overview = _detect_overview_from_paras(paras, include_heading=False)

    extras: Dict[str, Any] = {}
    if overview:
        extras["工程概况"] = overview
    if split_cnt is not None:
        extras["落网分裂导线数量"] = split_cnt

    return rows_out, extras


def extract_line_sections(docx_path: str) -> List[Dict]:
    rows, _ = extract_line_sections_and_meta(docx_path)
    return rows


# ======================== 命中查找与合并 ========================

def _find_exact(sections: List[Dict], start: str, end: str) -> Optional[Dict]:
    s = _normalize_code(start)
    e = _normalize_code(end)
    if not (s and e):
        return None
    for row in sections:
        a = _normalize_code(row.get("开始"))
        b = _normalize_code(row.get("结束"))
        if a == s and b == e:
            return row
    return None


def _find_chain(sections: List[Dict], start: str, end: str) -> Optional[Dict]:
    s = _normalize_code(start)
    e = _normalize_code(end)
    if not (s and e):
        return None
    # 找到起点行
    idx = -1
    for i, row in enumerate(sections):
        a = _normalize_code(row.get("开始"))
        if a == s:
            idx = i
            break
    if idx < 0:
        return None
    # 向后累加直到结束塔
    total_len = 0.0
    cur_end = None
    for j in range(idx, len(sections)):
        r = sections[j]
        a = _normalize_code(r.get("开始"))
        b = _normalize_code(r.get("结束"))
        if j == idx and a != s:
            continue
        if r.get("长度"):
            try:
                total_len += float(r.get("长度"))
            except Exception:
                pass
        cur_end = b or cur_end
        if b == e:
            return {
                "序号": sections[idx].get("序号"),
                "放线区段": None,
                "开始": start,
                "结束": end,
                "长度": total_len
            }
    return None


# ======================== 概况优先级选择 ========================

def _pick_overview(hit: dict | None, sections: List[Dict] | None, extras: Dict[str, Any]) -> Optional[str]:
    """概况优先级：hit > sections(任意) > extras("工程概况")"""
    def _get(o: dict | None) -> Optional[str]:
        if not o:
            return None
        for k in ("工程概况", "工程概述"):
            v = o.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
        return None

    v = _get(hit)
    if v:
        return v
    if sections:
        for item in sections:
            v = _get(item)
            if v:
                return v
    v = extras.get("工程概况")
    return v.strip() if isinstance(v, str) and v.strip() else None




if __name__ == '__main__':
    # path2 = r"E:\company\code\sk_backend\app\static\新版跨输电线路\架线施工方案\6、一般段架线施工方案.docx"
    # path2 = r"E:\company\code\sk_backend\app\static\新版跨输电线路\架线施工方案\6、张力架线施工方案.docx"
    path2 = r"E:\company\code\sk_backend\app\static\青豫线\架线施工方案\3.青豫甘1标架线施工方案9月15日.docx"
    data = extract_line_sections_and_meta(path2)
    import json
    print(json.dumps(data, ensure_ascii=False, indent=2))

