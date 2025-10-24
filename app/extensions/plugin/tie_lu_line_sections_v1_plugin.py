# -*- coding: utf-8 -*-
"""
line_sections_v1 插件
- 命中《架线施工方案》类文件，抽取放线区段表；
- 结合 ctx 中“跨越线路起始桩号/跨越线路终止桩号”，计算：
  放线段起始桩号 / 放线段终止桩号 / 放线段总长度(km) / 放线段含铁塔数量
"""
from __future__ import annotations

import logging
import re
from typing import Dict, Any, List, Optional

from app.extensions.registry_plugin import (register_plugin, MatchResult, resolve_local_docx_path)
from app.extensions.tielu.tie_lu_extract_line_construction_v2 import extract_line_sections_and_meta, _pick_overview
from app.extensions.tielu.tie_lu_extract_design_spec_v5 import extract_by_model_from_tables, extract_cable_models_in_order
from app.utils.content_matcher import match_score_v2
from app.utils.docReadUtil import read_docx_to_lines_and_tables
from app.extensions.tielu.tie_lu_extract_design_spec_v5 import extract_org_fields_for_doc

logger = logging.getLogger(__name__)

# 插件处理的基础字段
PROVIDES = {
    "放线段起始桩号",
    "放线段终止桩号",
    "放线段总长度",
    "放线段含铁塔数量",
    "工程概述",
    "落网分裂导线数量",
    "同时展放的分裂导线数量",

    # 光缆1/2
    "光缆1型号", "光缆1总截面", "光缆1外径", "光缆1弹性模量", "光缆1膨胀系数", "光缆1计算重量", "光缆1额定拉断力", "光缆1安全系数", "光缆1最大使用应力", "光缆1平均使用应力",
    "光缆2型号", "光缆2总截面", "光缆2外径", "光缆2弹性模量", "光缆2膨胀系数", "光缆2计算重量", "光缆2额定拉断力", "光缆2安全系数", "光缆2最大使用应力", "光缆2平均使用应力",

    "导线牵线方式",

    "建设管理单位名称", "设计单位名称", "监理单位名称", "施工单位名称", "运行单位名称",
}

# 1、默认包含的内容
INCLUDE = []
# 2、默认排除的内容
EXCLUDE = []
# 3、文件名称匹配（最关键）
NAME_PATS = [
    r"(张力)?架线(一般段)?(施工)?方案",
    r"架线方案",
    # r"(组塔|组立|杆塔组立|塔组立).{0,4}(施工)?方案",
]

# 3、黑名单 # 反向排
BL_NAME = [r"(勘察记录|勘察|踏勘|记录模板|现场勘查|现场勘测|现场记录)"]
# 4、黑名单内容 # 反向排
BL_CONT = []

# 提取导线牵线方式
def extract_line_lay_way(text):
    # 第一步：提取完整段落
    full_pattern = r'(?:采用|使用|应用|选取|选择|通过)?[^，。]*?(?:张力架线|架线|导线展放|展放导线)[^，。]*?(?:施工方案|方案|方式|方法)?'
    full_matches = re.findall(full_pattern, text)

    # 第二步：从每个段落中提取具体方案
    # 先以严格模式提取
    scheme_pattern = r'[“"](\d\s*[×xX*·]?\s*[（(]?\s*[一二三四五六七八九十\d]牵\s*[一二三四五六七八九十\d][）)]?\s*)[”"]'
    for paragraph in full_matches:
        scheme = re.search(scheme_pattern, paragraph)
        if scheme:
            return scheme.group(1).replace(' ', '')
    # 再以宽松模式提取
    scheme_pattern = r'(?:\d\s*[\.×xX*·]?\s*[（(]?\s*)?([一二三四五六七八九十\d]\s*牵\s*[一二三四五六七八九十\d])(?:\s*[）)]?)?'
    for paragraph in full_matches:
        scheme = re.search(scheme_pattern, paragraph)
        if scheme:
            return scheme.group(1).replace(' ', '')
    return None


def _match(file_info, _ctx):
    score, reason = match_score_v2(
        file_info,
        include=INCLUDE,
        exclude=EXCLUDE,
        name_patterns=NAME_PATS,
        blacklist_names=BL_NAME,
        blacklist_content=BL_CONT,
        struct_patterns=None,
        struct_cap_total=8,
        max_chars=8000, name_weight=1, content_weight=0, struct_weight=0.0,
        neg_penalty=0
    )
    return MatchResult(score=score, reason=reason)

def _digits(n: str) -> Optional[int]:
    if not n:
        return None
    m = re.search(r"(\d+)", n)
    return int(m.group(1)) if m else None

