"""Monitor stats + messaging endpoint tests — Phase 4 & 5 coverage."""
import pytest
from httpx import AsyncClient

from tests.conftest import AGENT_PAYLOAD


# ─── Monitor Stats ────────────────────────────────────────────────────────────

async def test_monitor_stats_schema(client: AsyncClient):
    r = await client.get("/api/v1/monitor/stats")
    assert r.status_code == 200
    data = r.json()
    assert "agents" in data
    assert "messages" in data
    assert "workflows" in data
    assert "runs" in data
    assert "tokens" in data
    assert "generated_at" in data


async def test_monitor_stats_agents_count(client: AsyncClient):
    # Before creating any agents
    r0 = await client.get("/api/v1/monitor/stats")
    before = r0.json()["agents"]["total"]

    await client.post("/api/v1/agents/", json=AGENT_PAYLOAD)

    r1 = await client.get("/api/v1/monitor/stats")
    after = r1.json()["agents"]["total"]

    assert after == before + 1


async def test_monitor_stats_active_agents(client: AsyncClient):
    await client.post("/api/v1/agents/", json=AGENT_PAYLOAD)
    r = await client.get("/api/v1/monitor/stats")
    assert r.json()["agents"]["active"] >= 1


async def test_monitor_stats_tokens_non_negative(client: AsyncClient):
    r = await client.get("/api/v1/monitor/stats")
    assert r.json()["tokens"]["total_used"] >= 0
    assert r.json()["tokens"]["estimated_cost_usd"] >= 0.0


async def test_monitor_stats_workflows_count(client: AsyncClient):
    wf_payload = {
        "name": "Monitor Test WF",
        "graph_definition": {"nodes": [], "edges": []},
        "status": "draft",
        "is_template": False,
    }
    r0 = await client.get("/api/v1/monitor/stats")
    before = r0.json()["workflows"]["total"]

    await client.post("/api/v1/workflows/", json=wf_payload)

    r1 = await client.get("/api/v1/monitor/stats")
    assert r1.json()["workflows"]["total"] == before + 1


# ─── Recent Messages ──────────────────────────────────────────────────────────

async def test_recent_messages_returns_list(client: AsyncClient):
    r = await client.get("/api/v1/monitor/recent-messages")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


async def test_recent_messages_limit(client: AsyncClient):
    r = await client.get("/api/v1/monitor/recent-messages", params={"limit": 3})
    assert r.status_code == 200
    assert len(r.json()) <= 3


async def test_recent_messages_schema(client: AsyncClient):
    # Trigger a run to create messages (requires no OpenAI key so agent_run will fail, but endpoint itself works)
    r = await client.get("/api/v1/monitor/recent-messages", params={"limit": 1})
    assert r.status_code == 200
    for msg in r.json():
        assert "id" in msg
        assert "role" in msg
        assert "content" in msg
        assert "created_at" in msg


# ─── Recent Runs ──────────────────────────────────────────────────────────────

async def test_recent_runs_returns_list(client: AsyncClient):
    r = await client.get("/api/v1/monitor/recent-runs")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


async def test_recent_runs_after_trigger(client: AsyncClient):
    wf_r = await client.post("/api/v1/workflows/", json={
        "name": "Run Test WF",
        "graph_definition": {"nodes": [], "edges": []},
        "status": "draft", "is_template": False,
    })
    wf_id = wf_r.json()["id"]
    await client.post(f"/api/v1/workflows/{wf_id}/runs", json={"input_data": {}})

    r = await client.get("/api/v1/monitor/recent-runs")
    assert r.status_code == 200
    assert len(r.json()) >= 1
    assert any(run["workflow_id"] == wf_id for run in r.json())


# ─── Messaging endpoints ──────────────────────────────────────────────────────

async def test_telegram_webhook_no_message(client: AsyncClient):
    """Webhook with no message body should return ok:True gracefully."""
    r = await client.post("/api/v1/messaging/telegram/webhook", json={"update_id": 1})
    assert r.status_code == 200
    assert r.json()["ok"] is True


async def test_telegram_webhook_info_no_token(client: AsyncClient):
    """Webhook info without bot token returns safe response."""
    r = await client.get("/api/v1/messaging/telegram/webhook-info")
    # Returns 200 with ok:False or actual info — either is valid
    assert r.status_code == 200


from app.core.config import settings

async def test_telegram_set_webhook_no_url(client: AsyncClient):
    """Set webhook without TELEGRAM_WEBHOOK_URL configured should 400."""
    original_url = settings.TELEGRAM_WEBHOOK_URL
    settings.TELEGRAM_WEBHOOK_URL = None
    try:
        r = await client.post("/api/v1/messaging/telegram/set-webhook")
        assert r.status_code == 400
    finally:
        settings.TELEGRAM_WEBHOOK_URL = original_url
