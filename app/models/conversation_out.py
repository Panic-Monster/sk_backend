from owl_common.base.model import BaseEntity
from datetime import datetime
from typing import Optional

class ConversationOut(BaseEntity):
    project_id: str
    client_id: str
    session_id: str
    app_key: str
    user_id: Optional[str] = None
    agent_id: str
    agent_version: str
    title: Optional[str] = None
    last_question: Optional[str] = None
    last_answer: Optional[str] = None
    last_message_at: datetime
    created_at: datetime
    updated_at: datetime
