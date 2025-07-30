from app.models.message import Message
from owl_admin.ext import db
from app.models.conversation import Conversation
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import desc
from datetime import datetime

from owl_common.sqlalchemy.transaction import Transactional


class ConversationService:

    # 1. 创建 / 更新会话
    @staticmethod
    def upsert_from_message(data,project_id:str=None,client_id: str = None, current_user_id=None) -> None:
        """
        将 message 写入后，同步维护会话表（Conversation）；
        不在此处提交事务，外层需自己 commit/rollback。
        """
        print("[ConversationService] upsert_from_message: ", data)
        print("clientId:", client_id)
        try:
            # 1. 查询会话
            with db.session.no_autoflush:
                conv = (
                    db.session.query(Conversation)
                    .filter_by(session_id=data.sessionId)
                    .with_for_update()
                    .first()
                )
            # 2. 不存在则新增
            if not conv:
                conv = Conversation(
                    session_id    = data.sessionId,
                    project_id    = project_id,
                    client_id     = client_id,
                    app_key       = data.appKey,
                    user_id       = current_user_id,
                    agent_id      = data.agentId,
                    agent_version = data.agentVersion,
                    title         = (data.question or "")[:30]
                )
                db.session.add(conv)
            # 3. 刷新最新会话预览字段
            conv.last_question   = data.question
            conv.last_answer     = data.answer
            conv.last_message_at = datetime.now()
        except SQLAlchemyError as e:
            raise RuntimeError(f"[会话列表更新] 失败: {e}") from e

    # 2. 获取左侧会话列表
    @staticmethod
    def list(
             project_id: str,
             client_id: str,
             agent_id: str,
             agent_version: str,
             user_id: str | None = None,
             page: int = 1,
             per_page: int = 500):
        """
        列表查询：始终按 agent_id/agent_version 过滤，
        登录时再按 user_id，否则按匿名 client_id。
        """
        q = (Conversation.query
             .filter_by(project_id=project_id, agent_id=agent_id,agent_version=agent_version))
        if user_id:
            q = q.filter_by(user_id=user_id)
        else:
            q = q.filter_by(client_id=client_id, user_id=None)
        pagination = q.order_by(desc(Conversation.last_message_at)) \
            .paginate(page=page, per_page=per_page, error_out=False)
        return pagination

    # 3. 修改左侧列表标题
    @staticmethod
    @Transactional(db.session)
    def rename(session_id, new_title, client_id, user_id=None):
        filters = {"session_id": session_id}
        filters.update({"user_id": user_id} if user_id
                       else {"client_id": client_id})
        conv = Conversation.query.filter_by(**filters).first_or_404()
        conv.title = new_title

    @staticmethod
    @Transactional(db.session)
    def delete(session_id: str,
               client_id: str,
               user_id: str | None = None) -> None:
        # 1. 删除当前设备的会话
        # 如果是登录用户，则按 user_id，否则按 client_id
        filters = {"session_id": session_id}
        if user_id:
            filters["user_id"] = user_id
        else:
            filters["client_id"] = client_id
        conv = Conversation.query.filter_by(**filters).first_or_404()
        # 2. 删除该会话下所有消息
        Message.query.filter_by(sessionId=session_id) \
                     .delete(synchronize_session=False)
        # 3. 删除会话自己
        db.session.delete(conv)