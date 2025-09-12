# -*- coding: utf-8 -*-
from __future__ import annotations

import logging
from typing import Dict, Any

from app.extensions.registry_plugin import register_plugin, MatchResult, resolve_local_docx_path
from app.extensions.shudianxian.shu_dian_extract_site_survey_rules_v7 import extract as extract_powerline, PARAMS as SS_PARAMS
from app.utils.content_matcher import match_score_v2
from app.utils.kancha_docx2html_v3 import docx2html_plugin
import re

# 1、默认包含的内容
INCLUDE = [
    r"现场勘察记录",
    r"(作业项目|作业地点)[:：]",
]
# 2、默认排除的内容
EXCLUDE = []
# 3、文件名称匹配（最关键）
NAME_PATS = [r"(现场勘察记录|现场勘察|现场勘查|勘察记录|现场踏勘)"]
# 3、黑名单    # 反向排
BL_NAME = []
# 4、黑名单内容 # 反向排
BL_CONT = []

# 现场勘察记录插件，基于规则引擎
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
        max_chars=8000, name_weight=0.9, content_weight=0.1, struct_weight=0.0,
        neg_penalty=0
    )
    return MatchResult(score=score, reason=reason)

# 注册现场勘察记录插件
@register_plugin("site_survey_v6", provides=list(SS_PARAMS), match=_match)
def run_site_survey(file_info: dict, _ctx: dict) -> Dict[str, Any]:
    # 已经是相对路径
    path = resolve_local_docx_path(file_info)
    if not path:
        return {}
    # 1) 规则提取
    data = extract_powerline(path)
    # 2) 生成 HTML（图片写入 app/static/images/现场勘察记录）
    try:
        html = docx2html_plugin(path)
        # ——移除 <title>…</title> 标签
        if isinstance(html, bytes):
            html = html.decode('utf-8', errors='ignore')
        html = re.sub(r'(?is)<title\b[^>]*>.*?</title>', '', html)
        # 3) 合并输出
        # 单位归一
        # print(f"现场勘察记录:{html}")
        data["现场勘察记录"] = html
    except Exception as e:
        logging.error(f"文档转换错误: {str(e)}")
    return data
