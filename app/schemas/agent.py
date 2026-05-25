from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


# ─── Base ─────────────────────────────────────────────────────────────────────
class AgentBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255, examples=["Customer Support Bot"])
    role: str = Field(..., min_length=1, max_length=255, examples=["Support Agent"])
    description: Optional[str] = None

    # LLM
    model: str = Field(default="gpt-4o-mini", examples=["gpt-4o-mini", "gpt-4o"])
    system_prompt: str = Field(..., min_length=1, examples=["You are a helpful support agent..."])
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int = Field(default=2048, ge=1, le=128000)

    # Capabilities
    tools: list[str] = Field(default_factory=list, examples=[["web_search", "calculator"]])
    skills: list[dict] = Field(default_factory=list)
    guardrails: dict = Field(default_factory=dict)

    # Memory
    memory_enabled: bool = True
    memory_config: dict = Field(default_factory=dict)

    # Schedule
    schedule_enabled: bool = False
    schedule_cron: Optional[str] = Field(None, examples=["0 9 * * 1-5"])

    # Channels
    channels: list[str] = Field(default_factory=list, examples=[["telegram"]])
    channel_config: dict = Field(default_factory=dict)

    # Interaction rules
    interaction_rules: dict = Field(default_factory=dict)


# ─── Create ───────────────────────────────────────────────────────────────────
class AgentCreate(AgentBase):
    pass


# ─── Update (all optional) ────────────────────────────────────────────────────
class AgentUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    role: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    model: Optional[str] = None
    system_prompt: Optional[str] = None
    temperature: Optional[float] = Field(None, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(None, ge=1, le=128000)
    tools: Optional[list[str]] = None
    skills: Optional[list[dict]] = None
    guardrails: Optional[dict] = None
    memory_enabled: Optional[bool] = None
    memory_config: Optional[dict] = None
    schedule_enabled: Optional[bool] = None
    schedule_cron: Optional[str] = None
    channels: Optional[list[str]] = None
    channel_config: Optional[dict] = None
    interaction_rules: Optional[dict] = None
    status: Optional[str] = None


# ─── Response ─────────────────────────────────────────────────────────────────
class AgentResponse(AgentBase):
    id: str
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ─── List Response ────────────────────────────────────────────────────────────
class AgentListResponse(BaseModel):
    total: int
    items: list[AgentResponse]
