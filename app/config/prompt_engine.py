# -*- coding: utf-8 -*-
from __future__ import annotations
import re
from typing import Any, Dict, List, Mapping
from .design_spec_prompts import PROMPTS, schema_context

# —— 轻量 JSONPath —— #
def jsonpath_get(data: Any, path: str):
    if not path or not isinstance(data, (dict, list)): return None
    if not path.startswith("$."): return None
    cur = data
    tokens = re.findall(r"\.([A-Za-z0-9_]+)|\[(\d+)\]", path[1:])
    for key, idx in tokens:
        if key:
            if isinstance(cur, dict) and key in cur: cur = cur[key]
            else: return None
        elif idx:
            i = int(idx)
            if isinstance(cur, list) and 0 <= i < len(cur): cur = cur[i]
            else: return None
    return cur

def render_prompt(ns: str, schema_key: str, *, window: str, candidates: Mapping[str, List[str]]):
    ns_conf = PROMPTS[ns]
    sc = ns_conf["schemas"][schema_key]
    ctx = schema_context(ns, schema_key)

    tpl = sc["prompt_template"]
    cand_keys = sc.get("candidate_keys", [])
    c_blocks = []
    for ck in cand_keys:
        if candidates.get(ck):
            c_blocks.append(f"{ck}={candidates[ck]}")
    c_text = "\n".join(c_blocks) if c_blocks else "[]"

    prompt = tpl.format(
        window=window,
        cands=c_text,
        schema_json=ctx["schema_json"],
        schema_min=ctx["schema_min"],
        keys=ctx["keys"],
    )
    return ctx["system"], prompt

def apply_bindings(ns: str, schema_key: str, llm_json_obj: dict) -> dict:
    sc = PROMPTS[ns]["schemas"][schema_key]
    bindings = sc.get("bindings", {})
    out = {}
    for field_name, jpath in bindings.items():
        v = jsonpath_get(llm_json_obj, jpath)
        if v is None:
            out[field_name] = ""
        elif isinstance(v, list):
            out[field_name] = "、".join(str(x) for x in v if str(x).strip())
        else:
            out[field_name] = str(v)
    return out


# ================== 对比：表证优先 + 规则候选 + LLM 结果 ================== #
# 归一化处理
# ===== 在 prompt_engine.py 里替换/补充 =====
_SPLIT_PREFIX = re.compile(r"^\s*\d+\s*[x×X]\s*")  # 2x / 6× 等
def _base_model(s: str) -> str:
    if not isinstance(s, str):
        return ""
    # 统一破折号/连字符
    s = s.replace("—", "-").replace("－", "-").replace("–", "-")
    # 去掉分裂数前缀
    s = _SPLIT_PREFIX.sub("", s.strip())
    # 统一 “ - ” 间距
    s = re.sub(r"\s*-\s*", "-", s)
    return s

def _norm_key(s: str) -> str:
    """用于比较/计分的key：去分裂数、统一横线、去空白和横线、lower"""
    s = _base_model(s)
    return re.sub(r"[\s\-]", "", s).lower()


def _table_support_count(tables: List[List[List[str]]], model: str) -> int:
    """统计某型号在表格中出现的单元格次数（粗匹配，去空格/连字符）"""
    if not model: return 0
    key = _norm_key(model)
    cnt = 0
    for grid in tables or []:
        for row in grid or []:
            for cell in row or []:
                if cell and key in _norm_key(cell):
                    cnt += 1
    return cnt

def _uniq_keep_order(items: List[str]) -> List[str]:
    seen=set(); out=[]
    for x in items:
        k=_norm_key(x)
        if k and k not in seen:
            seen.add(k); out.append(x.strip())
    return out


# ==== 通用：按 schema.coerce 纠偏 + 合并 + 绑定（无全局默认） ====
import json, re
from typing import Any, Dict, List

# 机构名清洗用的小工具（orgs_v1 用得到）
_ORG_LIKE = re.compile(r"(公司|集团|设计院|研究院|监理|咨询|送变电|供电|电力|工程|局|院|所|中心)")
_TBD = re.compile(r"(招标|另行|统筹|暂|待).{0,4}确定")
_SPLIT = re.compile(r"[、，,；;／/和与及]+")

def _ensure_list(v: Any) -> List[str]:
    if v is None: return []
    if isinstance(v, str):
        parts = [x.strip() for x in _SPLIT.split(v) if x.strip()]
        return parts or ([v.strip()] if v.strip() else [])
    if isinstance(v, list):
        out=[]
        for it in v:
            if isinstance(it, str):
                out.extend(_ensure_list(it))
            elif isinstance(it, dict):
                out.extend(_ensure_list(it.get("name") or it.get("value") or ""))
        return out
    return []

