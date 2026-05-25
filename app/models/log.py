import uuid
from datetime import datetime
from sqlalchemy import String, Text, JSON, DateTime, Enum as SAEnum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from app.db.database import Base
import enum


class LogLevel(str, enum.Enum):
    debug = "debug"
    info = "info"
    warning = "warning"
    error = "error"


class LogEventType(str, enum.Enum):
    agent_start = "agent_start"
    agent_end = "agent_end"
    tool_call = "tool_call"
    tool_result = "tool_result"
    llm_call = "llm_call"
    llm_response = "llm_response"
    agent_message = "agent_message"
    workflow_start = "workflow_start"
    workflow_end = "workflow_end"
    error = "error"


class Log(Base):
    __tablename__ = "logs"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )

    # Optional links
    agent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    workflow_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workflow_runs.id", ondelete="SET NULL"), nullable=True, index=True
    )

    level: Mapped[LogLevel] = mapped_column(SAEnum(LogLevel), default=LogLevel.info)
    event_type: Mapped[LogEventType] = mapped_column(SAEnum(LogEventType), nullable=False)

    message: Mapped[str] = mapped_column(Text, nullable=False)

    # Arbitrary structured data (tool inputs/outputs, token counts, etc.)
    metadata_: Mapped[dict] = mapped_column("metadata", JSON, default=dict)

    # Token usage for this log entry (if applicable)
    tokens_used: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float] = mapped_column(default=0.0)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
