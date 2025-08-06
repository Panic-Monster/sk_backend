import json
import time
import uuid

import requests
from requests.adapters import HTTPAdapter

# 全局常量 & 公共工具 #
MAX_WORKERS: int = 8               # 并发量 5‑10/s
CONNECT_TIMEOUT = 10                # 连接超时 10秒
READ_TIMEOUT   = 300              # 读取超时 300秒
RETRY_BACKOFF: int = 2             # 指数退避基数
MAX_RETRY: int = 1                 # 超时重试配合,只重试一次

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
    body: dict[str, any],
    *,
    session: requests.Session = HTTP_SESSION,
    max_retry: int = MAX_RETRY,
    backoff: int = RETRY_BACKOFF,
    timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
    **kwargs,
) -> dict | None:
    """带指数退避的重试；任何非 2xx 或超时将自动重试"""
    model = kwargs.get("model", "default_model")
    task_id = kwargs.get("task_id", uuid.uuid4().hex)
    for attempt in range(1, max_retry + 1):
        start_ts = time.time()
        resp = None
        try:
            print(f"任务ID={task_id}|请求模型名称={model}|url={url}|请求次数={attempt}|总字符数={len(json.dumps(body))}")
            resp = session.post(
                url, headers=headers, json=body, timeout=timeout
            )
            resp.raise_for_status()
            elapsed = time.time() - start_ts
            data = resp.json()
            print(f"任务ID={task_id}|请求成功|url={url}|请求次数={attempt}|status={resp.status_code}|cost={elapsed}s", )
            return data
        except Exception as e:
            status = getattr(resp, "status_code", "N/A")
            body = getattr(resp, "text", "N/A")
            print(f"任务ID={task_id}|请求异常|http={status}|body={body}|error={e}", flush=True)
            elapsed = time.time() - start_ts
            if attempt == max_retry:
                print(f"任务ID={task_id}|重试耗尽|url={url}|请求次数={attempt}|cost={elapsed}s|error={e}")
                raise
            else:
                # 计算等待时间 等待时间 1/2/3/4/8
                sleep_sec = backoff ** (attempt - 1)
                print(f"任务ID={task_id}|请求失败，准备重试|url={url}|请求次数={attempt}|cost={elapsed}s|next_backoff={sleep_sec}s|error={e}")
                time.sleep(sleep_sec)


