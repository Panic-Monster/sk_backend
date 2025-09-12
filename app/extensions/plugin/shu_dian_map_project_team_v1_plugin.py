# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from typing import Dict, Any, Iterable

from app.extensions.registry_plugin import register_plugin, MatchResult, resolve_local_docx_path
from app.extensions.shudianxian.shu_dian_extract_map_project_team_v1 import (
    extract as extract_team_base,
    PARAMS as TEAM_PARAMS,
)
from app.extensions.shudianxian.shu_dian_extract_project_team_change_rules_v1 import extract_changes
from app.extensions.shudianxian.shu_dian_extract_project_team_merge import merge_base_and_changes, same_project
from app.utils.content_matcher import match_score_v2

# 命中“成立文件”的匹配规则
INCLUDE = [r"(?:项目部成立|成立项目部|施工项目部)", r"(?:施工经理|项目经理|总工|安全员|技术员|协调员|材料员)[：:]"]
EXCLUDE = []
NAME_PATS = [r"(项目部成立文件|成立项目部|项目部成立|成立.*施工项目部|成立通知)"]

BL_NAME, BL_CONT = [], []

# 变更文件的快速筛（用于批内二次扫描）
CHG_NAME_PATS = [r"(变更文件|变更|调整).*(通知|文件)"]
CHG_INCLUDE = [r"(?:变更|调整).*(?:项目管理人员|项目人员|项目部人员|项目管理岗位)"]

def _match(file_info, _ctx):
    score, reason = match_score_v2(
        file_info,
        include=INCLUDE,
        exclude=EXCLUDE,
        name_patterns=NAME_PATS,
        blacklist_names=BL_NAME,
        blacklist_content=BL_CONT,
        struct_patterns=None,
        struct_cap_total=6,
        max_chars=6000,
        name_weight=0.8,
        content_weight=0.2,
        struct_weight=0.0,
        neg_penalty=0
    )
    return MatchResult(score=score, reason=reason)

def _iter_ctx_files(ctx: dict) -> Iterable[dict]:
    """尽量兼容你现有上下文：常见 key 都试一遍；没有就返回空。"""
    if not isinstance(ctx, dict):
        return []
    for k in ("batch_files", "files", "all_files", "related_files", "siblings"):
        v = ctx.get(k)
        if isinstance(v, list):
            for it in v:
                if isinstance(it, dict):
                    yield it

def _looks_like_change(file_info: dict) -> bool:
    """仅用文件名/title 进行快速判定，避免无意义打开；命中则再走解析确认。"""
    name = (file_info.get("name") or file_info.get("title") or "").strip()
    if not name:
        return False
    return any(re.search(p, name) for p in CHG_NAME_PATS)

# 注册项目部成立文件插件
@register_plugin("project_team_v1", provides=list(TEAM_PARAMS), match=_match)
def run_project_team(file_info: dict, _ctx: dict) -> Dict[str, Any]:
    """
    单插件完成“成立 + 变更覆盖”的整套逻辑：
    - 外部仍只需在模板中配置这一个插件名
    - 若批内存在“变更文件”，自动合并；否则仅返回基线
    """
    # 1) 基线：成立文件
    base_path = resolve_local_docx_path(file_info)
    if not base_path:
        return {}

    base_data = extract_team_base(base_path)  # -> 含六个字段 + "_工程名称" + "项目部成立文件"(空)
    base_proj = (base_data.get("_工程名称") or "").strip()

    # 3) 在当前批次中自动寻找“变更文件”并尝试合并
    candidates = []
    for f in _iter_ctx_files(_ctx):
        # 排除自己
        if f is file_info:
            continue
        # 先用名称做一次快速筛
        if not _looks_like_change(f):
            continue
        # 解析 + 工程名校验
        p = resolve_local_docx_path(f)
        if not p:
            continue
        delta = extract_changes(p)  # 只填发生变更的字段，外带 _工程名称/_文号/_发文日期
        chg_proj = (delta.get("_工程名称") or "").strip()
        # 如果成立文件已拿到工程名，则要求一致；否则放行（后续按你上层的工程上下文再兜底）
        if base_proj and chg_proj and not same_project(base_proj, chg_proj):
            continue
        candidates.append((delta, p))

    # 4) 覆盖合并（按日期/文号序排序在 merge 内部完成）
    if candidates:
        changes_only = [d for d, _ in candidates]
        merged_fields = merge_base_and_changes(base_data, changes_only)  # -> 最终六个字段
        # 把合并结果写回（只六个指标键）
        for k, v in merged_fields.items():
            base_data[k] = v

    # 5) 返回（包含：六个目标字段 + "项目部成立文件"）
    #    若你不希望返回 "_工程名称"，可以在 PARAMS 不包含它，或此处 pop 掉
    return base_data
