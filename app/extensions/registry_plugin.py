# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os, re, tempfile, logging, importlib, pkgutil
from dataclasses import dataclass
from typing import Callable, Dict, Any, List, Optional, Tuple

logger = logging.getLogger(__name__)

@dataclass
class MatchResult:
    score: float
    reason: str = ""

@dataclass
class DocPlugin:
    id: str
    provides: set[str]
    match: Callable[[dict, dict], MatchResult | None]   # (file_info, ctx)
    run:   Callable[[dict, dict], Dict[str, Any]]       # (file_info, ctx)

# 全局注册表
REGISTRY: Dict[str, DocPlugin] = {}

# 插件注册
def register_plugin(id: str, provides: List[str],
                    match: Callable[[dict, dict], MatchResult | None]):
    """
    用装饰器注册插件：
      @register_plugin("site_survey_v6", provides=[...], match=_match)
      def run(file_info, ctx): ...
    """
    def _decorator(run_fn: Callable[[dict, dict], Dict[str, Any]]):
        REGISTRY[id] = DocPlugin(id=id, provides=set(provides),
                                 match=match, run=run_fn)
        logger.info(f"[registry] registered plugin: {id}, provides={len(provides)}")
        return run_fn
    return _decorator

def detect_and_run_plugins(file_infos: List[dict],
                           target_keys: set[str],
                           binding: Optional[Dict[str, dict]] = None,
                           ctx: Optional[dict] = None,
                           threshold: float = 0.7) -> Dict[str, Any]:
    """
    binding: {参数名 -> {"plugin":"site_survey_v6", "args":{...}}}
    ctx:     传给插件的上下文，如 {"scene":"跨输电线"}
    """

    ctx = ctx or {}
    binding = binding or {}
    out: Dict[str, Any] = {}

    if not REGISTRY:
        logger.warning("[registry] REGISTRY is empty. Did you call load_plugins(...) ?")

    bound_ids = {b["plugin"] for b in binding.values() if isinstance(b, dict) and b.get("plugin")}

    for fi in (file_infos or []):

        logger.info(f"[doc_plugin] file={fi.get('name')} "
                    f"=> {[(p.id, (p.match(fi, ctx) or MatchResult(0, '')).score) for p in REGISTRY.values()]}")

        # 只考虑能产出目标 key 的插件
        candidates = [p for p in REGISTRY.values() if p.provides & target_keys]
        if bound_ids:
            candidates = [p for p in candidates if p.id in bound_ids]

        best_score, best_p = 0.0, None
        for p in candidates:
            try:
                mr = p.match(fi, ctx) or MatchResult(0.0)
                if mr.score > best_score:
                    best_score, best_p = mr.score, p
            except Exception as e:
                logger.exception(f"[plugin.match] {p.id} error: {e}")

        if best_p and best_score >= threshold:
            try:
                data = best_p.run(fi, ctx) or {}
                for k, v in data.items():
                    if k in target_keys and v not in (None, "", [], {}):
                        bind = binding.get(k)
                        if bind and bind.get("plugin") != best_p.id:
                            continue
                        out[k] = v
            except Exception as e:
                logger.exception(f"[plugin.run] {best_p.id} error: {e}")
    print(f"返回的数据1：{json.dumps(out, ensure_ascii=False)}")
    return out



def detect_and_run_plugins_v2(file_infos, target_keys, binding=None, ctx=None, threshold=0.7):
    ctx = ctx or {}
    binding = binding or {}
    out = {}
    key_best_score = {}           # ← 新增：每个参数的最好分
    match_cache = {}              # ← 建议：避免重复 match

    bound_ids = {b["plugin"] for b in binding.values() if isinstance(b, dict) and b.get("plugin")}

    # 先筛候选插件（只考虑能产出目标 key 的）
    candidates = [p for p in REGISTRY.values() if p.provides & target_keys]
    if bound_ids:
        candidates = [p for p in candidates if p.id in bound_ids]

    for fi in (file_infos or []):
        best_score, best_p = 0.0, None
        cand_scores = []
        # 仅对候选插件打分（并缓存）
        for p in candidates:
            ck = (id(fi), p.id)
            mr = match_cache.get(ck)
            if mr is None:
                try:
                    mr = p.match(fi, ctx) or MatchResult(0.0, "")
                    match_cache[ck] = mr
                except Exception as e:
                    logger.exception(f"[plugin.match] {p.id} error: {e}")
                    continue
            cand_scores.append((p.id, mr.score))
            if mr.score > best_score:
                best_score, best_p = mr.score, p

        logger.info(f"[doc_plugin] file={fi.get('name')} => {cand_scores}")

        if best_p and best_score >= threshold:
            try:
                # 确保ctx.batch_files存在且为数组
                if 'batch_files' in ctx:
                    # 从fi中获取文件标识信息
                    file_id = fi.get('id')

                    # 在batch_files数组中查找匹配的文件条目并更新
                    for i, file_entry in enumerate(ctx['batch_files']):
                        # 使用id或name进行匹配
                        if file_id and file_entry.get('id') == file_id:
                            # 更新匹配的文件条目
                            file_entry['plugin'] = best_p.id
                            # 显式更新ctx.batch_files中的条目，确保引用正确
                            ctx['batch_files'][i] = file_entry
                            break

                data = best_p.run(fi, ctx) or {}
                for k, v in (data.items() if data else []):
                    if k not in target_keys:
                        continue
                    if v in (None, "", [], {}):
                        continue
                    # 绑定到特定插件的 key 要求来源一致
                    bind = binding.get(k)
                    if bind and bind.get("plugin") != best_p.id:
                        continue
                    # ← 关键：只用更高分覆盖
                    prev = key_best_score.get(k, -1.0)
                    if best_score >= prev:
                        out[k] = v
                        key_best_score[k] = best_score

                # 可选：目标 key 都已就绪则提前结束
                if set(out.keys()) >= set(target_keys):
                    break

            except Exception as e:
                logger.exception(f"[plugin.run] {best_p.id} error: {e}")

    print(f"返回的数据：{json.dumps(out, ensure_ascii=False)}")
    return out



def resolve_local_docx_path(file_info: dict) -> Optional[str]:
    """优先用 file_info['local_path']；否则把 rawBytes 落临时 .docx 并返回路径。"""
    p = file_info.get("url")
    if isinstance(p, str) and os.path.exists(p):
        return p
    content_bytes = (file_info.get("rawBytes")
                     or file_info.get("bytes")
                     or file_info.get("fileBytes"))
    if content_bytes:
        if not isinstance(content_bytes, (bytes, bytearray)):
            # 可能是 BytesIO
            content_bytes = content_bytes.getvalue()
        fd, tmp = tempfile.mkstemp(suffix=".docx")
        with os.fdopen(fd, "wb") as f:
            f.write(content_bytes)
        return tmp
    return None

# ---------- 自动加载插件 ----------
def load_plugins(package: str = "app.extensions.plugin"):
    """
    自动 import 指定包下所有 *_plugin.py 模块，触发 @register_plugin
    你的插件目录：app/extensions/plugin/
    """
    try:
        pkg = importlib.import_module(package)
    except Exception as e:
        logger.error(f"[load_plugins] import base package failed: {package} -> {e}")
        return

    loaded = 0
    for _, modname, _ in pkgutil.walk_packages(pkg.__path__, pkg.__name__ + "."):
        if modname.endswith("_plugin"):
            try:
                importlib.import_module(modname)
                loaded += 1
            except Exception as e:
                logger.exception(f"[load_plugins] failed to import {modname}: {e}")
    logger.info(f"[load_plugins] loaded {loaded} plugin modules from {package}")
