"""LangGraph orchestration for NDR intent classification and durable thread memory."""
from __future__ import annotations

import os
from pathlib import Path
from typing import TypedDict

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from .agent import classify as deterministic_classify, STOP, ABUSE
from .pii import mask_pii
from . import store

INTENTS = {"opt_out", "close_politely", "no_promise", "redirect", "rto", "prepaid", "address_update", "reattempt", "unknown"}


class ConversationState(TypedDict, total=False):
    conversation_id: str
    text: str
    intent: str
    confidence: float
    rationale: str
    history: list[dict[str, str]]
    memory: dict[str, str]
    deterministic_intent: str
    language: str
    reason_code: str
    case_examples: list[dict]


def _checkpoint_path() -> str:
    configured = os.getenv("NDR_CHECKPOINT_DB")
    if configured:
        return configured
    return str(Path(os.getenv("DATABASE_PATH", "dellivery.db")).with_suffix(".langgraph.sqlite3"))


async def _classify_node(state: ConversationState) -> ConversationState:
    """Classify using deterministic multilingual rules; no model API is called."""
    safe_text = state.get("text", "")
    if STOP.search(safe_text):
        intent, confidence, rationale, source = "opt_out", 1.0, "mandatory_stop_override", "safety"
    elif any(word in safe_text.lower() for word in ABUSE):
        intent, confidence, rationale, source = "close_politely", 1.0, "abuse_safety_override", "safety"
    else:
        intent = deterministic_classify(safe_text)
        confidence = 0.0 if intent == "unknown" else 0.85
        rationale, source = "multilingual_rule_classifier", "rules"

    history = list(state.get("history", []))
    history.append({"role": "customer", "content": safe_text[:2000]})
    memory = dict(state.get("memory", {}))
    memory["last_intent"] = intent
    memory["turn_count"] = str(int(memory.get("turn_count", "0")) + 1)
    memory["last_classifier"] = source
    return {"intent": intent, "confidence": confidence, "rationale": rationale,
            "classifier": source, "history": history[-20:], "memory": memory}


def _build_graph(checkpointer):
    graph = StateGraph(ConversationState)
    graph.add_node("classify_intent", _classify_node)
    graph.add_edge(START, "classify_intent")
    graph.add_edge("classify_intent", END)
    return graph.compile(checkpointer=checkpointer)


async def startup():
    """Open a durable async SQLite checkpoint store (or in-memory test saver)."""
    global _connection, _graph
    if _graph is not None:
        return
    if os.getenv("NDR_CHECKPOINT_DRIVER", "sqlite").lower() == "memory":
        _graph = _build_graph(MemorySaver())
        return
    path = _checkpoint_path()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    _connection = await aiosqlite.connect(path)
    _checkpointer = AsyncSqliteSaver(_connection)
    await _checkpointer.setup()
    _graph = _build_graph(_checkpointer)


async def shutdown():
    global _connection, _graph, _llm, _llm_loaded
    _graph = None
    _llm = None
    _llm_loaded = False
    if _connection is not None:
        await _connection.close()
        _connection = None

async def classify_message(conversation_id: str, text: str, language: str = "unknown", reason_code: str = "unknown", case_id: str | None = None) -> dict:
    """Classify a turn using durable conversation-scoped LangGraph memory."""
    if _graph is None:
        await startup()
    transcript = store.messages(conversation_id)
    # Current inbound turn is persisted immediately before classification.
    if transcript and transcript[-1]["role"] == "customer":
        transcript = transcript[:-1]
    history = [{"role": item["role"], "content": mask_pii(item["text"])} for item in transcript[-20:]]
    result = await _graph.ainvoke(
        {"conversation_id": conversation_id, "text": mask_pii(text),
         "deterministic_intent": deterministic_classify(text), "history": history,
         "language": language, "reason_code": reason_code},
        config={"configurable": {"thread_id": conversation_id}},
    )
    return {"intent": result.get("intent", "unknown"),
            "confidence": result.get("confidence", 0.0),
            "rationale": result.get("rationale", ""),
            "classifier": result.get("classifier", "unknown"),
            "matched_cases": 0,
            "memory": result.get("memory", {})}


async def probe_llm() -> dict:
    """Compatibility status endpoint: the pilot intentionally has no model dependency."""
    return {"configured": False, "reachable": False, "provider": "predefined_rules",
            "model": None, "detail": "Model API disabled. Multilingual predefined responses and deterministic rules are active."}
