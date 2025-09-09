# app/utils/llm_client.py
# -*- coding: utf-8 -*-
"""
通用大模型客户端（BIGMODEL_SERVICES + 重试 + 线程池 + 结果解析）
- 配置来源：Flask current_app.config["BIGMODEL_SERVICES"] 取第一个（可指定 index）
- 请求：request_with_retry_util.request_with_retry（指数退避/分类重试/会话复用）
- 并发：优先 app.utils.model_io_pool；不可用时回退内置 ThreadPoolExecutor
- 解析：choices[0].message.content → <answer>… → ```json … ``` → {...} → 包成 {"value":"..."}
- API：
    ask_value(prompt, text) -> str
    ask_list(prompt, text, max_items=2) -> List[str]
    ask_json(prompt, text) -> Dict
    及 *_async / ask_batch_* 同名接口
"""
from __future__ import annotations
import os, re, json
from typing import Any, Dict, List, Optional, Tuple
from concurrent.futures import Future, ThreadPoolExecutor

# ---------------- 兼容导入：request_with_retry ----------------
try:
    from app.utils.request_with_retry_util import request_with_retry, ModelRequestError  # 优先包内路径
except Exception:
    from request_with_retry_util import request_with_retry, ModelRequestError            # 回退同级

# ---------------- 兼容导入：线程池提交器（优先使用项目内的 model_io_pool） ----------------
def _resolve_submitters():
    # 先尝试包路径
    try:
        from app.utils.model_io_pool import submit_io, submit_many_io  # type: ignore
        return submit_io, submit_many_io
    except Exception:
        pass
    # 再尝试同级模块
    try:
        from model_io_pool import submit_io, submit_many_io  # type: ignore
        return submit_io, submit_many_io
    except Exception:
        pass
    # 最后回退：本地线程池
    _executor = ThreadPoolExecutor(max_workers=int(os.getenv("LLM_POOL_WORKERS", "4")))
    def _submit_io(fn, *args, **kwargs):
        return _executor.submit(fn, *args, **kwargs)
    def _submit_many_io(call_list: List[Tuple[Any, tuple, dict]]):
        return [_submit_io(fn, *a, **k) for (fn, a, k) in call_list]
    return _submit_io, _submit_many_io

SUBMIT_IO, SUBMIT_MANY_IO = _resolve_submitters()

# ---------------- 工具 ----------------
def _strip(s: Optional[str]) -> str:
    return (s or "").strip()

def _pick_first_service(app_config: Dict[str, Any], index: int = 0) -> Dict[str, Any]:
    svcs = app_config.get("BIGMODEL_SERVICES") or app_config.get("BIGMODEL_SERVICE") or []
    if isinstance(svcs, dict):
        svcs = [svcs]
    if not isinstance(svcs, list) or not svcs:
        return {}
    idx = max(0, min(index, len(svcs) - 1))
    return svcs[idx] or {}

def _ensure_list_unique(items: List[str], limit: int | None = None) -> List[str]:
    seen, out = set(), []
    for x in items:
        k = x.strip().lower()
        if not k or k in seen:
            continue
        seen.add(k); out.append(x.strip())
        if limit and len(out) >= limit:
            break
    return out

