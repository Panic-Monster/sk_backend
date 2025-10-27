# -*- coding: utf-8 -*-
"""
tower_detail_v6 插件
- 命中“杆塔/塔位明细表”类文档；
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
from app.extensions.shudianxian.shu_dian_extract_tower_detail_v6 import (
    parse_docx_to_towers_with_order,  # -> (towers: Dict[str, TowerRow], order: List[str])
    build_misaligned_table,  # 使用文档顺序生成错位表
    tower_key,
    TowerRow,
)
# HTML 生成器（错位表）
from app.extensions.shudianxian.shu_dian_extract_tower_detail_html_v1 import build_stagger_table_html
from app.utils.content_matcher import match_score_v2
from app.utils.unit_normalization import merge_context

logger = logging.getLogger(__name__)

# 定义接口和处理的基础字段
PROVIDES = {
    "放线段内杆塔信息一览表",
    "耐张段起始桩号",
    "耐张段终止桩号",
    "耐张段总长度",
    "跨越档档距",
}

INCLUDE = []
EXCLUDE = []
# 当前插件匹配的内容名称
NAME_PATS = [r"(杆塔|杆位|塔位)[^/\\]*明细[^/\\]*\.docx?$"]
# 黑名单
BL_NAME = [r"(应急|勘察|踏勘|方案|施工组织)"]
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


def _idx_ge(order: List[str], target: str) -> int:
    """返回文档顺序里第一个 tower_key >= target 的下标；否则最后一个。"""
    tgt = tower_key(target)
    for i, c in enumerate(order):
        if tower_key(c) >= tgt:
            return i
    return len(order) - 1


def _idx_le(order: List[str], target: str) -> int:
    """返回文档顺序里最后一个 tower_key <= target 的下标；否则 0。"""
    tgt = tower_key(target)
    cand = [i for i, c in enumerate(order) if tower_key(c) <= tgt]
    return cand[-1] if cand else 0


def _expand_range_by_J_edges_ordered(
        towers: Dict[str, TowerRow],
        order: List[str],
        start: str,
        end: str,
) -> Tuple[str, str]:
    """
    在【文档顺序】上扩展到两侧最近的 J+有角 塔位（向内贴边版）：
      - 起点：从 start 所在位置（含）开始，向“下/后”扫描，命中第一个 J+角；
      - 终点：从 end   所在位置（含）开始，向“上/前”扫描，命中第一个 J+角；
    若某侧未命中 J+角，则保持原 start/end 对应的位置不变。
    """

    if not order:
        return start, end

    # —— 优先用“文档顺序的精确索引”；找不到再用旧的数值兜底 ——
    if start in order:
        s_idx = order.index(start)
    else:
        s_idx = _idx_ge(order, start)

    if end in order:
        e_idx = order.index(end)
    else:
        e_idx = _idx_le(order, end)

    if s_idx > e_idx:  # 防御：颠倒则交换
        s_idx, e_idx = e_idx, s_idx

    # === 起点向“下”（含自身）找第一个 J+角 ===
    s_edge_idx = None
    for i in range(s_idx, len(order)):
        if _is_J_with_angle(towers.get(order[i])):
            s_edge_idx = i
            break
    if s_edge_idx is None:
        s_edge_idx = s_idx  # 没找到就不扩展

    # === 终点向“上”（含自身）找第一个 J+角 ===
    e_edge_idx = None
    for i in range(e_idx, -1, -1):
        if _is_J_with_angle(towers.get(order[i])):
            e_edge_idx = i
            break
    if e_edge_idx is None:
        e_edge_idx = e_idx  # 没找到就不扩展

    # 防御：保证有序
    if s_edge_idx > e_edge_idx:
        s_edge_idx, e_edge_idx = e_edge_idx, s_edge_idx

    return order[s_edge_idx], order[e_edge_idx]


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
@register_plugin("tower_detail_v6", provides=list(PROVIDES), match=_match)
def run_tower_detail(file_info: dict, ctx: dict) -> Dict[str, Any]:
    """
    依赖 ctx：
      - '跨越线路起始桩号'
      - '跨越线路终止桩号'
    """
    start_raw = (ctx or {}).get("跨越线路起始桩号")
    end_raw = (ctx or {}).get("跨越线路终止桩号")
    if not start_raw or not end_raw:
        return {}  # 确保“现场勘察”先执行

    print(f"杆塔明细表----跨越线路起始桩号:{start_raw},跨越线路终止桩号:{end_raw}")

    path = resolve_local_docx_path(file_info)
    if not path:
        return {}

    # 1) 全量抽取（带文档顺序）
    towers, order = parse_docx_to_towers_with_order(path)
    if not towers or not order:
        return {}

    res = {}
    pulling_start_raw = (ctx or {}).get("放线段起始桩号")
    pulling_end_raw = (ctx or {}).get("放线段终止桩号")
    if pulling_start_raw and pulling_end_raw:
        print(f"杆塔明细表----放线段起始桩号:{pulling_start_raw},放线段终止桩号:{pulling_end_raw}")
        # 2) 文档顺序上扩展边界（J + 有角）
        s_edge, e_edge = _expand_range_by_J_edges_ordered(towers, order, pulling_start_raw, pulling_end_raw)

        # 3) 生成错位表（新版实现：基于文档顺序；区间末行不跨下一档）
        table = build_misaligned_table(path, s_edge, e_edge)  # {"headers": [...], "rows": [...]}
        rows = table.get("rows") or []
        headers = table.get("headers") or ["塔号", "杆塔型式及呼高", "转角度数", "档距(m)", "交叉跨越"]

        # 4) 渲染 HTML
        html = build_stagger_table_html({"headers": headers, "rows": rows})
        res.update({"放线段内杆塔信息一览表": html})

    # 5）重新生成，计算耐张段相关数据
    s_edge, e_edge = _expand_range_by_J_edges_ordered(towers, order, start_raw, end_raw)
    table = build_misaligned_table(path, s_edge, e_edge)  # {"headers": [...], "rows": [...]}
    rows = table.get("rows") or []
    headers = table.get("headers") or ["塔号", "杆塔型式及呼高", "转角度数", "档距(m)", "交叉跨越"]

    # ==== B. “跨越档档距”：优先在 rows 里找“塔号==起始桩号”的那一行，取“档距(m)” ====
    cross_span_val: Optional[float] = None

    # 定位两列索引（更稳健，不依赖固定下标）
    def _find_col(header_names: List[str], prefer: List[str], contains_kw: str = "") -> int:
        idx = -1
        for i, h in enumerate(header_names):
            t = (str(h) or "").strip()
            if t in prefer:
                return i
            if contains_kw and contains_kw in t:
                idx = i
        return idx if idx >= 0 else 0

    col_tower = _find_col(headers, ["塔号", "塔位", "桩号"])
    col_span = _find_col(headers, ["档距(m)", "档距"], contains_kw="档距")

    for r in rows:
        if not isinstance(r, (list, tuple)):
            continue
        if len(r) <= max(col_tower, col_span):
            continue
        if (str(r[col_tower]).strip() == str(start_raw).strip()):
            raw_val = r[col_span]
            if isinstance(raw_val, (int, float)):
                cross_span_val = float(raw_val)
            else:
                m = re.search(r'(\d+(?:\.\d+)?)', str(raw_val))
                if m:
                    cross_span_val = float(m.group(1))
            break

    # ==== C. rows 未命中时的兜底：用结构化（起点塔→下一塔） ====
    if cross_span_val is None:
        s_idx = _idx_ge(order, start_raw)
        e_idx = _idx_le(order, end_raw)
        if s_idx > e_idx:
            s_idx, e_idx = e_idx, s_idx
        if s_idx < e_idx and (s_idx + 1) < len(order):
            cur = towers.get(order[s_idx])
            nxt = towers.get(order[s_idx + 1])
            tmp = _misaligned_span_for(cur, nxt)
            if isinstance(tmp, (int, float)):
                cross_span_val = float(tmp)

        # ====== D. 新增：耐张段总长度（对 rows 中“档距(m)”逐行求和） ======
    total_len = 0.0
    has_any = False
    for r in rows:
        if not isinstance(r, (list, tuple)) or len(r) <= col_span:
            continue
        v = r[col_span]
        val = None
        if isinstance(v, (int, float)):
            val = float(v)
        else:
            m = re.search(r'(\d+(?:\.\d+)?)', str(v))
            if m:
                val = float(m.group(1))
        if val is not None:
            total_len += val
            has_any = True

    total_len_out = round(total_len, 3) if has_any else ""

    res.update({
        "耐张段起始桩号": s_edge,
        "耐张段终止桩号": e_edge,
        "耐张段总长度": total_len_out,
        "跨越档档距": (round(cross_span_val, 3) if isinstance(cross_span_val, (int, float)) else ctx.get("跨越档档距")),
    })
    # 上下文参数合并,合并只能使用这个方法
    # 调整：暂先不合并，否则会将勘察表中的跨越档档距取值重新覆盖到当前杆塔明细表中的值
    # merge_context(res, ctx, logger, prefix="杆塔明细")

    return res
