# app/extensions/process_pool_extension.py
from __future__ import annotations
import json
from typing import Optional
from _thread import LockType
from threading import Lock
from flask import Flask
from app.utils.requestUtil import request_model

class ProcessPoolExtension:
    def __init__(self, app: Flask):
        self.app = app
        self.lock = Lock()
        self.counter = -1

    def init(self, callback=None):
        if 'process_pool_extension' in self.app.extensions:
            raise RuntimeError('process_pool_extension already initialized')
        init_worker(self.app.config, self.counter, self.lock)
        self.app.extensions['process_pool_extension'] = self
        if callable(callback):
            try:
                callback()  # 仅 dev 时可能传入；生产 Gunicorn 不会走这里
            except TypeError:
                pass

def init_process_pool_extension(app: Flask, callback=None):
    extension = ProcessPoolExtension(app)
    extension.init(callback)

# —— 每个 worker 内部的轻量状态（不再创建多进程池） —— #
process_app_config = {}
process_lock: Optional[LockType] = None
process_counter: int = -1

def init_worker(app_config, counter, lock: Lock):
    global process_app_config, process_counter, process_lock
    process_app_config = app_config
    process_counter = counter
    process_lock = lock  # 实际对象是 threading.Lock

def counter_increase():
    global process_counter
    assert process_lock is not None, "process_lock not initialized"
    with process_lock:
        process_counter += 1
        return process_counter

def loop_bigmodel_service(err_services):
    services = process_app_config.get('BIGMODEL_SERVICES') or []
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
    services = process_app_config.get('BIGMODEL_SERVICES') or []
    n = len(services)
    if not n or len(err_services) >= n:
        return None, None
    assert process_lock is not None, "process_lock not initialized"
    with process_lock:
        counter_increase()
        return loop_bigmodel_service(err_services)

def process_request_model(**kargs):
    services = (process_app_config.get('BIGMODEL_SERVICES') or [])[:]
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
                request_timeout=process_app_config.get('REQUEST_TIMEOUT'),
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
