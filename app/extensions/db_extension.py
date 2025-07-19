# app/extensions/db_extension.py
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate

# 初始化SQLAlchemy（禁用修改跟踪以提升性能）
# db = SQLAlchemy(
#     engine_options={
#         "pool_pre_ping": True,
#         "pool_recycle": 3600,
#         "pool_size": 10,
#         "max_overflow": 20,
#         "connect_args": {"connect_timeout": 5}
#     }
# )

# 数据库迁移扩展
migrate = Migrate()

def init_db_extension(app):
    """延迟初始化所有扩展"""
    # db.init_app(app)
    # migrate.init_app(app, db)
    # 其他扩展初始化可以放在这里...