def _norm_org_names(items: List[str], prefer_real=True) -> List[str]:
    out, seen = [], set()
    for p in items:
        p = (p or "").strip()
        if not p:
            continue
        if _TBD.search(p):
            val = "待定"
        else:
            if not _ORG_LIKE.search(p):  # 丢掉叙述性短语
                continue
            val = re.sub(r"\s+", "", p)
        k = val.lower()
        if k not in seen:
            seen.add(k); out.append(val)
    if not out:
        return []
    if prefer_real:
        real = [x for x in out if x not in ("待定","暂定")]
        return real or out
    return out

# 策略注册表（以后要扩展数值/日期等，新增函数与映射即可）
NORMALIZERS = {
    "org_name": _norm_org_names,
}

def _canonical_keys_from_bindings(bindings: Dict[str, str]) -> List[str]:
    keys=[]
    for jpath in (bindings or {}).values():
        if isinstance(jpath, str) and jpath.startswith("$.") and "[" not in jpath:
            k = jpath[2:].split(".",1)[0].strip()
            if k and k not in keys:
                keys.append(k)
    return keys

def _try_parse_json_like(s: str) -> Any:
    s = s.strip()
    try:
        return json.loads(s)
    except Exception:
        m = re.search(r"\{.*\}", s, flags=re.S)
        if m:
            try: return json.loads(m.group(0))
            except Exception: return {}
        return {}

def coerce_json_to_canonical(ns: str, schema_key: str, llm_json_obj: Any) -> Dict[str, List[str]]:
    """
    仅按 schema.coerce 的配置做纠偏：
      - 没有 coerce.aliases 就只用 canonical key（不会猜测别名）
      - normalize 指定字段清洗策略名（未指定则不清洗）
    返回：{canonical_key: list[str]}
    """
    sc = PROMPTS[ns]["schemas"][schema_key]
    bindings = sc.get("bindings", {})
    canonical = _canonical_keys_from_bindings(bindings)

    cfg = sc.get("coerce") or {}
    aliases: Dict[str, List[str]] = cfg.get("aliases") or {k:[k] for k in canonical}
    normalize: Dict[str, str] = cfg.get("normalize") or {}
    prefer_real = bool(cfg.get("prefer_real", True))

    data = llm_json_obj
    if isinstance(data, str):
        data = _try_parse_json_like(data)
    if not isinstance(data, dict):
        data = {}

    # 一层常见包装拉平
    flat = dict(data)
    for wk in ("data","result","output","response"):
        if isinstance(data.get(wk), dict):
            flat.update(data[wk])

    # 抽取 -> 规整 list[str] -> 清洗
    out: Dict[str, List[str]] = {k: [] for k in canonical}
    for k in canonical:
        vals=[]
        for name in aliases.get(k, [k]):
            if name in flat:
                vals.extend(_ensure_list(flat[name]))
        strat = normalize.get(k)
        if strat:
            fn = NORMALIZERS.get(strat)
            out[k] = fn(vals, prefer_real=prefer_real) if fn else vals
        else:
            out[k] = vals

        # 去重保序
        seen=set(); uniq=[]
        for x in out[k]:
            kk=(x or "").lower()
            if kk in seen or not kk: continue
            seen.add(kk); uniq.append(x)
        out[k]=uniq
    return out

def bind_canonical_after_merge(ns: str, schema_key: str, *llm_json_objs: Any) -> Dict[str, str]:
    """
    多模型结果合并（并集去重） -> 交给既有 apply_bindings（数组会被“、”拼接）
    """
    sc = PROMPTS[ns]["schemas"][schema_key]
    canonical = _canonical_keys_from_bindings(sc.get("bindings", {}))
    merged = {k: [] for k in canonical}

    for obj in llm_json_objs:
        co = coerce_json_to_canonical(ns, schema_key, obj)
        for k,v in co.items():
            merged[k].extend(v)

    for k,v in merged.items():
        seen=set(); uniq=[]
        for x in v:
            kk=(x or "").lower()
            if kk in seen or not kk: continue
            seen.add(kk); uniq.append(x)
        merged[k]=uniq

    return apply_bindings(ns, schema_key, merged)


