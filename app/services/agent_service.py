from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.models.agent import Agent, AgentStatus
from app.schemas.agent import AgentCreate, AgentUpdate
import uuid


class AgentService:
    """Business logic for Agent CRUD operations."""

    @staticmethod
    async def create(db: AsyncSession, payload: AgentCreate) -> Agent:
        agent = Agent(
            id=str(uuid.uuid4()),
            **payload.model_dump()
        )
        db.add(agent)
        await db.flush()
        await db.refresh(agent)
        return agent

    @staticmethod
    async def get_by_id(db: AsyncSession, agent_id: str) -> Optional[Agent]:
        result = await db.execute(select(Agent).where(Agent.id == agent_id))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_all(
        db: AsyncSession,
        skip: int = 0,
        limit: int = 50,
        status: Optional[str] = None,
    ) -> tuple[int, list[Agent]]:
        query = select(Agent)
        count_query = select(func.count(Agent.id))

        if status:
            query = query.where(Agent.status == status)
            count_query = count_query.where(Agent.status == status)

        count_result = await db.execute(count_query)
        total = count_result.scalar_one()

        query = query.offset(skip).limit(limit).order_by(Agent.created_at.desc())
        result = await db.execute(query)
        agents = result.scalars().all()
        return total, list(agents)

    @staticmethod
    async def update(
        db: AsyncSession, agent_id: str, payload: AgentUpdate
    ) -> Optional[Agent]:
        agent = await AgentService.get_by_id(db, agent_id)
        if not agent:
            return None

        update_data = payload.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(agent, field, value)

        await db.flush()
        await db.refresh(agent)
        return agent

    @staticmethod
    async def delete(db: AsyncSession, agent_id: str) -> bool:
        agent = await AgentService.get_by_id(db, agent_id)
        if not agent:
            return False
        await db.delete(agent)
        return True

    @staticmethod
    async def set_status(
        db: AsyncSession, agent_id: str, status: AgentStatus
    ) -> Optional[Agent]:
        agent = await AgentService.get_by_id(db, agent_id)
        if not agent:
            return None
        agent.status = status
        await db.flush()
        await db.refresh(agent)
        return agent
