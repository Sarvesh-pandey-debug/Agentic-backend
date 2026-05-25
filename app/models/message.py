import uuid
from datetime import datetime
from sqlalchemy import String, Text, JSON, DateTime, Enum as SAEnum, ForeignKey, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from app.db.database import Base
import enum


class MessageRole(str, enum.Enum):
    user = "user"
    agent = "agent"
    system = "system"


class MessageChannel(str, enum.Enum):
    telegram = "telegram"
    slack = "slack"
    whatsapp = "whatsapp"
    internal = "internal"   # agent-to-agent messages
    api = "api"             # direct API calls


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )

    # Which agent handled or sent this message
    agent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # Optionally linked to a workflow run
    workflow_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workflow_runs.id", ondelete="SET NULL"), nullable=True
    )

    role: Mapped[MessageRole] = mapped_column(SAEnum(MessageRole), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    channel: Mapped[MessageChannel] = mapped_column(
        SAEnum(MessageChannel), default=MessageChannel.api
    )

    # External channel metadata (e.g. telegram chat_id, sender username)
    channel_metadata: Mapped[dict] = mapped_column(JSON, default=dict)

    # Session/thread grouping
    session_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)

    # Token usage for this specific message
    tokens_used: Mapped[int] = mapped_column(default=0)

    is_error: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
