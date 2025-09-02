# app/models/message.py
from datetime import datetime

from sqlalchemy import text
# from app.extensions.db_extension import db
from owl_admin.ext import db
class Message(db.Model):
    __tablename__ = 'message'
    
    __table_args__ = (
        db.Index('idx', 'session_id', 'created_at'),  # 搜索字段加索引
        # db.Index('idx_sort', 'created_at')  # 排序字段加索引
    )
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    appKey = db.Column('app_key', db.String(255), nullable=False)
    agentId = db.Column('agent_id', db.String(255), nullable=False)
    agentVersion = db.Column('agent_version', db.String(255), nullable=False)
    sessionId = db.Column('session_id', db.String(255), nullable=False)
    # 不能定义query，否则会导致SQLAlchemy无法正确地生成表结构
    question = db.Column('question', db.Text, nullable=False)
    answer = db.Column('answer', db.Text, nullable=False)
    files = db.Column('files', db.JSON)
    # 上传的文件信息，文件映射信息
    filesInfo = db.Column('files_info', db.JSON)
    createdAt = db.Column('created_at', db.DateTime, server_default=text('NOW()'), nullable=False)
    updatedAt = db.Column('updated_at', db.DateTime, server_default=text('NOW()'), onupdate=datetime.now, nullable=False)
    
    def __repr__(self):
        return f'<Message {self.id}>'