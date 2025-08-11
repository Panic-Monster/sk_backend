import importlib
import json
import pkgutil
from types import ModuleType

from flask import Flask, request
from flask_migrate import Migrate

from configs import AppConfig
from app.extensions.db_extension import init_db_extension
from app.utils.exceptions import register_error_handlers
import logging
import os, sys


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(PROJECT_ROOT)

def create_app(config_class=AppConfig) -> Flask:
    """应用工厂函数"""

    from owl_admin.ext import db, fredis, lm, cors, owl
    from owl_common.base.signal import app_completed

    # 初始化Flask核心
    app = Flask(__name__, static_folder='static')
    app.config.from_object(config_class)

    # 配置日志 若依框架已经注入日志对象了 owl_common/owl/log.py
    # configure_logging(app)

    # 注册请求参数
    register_request_logger(app)

    # 数据库迁移扩展
    migrate = Migrate()

    # 若依核心
    owl.init_app(app, PROJECT_ROOT)
    cors.init_app(app)
    fredis.init_app(app)
    db.init_app(app)
    migrate.init_app(app, db)
    lm.init_app(app)
    app_completed.send(app)

    # 初始化扩展
    # init_db_extension(app)

    # 注册蓝图
    register_blueprints(app)

    # 注册错误处理器
    # register_error_handlers(app)

    # 初始化CLI命令
    register_commands(app)

    from owl_system.service.sys_config import SysConfigService

    # print(app.url_map)
    print("Static folder:", app.static_folder)
    
    return app

def configure_logging(app: Flask):
    """日志配置"""
    if app.config.get("LOG_TO_FILE") and app.config.get("LOG_LEVEL"):
        handler = logging.FileHandler('app.log')
        handler.setFormatter(logging.Formatter(
            '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'
        ))
        app.logger.addHandler(handler)
        # INFO, WARNING, ERROR, CRITICAL
        # app.logger.info('处理 / 路由的请求')
        app.logger.setLevel(getattr(logging, app.config.get("LOG_LEVEL")))

def register_request_logger(app: Flask):

    @app.before_request
    def log_request_params():
        # 仅在不写文件时，才在控制台打印
        if app.config.get("LOG_TO_FILE"):
            return
        path = request.path
        method = request.method
        args = request.args.to_dict()
        try:
            body = request.get_json(silent=True) or {}
        except Exception:
            body = {}
        # 打印所有参数（URL + JSON）
        summary = {
            "method": method,
            "path": path,
            "args": args,
            "body": json.dumps(body, ensure_ascii=False) if isinstance(body, dict) else None
        }
        print("[request：] " + json.dumps(summary, ensure_ascii=False))

def register_blueprints(app: Flask):
    # """注册蓝图"""
    # app.register_blueprint(home_routers.bp)
    # # app.register_blueprint(user_routes.bp)
    # app.register_blueprint(message_routes.bp)
    # # 注册第三方接口路由
    # app.register_blueprint(thirdparty_routes.bp)
    # # # 注册会话列表路由
    # app.register_blueprint(conversation_routes.bp)
    # # 注册单点路由信息
    # app.register_blueprint(auth_routes.bp)
    # 动态导入并注册所有路由模块，不要在顶部导入，会和 Flask 的 import 机制冲突
    # 扫描app.routers包下所有子模块
    import app.routers as routers_pkg
    for finder, module_name, ispkg in pkgutil.iter_modules(routers_pkg.__path__):
        # 过滤掉 __init__、非路由模块
        if module_name.startswith('_'):
            continue
        # 动态 import
        # print(f"Registering module: {module_name}")
        module = importlib.import_module(f"{routers_pkg.__name__}.{module_name}")
        # 如果模块里定义了 Blueprint 实例 bp，就注册它
        bp = getattr(module, "bp", None)
        if bp:
            app.register_blueprint(bp)


def register_commands(app: Flask):
    """自定义CLI命令"""
    @app.cli.command("init-db")
    # @click.argument("file_path")
    # @click.option("--batch-size", default=100, help="批量插入数量")
    def init_db():
        """初始化数据库"""
        with app.app_context():
            db.create_all()
        print("Database initialized.")

    @app.cli.command("seed-db")
    def seed_db():
        """填充测试数据"""
        # 实现数据填充逻辑...
        print("Test data seeded.")

