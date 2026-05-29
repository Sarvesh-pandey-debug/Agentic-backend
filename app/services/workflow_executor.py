"""
Multi-Agent Workflow Execution Engine
======================================
Reads a React Flow graph_definition (nodes + edges), topologically sorts the
agent nodes, then executes them in sequence — passing each agent's output as
the next agent's input.  All inter-agent messages are persisted to the DB with
channel=internal, and the WorkflowRun record is updated throughout.
"""

import uuid
from collections import deque
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent, AgentStatus
from app.models.message import Message, MessageChannel, MessageRole
from app.models.workflow import WorkflowRun, WorkflowRunStatus
from app.services.agent_runtime import AgentRuntime


# ─── Graph helpers ────────────────────────────────────────────────────────────

def _build_adjacency(nodes: list[dict], edges: list[dict]) -> dict[str, list[str]]:
    """Return {node_id: [successor_node_ids]} adjacency map."""
    adj: dict[str, list[str]] = {n["id"]: [] for n in nodes}
    for e in edges:
        src, tgt = e.get("source"), e.get("target")
        if src in adj:
            adj[src].append(tgt)
    return adj


def _topological_sort(nodes: list[dict], edges: list[dict]) -> list[dict]:
    """
    Kahn's algorithm (BFS topological sort).
    Returns agent nodes in execution order (skips 'start' and 'end' sentinel nodes).
    Raises ValueError if a cycle is detected.
    """
    node_map = {n["id"]: n for n in nodes}
    adj = _build_adjacency(nodes, edges)

    # In-degree count
    in_degree: dict[str, int] = {n["id"]: 0 for n in nodes}
    for e in edges:
        tgt = e.get("target")
        if tgt in in_degree:
            in_degree[tgt] += 1

    queue: deque[str] = deque(nid for nid, deg in in_degree.items() if deg == 0)
    ordered: list[dict] = []

    while queue:
        nid = queue.popleft()
        node = node_map[nid]
        # Skip Start / End sentinel nodes — only collect agent nodes
        if node.get("type") == "agent":
            ordered.append(node)
        for successor in adj.get(nid, []):
            in_degree[successor] -= 1
            if in_degree[successor] == 0:
                queue.append(successor)

    total_nodes = len(nodes)
    processed = sum(1 for n in nodes if n["id"] not in in_degree or in_degree[n["id"]] == 0) + len(ordered)
    # Cycle check: if we didn't process all nodes, there's a cycle
    remaining = [nid for nid, deg in in_degree.items() if deg > 0]
    if remaining:
        raise ValueError(f"Workflow graph contains a cycle involving nodes: {remaining}")

    return ordered


# ─── Main executor ─────────────────────────────────────────────────────────────