def reconcile_models(
    *,
    tables: List[List[List[str]]],
    regex_candidates: Mapping[str, List[str]],
    llm_obj: Dict[str, Any],
    prefer_table: bool = True,
    prefer_ground_metal: bool = True,
    allow_optical_as_ground: bool = False,  # 默认不允许 OPGW/ADSS 作为地线
    cable_limit: int = 2
) -> Dict[str, str]:
    """
    返回：{"导线型号","导线型号_全部","地线型号","光缆1型号","光缆2型号"}（缺省为空串）
    策略：
      - 导线：表证分数优先；无表证退 LLM main / 先出现者；
      - 地线：金属优先（JLB/JL/语义“铝包钢绞线”），默认不把 OPGW/ADSS 当地线；
      - 光缆：合并全部候选，按表分降序取前 N（N=2），无表证则按出现顺序。
    """
    out = {"导线型号":"", "导线型号_全部":"", "地线型号":"", "光缆1型号":"", "光缆2型号":""}

    def is_conductor_like(s: str) -> bool:
        return bool(re.search(r"JL\s*\d+\s*/\s*G", s, re.I))

    # —— 汇总候选 —— #
    cond_all = []
    cond_all += (llm_obj.get("conductor_all") or [])
    if llm_obj.get("conductor_main"): cond_all = [llm_obj["conductor_main"]] + cond_all
    cond_all += (regex_candidates.get("conductor_candidates") or [])
    cond_all = _uniq_keep_order([str(x).strip() for x in cond_all if str(x).strip()])

    ground_all = []
    if llm_obj.get("ground_all"): ground_all += llm_obj["ground_all"]
    if llm_obj.get("ground_main"): ground_all = [llm_obj["ground_main"]] + ground_all
    ground_all += (regex_candidates.get("ground_candidates") or [])
    ground_all = _uniq_keep_order([str(x).strip() for x in ground_all if str(x).strip()])

    ground_all = [g for g in ground_all if not is_conductor_like(g)]

    cable_all = []
    cable_all += (llm_obj.get("cables") or [])
    cable_all += (regex_candidates.get("cable_candidates") or [])
    cable_all = _uniq_keep_order([str(x).strip() for x in cable_all if str(x).strip()])

    # —— 打分器（表证优先）—— #
    def pick_best(cands: List[str]) -> str:
        if not cands: return ""
        scored = [(_table_support_count(tables, m), i, m) for i, m in enumerate(cands)]
        scored.sort(key=lambda x: (-x[0], x[1]))
        top = scored[0]
        if prefer_table and top[0] <= 0:
            return ""
        return top[2]

    # —— 导线 —— #
    cond_pick = pick_best(cond_all)
    if not cond_pick and cond_all:
        cond_pick = llm_obj.get("conductor_main") or cond_all[0]
    out["导线型号"] = cond_pick or ""
    if cond_all:
        out["导线型号_全部"] = "、".join(cond_all)

    # —— 地线：金属优先；默认不把 OPGW/ADSS 当地线 —— #

    def is_metal_gw(s: str) -> bool:
        # 金属前缀：JLB/JL/…（实际由 extract 侧可配置），这里保底判断
        return bool(re.search(r"\bJL[B]?[0-9A-Z]*-?\d", s, re.I)) or bool(re.search(r"铝包钢绞线", s, re.I))

    metal = [x for x in ground_all if is_metal_gw(x)]
    nonmetal = [x for x in ground_all if not is_metal_gw(x)]  # 多为 OPGW/ADSS

    chosen = ""
    if prefer_ground_metal:
        if metal:
            chosen = pick_best(metal) or metal[0]
        else:
            if allow_optical_as_ground and nonmetal:
                chosen = pick_best(nonmetal) or nonmetal[0]
            else:
                chosen = ""  # 两根光缆场景：地线留空
    else:
        chosen = pick_best(ground_all) or (ground_all[0] if ground_all else "")
    out["地线型号"] = chosen or ""

    # —— 光缆：按表分优先取前 N —— #
    if cable_all:
        scored = [(_table_support_count(tables, m), i, m) for i, m in enumerate(cable_all)]
        scored.sort(key=lambda x: (-x[0], x[1]))
        picked = [m for _,_,m in scored if not prefer_table or _table_support_count(tables, m) > 0]
        if not picked: picked = [m for _,_,m in scored]  # 无表证也取
        picked = _uniq_keep_order(picked)[:max(1, int(cable_limit))]
        if len(picked) >= 1: out["光缆1型号"] = picked[0]
        if len(picked) >= 2: out["光缆2型号"] = picked[1]

    return out


