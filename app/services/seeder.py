"""
Startup Seeder — creates pre-built workflow templates on first launch.
Creates 2 template agents + 2 workflow templates if they don't already exist.
"""
from __future__ import annotations

import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import AsyncSessionLocal
from app.models.agent import Agent, AgentStatus
from app.models.workflow import Workflow, WorkflowStatus


# ─── Template agent definitions ───────────────────────────────────────────────

TEMPLATE_AGENTS = [
    {
        "id": "tmpl-agent-researcher-001",
        "name": "Research Specialist",
        "role": "researcher",
        "system_prompt": (
            "You are an expert research assistant. Given any topic, you search the web "
            "for accurate, up-to-date information and summarize the most relevant facts "
            "in a clear, structured way. Always cite key findings."
        ),
        "model": "gpt-4o-mini",
        "temperature": 0.3,
        "max_tokens": 600,
        "tools": ["web_search", "wikipedia"],
        "skills": ["research", "summarization"],
        "memory_enabled": True,
        "schedule_enabled": False,
        "channels": [],
    },
    {
        "id": "tmpl-agent-writer-001",
        "name": "Content Writer",
        "role": "writer",
        "system_prompt": (
            "You are a professional content writer. You take research summaries and "
            "transform them into engaging, well-structured articles or reports. "
            "Use clear language, add compelling introductions, and organize content with headers."
        ),
        "model": "gpt-4o-mini",
        "temperature": 0.7,
        "max_tokens": 800,
        "tools": [],
        "skills": ["writing", "editing"],
        "memory_enabled": True,
        "schedule_enabled": False,
        "channels": [],
    },
    {
        "id": "tmpl-agent-support-001",
        "name": "Support Agent",
        "role": "support",
        "system_prompt": (
            "You are a friendly and professional customer support assistant. "
            "Answer customer questions helpfully, empathetically, and concisely. "
            "If you need to look something up, use your tools. Always end with asking "
            "if there's anything else you can help with."
        ),
        "model": "gpt-4o-mini",
        "temperature": 0.5,
        "max_tokens": 400,
        "tools": ["web_search", "calculator", "datetime"],
        "skills": ["support", "empathy"],
        "memory_enabled": True,
        "schedule_enabled": False,
        "channels": ["telegram"],
    },
    {
        "id": "tmpl-agent-analyst-001",
        "name": "Data Analyst",
        "role": "analyst",
        "system_prompt": (
            "You are a data analysis expert. You interpret research findings, run "
            "calculations, identify trends, and present data-driven insights clearly. "
            "Use the calculator tool for any numerical computations."
        ),
        "model": "gpt-4o-mini",
        "temperature": 0.2,
        "max_tokens": 500,
        "tools": ["calculator", "datetime"],
        "skills": ["analysis", "math"],
        "memory_enabled": True,
        "schedule_enabled": False,
        "channels": [],
    },
]


# ─── Template workflow definitions ────────────────────────────────────────────

def _make_workflow_template(
    wf_id: str,
    name: str,
    description: str,
    agent_pairs: list[dict],  # [{"node_id", "agent_id", "agent_name", "model", "x", "y"}]
) -> dict:
    """Build a workflow dict with start/end + agent nodes wired in sequence."""
    nodes = [{"id": "start", "type": "start", "position": {"x": 300, "y": 30}, "data": {"label": "Start"}}]
    edges = []
    prev_id = "start"
    y = 130
    for p in agent_pairs:
        nid = p["node_id"]
        nodes.append({
            "id": nid, "type": "agent",
            "position": {"x": p.get("x", 300), "y": y},
            "data": {
                "label": p["agent_name"],
                "agent_id": p["agent_id"],
                "agent_name": p["agent_name"],
                "model": p["model"],
            },
        })
        edges.append({"id": f"e-{prev_id}-{nid}", "source": prev_id, "target": nid})
        prev_id = nid
        y += 120
    nodes.append({"id": "end", "type": "end", "position": {"x": 300, "y": y}, "data": {"label": "End"}})
    edges.append({"id": f"e-{prev_id}-end", "source": prev_id, "target": "end"})
    return {
        "id": wf_id,
        "name": name,
        "description": description,
        "status": WorkflowStatus.active,
        "is_template": True,
        "template_name": name,
        "graph_definition": {"nodes": nodes, "edges": edges},
    }


WORKFLOW_TEMPLATES = [
    _make_workflow_template(
        wf_id="tmpl-wf-research-write-001",
        name="Research → Write Pipeline",
        description="Searches the web for information on a topic, then writes a polished article.",
        agent_pairs=[
            {"node_id": "n-researcher", "agent_id": "tmpl-agent-researcher-001",
             "agent_name": "Research Specialist", "model": "gpt-4o-mini", "x": 300},
            {"node_id": "n-writer", "agent_id": "tmpl-agent-writer-001",
             "agent_name": "Content Writer", "model": "gpt-4o-mini", "x": 300},
        ],
    ),
    _make_workflow_template(
        wf_id="tmpl-wf-research-analyze-001",
        name="Research → Analyze Pipeline",
        description="Researches a topic and produces a data-driven analytical report with calculations.",
        agent_pairs=[
            {"node_id": "n-researcher2", "agent_id": "tmpl-agent-researcher-001",
             "agent_name": "Research Specialist", "model": "gpt-4o-mini", "x": 300},
            {"node_id": "n-analyst", "agent_id": "tmpl-agent-analyst-001",
             "agent_name": "Data Analyst", "model": "gpt-4o-mini", "x": 300},
        ],
    ),
]


# ─── Seeder entry point ───────────────────────────────────────────────────────

async def seed_templates() -> None:
    """
    Called on startup. Idempotent — checks existence before inserting.
    Creates template agents and workflow templates if they don't exist.
    """
    async with AsyncSessionLocal() as session:
        async with session.begin():
            # ── Seed template agents ─────────────────────────────────────────
            for tpl in TEMPLATE_AGENTS:
                existing = await session.get(Agent, tpl["id"])
                if existing:
                    continue
                agent = Agent(
                    id=tpl["id"],
                    name=tpl["name"],
                    role=tpl["role"],
                    system_prompt=tpl["system_prompt"],
                    model=tpl["model"],
                    temperature=tpl["temperature"],
                    max_tokens=tpl["max_tokens"],
                    tools=tpl["tools"],
                    skills=tpl["skills"],
                    memory_enabled=tpl["memory_enabled"],
                    memory_config={},
                    schedule_enabled=tpl["schedule_enabled"],
                    schedule_cron=None,
                    channels=tpl["channels"],
                    channel_config={},
                    guardrails={},
                    interaction_rules={},
                    status=AgentStatus.active,
                )
                session.add(agent)
                print(f"  ✅ Seeded template agent: {agent.name}")

            # ── Seed workflow templates ───────────────────────────────────────
            for tpl in WORKFLOW_TEMPLATES:
                existing = await session.get(Workflow, tpl["id"])
                if existing:
                    continue
                wf = Workflow(
                    id=tpl["id"],
                    name=tpl["name"],
                    description=tpl["description"],
                    status=tpl["status"],
                    is_template=tpl["is_template"],
                    template_name=tpl["template_name"],
                    graph_definition=tpl["graph_definition"],
                )
                session.add(wf)
                print(f"  ✅ Seeded workflow template: {wf.name}")

    print("✅  Template seeding complete")
