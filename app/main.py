from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from app.core.config import settings
from app.db.database import init_db
from app.api import api_router
from app.services.seeder import seed_templates
from app.services.scheduler import start_scheduler, shutdown_scheduler, sync_scheduler_jobs


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    # Startup: create DB tables
    await init_db()
    print(f"✅  Database initialized")
    
    # Seed workflow templates and default template agents
    try:
        await seed_templates()
    except Exception as e:
        print(f"⚠️  Template seeding failed: {e}")
        
    # Start the agent scheduler
    try:
        start_scheduler()
        await sync_scheduler_jobs()
    except Exception as e:
        print(f"⚠️  Scheduler startup failed: {e}")
        
    yield
    
    # Shutdown: stop the scheduler
    try:
        shutdown_scheduler()
    except Exception as e:
        print(f"⚠️  Scheduler shutdown failed: {e}")
    print("👋  Shutting down")



app = FastAPI(
    title=settings.APP_NAME,
    description="AI Agent Orchestration Platform — Yuno AI Engineer Challenge",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# ─── CORS ─────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://frontend:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Routes ───────────────────────────────────────────────────────────────────
app.include_router(api_router)


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "ok", "service": settings.APP_NAME}
