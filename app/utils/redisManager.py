import json
import redis

from configs import app_config

# 如果密码为空字符串或 None，就不传 password 参数
redis_kwargs = {
    "host": app_config.REDIS_HOST,
    "port": app_config.REDIS_PORT,
    "db": app_config.REDIS_DB,
    "decode_responses": True  # 让返回值是 str，而不是 bytes
}
if app_config.REDIS_PASSWORD:  # 仅当有密码时设置
    redis_kwargs["password"] = app_config.REDIS_PASSWORD

redis_client = redis.Redis(**redis_kwargs)

class RedisManager:
    @staticmethod
    def set(key, value, expire=3600):
        redis_client.set(key, json.dumps(value, ensure_ascii=False), ex=expire)

    @staticmethod
    def get(key):
        value = redis_client.get(key)
        return json.loads(value) if value else None

    @staticmethod
    def update(key, **kwargs):
        task = RedisManager.get(key)
        if task:
            task.update(kwargs)
            RedisManager.set(key, task)
