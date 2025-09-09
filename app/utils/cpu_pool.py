# app/extensions/cpu_pool.py
from __future__ import annotations
import os, sys, atexit
from concurrent.futures.process import BrokenProcessPool
from typing import Iterable, Tuple, Any, Callable, Optional, List
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from multiprocessing import get_context
from functools import partial

CPU_PROCS: int = int(os.getenv("DOC_PROCS_PER_WORKER", "2"))     # 每个 Gunicorn worker 里的进程数
CPU_BACKUP_THREADS: int = max(4, CPU_PROCS)                      # 进程不可用时的降级线程池大小

def _default_mp_start() -> str:
    env = os.getenv("MP_START")
    if env:
        return env
    return "spawn" if sys.platform.startswith("win") else "fork"

_MP_START = _default_mp_start()

_POOL: Optional[ProcessPoolExecutor] = None
_TBACK: Optional[ThreadPoolExecutor] = None

def _ensure_pools():
    global _POOL, _TBACK
    if _POOL is None:
        try:
            ctx = get_context(_MP_START)
        except ValueError:
            ctx = get_context("spawn")
        _POOL = ProcessPoolExecutor(max_workers=CPU_PROCS, mp_context=ctx)
        atexit.register(lambda: _POOL.shutdown(wait=True, cancel_futures=True))
    if _TBACK is None:
        _TBACK = ThreadPoolExecutor(max_workers=CPU_BACKUP_THREADS)
        atexit.register(lambda: _TBACK.shutdown(wait=True, cancel_futures=True))
    return _POOL, _TBACK

# 顶层包装：starmap 用
def _star_call(func: Callable[..., Any], args: Tuple[Any, ...]):
    return func(*args)

def psubmit(func: Callable[..., Any], *args, **kwargs):
    pool, tback = _ensure_pools()
    try:
        fut = pool.submit(func, *args, **kwargs)
        return fut
    except (BrokenProcessPool, Exception):
        return tback.submit(func, *args, **kwargs)

def pmap(func: Callable[[Any], Any], iterable: Iterable[Any]) -> List[Any]:
    pool, tback = _ensure_pools()
    try:
        return list(pool.map(func, iterable))
    except (BrokenProcessPool, Exception):
        return list(tback.map(func, iterable))

def pstarmap(func: Callable[..., Any], iterable: Iterable[Tuple[Any, ...]]) -> List[Any]:
    pool, tback = _ensure_pools()
    caller = partial(_star_call, func)
    try:
        return list(pool.map(caller, iterable))
    except (BrokenProcessPool, Exception):
        return list(tback.map(caller, iterable))
