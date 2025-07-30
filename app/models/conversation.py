from owl_admin.ext import db
from datetime import datetime
from typing import Dict, Any

class Conversation(db.Model):
    __tablename__ = 'conversation'
    __table_args__ = {
        'comment': '用户会话记录表',
        'mysql_charset': 'utf8mb4',
        'mysql_engine': 'InnoDB'
    }
    id = db.Column(db.Integer, primary_key=True, comment='自增主键ID')
    project_id = db.Column(db.String(100), nullable=False, comment='项目ID')
    client_id = db.Column(db.String(100),nullable=False, comment='客户端ID')
    # 会话唯一标识，通常是 UUID 或其他唯一字符串
    session_id = db.Column(db.String(255), unique=True, nullable=False, comment='会话唯一标识')
    app_key = db.Column(db.String(255), nullable=False, comment='应用标识')
    user_id = db.Column(db.String(100), nullable=True, comment='用户ID')
    agent_id = db.Column(db.String(255), nullable=False, comment='AI代理标识')
    agent_version = db.Column(db.String(255), nullable=False, comment='代理版本')
    title = db.Column(db.String(255), comment='会话标题')
    last_question = db.Column(db.Text, comment='最后问题内容')
    last_answer = db.Column(db.Text, comment='最后回答内容')
    last_message_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(),
        comment='最后消息时间'
    )
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(),
        comment='创建时间'
    )
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(),
        onupdate=lambda: datetime.now(),
        comment='更新时间'
    )

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {c.name: getattr(self, c.name) for c in self.__table__.columns}

    def __repr__(self) -> str:
        return f'<Conversation {self.session_id}>'