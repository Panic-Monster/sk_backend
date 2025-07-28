import json
import time

import requests
from requests.adapters import HTTPAdapter
from app.utils.redisManager import RedisManager

# 全局常量 & 公共工具 #
MAX_WORKERS: int = 8               # 并发量 5‑10/s
TIMEOUT: int = 300                 # 超时时间 200秒
RETRY_BACKOFF: int = 2             # 指数退避基数
MAX_RETRY: int = 3                 # 超时重试配合

def set_task_status(task_id: str, data: dict):
    key = f"{task_id}"
    RedisManager.set(key, data)

# 单例 Session，复用长连接 多线程环境 #
def _init_session(max_workers: int) -> requests.Session:
    s = requests.Session()
    # pool_maxsize ≧ max_workers，确保线程池不等待连接
    adapter = HTTPAdapter(pool_connections=max_workers, pool_maxsize=max_workers)
    s.mount("https://", adapter)
    s.mount("http://", adapter)
    return s

HTTP_SESSION: requests.Session = _init_session(MAX_WORKERS)

# 网络请求（带重试） #
def request_with_retry(
    url: str,
    headers: dict[str, str],
    body: dict,
    *,
    session: requests.Session = HTTP_SESSION,
    max_retry: int = MAX_RETRY,
    backoff: int = RETRY_BACKOFF,
    timeout: int = TIMEOUT,
) -> dict | None:
    """带指数退避的重试；任何非 2xx 或超时将自动重试"""
    for attempt in range(1, max_retry + 1):
        try:
            print(f"[DashScope] 第 {attempt} 次请求...", flush=True)
            resp = session.post(
                url, headers=headers, data=json.dumps(body), timeout=timeout
            )
            resp.raise_for_status()
            return resp.json()

        except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as e:
            if attempt == max_retry:
                print(f"[DashScope] 重试耗尽：{e}", flush=True)
                raise
            # 计算等待时间 等待时间 1/2/3/4/8
            sleep_sec = backoff ** (attempt - 1)
            print(
                f"[DashScope] 第 {attempt} 次失败，将在 {sleep_sec}s 后重试：{e}",
                flush=True,
            )
            time.sleep(sleep_sec)



