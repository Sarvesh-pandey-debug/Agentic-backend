from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class RunAgentRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=32000)
    session_id: Optional[str] = Field(None, max_length=100)


class RunAgentResponse(BaseModel):
    session_id: str
    user_message_id: str
    agent_message_id: str
    content: str
    tokens_used: int = 0
    cost_usd: float = 0.0


class MessageResponse(BaseModel):
    id: str
    agent_id: Optional[str]
    role: str
    content: str
    channel: str
    session_id: Optional[str]
    tokens_used: int
    is_error: bool
    created_at: datetime

    model_config = {"from_attributes": True}
