# -*- coding: utf-8 -*-
from __future__ import annotations

import logging
from typing import Dict, Any
from app.extensions.registry_plugin import register_plugin, MatchResult, resolve_local_docx_path
from app.utils.content_matcher import match_score_v2
from app.extensions.tielu.tie_lu_extract_design_spec_v5 import extract as extract_design_spec, PARAMS as SPEC_PARAMS
from app.utils.unit_normalization import merge_context

logger=logging.getLogger(__name__)

NAME_PATS = [
    r".*(施工图).*?(?:总)?说明(?:书)?(?:\.\w+)?",   # 施工图…设计说明(书)
    r".*(?:线路)?设计(?:总)?说明(?:书)?",            # 线路设计说明书 / 设计说明书
    r".*施工方案.*?(?:\.\w+)?",                     # 施工方案
]

INCLUDE = []
EXCLUDE = [r"(?:可研|初步设计|投标|招标|项目部成立|成立项目部|应急预案|变更通知)"]

def _match(file_info, _ctx):
    score, reason = match_score_v2(
        file_info,
        include=INCLUDE,
        exclude=EXCLUDE,
        name_patterns=NAME_PATS,
        blacklist_names=[],
        blacklist_content=[],
        struct_patterns=None,
        struct_cap_total=0,
        max_chars=8000,
        name_weight=0.9,
        content_weight=0.1,
        struct_weight=0.0,
        neg_penalty=0
    )
    return MatchResult(score=score, reason=reason)

@register_plugin("tie_lu_design_spec_v2", provides=list(SPEC_PARAMS), match=_match)
def run_design_spec_v2(file_info: dict, _ctx: dict) -> Dict[str, Any]:
    path = resolve_local_docx_path(file_info)
    if not path:
        return {}

    res = extract_design_spec(path)

    # 上下文参数合并
    # merge_context(res, _ctx, logger, prefix="施工设计总说明书")

    return res