class WorkflowExecutor:
    """
    Executes a multi-agent workflow defined as a React Flow graph.

    Execution model:
        1. Topologically sort agent nodes by edge connections.
        2. Start with the user's initial input (from WorkflowRun.input_data).
        3. For each agent in order:
            a. Call AgentRuntime.run() with current context as the message.
            b. Persist user→agent and agent→agent messages (channel=internal).
            c. Pass agent output as input to the next agent.
        4. Store final output in WorkflowRun.output_data.
        5. Update WorkflowRun status to completed or failed.
    """

    @staticmethod
    async def execute(run_id: str, db: AsyncSession) -> None:
        """
        Execute the workflow run identified by run_id.
        This is designed to run as a background task (asyncio.create_task).
        All DB state is managed inside this method.
        """
        # ── 1. Load the run and workflow ──────────────────────────────────────
        run_result = await db.execute(
            select(WorkflowRun).where(WorkflowRun.id == run_id)
        )
        run: Optional[WorkflowRun] = run_result.scalar_one_or_none()
        if not run:
            return  # Run was deleted before we started

        # Lazy-import to avoid circular imports
        from app.models.workflow import Workflow
        wf_result = await db.execute(
            select(Workflow).where(Workflow.id == run.workflow_id)
        )
        workflow = wf_result.scalar_one_or_none()
        if not workflow:
            await WorkflowExecutor._fail(run, db, "Workflow not found")
            return

        # ── 2. Mark as running ────────────────────────────────────────────────
        run.status = WorkflowRunStatus.running
        run.started_at = datetime.utcnow()
        await db.flush()

        graph: dict = workflow.graph_definition or {}
        nodes: list[dict] = graph.get("nodes", [])
        edges: list[dict] = graph.get("edges", [])

        # ── 3. Validate & sort ────────────────────────────────────────────────
        try:
            ordered_nodes = _topological_sort(nodes, edges)
        except ValueError as exc:
            await WorkflowExecutor._fail(run, db, str(exc))
            return

        agent_nodes = [n for n in ordered_nodes if n.get("type") == "agent"]

        if not agent_nodes:
            await WorkflowExecutor._fail(
                run, db,
                "Workflow has no agent nodes. Add agents to the canvas and connect them."
            )
            return

        # ── 4. Load agent ORM objects in order ────────────────────────────────
        agent_ids = [n["data"].get("agent_id") for n in agent_nodes]
        agent_id_to_node = {n["data"].get("agent_id"): n for n in agent_nodes}

        agents_result = await db.execute(
            select(Agent).where(Agent.id.in_([aid for aid in agent_ids if aid]))
        )
        agents_by_id: dict[str, Agent] = {
            a.id: a for a in agents_result.scalars().all()
        }

        # ── 5. Chain execution ────────────────────────────────────────────────
        # Initial prompt from input_data or a default trigger message
        current_message: str = (
            run.input_data.get("message")
            or run.input_data.get("prompt")
            or "Execute the workflow and complete your assigned task."
        )

        total_tokens = 0
        total_cost = 0.0
        session_id = f"wf-{run.id}"
        step_outputs: list[dict] = []   # [{agent_name, input, output, tokens}]

        for idx, agent_id in enumerate(agent_ids):
            agent = agents_by_id.get(agent_id)
            if not agent:
                await WorkflowExecutor._fail(
                    run, db,
                    f"Agent {agent_id} not found or has been deleted."
                )
                return

            if agent.status != AgentStatus.active:
                await WorkflowExecutor._fail(
                    run, db,
                    f"Agent '{agent.name}' is not active. Activate it before running the workflow."
                )
                return

            # Build history from prior step outputs so each agent has context
            history: list[dict] = []
            for step in step_outputs:
                history.append({"role": "user",  "content": step["input"]})
                history.append({"role": "agent", "content": step["output"]})

            # Run the agent
            try:
                result = await AgentRuntime.run(agent, current_message, history)
            except Exception as exc:
                await WorkflowExecutor._fail(
                    run, db,
                    f"Agent '{agent.name}' (step {idx + 1}) failed: {exc}"
                )
                return

            agent_output: str = result["content"]
            step_tokens: int = result["tokens_used"]
            step_cost: float = result["cost_usd"]
            total_tokens += step_tokens
            total_cost += step_cost

            now = datetime.utcnow()

            # Persist: user message (the input given to this agent)
            db.add(Message(
                id=str(uuid.uuid4()),
                agent_id=agent.id,
                workflow_run_id=run.id,
                role=MessageRole.user,
                content=current_message,
                channel=MessageChannel.internal,
                session_id=session_id,
                tokens_used=0,
                created_at=now,
            ))

            # Persist: agent reply
            db.add(Message(
                id=str(uuid.uuid4()),
                agent_id=agent.id,
                workflow_run_id=run.id,
                role=MessageRole.agent,
                content=agent_output,
                channel=MessageChannel.internal,
                session_id=session_id,
                tokens_used=step_tokens,
                created_at=now,
            ))

            await db.flush()

            step_outputs.append({
                "step": idx + 1,
                "agent_id": agent.id,
                "agent_name": agent.name,
                "input": current_message,
                "output": agent_output,
                "tokens_used": step_tokens,
                "cost_usd": step_cost,
            })

            # The next agent receives the current agent's output as its input
            current_message = agent_output

        # ── 6. Mark completed ─────────────────────────────────────────────────
        run.status = WorkflowRunStatus.completed
        run.completed_at = datetime.utcnow()
        run.total_tokens = total_tokens
        run.total_cost_usd = round(total_cost, 8)
        run.output_data = {
            "final_output": current_message,
            "steps": step_outputs,
            "total_tokens": total_tokens,
            "total_cost_usd": round(total_cost, 8),
            "agents_executed": len(agent_ids),
        }
        await db.flush()

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    async def _fail(run: WorkflowRun, db: AsyncSession, reason: str) -> None:
        """Mark a run as failed with an error message."""
        run.status = WorkflowRunStatus.failed
        run.error_message = reason
        run.completed_at = datetime.utcnow()
        await db.flush()