def _as_km(length_val) -> Optional[float]:
    """
    兼容两种来源：
      - 从 docx 解析器：单位“米 m” -> 转 km，保留 3 位小数
      - 若外部已是 km（接口给的 5.671 这类）：值 < 500 即认为是 km
    """
    if length_val is None:
        return None
    try:
        v = float(length_val)
    except Exception:
        return None
    # >500 基本是米；否则按 km 处理
    if v >= 500.0:
        return round(v / 1000.0, 3)
    return round(v, 3)

def _num(n: str) -> Optional[int]:
    if n is None:
        return None
    m = re.search(r"(-?\d+)", str(n))
    return int(m.group(1)) if m else None

# def _find_exact(secs: List[Dict], start: str, end: str) -> Optional[Dict]:
#     """
#     返回“覆盖了[start, end] 区间”的那一行：
#       rs <= s0  且  e0 <= re
#     其中 rs/re 是该行的开始/结束桩号（取数字部分），s0/e0 是目标区间（取数字部分）。
#     """
#     s0 = _num(start)
#     e0 = _num(end)
#     if s0 is None or e0 is None:
#         return None
#     if s0 > e0:
#         s0, e0 = e0, s0
#
#     for row in secs:
#         rs = _num(row.get("开始"))
#         re_ = _num(row.get("结束"))
#         if rs is None or re_ is None:
#             continue
#         if rs > re_:
#             rs, re_ = re_, rs
#
#         # 只要这行能覆盖 [s0, e0]，就认为命中
#         if rs <= s0 and e0 <= re_:
#             return row
#     return None

# 放在文件顶部已有 import re 的前提下

_RANGE_SPLIT = re.compile(r'([A-Za-z]*\d+)[\s]*(?:-|—|–|－|~|～|至|到)[\s]*([A-Za-z]*\d+)', re.IGNORECASE)

def _split_target_range(start: str | None, end: str | None) -> tuple[Optional[int], Optional[int]]:
    """
    解析目标区间：
    - 常规：start='N1669', end='N1670'
    - 特殊：start='N1669-N1670', end 为空/无效
    统一返回数字 (s0, e0)
    """
    s0 = _num(start)  # 仅取数字部分
    e0 = _num(end)

    # 若 end 缺失/无效，尝试从 start 的“范围串”里拆
    if e0 is None and isinstance(start, str):
        m = _RANGE_SPLIT.search(start)
        if m:
            s0 = _num(m.group(1))
            e0 = _num(m.group(2))

    # 仍无效则放弃
    if s0 is None or e0 is None:
        return None, None

    # 规范化顺序
    if s0 > e0:
        s0, e0 = e0, s0
    return s0, e0


def _find_exact(secs: List[Dict], start: str, end: str) -> Optional[Dict]:
    """
    返回“覆盖了 [start, end] 区间”的那一行：
      rs <= s0 且 e0 <= re_
    说明：
    - 支持 start 写成 'N1669-N1670' 的合并格式；
    - 无论行或目标是否带字母，均按数字比较；
    - 行若缺少“开始/结束”字段且仅有“放线区段”，也会尝试从区段里解析。
    """
    s0, e0 = _split_target_range(start, end)
    if s0 is None or e0 is None:
        return None

    for row in secs:
        rs = _num(row.get("开始"))
        re_ = _num(row.get("结束"))

        # 行里没有“开始/结束”时，尝试从“放线区段”解析
        if (rs is None or re_ is None) and row.get("放线区段"):
            m = _RANGE_SPLIT.search(str(row.get("放线区段")))
            if m:
                rs = _num(m.group(1))
                re_ = _num(m.group(2))

        if rs is None or re_ is None:
            continue
        if rs > re_:
            rs, re_ = re_, rs

        # 覆盖判断
        if rs <= s0 and e0 <= re_:
            return row

    return None


def _find_chain(secs: List[Dict], start: str, end: str) -> Optional[Dict]:
    """
    若没有单行命中，尝试从 start 起依次拼接到 end，累计长度
    """
    if not secs:
        return None
    # 建索引：开始桩 -> 行
    idx = {}
    for r in secs:
        ks = r.get("开始")
        if ks and ks not in idx:
            idx[ks] = r

    cur = start
    acc_len = 0.0
    guard = 0
    while cur and cur in idx and guard < 10000:
        r = idx[cur]
        v = r.get("长度")
        acc_len += float(v) if (v is not None) else 0.0
        cur = r.get("结束")
        if cur == end:
            return {"开始": start, "结束": end, "长度": acc_len}
        guard += 1
    return None

