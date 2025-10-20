# -*- coding: utf-8 -*-
"""
emergency_team_v7 插件
- 匹配：白名单 + 黑名单 + 正文信号，降低“现场勘察记录”误命中概率
- 运行：调用 extract_emergency_team_v7.extract_from_docx()，并把结果映射成模板字段
"""
from __future__ import annotations
from typing import Dict, Any, Iterable

from app.extensions.registry_plugin import (
    register_plugin, MatchResult, resolve_local_docx_path
)
from app.extensions.tielu.tie_lu_extract_emergency_team_v8 import extract_from_docx
from app.utils.content_matcher import match_score_v2

# ===== 可调参数 =========================================
MAX_MEMBERS = 10  # 应急小组成员数量

# 插件处理的基础字段
PROVIDES = {
    "应急小组组长姓名", "应急小组组长联系电话",
    "应急小组副组长姓名", "应急小组副组长联系电话",
    *{f"应急小组组员{i}姓名" for i in range(1, MAX_MEMBERS + 1)},
    *{f"应急小组组员{i}联系电话" for i in range(1, MAX_MEMBERS + 1)},
    "医院名称", "医院电话",
    "应急车辆车牌", "应急司机姓名", "应急司机联系电话",
}
# ==========================================================================

# 1、默认包含的内容
INCLUDE = []
# 2、默认排除的内容
EXCLUDE = []
# 3、文件名称匹配（最关键）
NAME_PATS = [
    r"(现场)?\s*应急(处置|处理|管理|预案|方案)?",
    r"(事故|抢险|救援).{0,8}(应急|方案|预案)",
    r"应急(小组|组织|通讯录|联络|领导小组)",
]

# 3、黑名单    # 反向排
BL_NAME = [r"(勘察记录|勘察|踏勘|记录模板|现场勘查|现场勘测|现场记录)"]
# 4、黑名单内容 # 反向排
BL_CONT = []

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

def _first_hit(dicts: Iterable[Dict[str, Any]], *keys: str) -> Any:
    """在多个 dict 中按优先顺序返回第一个非空值。"""
    for d in dicts:
        if not d:
            continue
        for k in keys:
            v = d.get(k)
            if v not in (None, "", [], {}):
                return v
    return None

# 注册现场应急处置方案插件
@register_plugin("tie_lu_emergency_team_v7", provides=list(PROVIDES), match=_match)
def run_emergency_team(file_info: dict, _ctx: dict) -> Dict[str, Any]:
    """
    调用你的解析器并映射到模板字段。
    解析器返回结构约定：
      {
        "mapping": { "组长": "...", "副组长": "...", "组员1": "...", ... },
        "phones":  { "组长联系电话": "...", "副组长联系电话": "...", "组员1联系电话": "...", ... },
        "extra":   { 可选: "医院名称": "...", "医院电话": "...", ... }
      }
    """
    path = resolve_local_docx_path(file_info)
    if not path:
        return {}

    data = extract_from_docx(path, vice_mode="drop_rest", max_members=MAX_MEMBERS) or {}
    mapping: Dict[str, Any] = data.get("mapping") or {}
    phones:  Dict[str, Any] = data.get("phones") or {}
    extras:   Dict[str, Any] = data.get("extras") or {}

    out: Dict[str, Any] = {}

    # 组长 / 副组长
    out["应急小组组长姓名"]     = _first_hit([mapping, extras], "组长", "组长姓名")
    out["应急小组组长联系电话"] = _first_hit([phones, mapping, extras], "组长联系电话", "组长电话", "组长联系方式")

    out["应急小组副组长1姓名"]     = _first_hit([mapping, extras], "副组长1", "副组长1姓名")
    out["应急小组副组长1联系电话"] = _first_hit([phones, mapping, extras], "副组长1联系电话", "副组长1电话", "副组长1联系方式")

    out["应急小组副组长2姓名"] = _first_hit([mapping, extras], "副组长2", "副组长2姓名")
    out["应急小组副组长2联系电话"] = _first_hit([phones, mapping, extras], "副组长2联系电话", "副组长2电话", "副组长2联系方式")

    # 组员 1..N
    for i in range(1, MAX_MEMBERS + 1):
        out[f"应急小组组员{i}姓名"]     = _first_hit([mapping, extras], f"组员{i}", f"成员{i}", f"队员{i}")
        out[f"应急小组组员{i}联系电话"] = _first_hit([phones,  mapping, extras], f"组员{i}联系电话", f"成员{i}联系电话", f"队员{i}联系电话")

    # 医院 / 车辆 / 司机
    out["医院名称"]          = _first_hit([mapping, phones, extras], "医院名称", "就近医院", "附近医院", "医院")
    out["医院电话"]          = _first_hit([phones,  mapping, extras], "医院电话", "医院联系电话", "急救电话", "120电话")
    out["应急车辆车牌"]      = _first_hit([mapping, phones, extras], "应急车辆车牌", "车辆车牌", "车牌号", "应急车辆")
    out["应急司机姓名"]      = _first_hit([mapping, phones, extras], "应急司机姓名", "司机姓名", "驾驶员")
    out["应急司机联系电话"]   = _first_hit([phones,  mapping, extras], "应急司机联系电话", "司机联系电话", "驾驶员电话", "司机电话")

    return out
