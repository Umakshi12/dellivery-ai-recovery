"""LangGraph orchestration for NDR conversations.

The graph owns intent routing and durable conversational memory. Existing
policy functions and TMS write gates remain deterministic and authoritative.
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import TypedDict

from langchain_core.prompts import ChatPromptTemplate
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from .agent import classify as deterministic_classify

INTENTS = {
    "opt_out", "close_politely", "no_promise", "redirect", "rto",
    "prepaid", "address_update", "reattempt", "unknown",
}


class IntentResult(BaseModel):
    intent: str = Field(description="One supported NDR intent")
    confidence: float = Field(ge=0, le=1)
    rationale: str = Field(description="Short internal classification reason")


class ConversationState(TypedDict, total=False):
    conversation_id: str
    text: str
    intent: str
    confidence: float
    rationale: str
    history: list[dict[str, str]]


def _checkpoint_path() -> str:
    configured = os.getenv("NDR_CHECKPOINT_DB")
    if configured:
        return configured
    main_db = os.getenv("DATABASE_PATH", "dellivery.db")
    return str(Path(main_db).with_suffix(".langgraph.sqlite3"))


def _build_llm():
    """Create an optional LangChain classifier; no key means deterministic mode."""
    if not os.getenv("OPENAI_API_KEY"):
        return None
    from langchain_openai import ChatOpenAI

    model = os.getenv("NDR_LLM_MODEL", "gpt-4o-mini")
    temperature = 0
    return ChatOpenAI(model=model, temperature=temperature, timeout=12, max_retries=1).with_structured_output(IntentResult)


_prompt = ChatPromptTemplate.from_messages([
    ("system",
     "Classify the latest customer message for a delivery NDR support workflow. "
     "Allowed intents: opt_out, close_politely, no_promise, redirect, rto, prepaid, "
     "address_update, reattempt, unknown. Use conversation history only to resolve "
     "references. Do not decide or execute shipment actions. If uncertain, choose unknown. "
     "Return only the structured classification."),
    ("human", "Recent conversation: {history}\nLatest customer message: {text}"),
])

_llm = None


def _get_llm():
    global _llm
    if _llm is None:
        try:
            _llm = _build_llm()
        except Exception:
            _llm = None
    return _llm


async def _classify_node(state: ConversationState) -> ConversationState:
    text = state.get("text", "")
    # Deterministic high-risk and known-intent matches always win.
    deterministic = deterministic_classify(text)
    if deterministic != "unknown":
        intent, confidence, rationale = deterministic, 1.0, "deterministic_policy_match"
    else:
        llm = _get_llm()
        if llm is None:
            intent, confidence, rationale = "unknown", 0.0, "llm_not_configured"
        else:
            try:
                history = state.get("history", [])[-8:]
                result = await llm.ainvoke(_prompt.format_messages(
                    history=history, text=text
                ))
                candidate = result.intent if result.intent in INTENTS else "unknown"
                # Low-confidence model output abstains to the safe fallback.
                intent = candidate if result.confidence >= float(os.getenv("NDR_INTENT_MIN_CONFIDENCE", "0.70")) else "unknown"
                confidence = float(result.confidence)
                rationale = result.rationale[:240]
            except Exception:
                intent, confidence, rationale = "unknown", 0.0, "llm_classification_failed"
    history = list(state.get("history", []))
    history.append({"role": "customer", "content": text[:2000]})
    return {
        "intent": intent,
        "confidence": confidence,
        "rationale": rationale,
        "history": history[-20:],
    }


def _build_graph(checkpointer):
    graph = StateGraph(ConversationState)
    graph.add_node("classify_intent", _classify_node)
    graph.add_edge(START, "classify_intent")
    graph.add_edge("classify_intent", END)
    return graph.compile(checkpointer=checkpointer)


_db_path = _checkpoint_path()
Path(_db_path).parent.mkdir(parents=True, exist_ok=True)
_connection = sqlite3.connect(_db_path, check_same_thread=False)
_connection.execute("PRAGMA journal_mode=WAL")
_checkpointer = SqliteSaver(_connection)
_checkpointer.setup()
_graph = _build_graph(_checkpointer)


async def classify_message(conversation_id: str, text: str) -> dict:
    """Classify one turn using durable thread-scoped LangGraph checkpoint memory."""
    result = await _graph.ainvoke(
        {"conversation_id": conversation_id, "text": text},
        config={"configurable": {"thread_id": conversation_id}},
    )
    return {
        "intent": result.get("intent", "unknown"),
        "confidence": result.get("confidence", 0.0),
        "rationale": result.get("rationale", ""),
    }
