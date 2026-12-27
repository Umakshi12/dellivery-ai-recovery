import pytest

from app import store, workflow


@pytest.mark.asyncio
async def test_stop_is_deterministic_and_never_delegated_to_llm(monkeypatch):
    def unexpected_llm():
        raise AssertionError("STOP must not invoke the LLM")

    monkeypatch.setattr(workflow, "_get_llm", unexpected_llm)
    result = await workflow._classify_node({"text": "STOP"})
    assert result["intent"] == "opt_out"
    assert result["confidence"] == 1.0


@pytest.mark.asyncio
async def test_unknown_intent_abstains_without_provider_key(monkeypatch):
    monkeypatch.setattr(workflow, "_get_llm", lambda: None)
    result = await workflow._classify_node({"text": "Can you help me with this parcel?"})
    assert result["intent"] == "unknown"
    assert result["rationale"] == "llm_not_configured"


@pytest.mark.asyncio
async def test_langgraph_memory_is_scoped_to_conversation():
    store.init()
    cid = "workflow-memory-test-conversation"
    store.add_message(cid, "customer", "Please reschedule my delivery")
    first = await workflow.classify_message(cid, "Please reschedule my delivery")
    store.add_message(cid, "agent", "Which day and slot works?")
    store.add_message(cid, "customer", "tomorrow morning")
    second = await workflow.classify_message(cid, "tomorrow morning")
    snapshot = await workflow._graph.aget_state(
        {"configurable": {"thread_id": cid}}
    )
    assert first["intent"] == "unknown"
    assert second["intent"] == "reattempt"
    assert len(snapshot.values["history"]) >= 2


@pytest.mark.asyncio
async def test_sqlite_checkpoint_survives_reopen(tmp_path, monkeypatch):
    await workflow.shutdown()
    monkeypatch.setenv("NDR_CHECKPOINT_DRIVER", "sqlite")
    monkeypatch.setenv("NDR_CHECKPOINT_DB", str(tmp_path / "durable-checkpoints.sqlite3"))
    store.init()
    cid = "sqlite-memory-reopen-test"
    store.add_message(cid, "customer", "Please reschedule my parcel")
    first = await workflow.classify_message(cid, "Please reschedule my parcel")
    assert first["intent"] == "unknown"
    before = await workflow._graph.aget_state({"configurable": {"thread_id": cid}})
    assert before.values["memory"]["turn_count"] == "1"

    await workflow.shutdown()
    await workflow.startup()
    after = await workflow._graph.aget_state({"configurable": {"thread_id": cid}})
    assert after.values["memory"]["turn_count"] == "1"
    assert after.values["history"][-1]["content"] == "Please reschedule my parcel"
    await workflow.shutdown()
