from pathlib import Path

# 项目根目录（sk_backend）
BASE_DIR = Path(__file__).resolve().parents[2]

# app 目录
APP_DIR = BASE_DIR / "app"

# 静态目录
STATIC_DIR = APP_DIR / "static"


def get_app_dir() -> Path:
    """返回 app 目录"""
    return APP_DIR


def get_static_dir() -> Path:
    """返回 app/static 目录"""
    return STATIC_DIR


def get_tables_dir(scheme_type: str | None = None) -> Path:
    """返回静态表格目录"""
    return STATIC_DIR / "tables" / (scheme_type or "跨输电线")
