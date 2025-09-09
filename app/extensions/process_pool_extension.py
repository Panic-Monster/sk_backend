# app/extensions/process_pool_extension.py
from __future__ import annotations

import json
from typing import Optional, Mapping, Any, List, Dict
from threading import Lock
from flask import current_app, has_app_context, Flask
from app.utils.requestUtil import request_model

# -----------------------
# 运行时轻量状态（懒初始化）
# -----------------------
_process_lock: Optional[Lock] = None
_counter: int = -1
# 兼容：若别处显式绑定过 app.config，则优先用它
_bound_config: Optional[Mapping[str, Any]] = None

def _ensure_lock() -> Lock:
    global _process_lock
    if _process_lock is None:
        _process_lock = Lock()
    return _process_lock

def _cfg() -> Mapping[str, Any]:
    """
    获取配置映射：
    1) 若显式绑定过 _bound_config → 用它（几乎等同于 init_worker 行为）；
    2) 处于 Flask 上下文 → 用 current_app.config；
    3) 兜底：从环境变量解析（支持 BIGMODEL_SERVICES / REQUEST_TIMEOUT）。
    """
    if _bound_config is not None:
        return _bound_config
    if has_app_context():
        return current_app.config
    # —— 无 app 上下文的兜底（脚本/单测等）——
    import os
    def _get_json_env(key: str, default=None):
        raw = os.getenv(key)
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except Exception:
            return default
    return {
        "BIGMODEL_SERVICES": _get_json_env("BIGMODEL_SERVICES", []) or [],
        "REQUEST_TIMEOUT": _get_json_env("REQUEST_TIMEOUT", None),
    }

def _services_excluding(services: List[Dict[str, Any]], err_services: List[Dict[str, Any]]):
    if not services:
        _log_once("BIGMODEL_SERVICES empty; source=%s" % (
            "bound_config" if _bound_config is not None
            else "current_app.config" if has_app_context() else "env"
        ))
        return []
    if not err_services:
        return services
    bad = {s.get("url") for s in err_services}
    return [s for s in services if s.get("url") not in bad]

# 简单的一次性告警（避免刷屏）
_warned_keys = set()
def _log_once(msg: str):
    key = ("once", msg)
    if key in _warned_keys:
        return
    _warned_keys.add(key)
    print(f"[bigmodel] {msg}")

def counter_increase() -> int:
    """轮询计数 +1（线程安全，懒创建锁）。"""
    global _counter
    lk = _ensure_lock()
    with lk:
        _counter += 1
        return _counter

def loop_bigmodel_service(err_services: List[Dict[str, Any]]):
    """基于当前计数器从服务列表里挑选一个。"""
    cfg = _cfg()
    services = _services_excluding(cfg.get("BIGMODEL_SERVICES") or [], err_services)
    n = len(services)
    if n == 0:
        return None, None
    cur = _counter if _counter >= 0 else 0
    svc = services[cur % n]
    # 低噪声调试：仅在明确需要时打开
    # print(f"[bigmodel] counter={cur}, pick={json.dumps(svc, ensure_ascii=False)}")
    return svc, cur

def counter_increase_unlocked():
    global _counter
    _counter += 1
    return _counter

def next_bigmodel_service(err_services=None):
    if err_services is None:
        err_services = []
    lk = _ensure_lock()
    with lk:
        cur = counter_increase_unlocked()
        return loop_bigmodel_service(err_services)


def process_request_model(**kargs):
    """
    对外主函数：按轮询从 BIGMODEL_SERVICES 选择服务并请求。
    仅依赖 _cfg()，无需任何启动期初始化。
    """
    cfg = _cfg()
    services = (cfg.get("BIGMODEL_SERVICES") or [])[:]
    if not services:
        _log_once("BIGMODEL_SERVICES not configured; return empty string")
        return ''

    err_services = list(kargs.get('err_services', []))
    tried = 0
    while tried < len(services):
        bigmodel_service, counter = next_bigmodel_service(err_services)
        if not bigmodel_service:
            _log_once(f"no candidate after filtering; tried={tried}")
            return ''
        try:
            res = request_model(
                request_timeout=cfg.get('REQUEST_TIMEOUT'),
                **bigmodel_service,
                **{k: v for k, v in kargs.items() if k != 'err_services'}
            )
            # print(f"[bigmodel] success counter={counter}, url={bigmodel_service.get('url')}")
            return res
        except Exception as e:
            print(f"[bigmodel] error counter={counter}, url={bigmodel_service.get('url')}, err={e}")
            err_services.append(bigmodel_service)
            tried += 1
    return ''

# -----------------------
# 兼容：以下函数保留但不做“池初始化”
# -----------------------
def init_process_pool_extension(app: Flask, callback=None):
    """
    兼容旧接口：不做进程/线程池初始化。
    若你愿意显式绑定 config（可选），可调用本函数；否则完全可以不调用。
    """
    global _bound_config
    _bound_config = app.config
    # 可选：callback 仍然允许被调用，但这不是必须的
    if callable(callback):
        try:
            callback()
        except TypeError:
            pass

def init_worker(app_config, counter, lock: Lock):
    """
    兼容旧接口：允许显式绑定配置与锁，但不是必须。
    """
    global _bound_config, _process_lock
    _bound_config = app_config
    _process_lock = lock
    print("[bigmodel] init_worker: config bound (compat), counter ignored")
