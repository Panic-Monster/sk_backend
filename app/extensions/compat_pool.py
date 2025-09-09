# app/extensions/compat_pool.py
import os, sys, atexit
from concurrent.futures.process import BrokenProcessPool
from typing import Iterable, Any, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from multiprocessing import get_context
from functools import partial

def _default_mp_start() -> str:
    env = os.getenv("MP_START")
    if env:
        return env
    return "spawn" if sys.platform.startswith("win") else "fork"

DEFAULT_KIND = os.getenv("POOL_KIND", "process").lower()   # 'process' | 'thread'
DEFAULT_SIZE = int(os.getenv("POOL_SIZE", "2"))
DEFAULT_MP_START = _default_mp_start()

# ===== 顶层包装函数（可被子进程序列化）=====
def _map_call_variadic(func, x):
    if isinstance(x, (tuple, list)):
        return func(*x)
    return func(x)

def _starmap_call(func, args):
    return func(*args)

class CompatPool:
    """
    轻量“兼容池”：
      - apply(func, args=(), kwds=None)
      - map(func, iterable, chunksize=1)
      - starmap(func, iterable, chunksize=1)
      - shutdown()
    内部优先用进程池；若遇到 pickling 问题，自动退化为线程池执行本次调用。
    """
    def __init__(self, kind: str = DEFAULT_KIND, max_workers: int = DEFAULT_SIZE, mp_start: str = DEFAULT_MP_START):
        self.kind = kind
        self.max_workers = max_workers
        self._thread_backup: Optional[ThreadPoolExecutor] = None

        if kind == "process":
            try:
                ctx = get_context(mp_start)              # Windows: spawn；Linux/mac: fork
            except ValueError:
                ctx = get_context("spawn")
            self._ex = ProcessPoolExecutor(max_workers=max_workers, mp_context=ctx)
            self._is_process = True
        else:
            self._ex = ThreadPoolExecutor(max_workers=max_workers)
            self._is_process = False

    @staticmethod
    def _norm_args(args: Optional[Any]) -> Tuple:
        if args is None:
            return ()
        if isinstance(args, tuple):
            return args
        if isinstance(args, list):
            if len(args) == 1 and isinstance(args[0], (tuple, list)):
                return (args[0],)  # ← 关键：而不是 tuple(args[0])
            return tuple(args)
        return (args,)

    def _ensure_thread_backup(self) -> ThreadPoolExecutor:
        if self._thread_backup is None:
            # 备份线程池大小取 max(4, 进程池大小)
            self._thread_backup = ThreadPoolExecutor(max_workers=max(4, self.max_workers))
        return self._thread_backup

    def apply(self, func, args=None, kwds=None):
        args = self._norm_args(args); kwds = kwds or {}
        try:
            fut = self._ex.submit(func, *args, **kwds)
            return fut.result()
        except (AttributeError, BrokenProcessPool, TypeError, RuntimeError, Exception) as e:
            # 进程池不可序列化/已损坏 → 退化到线程池同步执行一次，保证不宕
            if self._is_process:
                tb = self._ensure_thread_backup()
                fut = tb.submit(func, *args, **kwds)
                return fut.result()
            raise

    def map(self, func, iterable: Iterable, chunksize: int = 1):
        """
        语义与 multiprocessing.Pool.map 保持一致：
        - 不对 iterable 的元素做拆包，元素直接作为 func 的单个参数传入。
        """
        try:
            return list(self._ex.map(func, iterable))
        except (AttributeError, BrokenProcessPool, TypeError, RuntimeError, Exception):
            # 进程池不可用/不可序列化 → 退化为线程池
            tb = self._ensure_thread_backup()
            return list(tb.map(func, iterable))

    def starmap(self, func, iterable: Iterable, chunksize: int = 1):
        """
        拆包版本：iterable 里是 (a,b,...) 的元组，调用 func(*args)。
        """
        try:
            # 用顶层函数 + partial，避免 Windows spawn 下的 pickling 问题
            return list(self._ex.map(partial(_starmap_call, func), iterable))
        except (AttributeError, BrokenProcessPool, TypeError, RuntimeError, Exception):
            tb = self._ensure_thread_backup()
            return list(tb.map(partial(_starmap_call, func), iterable))

    def shutdown(self, wait=True, cancel_futures=False):
        try:
            self._ex.shutdown(wait=wait, cancel_futures=cancel_futures)
        finally:
            if self._thread_backup:
                self._thread_backup.shutdown(wait=wait, cancel_futures=cancel_futures)

# —— 每个 worker 内懒加载单例 —— #
_singleton: Optional[CompatPool] = None
def get_pool(kind: Optional[str] = None, size: Optional[int] = None) -> CompatPool:
    global _singleton
    if _singleton is None:
        _singleton = CompatPool(kind or DEFAULT_KIND, int(size or DEFAULT_SIZE))
        atexit.register(_singleton.shutdown)
    return _singleton
