from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.database import get_db
from app.schemas.agent import AgentCreate, AgentUpdate, AgentResponse, AgentListResponse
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
    return agent
