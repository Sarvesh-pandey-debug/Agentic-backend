"""
Agent Runtime — Phase 2 (with real tool execution)
====================================================
Builds a LangGraph state machine per agent.
- If the agent has tools configured → uses a ReAct tool-calling graph
  (LLM decides when to call tools, ToolNode executes them)
- If no tools → simple LLM-only graph (fast path)

Supported tools (no extra API keys required):
  web_search    — DuckDuckGo search (langchain_community)
  calculator    — safe Python math expression evaluator
  wikipedia     — Wikipedia summary lookup
  datetime      — returns current date/time
"""
from __future__ import annotations

import operator
import math as _math
from datetime import datetime
from typing import Annotated, Optional

from langchain_core.messages import (
    AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage,
)
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode
from typing_extensions import TypedDict

from app.core.config import settings
from app.models.agent import Agent


# ─── Tool definitions (no extra API keys needed) ──────────────────────────────

@tool
def calculator(expression: str) -> str:
    """
    Evaluate a mathematical expression safely.
    Examples: '2 + 2', 'sqrt(144)', '15 * 8 / 3', 'pi * r**2'
    """
    try:
        allowed = {k: getattr(_math, k) for k in dir(_math) if not k.startswith("_")}
        allowed.update({"abs": abs, "round": round, "min": min, "max": max, "sum": sum})
        result = eval(expression, {"__builtins__": {}}, allowed)  # noqa: S307
        return str(result)
    except Exception as exc:
        return f"Calculation error: {exc}"


@tool
def get_datetime(timezone: str = "UTC") -> str:
    """Return the current date and time."""
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")


@tool
def web_search(query: str) -> str:
    """
    Search the web using DuckDuckGo. Returns top results as text.
    Use this for current events, facts, or any real-world information.
    """
    try:
        import httpx
        import re
        from urllib.parse import unquote
        from html import unescape

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        }
        r = httpx.get(f"https://html.duckduckgo.com/html/?q={query}", headers=headers, timeout=10.0)
        if r.status_code != 200:
            return f"DuckDuckGo search failed with status {r.status_code}"

        html = r.text
        snippets = re.findall(r'<a class="result__snippet"[^>]*>(.*?)</a>', html, re.DOTALL)
        titles_and_urls = re.findall(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.DOTALL)
        
        results = []
        for i, (url, title) in enumerate(titles_and_urls):
            if i >= len(snippets):
                break
            snippet = re.sub(r"<[^>]+>", "", snippets[i]).strip()
            clean_title = re.sub(r"<[^>]+>", "", title).strip()
            
            # Extract actual URL from redirect parameters
            if "uddg=" in url:
                actual_url = unquote(url.split("uddg=")[1].split("&")[0])
            else:
                actual_url = url
                
            results.append(
                f"Title: {unescape(clean_title)}\n"
                f"Snippet: {unescape(snippet)}\n"
                f"Link: {actual_url}"
            )
            
        if not results:
            return "No results found."
        return "\n\n".join(results[:5])
    except Exception as exc:
        return f"Search failed: {exc}"



@tool
def wikipedia_search(query: str) -> str:
    """
    Look up a topic on Wikipedia. Returns a brief summary.
    Use for definitions, historical facts, and encyclopedic knowledge.
    """
    try:
        from langchain_community.tools import WikipediaQueryRun
        from langchain_community.utilities import WikipediaAPIWrapper
        wiki = WikipediaQueryRun(api_wrapper=WikipediaAPIWrapper(top_k_results=1, doc_content_chars_max=800))
        return wiki.run(query)
    except ImportError:
        return "wikipedia_search requires langchain-community and wikipedia packages."
    except Exception as exc:
        return f"Wikipedia lookup failed: {exc}"


# ─── Tool registry ─────────────────────────────────────────────────────────────

TOOL_REGISTRY: dict[str, object] = {
    "web_search":      web_search,
    "calculator":      calculator,
    "datetime":        get_datetime,
    "wikipedia":       wikipedia_search,
    "wikipedia_search": wikipedia_search,
    # Aliases for UI display names
    "code_interpreter": calculator,
    "file_reader":     calculator,   # placeholder — returns calculator
    "email_sender":    get_datetime, # placeholder
}


