import os
import json
import redis
from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
REDIS_DB = int(os.getenv("REDIS_DB", 0))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD")

# 如果密码为空字符串或 None，就不传 password 参数
redis_kwargs = {
    "host": REDIS_HOST,
    "port": REDIS_PORT,
    "db": REDIS_DB,
    "decode_responses": True  # 让返回值是 str，而不是 bytes
}
if REDIS_PASSWORD:  # 仅当有密码时设置
    redis_kwargs["password"] = REDIS_PASSWORD

redis_client = redis.Redis(**redis_kwargs)

class RedisTaskManager:
    @staticmethod
    def set(task_id, data, expire=3600):
        redis_client.set(task_id, json.dumps(data), ex=expire)

    @staticmethod
    def get(task_id):
        value = redis_client.get(task_id)
        return json.loads(value) if value else None

    @staticmethod
    def update_progress(task_id, percent, message=None):
        task = RedisTaskManager.get(task_id)
        if task:
            task.update({
                'result': percent,
                'status': 'deal',
                **({'message': message} if message else {})
            })
            RedisTaskManager.set(task_id, task)
