
# 处理负载均衡与主备切换
import random
import time
import uuid
from urllib.parse import urljoin

from flask import Response

from app.utils.redisKeyUtil import get_inactive_server_key, get_user_server_key
from app.utils.redisManager import RedisManager
from app.utils.requestProxy import proxy_request
from configs import app_config


def get_active_server(user_id) -> tuple[str, dict]:
    t = time.time()
    active_server = None
    server_key = get_user_server_key(user_id)
    if user_id:
        active_server = RedisManager.get(server_key)
    else:
        user_id = str(uuid.uuid4())
        server_key = get_user_server_key(user_id)
    
    if not active_server:
        active_main_servers = [v for k,v in app_config.LMP_CLOUD_IAS_MAIN_SERVER_MAP.items() if not RedisManager.get(get_inactive_server_key(k))]
        active_server = select_server(active_main_servers)  # 如果没有分配服务器，则选择一个
        if not active_server:
            active_backup_servers = [v for k,v in app_config.LMP_CLOUD_IAS_BACKUP_SERVER_MAP.items() if not RedisManager.get(get_inactive_server_key(k))]
            active_server = select_server(active_backup_servers)  # 如果没有分配服务器，则选择一个
        if not active_server:
            raise Exception('has no active_server')
        RedisManager.set(server_key, active_server, ex=app_config.LMP_CLOUD_IAS_SERVER_EXPIRE_TIME)  # 设置过期时间
    else:
        inactive_server = RedisManager.get(get_inactive_server_key(active_server))
        if inactive_server:
            active_backup_servers = [v for k,v in app_config.LMP_CLOUD_IAS_BACKUP_SERVER_MAP.items() if not RedisManager.get(get_inactive_server_key(k))]
            active_server = select_server(active_backup_servers)  # 如果没有分配服务器，则选择一个
            if not active_server:
                raise Exception('has no active_server')
    print('get_active_server const time = ', time.time() - t)
    return user_id, active_server

def select_server(*weighted_serverss) -> dict|None:
    # t = time.time()
    # 根据权重选择服务器
    chosen_server = None
    weighted_serverss = [a for a in weighted_serverss if a]
    for weighted_servers in weighted_serverss:
        if not weighted_servers:
            chosen_server = select_server(weighted_servers)
        else:
            chosen_server = random.choices(weighted_servers, weights=[s['weight'] for s in weighted_servers], k=1)[0]
            return chosen_server
    # print('select_server const time = ', time.time() - t)
    return chosen_server

# 请求代理函数
def balance_proxy_request(user_id, subpath='', on_url=None, on_authorization=None, retry_count=0, **kargs):
    # 设置最大重试次数
    max_retries = 3
    
    # t = time.time()
    # 获取当前活动服务器
    user_id, active_server = get_active_server(user_id)
    if not active_server:
        return None
    
    url = ''
    if on_url:
        url0 = on_url(active_server)
        url = urljoin(url0, subpath)
    else:
        url0 = str(active_server.get('server'))
        url = urljoin(url0, subpath)
        
    authorization = ''
    if on_authorization:
        authorization = on_authorization(active_server)
    else:
        authorization = active_server.get('authorization')
    
    headers = { 'Authorization': authorization }
    
    def fail():
        # 增加重试次数
        nonlocal retry_count
        retry_count += 1
        
        # 将当前服务器标记为不可用
        inactive_server_key = get_inactive_server_key(active_server)
        RedisManager.set(inactive_server_key, 1, ex=app_config.LMP_CLOUD_IAS_SERVER_EXPIRE_TIME)  # 设置过期时间
        
        # 检查是否超过最大重试次数
        if retry_count > max_retries:
            # 重试次数过多，返回错误响应
            print(f"请求失败: 已超过最大重试次数 {max_retries}")
            return Response(f"请求失败: 已超过最大重试次数 {max_retries}", status=500)

        # 递归调用，但传递已增加的重试次数
        try:
            resp = balance_proxy_request(user_id, subpath=subpath, on_url=on_url, on_authorization=on_authorization, retry_count=retry_count, **kargs)
            if resp and resp.status_code == 200:
                resp.set_cookie(app_config.LMP_CLOUD_IAS_SERVER_USER_ID_KEY, user_id)
                return resp
        except Exception as e:
            print(f"重试请求失败: {e}")
        
        # 如果递归调用失败，返回错误响应
        print(f"请求失败: 服务器不可用")
        return Response(f"请求失败: 服务器不可用", status=500)
    
    resp = proxy_request(url=url, headers=headers, fail=fail, **kargs)
    if resp and resp.status_code == 200:
        resp.set_cookie(app_config.LMP_CLOUD_IAS_SERVER_USER_ID_KEY, user_id)
    return resp
    # except requests.exceptions.RequestException as e:
    #     print(e)
    
    # inactive_server_key = get_inactive_server_key(active_server)
    # RedisManager.set(inactive_server_key, 1, ex=app_config.LMP_CLOUD_IAS_SERVER_EXPIRE_TIME)  # 设置过期时间
    
    # resp = balance_proxy_request(user_id, subpath=subpath, **kargs)
    # resp.set_cookie(app_config.LMP_CLOUD_IAS_SERVER_USER_ID_KEY, user_id)
    # return resp