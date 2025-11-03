import json
import os
from pathlib import Path
from dotenv import load_dotenv

env = os.getenv('APP_ENV', 'dev').lower()
# print('')
# print('env = ', env)
# print('')
dotenv_file_path = Path(f'configs/.env.{env}').resolve()
load_dotenv(dotenv_file_path)  # 加载.env文件

# 自定义解析函数
def parse_value(value, default_value=None):
    if value == None:
        return default_value
    val = os.getenv(value)
    try:
        return json.loads(val)
    except:
        return val

class AppConfig:
    # 应用
    PORT = parse_value('PORT', 5000)
    DEBUG = parse_value('DEBUG', False)
    TIQU_SIZE = parse_value('TIQU_SIZE', 1)
    TUILI_SIZE = parse_value('TUILI_SIZE', 1)
    PROCESS_POOL_SIZE = parse_value('PROCESS_POOL_SIZE', 1)
    cpu_count = os.cpu_count()
    if PROCESS_POOL_SIZE > cpu_count:
        print(f'进程池大小不能超过CPU数量 = {cpu_count}')
        PROCESS_POOL_SIZE = cpu_count
    PROCESS_THREAD_POOL_SIZE = parse_value('PROCESS_THREAD_POOL_SIZE', 1)
    THREAD_POOL_SIZE = parse_value('THREAD_POOL_SIZE', 1)
    REQUEST_TIMEOUT = parse_value('REQUEST_TIMEOUT', 180)
    
    # msyql
    DB_USER=parse_value('DB_USER')
    DB_PASSWORD=parse_value('DB_PASSWORD')
    DB_HOST=parse_value('DB_HOST')
    DB_PORT=parse_value('DB_PORT')
    DB_NAME=parse_value('DB_NAME')
    SQLALCHEMY_DATABASE_URI = (
        f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}"
        f"@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    )
    # SQLALCHEMY_DATABASE_URI = f'mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}'
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 3600,
        "pool_size": 10,
        "max_overflow": 5
    }
    SQLALCHEMY_TRACK_MODIFICATIONS = False


    # redis
    REDIS_HOST = parse_value("REDIS_HOST")
    REDIS_PORT = parse_value("REDIS_PORT")
    REDIS_DB = parse_value("REDIS_DB")
    REDIS_PASSWORD = parse_value("REDIS_PASSWORD")

    # logging
    LOG_TO_FILE=parse_value('LOG_TO_FILE')
    # INFO, WARNING, ERROR, CRITICAL
    LOG_LEVEL=parse_value('LOG_LEVEL')
    
    # 绘图服务
    DRAW_SERVICE=parse_value('DRAW_SERVICE') # 绘图服务地址
    DRAW_IMAGE_SERVICE=parse_value('DRAW_IMAGE_SERVICE') # 绘图图片服务地址
    DRAW_IMAGE_PREFIX = parse_value('DRAW_IMAGE_PREFIX') # 绘图图片前缀
    DRAW_DEFAULT_ENABLED=parse_value('DRAW_DEFAULT_ENABLED', False) # 是否启用默认绘图

    # 计算书服务
    COUNT_SERVICE = parse_value('COUNT_SERVICE') # 计算书服务地址

    # OCR服务
    OCR_SERVICE = parse_value('OCR_SERVICE')
    
    # 人工智能平台服务
    LMP_CLOUD_IAS_SERVER = parse_value('LMP_CLOUD_IAS_SERVER')
    LMP_CLOUD_IAS_AUTHORIZATION = parse_value('LMP_CLOUD_IAS_AUTHORIZATION')
    LMP_CLOUD_IAS_CHAT_SUBPATH = parse_value('LMP_CLOUD_IAS_CHAT_SUBPATH')
    LMP_CLOUD_IAS_RESPONSE_TYPE = parse_value('LMP_CLOUD_IAS_RESPONSE_TYPE')
    LMP_CLOUD_IAS_MODEL_SUBPATH = parse_value('LMP_CLOUD_IAS_MODEL_SUBPATH')
    XLM_GATEWAY_JSVHHG_SERVICE = parse_value('XLM_GATEWAY_JSVHHG_SERVICE')
    XLM_GATEWAY_JSVHHG_AUTHORIZATION = parse_value('XLM_GATEWAY_JSVHHG_AUTHORIZATION')
    LMP_CLOUD_IAS_SERVERS = parse_value('LMP_CLOUD_IAS_SERVERS')
    LMP_CLOUD_IAS_MAIN_SERVER_MAP = {a.get('server'): a for a in LMP_CLOUD_IAS_SERVERS if not a.get('backup')}
    LMP_CLOUD_IAS_BACKUP_SERVER_MAP = {a.get('server'): a for a in LMP_CLOUD_IAS_SERVERS if a.get('backup')}
    LMP_CLOUD_IAS_SERVER_EXPIRE_TIME = parse_value('LMP_CLOUD_IAS_SERVER_EXPIRE_TIME')
    LMP_CLOUD_IAS_SERVER_USER_ID_KEY = parse_value('LMP_CLOUD_IAS_SERVER_USER_ID_KEY')
    
    # 大模型服务
    BIGMODEL_SERVICES = parse_value('BIGMODEL_SERVICES')

    # 审查大模型配置（为了和其他区分，先使用独立的配置）
    CHECK_BIGMODEL_SERVICES = parse_value('CHECK_BIGMODEL_SERVICES')

    #单点登录服务
    SSO_URL = parse_value('SSO_URL')  # SSO服务基础URL
    CLIENT_ID = parse_value('CLIENT_ID')  # 客户端ID
    CALLBACK_URL = parse_value('CALLBACK_URL')  # 登录回调地址
    LOGOUT_CALLBACK_URL = parse_value('LOGOUT_CALLBACK_URL')  # 注销回调地址

    # 其他地址直接拼接
    SSO_AUTHORIZE_URL = f"{SSO_URL}/oauth2.0/authorize"  # 获取授权地址
    SSO_USERINFO_URL = f"{SSO_URL}/oauth2.0/profile" # 获取用户信息地址
    SSO_TOKEN_URL = f"{SSO_URL}/oauth2.0/accessToken" # 获取访问令牌地址
    LOGOUT_URL = f"{SSO_URL}/logout" # 注销地址
    
    
    # BIGMODEL_SERVICE = parse_value('BIGMODEL_SERVICE')
    # BIGMODEL_AUTHORIZATION = parse_value('BIGMODEL_AUTHORIZATION')
    # BIGMODEL_MODEL = parse_value('BIGMODEL_MODEL')
    # BIGMODEL_MIN_TEMPERATURE = parse_value('BIGMODEL_MIN_TEMPERATURE', 0)
    # BIGMODEL_RESPONSE = parse_value('BIGMODEL_RESPONSE', 0)
    # print(111)
    
    # 组合型配置
    # @property
    # def SQLALCHEMY_DATABASE_URI(self):
    #     return (
    #         f"postgresql://{'DB_USER')}:{'DB_PASS')}"
    #         f"@{'DB_HOST')}:{'DB_PORT')}"
    #         f"/{'DB_NAME')}"
    #     )
    
    # 环境特定配置
    # @property
    # def CACHE_CONFIG(self):
    #     return {
    #         'CACHE_TYPE': 'redis' if 'REDIS_URL') else 'simple',
    #         'CACHE_REDIS_URL': 'REDIS_URL')
    #     }
        
    # @classmethod
    # def get_current_config(cls) -> Type['AppConfig']:
    #     """根据FLASK_DEBUG获取当前配置类"""
    #     env = 'FLASK_DEBUG', 'development').lower()
    #     return config_dict.get(env, DevelopmentConfig)
# app_config.__dict__
app_config = AppConfig()