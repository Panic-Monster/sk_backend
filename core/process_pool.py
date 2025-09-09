# app/extensions/process_pool.py
from __future__ import annotations
import json
from typing import Optional
from _thread import LockType
from threading import Lock
from flask import Flask
from app.utils.requestUtil import request_model
from app.extensions.compat_pool import get_pool, CompatPool

class ProcessPool:
    """兼容旧接口：不再创建 multiprocessing.Pool，只做轻量初始化 + 提供 submit_task。"""
    def __init__(self, app: Flask | None):
        self.app = app
        self.pool: Optional[CompatPool] = None

    def init_app(self, callback=None):
        self.pool = get_pool()
        if self.app:
            _init_worker(self.app, -1, Lock())
        if callable(callback):
            try:
                callback()
            except TypeError:
                pass

    def submit_task(self, task_func, *args):
        if not self.pool:
            self.pool = get_pool()
        return self.pool.apply(task_func, args)

# —— 轻量轮询，跟 extension 里一致 —— #
process_app: Optional[Flask] = None
process_lock: Optional[LockType] = None
process_counter: int = -1

def _init_worker(app: Flask, counter, lock: Lock):
    global process_app, process_counter, process_lock
    process_app = app
    process_counter = counter
    process_lock = lock

def counter_increase():
    global process_counter
    assert process_lock is not None, "process_lock not initialized"
    with process_lock:
        process_counter += 1
        return process_counter

def loop_bigmodel_service(err_services):
    services = getattr(process_app, "BIGMODEL_SERVICES", []) or []
    n = len(services)
    if not n or len(err_services) >= n:
        return None, None
    cur = process_counter
    for _ in range(n):
        svc = services[cur % n]
        if not any(a.get('url') == svc.get('url') for a in err_services):
            print(f"[loop_bigmodel_service] counter = {cur}, next = {json.dumps(svc, ensure_ascii=False)}")
            return svc, cur
        cur += 1
    return None, None

def next_bigmodel_service(err_services=None):
    if err_services is None:
        err_services = []
    services = getattr(process_app, "BIGMODEL_SERVICES", []) or []
    n = len(services)
    if not n or len(err_services) >= n:
        return None, None
    assert process_lock is not None, "process_lock not initialized"
    with process_lock:
        counter_increase()
        return loop_bigmodel_service(err_services)

def process_request_model(**kargs):
    services = (getattr(process_app, "BIGMODEL_SERVICES", []) or [])[:]
    if not services:
        return ''
    err_services = list(kargs.get('err_services', []))
    tried = 0
    while tried < len(services):
        bigmodel_service, counter = next_bigmodel_service(err_services)
        if not bigmodel_service:
            print(f"[process_request_model.response.None] counter = {counter}")
            return ''
        try:
            res = request_model(
                request_timeout=getattr(process_app, "REQUEST_TIMEOUT", None),
                **bigmodel_service,
                **{k: v for k, v in kargs.items() if k != 'err_services'}
            )
            print(f"[process_request_model.response.success] counter = {counter}, url = {bigmodel_service.get('url')}")
            return res
        except Exception as e:
            print(f"[process_request_model.response.err] counter = {counter}, url = {bigmodel_service.get('url')}, err = {e}")
            err_services.append(bigmodel_service)
            tried += 1
    return ''