def _get_tools(agent: Agent) -> list:
    """Return langchain tool objects for the agent's configured tools list."""
    tools = []
    seen = set()
    for name in (agent.tools or []):
        obj = TOOL_REGISTRY.get(name)
        if obj and id(obj) not in seen:
            tools.append(obj)
            seen.add(id(obj))
    return tools


# ─── LangGraph state ──────────────────────────────────────────────────────────

class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], operator.add]


# ─── Graph builders ───────────────────────────────────────────────────────────

def _build_simple_graph(llm):
    """No-tool graph: single LLM node."""
    async def call_llm(state: AgentState) -> dict:
        response = await llm.ainvoke(state["messages"])
        return {"messages": [response]}

    graph = StateGraph(AgentState)
    graph.add_node("llm", call_llm)
    graph.set_entry_point("llm")
    graph.add_edge("llm", END)
    return graph.compile()


def _build_tool_graph(llm, tools: list):
    """
    ReAct-style tool-calling graph:
      llm → (if tool_calls) → tool_node → llm → ... → END
    """
    llm_with_tools = llm.bind_tools(tools)
    tool_node = ToolNode(tools)

    async def call_llm(state: AgentState) -> dict:
        response = await llm_with_tools.ainvoke(state["messages"])
        return {"messages": [response]}

    def should_continue(state: AgentState) -> str:
        last = state["messages"][-1]
        if hasattr(last, "tool_calls") and last.tool_calls:
            return "tools"
        return END

    graph = StateGraph(AgentState)
    graph.add_node("llm", call_llm)
    graph.add_node("tools", tool_node)
    graph.set_entry_point("llm")
    graph.add_conditional_edges("llm", should_continue, {"tools": "tools", END: END})
    graph.add_edge("tools", "llm")
    return graph.compile()


def _build_graph(agent: Agent):
    llm = ChatOpenAI(
        model=agent.model,
        temperature=agent.temperature,
        max_tokens=agent.max_tokens,
        openai_api_key=settings.OPENAI_API_KEY or "not-set",
    )
    tools = _get_tools(agent)
    if tools:
        return _build_tool_graph(llm, tools)
    return _build_simple_graph(llm)


# ─── Public runtime ───────────────────────────────────────────────────────────

class AgentRuntime:
    """High-level async interface for running agents via LangGraph."""

    COST_MAP = {
        "gpt-4o-mini":   0.00000015,
        "gpt-4o":        0.000005,
        "gpt-4-turbo":   0.00001,
        "gpt-3.5-turbo": 0.0000005,
    }

    @staticmethod
    async def run(
        agent: Agent,
        user_message: str,
        history: Optional[list[dict]] = None,
    ) -> dict:
        if not settings.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY is not set. Add it to backend/.env and restart.")

        messages: list[BaseMessage] = []
        if agent.system_prompt:
            messages.append(SystemMessage(content=agent.system_prompt))
        if history:
            for msg in history:
                if msg["role"] == "user":
                    messages.append(HumanMessage(content=msg["content"]))
                else:
                    messages.append(AIMessage(content=msg["content"]))
        messages.append(HumanMessage(content=user_message))

        compiled = _build_graph(agent)
        result = await compiled.ainvoke({"messages": messages})

        # Find the last AIMessage (tool messages come in between)
        final: AIMessage = next(
            (m for m in reversed(result["messages"]) if isinstance(m, AIMessage)),
            result["messages"][-1],
        )
        content: str = final.content if isinstance(final.content, str) else str(final.content)

        usage = getattr(final, "usage_metadata", None) or {}
        tokens_used = (
            usage.get("total_tokens", 0) if isinstance(usage, dict)
            else getattr(usage, "total_tokens", 0)
        )
        cost_usd = int(tokens_used) * AgentRuntime.COST_MAP.get(agent.model, 0.000001)

        return {
            "content": content,
            "tokens_used": int(tokens_used),
            "cost_usd": round(cost_usd, 8),
        }