# ---------------- 客户端 ----------------
class LLMClient:
    def __init__(
        self,
        *,
        url: Optional[str] = None,
        model: Optional[str] = None,
        authorization: Optional[str] = None,
        stream: Optional[bool] = None,
        temperature: Optional[float] = None,
        top_p: Optional[float] = None,
        presence_penalty: Optional[float] = None,
        vendor: Optional[str] = None,
        timeout_connect: int = 10,
        timeout_read: int = 60,
        max_retry: int = 2,
    ) -> None:
        # 1) 显式参数
        self.url = _strip(url)
        self.model = _strip(model)
        self.authorization = _strip(authorization)
        self.stream = bool(stream) if stream is not None else False
        self.temperature = float(temperature) if temperature is not None else 0.2
        self.top_p = float(top_p) if top_p is not None else 0.3
        self.presence_penalty = float(presence_penalty) if presence_penalty is not None else 0.0
        self.vendor = _strip(vendor) or "LLM"

        # 2) 环境变量兜底
        if not self.url:  self.url  = _strip(os.getenv("BIGMODEL_URL"))
        if not self.model:self.model= _strip(os.getenv("BIGMODEL_MODEL"))
        if not self.authorization:
            self.authorization = _strip(os.getenv("BIGMODEL_AUTH"))

        self.timeout = (int(timeout_connect), int(timeout_read))
        self.max_retry = int(max_retry)

    # -------- 从 Flask 配置读 BIGMODEL_SERVICES 第 index 个 --------
    @classmethod
    def from_app_config(cls, app_config: Dict[str, Any], index: int = 0, **overrides) -> "LLMClient":
        svc = _pick_first_service(app_config, index=index)
        return cls(
            url=svc.get("url"),
            model=svc.get("model"),
            authorization=svc.get("authorization"),
            stream=svc.get("stream", False),
            temperature=svc.get("min_temperature", svc.get("temperature", 0.2)),
            top_p=svc.get("top_p", 0.3),
            presence_penalty=svc.get("presence_penalty", 0.0),
            vendor=svc.get("vendor") or svc.get("name") or "LLM",
            **overrides
        )

    @classmethod
    def from_flask_current_app(cls, index: int = 0, **overrides) -> "LLMClient":
        from flask import current_app
        return cls.from_app_config(current_app.config.copy(), index=index, **overrides)

    @classmethod
    def from_env(cls, **overrides) -> "LLMClient":
        # 仅当你想走环境变量时使用
        return cls(**overrides)

    @property
    def ready(self) -> bool:
        return bool(self.url and self.model and self.authorization)

    # ==================== 同步 API ====================
    def ask_value(self, prompt: str, text: str, key: str = "value", system: str | None = None) -> str:
        raw_text = self._chat(prompt, text, system=system)
        js = self._extract_json_strict_first(raw_text)
        if not js:
            return raw_text.strip()
        try:
            data = json.loads(js)
            v = data.get(key, "")
            if isinstance(v, list):
                return ",".join(str(x).strip() for x in v if str(x).strip())
            return str(v).strip()
        except Exception:
            return raw_text.strip()

    def ask_list(self, prompt: str, text: str, key: str = "value", max_items: int = 2, system: str | None = None) -> list[str]:
        raw_text = self._chat(prompt, text, system=system)
        js = self._extract_json_strict_first(raw_text)
        if not js:
            return _ensure_list_unique(re.split(r"[，,;；]\s*", raw_text), limit=max_items)
        try:
            data = json.loads(js)
            v = data.get(key, "")
            items = [str(x).strip() for x in v] if isinstance(v, list) else [s.strip() for s in re.split(r"[，,;；]\s*", str(v)) if s.strip()]
            return _ensure_list_unique(items, limit=max_items)
        except Exception:
            return _ensure_list_unique(re.split(r"[，,;；]\s*", raw_text), limit=max_items)

    def ask_json(self, prompt: str, text: str, system: str | None = None) -> dict:
        raw_text = self._chat(prompt, text, system=system)
        js = self._extract_json_strict_first(raw_text)
        return json.loads(js) if js else {}

    # ======= 异步 API：同样新增 system 参数 =======
    def ask_value_async(self, prompt: str, text: str, key: str = "value", system: str | None = None):
        return SUBMIT_IO(self.ask_value, prompt, text, key, system)

    def ask_list_async(self, prompt: str, text: str, key: str = "value", max_items: int = 2,
                       system: str | None = None):
        return SUBMIT_IO(self.ask_list, prompt, text, key, max_items, system)

    def ask_json_async(self, prompt: str, text: str, system: str | None = None):
        return SUBMIT_IO(self.ask_json, prompt, text, system)

    # ======= 批量 API（可选）：把 system 放进每个 job 元组里 =======
    def ask_batch_value(self, jobs: list[tuple[str, str, str, str | None]]) -> list[str]:
        futs = SUBMIT_MANY_IO([(self.ask_value, (p, t, k, sys), {}) for (p, t, k, sys) in jobs])
        return [f.result() for f in futs]

    def ask_batch_list(self, jobs: list[tuple[str, str, str, int, str | None]]) -> list[list[str]]:
        futs = SUBMIT_MANY_IO([(self.ask_list, (p, t, k, n, sys), {}) for (p, t, k, n, sys) in jobs])
        return [f.result() for f in futs]

    def ask_batch_json(self, jobs: list[tuple[str, str, str | None]]) -> list[dict]:
        futs = SUBMIT_MANY_IO([(self.ask_json, (p, t, sys), {}) for (p, t, sys) in jobs])
        return [f.result() for f in futs]

    # ======= 核心 HTTP 调用：改为收 system 参数 =======
    def _chat(self, prompt: str, text: str, system: str | None = None) -> str:
        if not self.ready: return ""
        headers = {"Content-Type": "application/json;charset=utf-8", "Authorization": self.authorization}
        system_prompt = system or "你是一个结构化抽取助手。除非特别说明，请严格按提示词要求的 JSON 输出。"
        user_prompt = self._render_prompt(prompt, text)
        body = {"model": self.model, "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
                "stream": bool(self.stream), "temperature": self.temperature, "top_p": self.top_p}

        print(f"系统提示：system_prompt:{system_prompt}")
        print(f"用户提示：user_prompt:{user_prompt}")

        if self.presence_penalty is not None: body["presence_penalty"] = self.presence_penalty
        try:
            resp_json = request_with_retry(self.url, headers, body, model=self.model, vendor=self.vendor,
                                           timeout=(self.timeout[0], self.timeout[1]), max_retry=self.max_retry)
        except ModelRequestError:
            return ""
        return self._parse_raw_text(resp_json) or ""

    # ==================== HTTP + 重试 ====================
    def _chat_v1(self, prompt: str, text: str) -> str:
        if not self.ready:
            return ""
        headers = {
            "Content-Type": "application/json;charset=utf-8",
            "Authorization": self.authorization,
        }
        system_prompt = """
                   你是一个结构化抽取助手，任务是从电力工程施工图设计说明文本中，抽取导线、地线、光缆等型号信息。
                   必须严格遵守以下规则：
                   1. 输出格式必须是 JSON，不要包含任何额外解释或文字。
                   2. JSON 字段定义如下：
                      - "conductor_main": 导线主型号（字符串，优先取第一个出现的导线型号）。
                      - "conductor_all": 所有导线型号组成的数组（去重，按出现顺序）。
                      - "ground_main": 地线型号（优先选择 JLB/JL 型等非光缆型号；如果没有则选择 OPGW/ADSS）。
                      - "cables": 光缆型号数组（仅限 OPGW 或 ADSS 型号，按出现顺序提取，最多两条）。
                   3. 型号必须完整提取，不得截断或修改。
                   4. 若未找到对应信息，填空字符串 "" 或空数组 []。
                   5. 严禁输出 JSON 以外的任何文字。
               """
        # user_prompt = self._render_prompt(prompt, text)
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": text}
            ],
            "stream": bool(self.stream),
            "temperature": self.temperature,
            "top_p": self.top_p,
        }
        if self.presence_penalty is not None:
            body["presence_penalty"] = self.presence_penalty

        try:
            resp_json = request_with_retry(
                self.url, headers, body,
                model=self.model, vendor=self.vendor,
                timeout=(self.timeout[0], self.timeout[1]),
                max_retry=self.max_retry,
            )
        except ModelRequestError:
            return ""

        # —— choices[].message.content -> <answer> -> ```json —— #
        raw_text = self._parse_raw_text(resp_json)
        return raw_text or ""

    # ==================== 解析辅助 ====================
    @staticmethod
    def _render_prompt(prompt: str, text: str) -> str:
        if "{text}" in (prompt or ""):
            try:
                return prompt.format(text=text)
            except Exception:
                pass
        return f"{(prompt or '').strip()}\n\n文本：<<<\n{text}\n>>>"

    @staticmethod
    def _parse_raw_text(response_json: Any) -> str:
        """
        兼容：直接字符串 / {"choices":[{"message":{"content"}}]} / {"message":{"content"}} / {"content": "..."}
        再抽取 <answer>… 段落
        """
        raw_text = ""
        if isinstance(response_json, str):
            raw_text = response_json
        elif isinstance(response_json, dict):
            try:
                raw_text = response_json.get("choices", [])[0].get("message", {}).get("content", "")
            except Exception:
                raw_text = ""
            if not raw_text:
                raw_text = (response_json.get("message") or {}).get("content", "") \
                           or response_json.get("content", "") \
                           or str(response_json)
        else:
            raw_text = str(response_json)

        # 兼容推理模型：<answer>…</answer>
        m_ans = re.search(r"<answer>(.*?)(?=</answer>|<answer>)", raw_text, re.S)
        if m_ans:
            raw_text = m_ans.group(1)
        return raw_text

    @staticmethod
    def _extract_json_strict_first(raw_text: str) -> str:
        """
        解析顺序：
        1) 若包含 ```json … ```，严格抽取代码块；未命中则返回空（与线上行为一致）
        2) 否则尝试提取首个 {...} JSON
        3) 否则返回空（由上层决定是否把 raw_text 当 value）
        """
        print(f"大模型返回：{raw_text}")
        if not raw_text:
            return ""
        if "```json" in raw_text:
            m = re.search(r"```json\s*(.*?)\s*```", raw_text, re.S)
            return m.group(1) if m else ""  # 严格模式：有标记但没匹配 -> 视为无 JSON
        m = re.search(r"(\{[\s\S]*\})", raw_text)
        return m.group(1) if m else ""
