import uuid as _uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.message import Message, MessageChannel, MessageRole
from app.schemas.agent import AgentCreate, AgentUpdate, AgentResponse, AgentListResponse
from app.schemas.message import MessageResponse, RunAgentRequest, RunAgentResponse
from app.services.agent_runtime import AgentRuntime
from app.services.agent_service import AgentService

router = APIRouter(prefix="/agents", tags=["Agents"])


@router.post(
    "/",
    response_model=AgentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new agent",
)
async def create_agent(
    payload: AgentCreate,
    db: AsyncSession = Depends(get_db),
):
    agent = await AgentService.create(db, payload)
    try:
        from app.services.scheduler import sync_scheduler_jobs
        await sync_scheduler_jobs()
    except Exception as e:
        print(f"⚠️ Failed to sync scheduler: {e}")
    return agent


@router.get(
    "/",
    response_model=AgentListResponse,
    summary="List all agents",
)
async def list_agents(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    status: str | None = Query(None, description="Filter by status: active, inactive, error"),
    db: AsyncSession = Depends(get_db),
):
    total, agents = await AgentService.get_all(db, skip=skip, limit=limit, status=status)
    return AgentListResponse(total=total, items=agents)


@router.get(
    "/{agent_id}",
    response_model=AgentResponse,
    summary="Get a single agent by ID",
)
async def get_agent(
    agent_id: str,
    db: AsyncSession = Depends(get_db),
):
    agent = await AgentService.get_by_id(db, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")
    return agent


@router.patch(
    "/{agent_id}",
    response_model=AgentResponse,
    summary="Update an agent (partial update)",
)
async def update_agent(
    agent_id: str,
    payload: AgentUpdate,
    db: AsyncSession = Depends(get_db),
):
    agent = await AgentService.update(db, agent_id, payload)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")
    try:
        from app.services.scheduler import sync_scheduler_jobs
        await sync_scheduler_jobs()
    except Exception as e:
        print(f"⚠️ Failed to sync scheduler: {e}")
    return agent


@router.delete(
    "/{agent_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an agent",
)
async def delete_agent(
    agent_id: str,
    db: AsyncSession = Depends(get_db),
):
    deleted = await AgentService.delete(db, agent_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")
    try:
        from app.services.scheduler import sync_scheduler_jobs
        await sync_scheduler_jobs()
    except Exception as e:
        print(f"⚠️ Failed to sync scheduler: {e}")


@router.patch(
    "/{agent_id}/status",
    response_model=AgentResponse,
    summary="Toggle agent status (active/inactive)",
)
async def set_agent_status(
    agent_id: str,
    new_status: str = Query(..., description="active | inactive | error"),
    db: AsyncSession = Depends(get_db),
):
    from app.models.agent import AgentStatus
    try:
        status_enum = AgentStatus(new_status)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid status: {new_status}")

    agent = await AgentService.set_status(db, agent_id, status_enum)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")
    
    # Sync scheduler status
    try:
        from app.services.scheduler import sync_scheduler_jobs
        await sync_scheduler_jobs()
    except Exception as e:
        print(f"⚠️ Failed to sync scheduler: {e}")
        
    return agent


# ─── Phase 2: Agent Runtime ───────────────────────────────────────────────────

@router.post(
    "/{agent_id}/run",
    response_model=RunAgentResponse,
    summary="Run agent with a user message (LangGraph execution)",
)
async def run_agent(
    agent_id: str,
    payload: RunAgentRequest,
    db: AsyncSession = Depends(get_db),
):
    agent = await AgentService.get_by_id(db, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")
    if agent.status != "active":
        raise HTTPException(status_code=400, detail="Agent must be active to run")

    session_id = payload.session_id or str(_uuid.uuid4())

    # Load prior conversation history for this session (last 20 msgs)
    hist_result = await db.execute(
        select(Message)
        .where(Message.agent_id == agent_id, Message.session_id == session_id)
        .order_by(Message.created_at.asc())
        .limit(20)
    )
    history = [
        {"role": m.role.value, "content": m.content}
        for m in hist_result.scalars().all()
    ]

    # Execute via LangGraph
    try:
        result = await AgentRuntime.run(agent, payload.message, history)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Agent execution failed: {exc}")

    # Persist messages
    now = datetime.utcnow()
    user_msg = Message(
        id=str(_uuid.uuid4()),
        agent_id=agent_id,
        role=MessageRole.user,
        content=payload.message,
        channel=MessageChannel.api,
        session_id=session_id,
        tokens_used=0,
        created_at=now,
    )
    agent_msg = Message(
        id=str(_uuid.uuid4()),
        agent_id=agent_id,
        role=MessageRole.agent,
        content=result["content"],
        channel=MessageChannel.api,
        session_id=session_id,
        tokens_used=result["tokens_used"],
        created_at=now,
    )
    db.add(user_msg)
    db.add(agent_msg)
    await db.flush()

    return RunAgentResponse(
        session_id=session_id,
        user_message_id=user_msg.id,
        agent_message_id=agent_msg.id,
        content=result["content"],
        tokens_used=result["tokens_used"],
        cost_usd=result["cost_usd"],
    )


@router.get(
    "/{agent_id}/messages",
    response_model=list[MessageResponse],
    summary="Get conversation history for an agent",
)
async def get_agent_messages(
    agent_id: str,
    session_id: Optional[str] = Query(None, description="Filter by session ID"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    agent = await AgentService.get_by_id(db, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")

    q = select(Message).where(Message.agent_id == agent_id)
    if session_id:
        q = q.where(Message.session_id == session_id)
    q = q.order_by(Message.created_at.asc()).offset(skip).limit(limit)
    result = await db.execute(q)
    return result.scalars().all()
