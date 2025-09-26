# -*- coding: utf-8 -*-
"""
tower_detail_v6 插件
- 命中“铁塔组立施工方案”类文档；
- 先按【文档出现顺序】提取全量杆塔（结构化 + 顺序列表）；
- 根据 ctx 的“跨越线路起始/终止桩号”，在文档顺序上做边界扩展：
  起点向上找 / 终点向下找，直到“型号含 J 且有转角”的塔位；
- 用新版 build_misaligned_table（走文档顺序）产出错位表，再渲染 HTML。

返回字段：
  - 放线段内杆塔信息一览表     : HTML 字符串
  - 耐张段起始桩号             : 扩展后的起点塔位
  - 耐张段终止桩号             : 扩展后的终点塔位
  - 跨越档档距                 : 本次范围内的塔位数量（行数）
"""
from __future__ import annotations

import logging
import re
from typing import Dict, Any, Optional, Tuple, List
from app.extensions.registry_plugin import (register_plugin, MatchResult, resolve_local_docx_path)

# === 结构化抽取与工具（v6：支持“文档顺序”） ===
from app.extensions.gaosu.gao_su_extract_tower_design_v6 import (
    parse_docx_to_towers_with_order,   # -> (towers: Dict[str, TowerRow], order: List[str])
    build_extracted_table,            # 使用文档顺序生成表
    TowerRow,
    parse_docx_to_tower_structures_with_order,
    build_extracted_structure_table,
    TowerStructureRow
)
# HTML 生成器（错位表）
from app.utils.content_matcher import match_score_v2
from app.utils.unit_normalization import merge_context

logger=logging.getLogger(__name__)

# 定义接口和处理的基础字段
PROVIDES = {
    "起始杆塔图纸型号",
    "终止杆塔图纸型号",

    "跨越高速起始桩桩型",
    "跨越高速终止桩桩型",
    "跨越高速起始桩呼高",
    "跨越高速终止桩呼高",
    "跨越高速起始桩全高",
    "跨越高速终止桩全高",
    "跨越高速起始桩地线横担宽度",
    "跨越高速终止桩地线横担宽度",
    "跨越高速起始桩导线横担宽度",
    "跨越高速终止桩导线横担宽度",
}

INCLUDE = []
EXCLUDE = []
# 当前插件匹配的内容名称
NAME_PATS = [r"(组塔|组立|杆塔组立|塔组立).{0,4}(施工)?方案"]
# 黑名单
BL_NAME = [r"(应急|勘察|踏勘|施工组织)"]
# 内名单内容
BL_CONT = []
STRUCT = {}

def _match(file_info, ctx):
    score, reason = match_score_v2(
        file_info,
        include=INCLUDE, exclude=EXCLUDE,
        name_patterns=NAME_PATS,
        blacklist_names=BL_NAME, blacklist_content=BL_CONT,
        struct_patterns=STRUCT, struct_cap_total=8,
        max_chars=(ctx or {}).get("max_chars", 8000),
        name_weight=1,
        content_weight=0,
        struct_weight=0,
        neg_penalty=0
    )
    return MatchResult(score=score, reason=reason)



# ---------- 辅助：文档顺序下的边界扩展 ----------
def _is_J_with_angle(t: Optional[TowerRow]) -> bool:
    if not t:
        return False
    return ("J" in (t.model_base or "")) and bool((t.angle_text or "").strip())

def _misaligned_span_for(cur: Optional[TowerRow], nxt: Optional[TowerRow]) -> Optional[float]:
    """
    与 v6 保持一致的“错位档距”定义：
      1) 当前塔第二行的单档距（span_single）
      2) 当前塔后档距（span_after）
      3) 下一塔前档距（nxt.span_before）
    """
    if not cur:
        return None
    if cur.span_single is not None:
        return cur.span_single
    if cur.span_after is not None:
        return cur.span_after
    if nxt and nxt.span_before is not None:
        return nxt.span_before
    return None

# 注册杆塔明细插件
@register_plugin("gao_su_tower_design_v6", provides=list(PROVIDES), match=_match)
def run_tower_ddesign(file_info: dict, ctx: dict) -> Dict[str, Any]:
    """
    依赖 ctx：
      - '跨越线路起始桩号'
      - '跨越线路终止桩号'
    """
    start_raw = (ctx or {}).get("跨越起始桩号")
    end_raw   = (ctx or {}).get("跨越终止桩号")
    if not start_raw or not end_raw:
        return {}  # 确保“现场勘察”先执行

    print(f"杆塔明细表----跨越起始桩号:{start_raw},跨越终止桩号:{end_raw}")

    path = resolve_local_docx_path(file_info)
    if not path:
        return {}

    # 1) 全量抽取（带文档顺序）
    towers, order = parse_docx_to_towers_with_order(path)
    if not towers or not order:
        return {}

    tower_structures, structure_order = parse_docx_to_tower_structures_with_order(path)
    if not tower_structures or not structure_order:
        return {}

    res = {
        "起始杆塔图纸型号": None,
        "终止杆塔图纸型号": None,
        "跨越高速起始桩桩型": None,
        "跨越高速终止桩桩型": None,
        "跨越高速起始桩呼高": None,
        "跨越高速终止桩呼高": None,
        "跨越高速起始桩全高": None,
        "跨越高速终止桩全高": None,
        "跨越高速起始桩地线横担宽度": None,
        "跨越高速终止桩地线横担宽度": None,
        "跨越高速起始桩导线横担宽度": None,
        "跨越高速终止桩导线横担宽度": None
    }
    
    # 为res赋值：根据塔号获取对应的杆塔信息
    if start_raw in towers:
        start_tower = towers[start_raw]

        # 提取杆塔型式，只保留'-'前面的部分
        tower_model = start_tower.tower_model
        if tower_model and '-' in tower_model:
            tower_model = tower_model.split('-')[0]
        res["起始杆塔图纸型号"] = tower_model  # 杆塔型式
        res["跨越高速起始桩桩型"] = tower_model  # 杆塔型式
        res["跨越高速起始桩呼高"] = start_tower.call_height  # 呼高
        res["跨越高速起始桩全高"] = start_tower.total_height  # 全高

        if tower_model in tower_structures:
            start_structure = tower_structures[tower_model]
            res["跨越高速起始桩地线横担宽度"] = start_structure.ground_crossarm_length
            res["跨越高速起始桩导线横担宽度"] = start_structure.conductor_crossarm_length

        
    if end_raw in towers:
        end_tower = towers[end_raw]

        # 提取杆塔型式，只保留'-'前面的部分
        tower_model = end_tower.tower_model
        if tower_model and '-' in tower_model:
            tower_model = tower_model.split('-')[0]
        res["终止杆塔图纸型号"] = tower_model  # 杆塔型式
        res["跨越高速终止桩桩型"] = tower_model  # 杆塔型式
        res["跨越高速终止桩呼高"] = end_tower.call_height  # 呼高
        res["跨越高速终止桩全高"] = end_tower.total_height  # 全高

        if tower_model in tower_structures:
            end_structure = tower_structures[tower_model]
            res["跨越高速终止桩地线横担宽度"] = end_structure.ground_crossarm_length
            res["跨越高速终止桩导线横担宽度"] = end_structure.conductor_crossarm_length
    
    # 上下文参数合并,合并只能使用这个方法
    # 调整：暂先不合并，否则会将勘察表中的跨越档档距取值重新覆盖到当前杆塔明细表中的值
    # merge_context(res, ctx, logger, prefix="杆塔明细")

    return res