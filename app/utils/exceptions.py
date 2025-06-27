from functools import wraps
from http import HTTPStatus
from typing import Any, Dict
from flask import jsonify

class APIError(Exception):
    """基础API异常类"""
    
    def __init__(
        self,
        messages: str = "Internal Server Error",
        status_code: int = HTTPStatus.INTERNAL_SERVER_ERROR,
        payload: Dict[str, Any] = None
    ):
        super().__init__()
        self.messages = messages
        self.status_code = status_code
        self.payload = payload or {}

    def to_dict(self) -> Dict[str, Any]:
        """转换为API响应格式"""
        rv = dict(self.payload)
        rv["messages"] = self.messages
        rv["status_code"] = self.status_code
        return rv

class DatabaseError(APIError):
    """数据库操作异常"""
    def __init__(self, messages: str = "Database operation failed"):
        super().__init__(
            messages=messages,
            status_code=HTTPStatus.INTERNAL_SERVER_ERROR
        )

class NotFoundError(APIError):
    """资源不存在异常"""
    def __init__(self, resource: str = "Resource"):
        super().__init__(
            messages=f"{resource} not found",
            status_code=HTTPStatus.NOT_FOUND
        )

def register_error_handlers(app):
    """全局异常处理器注册"""
    
    @app.errorhandler(APIError)
    def handle_api_error(e: APIError):
        return jsonify(e.to_dict()), e.status_code

    @app.errorhandler(404)
    def handle_404(e):
        return jsonify({
            "messages": "Endpoint not found",
            "status_code": HTTPStatus.NOT_FOUND
        }), HTTPStatus.NOT_FOUND

    @app.errorhandler(500)
    def handle_500(e):
        return jsonify({
            "messages": "Internal server error",
            "status_code": HTTPStatus.INTERNAL_SERVER_ERROR
        }), HTTPStatus.INTERNAL_SERVER_ERROR
        
def handle_error(f):
    """统一错误处理装饰器"""
    @wraps(f)
    def wrapper(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except APIError as e:
            return jsonify(e.to_dict()), e.status_code
        except Exception as e:
            return jsonify({
                "messages": str(e),
                "status_code": HTTPStatus.INTERNAL_SERVER_ERROR
            }), HTTPStatus.INTERNAL_SERVER_ERROR
    return wrapper