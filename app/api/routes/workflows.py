from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.db.database import get_db
from app.models.workflow import Workflow, WorkflowRun, WorkflowStatus
from app.schemas.workflow import (
    WorkflowCreate, WorkflowUpdate,
    WorkflowResponse, WorkflowListResponse,
    WorkflowRunCreate, WorkflowRunResponse,
)
import uuid
from datetime import datetime

router = APIRouter(prefix="/workflows", tags=["Workflows"])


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
    items = (await db.execute(query.offset(skip).limit(limit).order_by(Workflow.created_at.desc()))).scalars().all()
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


@router.post("/{workflow_id}/runs", response_model=WorkflowRunResponse, status_code=201)
async def trigger_workflow_run(
    workflow_id: str, payload: WorkflowRunCreate, db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Workflow).where(Workflow.id == workflow_id))
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Workflow not found")

    run = WorkflowRun(
        id=str(uuid.uuid4()),
        workflow_id=workflow_id,
        input_data=payload.input_data,
        started_at=datetime.utcnow(),
    )
    db.add(run)
    await db.flush()
    await db.refresh(run)
    # TODO: dispatch to Celery task in Phase 3
    return run


@router.get("/{workflow_id}/runs", response_model=list[WorkflowRunResponse])
async def list_workflow_runs(workflow_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(WorkflowRun)
        .where(WorkflowRun.workflow_id == workflow_id)
        .order_by(WorkflowRun.created_at.desc())
    )
    return result.scalars().all()
