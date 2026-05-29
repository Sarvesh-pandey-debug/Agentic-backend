"""Workflow CRUD + real multi-agent execution via WorkflowExecutor."""

import asyncio
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.workflow import Workflow, WorkflowRun, WorkflowStatus
from app.schemas.workflow import (
    WorkflowCreate, WorkflowUpdate,
    WorkflowResponse, WorkflowListResponse,
    WorkflowRunCreate, WorkflowRunResponse,
)

router = APIRouter(prefix="/workflows", tags=["Workflows"])


# ─── Workflow CRUD ─────────────────────────────────────────────────────────────

@router.post("/", response_model=WorkflowResponse, status_code=status.HTTP_201_CREATED)
async def create_workflow(payload: WorkflowCreate, db: AsyncSession = Depends(get_db)):
    workflow = Workflow(id=str(uuid.uuid4()), **payload.model_dump())
    db.add(workflow)
    await db.flush()
    await db.refresh(workflow)
    return workflow


@router.get("/", response_model=WorkflowListResponse)
async def list_workflows(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    templates_only: bool = Query(False),
    db: AsyncSession = Depends(get_db),
):
    query = select(Workflow)
    count_query = select(func.count(Workflow.id))
    if templates_only:
        query = query.where(Workflow.is_template == True)
        count_query = count_query.where(Workflow.is_template == True)

    total = (await db.execute(count_query)).scalar_one()
    items = (
        await db.execute(
            query.offset(skip).limit(limit).order_by(Workflow.created_at.desc())
        )
    ).scalars().all()
    return WorkflowListResponse(total=total, items=list(items))


@router.get("/{workflow_id}", response_model=WorkflowResponse)
async def get_workflow(workflow_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Workflow).where(Workflow.id == workflow_id))
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return workflow


@router.patch("/{workflow_id}", response_model=WorkflowResponse)
async def update_workflow(
    workflow_id: str, payload: WorkflowUpdate, db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Workflow).where(Workflow.id == workflow_id))
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(workflow, field, value)
    await db.flush()
    await db.refresh(workflow)
    return workflow


@router.delete("/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_workflow(workflow_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Workflow).where(Workflow.id == workflow_id))
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    await db.delete(workflow)


# ─── Workflow Runs ─────────────────────────────────────────────────────────────

async def _run_workflow_background(run_id: str) -> None:
    """
    Background coroutine: opens its own DB session and executes the workflow.
    Uses a fresh session so it doesn't share state with the HTTP request session.
    """
    from app.db.database import AsyncSessionLocal
    from app.services.workflow_executor import WorkflowExecutor

    async with AsyncSessionLocal() as session:
        async with session.begin():
            try:
                await WorkflowExecutor.execute(run_id, session)
            except Exception as exc:
                # Last-resort: mark run as failed so it doesn't hang in 'pending'
                from app.models.workflow import WorkflowRun, WorkflowRunStatus
                result = await session.execute(
                    select(WorkflowRun).where(WorkflowRun.id == run_id)
                )
                run = result.scalar_one_or_none()
                if run:
                    run.status = WorkflowRunStatus.failed
                    run.error_message = f"Unexpected executor error: {exc}"
                    run.completed_at = datetime.utcnow()
                raise


@router.post(
    "/{workflow_id}/runs",
    response_model=WorkflowRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Trigger a workflow run (real multi-agent execution)",
)
async def trigger_workflow_run(
    workflow_id: str,
    payload: WorkflowRunCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """
    Creates a WorkflowRun record and immediately dispatches execution as an
    asyncio background task.  Returns the run (status=pending) right away so
    the UI can start polling for updates.
    """
    result = await db.execute(select(Workflow).where(Workflow.id == workflow_id))
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")

    # Basic pre-flight: warn if graph is empty
    nodes = (workflow.graph_definition or {}).get("nodes", [])
    agent_nodes = [n for n in nodes if n.get("type") == "agent"]
    if not agent_nodes:
        raise HTTPException(
            status_code=400,
            detail=(
                "This workflow has no agent nodes. "
                "Open the Workflow Builder, drag agents onto the canvas, "
                "connect them, and save before running."
            ),
        )

    run = WorkflowRun(
        id=str(uuid.uuid4()),
        workflow_id=workflow_id,
        input_data=payload.input_data,
        started_at=datetime.utcnow(),
    )
    db.add(run)
    await db.flush()
    await db.refresh(run)

    # Dispatch real execution as a background task (non-blocking)
    background_tasks.add_task(_run_workflow_background, run.id)

    return run


@router.get(
    "/{workflow_id}/runs",
    response_model=list[WorkflowRunResponse],
    summary="List all runs for a workflow",
)
async def list_workflow_runs(workflow_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(WorkflowRun)
        .where(WorkflowRun.workflow_id == workflow_id)
        .order_by(WorkflowRun.created_at.desc())
    )
    return result.scalars().all()


@router.get(
    "/{workflow_id}/runs/{run_id}",
    response_model=WorkflowRunResponse,
    summary="Get a specific workflow run (poll for status updates)",
)
async def get_workflow_run(
    workflow_id: str,
    run_id: str,
    db: AsyncSession = Depends(get_db),
):
    """
    Poll this endpoint every 2-3 seconds after triggering a run.
    Status transitions: pending → running → completed | failed
    The output_data field is populated when status == completed.
    """
    result = await db.execute(
        select(WorkflowRun).where(
            WorkflowRun.id == run_id,
            WorkflowRun.workflow_id == workflow_id,
        )
    )
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return run