# 注册架线施工方案插件
@register_plugin("tie_lu_line_sections_v1", provides=list(PROVIDES), match=_match)
def run_line_sections(file_info: dict, ctx: dict) -> Dict[str, Any]:
    """
    依赖 ctx 中的：
      - '跨越线路起始桩号'
      - '跨越线路终止桩号'
    可选 ctx['_line_sections_api']：外部接口已提供分段表
    """
    start = (ctx or {}).get("跨越线路起始桩号")
    end   = (ctx or {}).get("跨越线路终止桩号")
    if not start or not end:
        logger.info("未提取到跨越起始/终止桩号，跳过 line_sections_v1 插件")
        return {}

    print(f"架线施工方案----跨越线路起始桩号:{start},跨越线路终止桩号:{end}")

    # 先看 ctx 是否已有外部接口的 sections（可选）
    sections: List[Dict] = (ctx or {}).get("_line_sections_api") or []
    extras: Dict[str, Any] = {}
    out: Dict[str, Any] = {}

    # 若没有接口数据，则本地解析（一次读取，拿 rows+extras）
    if not sections:
        path = resolve_local_docx_path(file_info)
        if not path:
            return {}
        try:
            sections, extras = extract_line_sections_and_meta(path)

            lines, tables = read_docx_to_lines_and_tables(path)
            text = "\n".join(lines)

            # 单位名称
            org_str = extract_org_fields_for_doc(text)
            out.update(org_str)

            # 光缆数据
            cables = extract_cable_models_in_order(text)
            if cables:
                out["光缆1型号"] = cables[0]
                if len(cables) >= 2:
                    out["光缆2型号"] = cables[1]

            if out.get("光缆1型号"):
                vals = extract_by_model_from_tables(tables, out["光缆1型号"])
                if vals:
                    out["光缆1总截面"] = vals.get("总截面", "")
                    out["光缆1外径"] = vals.get("外径", "")
                    out["光缆1弹性模量"] = vals.get("弹性模量", "")
                    out["光缆1膨胀系数"] = vals.get("膨胀系数", "")
                    out["光缆1计算重量"] = vals.get("计算重量", "")
                    out["光缆1额定拉断力"] = vals.get("额定拉断力", "")
                    out["光缆1安全系数"] = vals.get("安全系数", "")
                    out["光缆1最大使用应力"] = vals.get("最大使用张力", "")
                    out["光缆1平均使用应力"] = vals.get("平均使用张力", "")

            # 光缆2参数
            if out.get("光缆2型号"):
                vals = extract_by_model_from_tables(tables, out["光缆2型号"])
                if vals:
                    out["光缆2总截面"] = vals.get("总截面", "")
                    out["光缆2外径"] = vals.get("外径", "")
                    out["光缆2弹性模量"] = vals.get("弹性模量", "")
                    out["光缆2膨胀系数"] = vals.get("膨胀系数", "")
                    out["光缆2计算重量"] = vals.get("计算重量", "")
                    out["光缆2额定拉断力"] = vals.get("额定拉断力", "")
                    out["光缆2安全系数"] = vals.get("安全系数", "")
                    out["光缆2最大使用应力"] = vals.get("最大使用张力", "")
                    out["光缆2平均使用应力"] = vals.get("平均使用张力", "")

            out["导线牵线方式"] = extract_line_lay_way(text)
        except Exception as e:
            logger.exception("[line_sections_v1] 解析 docx 失败: %s", e)
            return {}
    else:
        # 有接口分段时：如需补“工程概况/分裂数”，尽量解析一次本地文档
        path = resolve_local_docx_path(file_info)
        if path:
            try:
                _rows, extras = extract_line_sections_and_meta(path)
            except Exception:
                extras = {}

    if not sections and not extras:
        return {}

    # 命中当前放线段（先精确，后链式累计）
    hit = _find_exact(sections, start, end) or _find_chain(sections, start, end)

    # 概况优先级：hit > sections任意一条 > extras
    overview = _pick_overview(hit, sections, extras)

    if overview:
        out["工程概述"] = overview
        short = overview[:80] + ("..." if len(overview) > 80 else "")
        print(f"工程概述：{short}")
    if "落网分裂导线数量" in extras and extras["落网分裂导线数量"] is not None:
        out["落网分裂导线数量"] = extras["落网分裂导线数量"]
        out["同时展放的分裂导线数量"] = out["落网分裂导线数量"]

    # 命不中也允许只回填概况/分裂数
    if not hit:
        return out or {}

    # 命中后回填四个字段
    line_start = hit.get("开始")
    line_end   = hit.get("结束")

    start_num = _digits(line_start)
    end_num   = _digits(line_end)
    tower_cnt = (end_num - start_num + 1) if (start_num is not None and end_num is not None) else None

    out.update(
        {
            "放线段起始桩号": line_start,
            "放线段终止桩号": line_end,
            "放线段总长度": _as_km(hit.get("长度")),
            "放线段含铁塔数量": tower_cnt,
        }
    )

    # 清理空值
    return {k: v for k, v in out.items() if v not in (None, "", [], {})}
