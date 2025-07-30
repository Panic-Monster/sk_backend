# app/services/message_service.py
from sqlalchemy.exc import SQLAlchemyError
from app.models.message import Message
from app.utils.database import paginate_query
from app.utils.exceptions import DatabaseError
# from app.extensions.db_extension import db
from owl_admin.ext import db
from app.utils.jsonUtil import toJson
from app.services.conversation_service import ConversationService
from owl_common.utils import security_util
from owl_common.utils.base import UtilException

class MessageService:
    @staticmethod
    def create(data: dict,project_id:str = None, client_id: str = None) -> Message:
        try:
            with db.session.begin():
                msg = Message(**data)
                db.session.add(msg)
                # 取当前登录用户 ID（可 None）
                try:
                    uid = security_util.get_username()
                except UtilException:
                    uid = None
                # 同一事务内同步更新会话表
                ConversationService.upsert_from_message(msg,project_id, client_id, uid)
            return msg
        except SQLAlchemyError as e:
            # 事务已自动 rollback
            raise DatabaseError(f"[Message create] 失败: {e}") from e

    @staticmethod
    def select_by_id(id: int) -> Message:
        return Message.query.get_or_404(id)

    @staticmethod
    def update_by_id(id: int, data: dict) -> Message:
        message = Message.query.get_or_404(id)
        try:
            for k,v in data:
                if hasattr(message,k):
                    setattr(message,k,v)
            db.session.commit()
            return message
        except SQLAlchemyError as e:
            db.session.rollback()
            raise DatabaseError(str(e))

    @staticmethod
    def delete_by_id(id: int) -> None:
        message = Message.query.get_or_404(id)
        try:
            db.session.delete(message)
            db.session.commit()
        except SQLAlchemyError as e:
            db.session.rollback()
            raise DatabaseError(str(e))
        
    @staticmethod
    def select_by_page(page, per_page, data={}, sort_by=None, order='asc'):
        # 基础查询
        query = Message.query
        
        # 添加过滤条件
        for k,v in data.items():
            if v is not None and hasattr(Message, k):
                # query = query.filter(getattr(Message, k).like(f'%{v}%'))
                query = query.filter(getattr(Message, k) == v)
        
        # 排序处理
        
        if sort_by and isinstance(sort_by, str) and hasattr(Message, sort_by):
            sort_column = getattr(Message, sort_by, None)
            if sort_column:
                query = query.order_by(
                    sort_column.asc() if order == 'asc' else sort_column.desc()
                )
        
        # 应用分页
        pagination = query.paginate(
            page=page,
            per_page=per_page,
            error_out=False
        )
        # print(11)
        
        # 构建响应数据
        return {
            'list': [toJson(a.__dict__) for a in pagination.items],
            'total': pagination.total,
            'pages': pagination.pages,
            'page': page,
            'per_page': per_page,
            'has_next': pagination.has_next,
            'has_prev': pagination.has_prev
        }
