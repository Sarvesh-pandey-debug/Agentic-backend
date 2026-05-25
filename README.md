# Yuno AI — Backend

FastAPI backend for the **AI Agent Orchestration Platform**.

Provides the REST API, agent runtime (LangGraph), database persistence, and messaging channel integrations.

---

## 🚀 Quick Start

```bash
# 1. Copy env and fill in your API keys
cp .env.example .env

# 2. Start with Docker Compose (Postgres + Redis + Backend)
docker compose up --build -d

# 3. API is live at:
# http://localhost:8000
# http://localhost:8000/docs  ← Swagger UI
```

### Run locally (without Docker)

```bash
# Install dependencies
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Make sure Postgres and Redis are running, then:
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

---

## 📁 Structure

```
backend/
├── app/
│   ├── api/routes/        # FastAPI route handlers
│   │   ├── agents.py      # Agent CRUD endpoints
│   │   └── workflows.py   # Workflow CRUD + run trigger
│   ├── models/            # SQLAlchemy ORM models
│   │   ├── agent.py
│   │   ├── workflow.py
│   │   ├── message.py
│   │   └── log.py
│   ├── schemas/           # Pydantic request/response schemas
│   ├── services/          # Business logic (AgentService, etc.)
│   ├── core/config.py     # Settings (env-based)
│   ├── db/database.py     # Async SQLAlchemy engine
│   └── main.py            # FastAPI app entry point
├── alembic/               # DB migrations (Phase 2+)
├── tests/                 # Unit & integration tests
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

---

## 📡 API Reference

### Agents
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/agents/` | Create agent |
| `GET` | `/api/v1/agents/` | List all agents |
| `GET` | `/api/v1/agents/{id}` | Get single agent |
| `PATCH` | `/api/v1/agents/{id}` | Update agent (partial) |
| `DELETE` | `/api/v1/agents/{id}` | Delete agent |
| `PATCH` | `/api/v1/agents/{id}/status` | Toggle active/inactive |

### Workflows
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/workflows/` | Create workflow |
| `GET` | `/api/v1/workflows/` | List workflows |
| `GET` | `/api/v1/workflows/{id}` | Get workflow |
| `PATCH` | `/api/v1/workflows/{id}` | Update workflow |
| `DELETE` | `/api/v1/workflows/{id}` | Delete workflow |
| `POST` | `/api/v1/workflows/{id}/runs` | Trigger workflow run |
| `GET` | `/api/v1/workflows/{id}/runs` | List runs |

---

## 🔑 Environment Variables

| Variable | Description | Required |
|---|---|---|
| `OPENAI_API_KEY` | OpenAI API key for LLM calls | ✅ |
| `POSTGRES_USER` | DB username | ✅ |
| `POSTGRES_PASSWORD` | DB password | ✅ |
| `POSTGRES_DB` | DB name | ✅ |
| `DATABASE_URL` | Full async DB URL | ✅ |
| `REDIS_URL` | Redis connection URL | ✅ |
| `TELEGRAM_BOT_TOKEN` | Telegram bot token (Phase 4) | Phase 4 |
| `SECRET_KEY` | App secret key | ✅ |

---

## 🏗️ Build Phases

| Phase | Status | What |
|---|---|---|
| 1 | ✅ Done | DB models, CRUD API |
| 2 | 🔄 Next | LangGraph agent runtime |
| 3 | ⏳ | Multi-agent workflow execution |
| 4 | ⏳ | Telegram integration |
| 5 | ⏳ | Live monitoring (WebSocket) |
| 6 | ⏳ | Tests + documentation |
