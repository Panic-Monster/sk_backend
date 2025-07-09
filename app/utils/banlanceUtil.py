
# 处理负载均衡与主备切换
import random
import time
import uuid
import requests

from app.utils.redisKeyUtil import get_inactive_server_key, get_user_server_key
from app.utils.redisManager import RedisManager
from configs import app_config


def get_active_server(user_id):
    t = time.time()
    active_server = None
    if user_id:
        server_key = get_user_server_key(user_id)
        active_server = RedisManager.get(server_key)
    else:
        user_id = str(uuid.uuid4())
    
    if not active_server:
        active_main_servers = [v for k,v in app_config.LMP_CLOUD_IAS_MAIN_SERVER_MAP.items() if not RedisManager.get(get_inactive_server_key(k))]
        active_server_item = select_server(active_main_servers)  # 如果没有分配服务器，则选择一个
        if not active_server_item:
            active_backup_servers = [v for k,v in app_config.LMP_CLOUD_IAS_BACKUP_SERVER_MAP.items() if not RedisManager.get(get_inactive_server_key(k))]
            active_server_item = select_server(active_backup_servers)  # 如果没有分配服务器，则选择一个
        if not active_server_item:
            raise Exception('has no active_server')
        active_server = str(active_server_item.get('server'))
        RedisManager.set(server_key, active_server, ex=app_config.LMP_CLOUD_IAS_SERVER_EXPIRE_TIME)  # 设置过期时间
    else:
        inactive_server = RedisManager.get(get_inactive_server_key(active_server))
        if inactive_server:
            active_backup_servers = [v for k,v in app_config.LMP_CLOUD_IAS_BACKUP_SERVER_MAP.items() if not RedisManager.get(get_inactive_server_key(k))]
            active_server_item = select_server(active_backup_servers)  # 如果没有分配服务器，则选择一个
            if not active_server_item:
                raise Exception('has no active_server')
            active_server = str(active_server_item.get('server'))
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
def proxy_request(user_id, path, headers, params=None, data=None):
    # t = time.time()
    # 获取当前活动服务器
    user_id, active_server = get_active_server(user_id)
    if not active_server:
        return None
    
    url = f"{active_server}/{path}"
    try:
        resp = requests.request("GET" if not data else "POST", url, headers=headers, params=params, json=data)
        return user_id, resp.content, resp.status_code, resp.headers.items()
    except requests.exceptions.RequestException as e:
        print(e)
        # return jsonify({'error': str(e)}), 502
    
    inactive_server_key = get_inactive_server_key(active_server)
    RedisManager.set(inactive_server_key, 1, ex=app_config.LMP_CLOUD_IAS_SERVER_EXPIRE_TIME)  # 设置过期时间
    
    res = proxy_request(user_id, path, headers, params, data)
    
    return res