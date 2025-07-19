from contextlib import contextmanager
from typing import Iterator
from sqlalchemy.orm import Session
# from app.extensions.db_extension import db
from owl_admin.ext import db
from app.utils.exceptions import DatabaseError

@contextmanager
def session_scope() -> Iterator[Session]:
    """提供事务范围的数据库会话"""
    session = db.session
    try:
        yield session
        session.commit()
    except Exception as e:
        session.rollback()
        raise DatabaseError(f"Database operation failed: {str(e)}")
    finally:
        session.close()

def health_check() -> bool:
    """数据库健康检查"""
    try:
        with session_scope() as session:
            session.execute("SELECT 1")
        return True
    except Exception:
        return False

def paginate_query(query, page: int = 1, per_page: int = 20):
    """标准分页工具"""
    return query.paginate(
        page=page,
        per_page=per_page,
        error_out=False
    )