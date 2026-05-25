from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


# ─── Workflow Schemas ─────────────────────────────────────────────────────────
class WorkflowBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    graph_definition: dict = Field(default_factory=dict)
    is_template: bool = False
    template_name: Optional[str] = None


class WorkflowCreate(WorkflowBase):
    pass


class WorkflowUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    graph_definition: Optional[dict] = None
    status: Optional[str] = None


class WorkflowResponse(WorkflowBase):
    id: str
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class WorkflowListResponse(BaseModel):
    total: int
    items: list[WorkflowResponse]


# ─── WorkflowRun Schemas ──────────────────────────────────────────────────────
class WorkflowRunCreate(BaseModel):
    input_data: dict = Field(default_factory=dict)


class WorkflowRunResponse(BaseModel):
    id: str
    workflow_id: str
    status: str
    input_data: dict
    output_data: dict
    total_tokens: int
    total_cost_usd: float
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}
