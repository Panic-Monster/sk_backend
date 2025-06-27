import json
from multiprocessing import Pool, Value, Lock

from flask import Flask

from app.utils.requestUtil import request_model

class ProcessPoolExtension:
    def __init__(self, app:Flask):
        self.app = app
        self.process_pool = None
        # 初始化共享变量
        self.counter = Value('i', -1)
        self.lock = Lock()

    def init(self, callback):
         # 确保单例初始化
        if 'process_pool_extension' in self.app.extensions:
            raise RuntimeError('process_pool_extension already initialized')        
        
        init_worker(self.app.config, self.counter, self.lock)
        # 进程池初始化
        print('启动进程池...')
        with Pool(
            # processes=os.cpu_count(),
            processes=self.app.config.get('PROCESS_POOL_SIZE'),
            initializer=init_worker,
            initargs=(self.app.config, self.counter, self.lock)
        ) as process_pool:
            self.process_pool = process_pool
            # 绑定到app实例
            self.app.extensions['process_pool_extension'] = self
            # self.app.run(host='0.0.0.0', port=args.port, debug=args.debug)
            callback()
            
def init_process_pool_extension(app: Flask, callback):
    extension = ProcessPoolExtension(app)
    extension.init(callback)
    
def init_worker(app_config, counter, lock):
    """子进程初始化"""
    global process_app_config, process_counter, process_lock
    process_app_config = app_config
    process_counter = counter
    process_lock = lock
    
def counter_increase():
    with process_lock:
        process_counter.value += 1
        # print('counter_increase =', process_counter.value)
        return process_counter.value

def loop_bigmodel_service(err_services):
    if len(err_services) >= len(process_app_config.get('BIGMODEL_SERVICES')):
        return None, None
    service = process_app_config.get('BIGMODEL_SERVICES')[process_counter.value % len(process_app_config.get('BIGMODEL_SERVICES'))]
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
    if len(err_services) >= len(process_app_config.get('BIGMODEL_SERVICES')):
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
        res = request_model(request_timeout=process_app_config.get('REQUEST_TIMEOUT'), **bigmodel_service, **kargs)
        print(f"[process_request_model.response.success] counter = {counter}, url = {bigmodel_service.get('url')}")
        return res
    except Exception as e:
        print(f"[process_request_model.response.err] counter = {counter}, url = {bigmodel_service.get('url')}, err = {e}")
        err_services.append(bigmodel_service)
        kargs.setdefault('err_services', err_services)
        return process_request_model(**kargs)
