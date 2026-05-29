"""Phase 5 — Live Monitoring Stats & Feed"""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.agent import Agent, AgentStatus
from app.models.message import Message
from app.models.workflow import Workflow, WorkflowRun, WorkflowRunStatus, WorkflowStatus

router = APIRouter(prefix="/monitor", tags=["Monitor"])


class AgentStats(BaseModel):
    total: int; active: int; inactive: int; error: int

class MessageStats(BaseModel):
    total: int; last_24h: int

class WorkflowStats(BaseModel):
    total: int; draft: int; active: int; archived: int

class RunStats(BaseModel):
    total: int; pending: int; running: int; completed: int; failed: int

class TokenStats(BaseModel):
    total_used: int; estimated_cost_usd: float

class PlatformStats(BaseModel):
    agents: AgentStats
    messages: MessageStats
    workflows: WorkflowStats
    runs: RunStats
    tokens: TokenStats
    generated_at: str


@router.get("/stats", response_model=PlatformStats, summary="Aggregate platform statistics")
async def get_stats(db: AsyncSession = Depends(get_db)):
    async def count(q): return (await db.execute(q)).scalar_one() or 0

    since_24h = datetime.utcnow() - timedelta(hours=24)

    agents = AgentStats(
        total=await count(select(func.count(Agent.id))),
        active=await count(select(func.count(Agent.id)).where(Agent.status == AgentStatus.active)),
        inactive=await count(select(func.count(Agent.id)).where(Agent.status == AgentStatus.inactive)),
        error=await count(select(func.count(Agent.id)).where(Agent.status == AgentStatus.error)),
    )
    messages = MessageStats(
        total=await count(select(func.count(Message.id))),
        last_24h=await count(select(func.count(Message.id)).where(Message.created_at >= since_24h)),
    )
    workflows = WorkflowStats(
        total=await count(select(func.count(Workflow.id))),
        draft=await count(select(func.count(Workflow.id)).where(Workflow.status == WorkflowStatus.draft)),
        active=await count(select(func.count(Workflow.id)).where(Workflow.status == WorkflowStatus.active)),
        archived=await count(select(func.count(Workflow.id)).where(Workflow.status == WorkflowStatus.archived)),
    )
    runs = RunStats(
        total=await count(select(func.count(WorkflowRun.id))),
        pending=await count(select(func.count(WorkflowRun.id)).where(WorkflowRun.status == WorkflowRunStatus.pending)),
        running=await count(select(func.count(WorkflowRun.id)).where(WorkflowRun.status == WorkflowRunStatus.running)),
        completed=await count(select(func.count(WorkflowRun.id)).where(WorkflowRun.status == WorkflowRunStatus.completed)),
        failed=await count(select(func.count(WorkflowRun.id)).where(WorkflowRun.status == WorkflowRunStatus.failed)),
    )
    total_tokens = await count(select(func.sum(Message.tokens_used)))
    tokens = TokenStats(total_used=int(total_tokens), estimated_cost_usd=round(total_tokens * 0.00000015, 6))

    return PlatformStats(
        agents=agents, messages=messages, workflows=workflows,
        runs=runs, tokens=tokens, generated_at=datetime.utcnow().isoformat(),
    )


@router.get("/recent-messages", summary="Recent messages feed")
async def recent_messages(limit: int = 15, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Message).order_by(Message.created_at.desc()).limit(limit))
    return [
        {"id": m.id, "agent_id": m.agent_id, "role": m.role.value, "content": m.content[:180],
         "channel": m.channel.value, "session_id": m.session_id, "tokens_used": m.tokens_used,
         "created_at": m.created_at.isoformat()}
        for m in result.scalars().all()
    ]


@router.get("/recent-runs", summary="Recent workflow runs")
async def recent_runs(limit: int = 10, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(WorkflowRun).order_by(WorkflowRun.created_at.desc()).limit(limit))
    return [
        {"id": r.id, "workflow_id": r.workflow_id, "status": r.status.value,
         "total_tokens": r.total_tokens, "total_cost_usd": r.total_cost_usd,
         "error_message": r.error_message,
         "started_at": r.started_at.isoformat() if r.started_at else None,
         "completed_at": r.completed_at.isoformat() if r.completed_at else None,
         "created_at": r.created_at.isoformat()}
        for r in result.scalars().all()
    ]
