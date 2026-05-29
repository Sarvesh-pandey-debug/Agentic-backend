"""Agent CRUD API tests — Phase 1 + Phase 2 coverage."""
import pytest
from httpx import AsyncClient

from tests.conftest import AGENT_PAYLOAD


# ─── Create ───────────────────────────────────────────────────────────────────

async def test_create_agent(client: AsyncClient):
    r = await client.post("/api/v1/agents/", json=AGENT_PAYLOAD)
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "Test Bot"
    assert data["role"] == "Tester"
    assert data["status"] == "active"
    assert "id" in data
    assert "created_at" in data


async def test_create_agent_missing_required_fields(client: AsyncClient):
    r = await client.post("/api/v1/agents/", json={"name": "Incomplete"})
    assert r.status_code == 422  # Pydantic validation error


async def test_create_agent_empty_name(client: AsyncClient):
    bad = {**AGENT_PAYLOAD, "name": ""}
    r = await client.post("/api/v1/agents/", json=bad)
    assert r.status_code == 422


# ─── List ─────────────────────────────────────────────────────────────────────

async def test_list_agents_empty(client: AsyncClient):
    r = await client.get("/api/v1/agents/")
    assert r.status_code == 200
    data = r.json()
    assert "items" in data
    assert "total" in data
    assert isinstance(data["items"], list)


async def test_list_agents_after_create(client: AsyncClient):
    await client.post("/api/v1/agents/", json=AGENT_PAYLOAD)
    r = await client.get("/api/v1/agents/")
    assert r.status_code == 200
    data = r.json()
    assert data["total"] >= 1
    assert len(data["items"]) >= 1


async def test_list_agents_pagination(client: AsyncClient):
    for i in range(3):
        await client.post("/api/v1/agents/", json={**AGENT_PAYLOAD, "name": f"Agent {i}"})
    r = await client.get("/api/v1/agents/", params={"skip": 0, "limit": 2})
    assert r.status_code == 200
    assert len(r.json()["items"]) <= 2


async def test_list_agents_filter_by_status(client: AsyncClient):
    r = await client.get("/api/v1/agents/", params={"status": "active"})
    assert r.status_code == 200
    for agent in r.json()["items"]:
        assert agent["status"] == "active"


# ─── Get ──────────────────────────────────────────────────────────────────────

async def test_get_agent(client: AsyncClient):
    create = await client.post("/api/v1/agents/", json=AGENT_PAYLOAD)
    agent_id = create.json()["id"]

    r = await client.get(f"/api/v1/agents/{agent_id}")
    assert r.status_code == 200
    assert r.json()["id"] == agent_id


async def test_get_agent_not_found(client: AsyncClient):
    r = await client.get("/api/v1/agents/nonexistent-id")
    assert r.status_code == 404


# ─── Update ───────────────────────────────────────────────────────────────────

async def test_update_agent(client: AsyncClient):
    create = await client.post("/api/v1/agents/", json=AGENT_PAYLOAD)
    agent_id = create.json()["id"]

    r = await client.patch(f"/api/v1/agents/{agent_id}", json={"name": "Updated Bot", "temperature": 0.5})
    assert r.status_code == 200
    data = r.json()
    assert data["name"] == "Updated Bot"
    assert data["temperature"] == 0.5


async def test_update_agent_not_found(client: AsyncClient):
    r = await client.patch("/api/v1/agents/bad-id", json={"name": "X"})
    assert r.status_code == 404


# ─── Status ───────────────────────────────────────────────────────────────────

async def test_set_agent_status_inactive(client: AsyncClient):
    create = await client.post("/api/v1/agents/", json=AGENT_PAYLOAD)
    agent_id = create.json()["id"]

    r = await client.patch(f"/api/v1/agents/{agent_id}/status", params={"new_status": "inactive"})
    assert r.status_code == 200
    assert r.json()["status"] == "inactive"


async def test_set_agent_status_invalid(client: AsyncClient):
    create = await client.post("/api/v1/agents/", json=AGENT_PAYLOAD)
    agent_id = create.json()["id"]

    r = await client.patch(f"/api/v1/agents/{agent_id}/status", params={"new_status": "flying"})
    assert r.status_code == 400


# ─── Delete ───────────────────────────────────────────────────────────────────

async def test_delete_agent(client: AsyncClient):
    create = await client.post("/api/v1/agents/", json=AGENT_PAYLOAD)
    agent_id = create.json()["id"]

    r = await client.delete(f"/api/v1/agents/{agent_id}")
    assert r.status_code == 204

    get = await client.get(f"/api/v1/agents/{agent_id}")
    assert get.status_code == 404


async def test_delete_agent_not_found(client: AsyncClient):
    r = await client.delete("/api/v1/agents/ghost-id")
    assert r.status_code == 404


# ─── Health check ─────────────────────────────────────────────────────────────

async def test_health_check(client: AsyncClient):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
