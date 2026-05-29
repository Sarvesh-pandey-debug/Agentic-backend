"""Workflow CRUD + run trigger tests — Phase 3 coverage."""
import pytest
from httpx import AsyncClient


WORKFLOW_PAYLOAD = {
    "name": "Test Pipeline",
    "description": "A test workflow",
    "graph_definition": {
        "nodes": [
            {"id": "start", "type": "start", "position": {"x": 0, "y": 0}, "data": {"label": "Start"}},
            {"id": "end",   "type": "end",   "position": {"x": 0, "y": 200}, "data": {"label": "End"}},
        ],
        "edges": [{"id": "e1", "source": "start", "target": "end"}],
    },
    "status": "draft",
    "is_template": False,
}


# ─── Create ───────────────────────────────────────────────────────────────────

async def test_create_workflow(client: AsyncClient):
    r = await client.post("/api/v1/workflows/", json=WORKFLOW_PAYLOAD)
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "Test Pipeline"
    assert data["status"] == "draft"
    assert "id" in data
    nodes = data["graph_definition"]["nodes"]
    assert len(nodes) == 2


async def test_create_workflow_missing_name(client: AsyncClient):
    r = await client.post("/api/v1/workflows/", json={"description": "No name"})
    assert r.status_code == 422


# ─── List ─────────────────────────────────────────────────────────────────────

async def test_list_workflows(client: AsyncClient):
    await client.post("/api/v1/workflows/", json=WORKFLOW_PAYLOAD)
    r = await client.get("/api/v1/workflows/")
    assert r.status_code == 200
    data = r.json()
    assert "items" in data
    assert data["total"] >= 1


async def test_list_workflows_pagination(client: AsyncClient):
    for i in range(3):
        await client.post("/api/v1/workflows/", json={**WORKFLOW_PAYLOAD, "name": f"WF {i}"})
    r = await client.get("/api/v1/workflows/", params={"limit": 2})
    assert r.status_code == 200
    assert len(r.json()["items"]) <= 2


# ─── Get ──────────────────────────────────────────────────────────────────────

async def test_get_workflow(client: AsyncClient):
    create = await client.post("/api/v1/workflows/", json=WORKFLOW_PAYLOAD)
    wf_id = create.json()["id"]
    r = await client.get(f"/api/v1/workflows/{wf_id}")
    assert r.status_code == 200
    assert r.json()["id"] == wf_id


async def test_get_workflow_not_found(client: AsyncClient):
    r = await client.get("/api/v1/workflows/no-such-id")
    assert r.status_code == 404


# ─── Update ───────────────────────────────────────────────────────────────────

async def test_update_workflow(client: AsyncClient):
    create = await client.post("/api/v1/workflows/", json=WORKFLOW_PAYLOAD)
    wf_id = create.json()["id"]

    r = await client.patch(f"/api/v1/workflows/{wf_id}", json={"name": "Renamed", "status": "active"})
    assert r.status_code == 200
    data = r.json()
    assert data["name"] == "Renamed"
    assert data["status"] == "active"


async def test_update_workflow_not_found(client: AsyncClient):
    r = await client.patch("/api/v1/workflows/bad-id", json={"name": "X"})
    assert r.status_code == 404


# ─── Delete ───────────────────────────────────────────────────────────────────

async def test_delete_workflow(client: AsyncClient):
    create = await client.post("/api/v1/workflows/", json=WORKFLOW_PAYLOAD)
    wf_id = create.json()["id"]

    r = await client.delete(f"/api/v1/workflows/{wf_id}")
    assert r.status_code == 204

    get = await client.get(f"/api/v1/workflows/{wf_id}")
    assert get.status_code == 404


# ─── Run trigger ──────────────────────────────────────────────────────────────

async def test_trigger_workflow_run(client: AsyncClient):
    create = await client.post("/api/v1/workflows/", json=WORKFLOW_PAYLOAD)
    wf_id = create.json()["id"]

    r = await client.post(f"/api/v1/workflows/{wf_id}/runs", json={"input_data": {"message": "hello"}})
    assert r.status_code == 201
    data = r.json()
    assert data["workflow_id"] == wf_id
    assert data["status"] == "pending"
    assert "id" in data


async def test_trigger_run_not_found_workflow(client: AsyncClient):
    r = await client.post("/api/v1/workflows/ghost/runs", json={"input_data": {}})
    assert r.status_code == 404


async def test_list_workflow_runs(client: AsyncClient):
    create = await client.post("/api/v1/workflows/", json=WORKFLOW_PAYLOAD)
    wf_id = create.json()["id"]

    await client.post(f"/api/v1/workflows/{wf_id}/runs", json={"input_data": {}})
    await client.post(f"/api/v1/workflows/{wf_id}/runs", json={"input_data": {}})

    r = await client.get(f"/api/v1/workflows/{wf_id}/runs")
    assert r.status_code == 200
    assert isinstance(r.json(), list)
    assert len(r.json()) >= 2
