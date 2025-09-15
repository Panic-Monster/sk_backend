# -*- coding: utf-8 -*-
from __future__ import annotations
import re
from datetime import datetime
from typing import Dict, List

FINAL_FIELDS = [
    "施工项目经理姓名",
    "施工项目总工姓名",
    "施工项目安全员姓名",
    "施工项目技术员姓名",
    "施工项目协调员姓名",
    "施工项目材料员姓名",
]

def _canon_proj_name(name: str) -> str:
    if not name: return ""
    s = re.sub(r"\s+", "", name)
    # 可按需做更强归一：去“工程”尾缀、统一“输电线路工程”等
    s = s.replace("输电线路工程", "输电线路").replace("输变电工程", "输变电工程")
    return s

def _parse_date(d: str) -> datetime | None:
    if not d: return None
    m = re.match(r"(\d{4})年(\d{1,2})月(\d{1,2})日", d)
    if not m: return None
    y, mo, da = map(int, m.groups())
    return datetime(y, mo, da)

def merge_base_and_changes(base: Dict[str, str], changes: List[Dict[str, str]]) -> Dict[str, str]:
    """
    base：来自“项目部成立文件”插件的结果（六个字段都尽量齐全）
    changes：来自“变更文件”插件的若干结果（只填发生变更的字段，外带 _工程名称/_文号/_发文日期）
    规则：按日期升序（无日期再按文号中的序号）依次覆盖，非空覆盖。
    """
    merged = {k: base.get(k, "") for k in FINAL_FIELDS}
    # 排序
    def order_key(x):
        d = _parse_date(x.get("_发文日期", ""))
        if d: return (0, d)
        # 无日期则按文号内数字
        m = re.search(r"〔\s*\d{4}\s*〕\s*(\d{1,4})\s*号", x.get("_文号", ""))
        n = int(m.group(1)) if m else 99999
        return (1, n)

    for delta in sorted(changes, key=order_key):
        for k in FINAL_FIELDS:
            v = (delta.get(k) or "").strip()
            if v:  # 仅非空覆盖
                merged[k] = v
    return merged

def same_project(a_name: str, b_name: str) -> bool:
    return _canon_proj_name(a_name) == _canon_proj_name(b_name)
