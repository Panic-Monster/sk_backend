# model_io_pool.py
from __future__ import annotations

import os
import atexit
import threading
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, Future, as_completed

# ----------------- 可配参数（环境变量） -----------------
MODEL_THREADS: int = int(os.getenv("MODEL_THREADS", "16"))            # 线程池大小（每个进程一份）
MODEL_QUEUE_MULT: int = int(os.getenv("MODEL_QUEUE_MULT", "2"))       # 背压倍数：可排队任务上限 = 线程数 * 倍数
MODEL_REQ_TIMEOUT: float = float(os.getenv("MODEL_REQ_TIMEOUT", "60"))# 单个任务默认超时（给调用方参考）
MODEL_LOG: bool = os.getenv("MODEL_POOL_LOG", "1") == "1"             # 打印初始化日志

# ----------------- 单例状态（惰性创建） -----------------
_MODEL_LOCK = threading.Lock()
_MODEL_POOL: Optional[ThreadPoolExecutor] = None
_MODEL_GATE: Optional[threading.Semaphore] = None   # 全局背压闸门

def _shutdown_pool() -> None:
    """进程退出时优雅关闭线程池。"""
    global _MODEL_POOL, _MODEL_GATE
    pool, gate = _MODEL_POOL, _MODEL_GATE
    _MODEL_POOL = None
    _MODEL_GATE = None
    if pool is not None:
        try:
            pool.shutdown(wait=True, cancel_futures=True)
        except Exception:
            pass

def _ensure_pool() -> Tuple[ThreadPoolExecutor, threading.Semaphore]:
    """惰性创建：第一次调用时才建池；每个进程内只有一份。"""
    global _MODEL_POOL, _MODEL_GATE
    if _MODEL_POOL is None:
        with _MODEL_LOCK:
            if _MODEL_POOL is None:
                _MODEL_POOL = ThreadPoolExecutor(
                    max_workers=max(1, MODEL_THREADS),
                    thread_name_prefix="io",
                )
                _MODEL_GATE = threading.Semaphore(
                    max(1, MODEL_THREADS * max(1, MODEL_QUEUE_MULT))
                )
                atexit.register(_shutdown_pool)
                if MODEL_LOG:
                    print(f"[model-pool] threads={MODEL_THREADS}, queue_mult={MODEL_QUEUE_MULT}")
    # 类型断言给编辑器
    assert _MODEL_POOL is not None and _MODEL_GATE is not None
    return _MODEL_POOL, _MODEL_GATE

# ----------------- 对外 API -----------------
def submit_io(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Future:
    """
    提交一个 I/O 任务到全局线程池（带背压）。
    队列满会阻塞 `submit_io`，避免无限堆积任务。
    """
    pool, gate = _ensure_pool()
    gate.acquire()
    fut = pool.submit(fn, *args, **kwargs)
    fut.add_done_callback(lambda _f: gate.release())
    return fut

def submit_many_io(tasks: Iterable[Tuple[Callable[..., Any], tuple, dict]]) -> List[Future]:
    """
    批量提交：tasks = [(func, args_tuple, kwargs_dict), ...]
    返回 Future 列表，配合 as_completed 使用。
    """
    futures: List[Future] = []
    for fn, a, kw in tasks:
        futures.append(submit_io(fn, *(a or ()), **(kw or {})))
    return futures

def gather_as_completed(fut2key: Dict[Future, Any], timeout: Optional[float] = None) -> Dict[Any, Any]:
    """
    辅助收集：传入 {Future: key} 映射，返回 {key: result 或异常对象}
    """
    out: Dict[Any, Any] = {}
    for fut in as_completed(fut2key, timeout=timeout):
        key = fut2key[fut]
        try:
            out[key] = fut.result()
        except Exception as e:
            out[key] = e
    return out

def get_pool() -> ThreadPoolExecutor:
    """必要时手动拿到底层线程池实例（不建议滥用）。"""
    return _ensure_pool()[0]

def get_gate() -> threading.Semaphore:
    """必要时手动拿到全局背压信号量（不建议滥用）。"""
    return _ensure_pool()[1]

# --------- 可选：每请求并发上限（避免单请求独占） ---------
class PerRequestLimiter:
    """
    给单个请求增加一个“本请求的并发上限”，避免一个大请求把全局线程全部占满。
    用法：
        limiter = PerRequestLimiter(limit=8)
        fut = limiter.submit(call_model_api_v7, n, c)
    """
    def __init__(self, limit: int):
        self._sem = threading.Semaphore(max(1, int(limit)))

    def submit(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Future:
        pool, gate = _ensure_pool()
        gate.acquire()
        self._sem.acquire()
        fut = pool.submit(fn, *args, **kwargs)
        def _release(_f):
            self._sem.release()
            gate.release()
        fut.add_done_callback(_release)
        return fut
