from fastapi import APIRouter
from app.api.routes import agents, workflows

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(agents.router)
api_router.include_router(workflows.router)
