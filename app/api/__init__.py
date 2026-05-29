from fastapi import APIRouter
from app.api.routes.agents import router as agents_router
from app.api.routes.workflows import router as workflows_router
from app.api.routes.monitor import router as monitor_router
from app.api.routes.messaging import router as messaging_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(agents_router)
api_router.include_router(workflows_router)
api_router.include_router(monitor_router)
api_router.include_router(messaging_router)
