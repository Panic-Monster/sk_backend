import json
import logging
import time
import uuid

import requests
from requests.exceptions import Timeout, ConnectionError as ReqConnErr, HTTPError
from requests.adapters import HTTPAdapter

logger = logging.getLogger(__name__)

# 自定义异常
class ModelRequestError(Exception):
    def __init__(self, message, *, http_status=None, response_text=None,
                 vendor=None, endpoint=None, model=None, attempt=None, code=None, retriable=None):
        super().__init__(message)
        self.http_status = http_status
        self.response_text = response_text
        self.vendor = vendor
        self.endpoint = endpoint
        self.model = model
        self.attempt = attempt
        self.code = code              # 自定义错误分类，如 UNAUTHORIZED / RATE_LIMIT / UPSTREAM_5XX / BAD_REQUEST
        self.retriable = retriable    # True/False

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
    body: dict,
    *,
    session: requests.Session = HTTP_SESSION,
    max_retry: int = MAX_RETRY,
    backoff: int = RETRY_BACKOFF,
    timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
    success_predicate=None,
    **kwargs,
) -> dict | None:
    """
    带分类重试：
    - 401/403：不可重试（鉴权失败）→ 直接抛 ModelRequestError(code='UNAUTHORIZED')
    - 429/5xx/连接/超时：可重试（指数退避），用尽再抛
    - 其它 4xx：不可重试 → BAD_REQUEST
    - 2xx：若 success_predicate 给出且判定失败 → BUSINESS_ERROR
    """
    model  = kwargs.get("model", "default_model")
    vendor = kwargs.get("vendor")
    task_id = kwargs.get("task_id", uuid.uuid4().hex)

    def _raise(err_msg, resp=None, attempt=1, code=None, retriable=None):
        raise ModelRequestError(
            err_msg,
            http_status=getattr(resp, "status_code", None),
            response_text=getattr(resp, "text", None),
            vendor=vendor,
            endpoint=url,
            model=model,
            attempt=attempt,
            code=code,
            retriable=retriable,
        )

    for attempt in range(1, max_retry + 1):
        start_ts = time.time()
        resp = None
        try:
            logger.info(f"任务ID={task_id}|请求模型名称={model}|url={url}|请求次数={attempt}|总字符数={len(json.dumps(body))}")
            resp = session.post(url, headers=headers, json=body, timeout=timeout)
            status = resp.status_code

            # HTTP 分类处理 #
            if 200 <= status < 300:
                data = resp.json() if resp.content else {}
                # 业务成功判定
                if success_predicate and not success_predicate(data):
                    _raise("上游返回业务失败（HTTP 200）", resp, attempt, code="BUSINESS_ERROR", retriable=False)
                elapsed = time.time() - start_ts
                logger.info(f"任务ID={task_id}|请求成功|url={url}|请求次数={attempt}|status={status}|cost={elapsed}s")
                return data

            # 鉴权失败：不重试
            if status in (401, 403):
                logger.info(f"任务ID={task_id}|鉴权失败|http={status}")
                _raise("上游鉴权失败（请检查 API Key/权限）", resp, attempt, code="UNAUTHORIZED", retriable=False)

            # 限流： Retry-After，否则指数退避
            if status == 429:
                elapsed = time.time() - start_ts
                retry_after = resp.headers.get("Retry-After")
                sleep_sec = int(retry_after) if retry_after and retry_after.isdigit() else backoff ** (attempt - 1)
                logger.info(f"任务ID={task_id}|限流|http=429|准备重试|backoff={sleep_sec}s|cost={elapsed}s")
                if attempt == max_retry:
                    _raise("上游限流，重试耗尽", resp, attempt, code="RATE_LIMIT", retriable=True)
                time.sleep(sleep_sec)
                continue

            # 上游 5xx：
            if 500 <= status < 600:
                elapsed = time.time() - start_ts
                sleep_sec = backoff ** (attempt - 1)
                logger.info(f"任务ID={task_id}|上游5xx|http={status}|准备重试|backoff={sleep_sec}s|cost={elapsed}s")
                if attempt == max_retry:
                    _raise(f"上游服务异常（{status}），重试耗尽", resp, attempt, code="UPSTREAM_5XX", retriable=True)
                time.sleep(sleep_sec)
                continue

            # 其它 4xx：不可重试
            _raise(f"上游请求失败（HTTP {status}）", resp, attempt, code="BAD_REQUEST", retriable=False)

        except ModelRequestError:
            raise
        except (Timeout, ReqConnErr) as e:
            logger.error(f"任务ID={task_id}|网络连接错误：{e}")
            # 网络/超时：可重试
            elapsed = time.time() - start_ts
            sleep_sec = backoff ** (attempt - 1)
            logger.info(f"任务ID={task_id}|网络超时/连接错误|准备重试|backoff={sleep_sec}s|cost={elapsed}s|error={e}")
            if attempt == max_retry:
                _raise("网络超时/连接失败，重试耗尽", resp, attempt, code="NETWORK_ERROR", retriable=True)
            time.sleep(sleep_sec)

        except HTTPError as e:
            logger.error(f"任务ID={task_id}|HTTP错误：{e}")
            status = getattr(resp, "status_code", None)
            _raise(f"HTTPError：{e}", resp, attempt, code="HTTP_ERROR", retriable=(status and status >= 500))
        except Exception as e:
            # 未知异常
            logger.error(f"任务ID={task_id}|未知异常：{e}")
            _raise(f"未知异常：{e}", resp, attempt, code="UNKNOWN", retriable=False)


