import json
from multiprocessing import Pool, Value, Lock

from multiprocessing import Manager, Value, Lock

from flask import Flask

from app.utils.requestUtil import request_model

class ProcessPool:
    def __init__(self, app:Flask):
        self.pool = None
        self.app = app

    def init_app(self, callback):        
        # 初始化共享变量
        self.counter = Value('i', -1)
        self.lock = Lock()
        _init_worker(self.app, self.counter, self.lock)
        
        # 进程池初始化
        print('启动进程池...')
        with Pool(
            # processes=os.cpu_count(),
            processes=self.app.config.get('PROCESS_POOL_SIZE'),
            initializer=_init_worker,
            initargs=(self.app, self.counter, self.lock)
        ) as process_pool:
            self.pool = process_pool
            # self.app.run(host='0.0.0.0', port=args.port, debug=args.debug)
            callback()

    # @staticmethod
    def submit_task(self, task_func, *args):
        """提交任务到进程池"""
        return self.pool.apply_async(task_func, args)

    # def close(self):
    #     if self.pool:
    #         self.pool.close()
    #         self.pool.join()
    
def _init_worker(app: Flask, counter, lock):
    """子进程初始化"""
    global process_app, process_counter, process_lock
    process_app = app
    process_counter = counter
    process_lock = lock
    
def counter_increase():
    with process_lock:
        process_counter.value += 1
        # print('counter_increase =', process_counter.value)
        return process_counter.value

def loop_bigmodel_service(err_services):
    if len(err_services) >= len(process_app.BIGMODEL_SERVICES):
        return None, None
    service = process_app.BIGMODEL_SERVICES[process_counter.value % len(process_app.BIGMODEL_SERVICES)]
    if any(a.get('url') == service.get('url') for a in err_services):
        print(f"[loop_bigmodel_service] counter = {process_counter.value}, 跳过 url = {service.get('url')}")
        print()
        process_counter.value += 1
        service, counter = loop_bigmodel_service(err_services)
        return service, counter
    else:
        print(f'''[loop_bigmodel_service] counter = {process_counter.value}, next_bigmodel_service = {json.dumps(service, ensure_ascii=False, indent=4)}''')
        return service, process_counter.value

def next_bigmodel_service(err_services = []):
    if len(err_services) >= len(process_app.BIGMODEL_SERVICES):
        return None, None
    with process_lock:
        process_counter.value += 1 #是否需要负载均衡
        service, counter = loop_bigmodel_service(err_services)
        return service, counter
    
# 请求大模型 - 多线程不能返回None
def process_request_model(**kargs):
    err_services = kargs.get('err_services', [])
    bigmodel_service, counter = next_bigmodel_service(err_services)
    if not bigmodel_service:
        print(f"[process_request_model.response.None] counter = {counter}")
        return ''
        
    try:
        res = request_model(request_timeout=process_app.REQUEST_TIMEOUT, **bigmodel_service, **kargs)
        print(f"[process_request_model.response.success] counter = {counter}, url = {bigmodel_service.get('url')}")
        return res
    except Exception as e:
        print(f"[process_request_model.response.err] counter = {counter}, url = {bigmodel_service.get('url')}, err = {e}")
        err_services.append(bigmodel_service)
        kargs.setdefault('err_services', err_services)
        return process_request_model(**kargs)
