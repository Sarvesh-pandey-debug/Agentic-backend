import uuid
from datetime import datetime
from sqlalchemy import String, Text, JSON, Boolean, DateTime, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column
from app.db.database import Base
import enum


class AgentStatus(str, enum.Enum):
    active = "active"
    inactive = "inactive"
    error = "error"


class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # LLM config
    model: Mapped[str] = mapped_column(String(100), default="gpt-4o-mini")
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    temperature: Mapped[float] = mapped_column(default=0.7)
    max_tokens: Mapped[int] = mapped_column(default=2048)

    # Tools & capabilities
    tools: Mapped[list] = mapped_column(JSON, default=list)         # list of tool names
    skills: Mapped[list] = mapped_column(JSON, default=list)        # custom skill configs
    guardrails: Mapped[dict] = mapped_column(JSON, default=dict)    # safety limits

    # Memory config
    memory_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    memory_config: Mapped[dict] = mapped_column(JSON, default=dict)

    # Scheduling
    schedule_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    schedule_cron: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Channels (e.g. ["telegram", "slack"])
    channels: Mapped[list] = mapped_column(JSON, default=list)
    channel_config: Mapped[dict] = mapped_column(JSON, default=dict)

    # Interaction rules
    interaction_rules: Mapped[dict] = mapped_column(JSON, default=dict)

    # Status
    status: Mapped[AgentStatus] = mapped_column(
        SAEnum(AgentStatus), default=AgentStatus.active
    )

    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    def __repr__(self) -> str:
        return f"<Agent id={self.id} name={self.name}>"
