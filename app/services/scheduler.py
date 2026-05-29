"""
Agent Scheduling Service
=========================
Periodically checks for agents that have scheduling enabled (via schedule_cron),
and triggers their actions or logs a tick using APScheduler.
"""

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select
from app.db.database import AsyncSessionLocal
from app.models.agent import Agent, AgentStatus
from app.services.agent_runtime import AgentRuntime
import logging

logger = logging.getLogger("scheduler")
scheduler = AsyncIOScheduler()

async def run_scheduled_agent(agent_id: str):
    """
    Background job triggered by cron. Loads agent state and triggers an execution cycle.
    """
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(Agent).where(Agent.id == agent_id))
        agent = result.scalar_one_or_none()
        if not agent or agent.status != AgentStatus.active:
            logger.info(f"Scheduled agent {agent_id} not active or not found. Skipping.")
            return
        
        logger.info(f"Running scheduled tick for Agent: {agent.name}")
        # Run a default tick prompt to keep memory or perform automated tasks
        try:
            res = await AgentRuntime.run(
                agent=agent,
                user_message="Perform your scheduled routine check. Output your current state/findings."
            )
            logger.info(f"Agent {agent.name} scheduled run complete. Tokens: {res['tokens_used']}")
        except Exception as e:
            logger.error(f"Failed to execute scheduled agent {agent.name}: {e}")

async def sync_scheduler_jobs():
    """
    Queries active agents with schedules enabled and schedules/reschedules them in APScheduler.
    """
    # Remove all current jobs to sync clean
    scheduler.remove_all_jobs()
    
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Agent).where(
                Agent.schedule_enabled == True,
                Agent.status == AgentStatus.active,
                Agent.schedule_cron != None
            )
        )
        agents = result.scalars().all()
        for agent in agents:
            cron_str = agent.schedule_cron
            try:
                trigger = CronTrigger.from_crontab(cron_str)
                scheduler.add_job(
                    run_scheduled_agent,
                    trigger=trigger,
                    args=[agent.id],
                    id=f"agent-{agent.id}",
                    replace_existing=True
                )
                logger.info(f"Scheduled agent '{agent.name}' with cron: '{cron_str}'")
            except Exception as e:
                logger.error(f"Failed to schedule agent '{agent.name}' with cron '{cron_str}': {e}")

def start_scheduler():
    if not scheduler.running:
        scheduler.start()
        logger.info("APScheduler started successfully.")

def shutdown_scheduler():
    if scheduler.running:
        scheduler.shutdown()
        logger.info("APScheduler shut down.")
