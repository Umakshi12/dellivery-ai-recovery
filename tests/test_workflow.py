import pytest

from app import store, workflow
from app.agent import classify


@pytest.mark.asyncio
async def test_stop_is_deterministic_without_any_model_dependency():
    result = await workflow._classify_node({"text": "STOP"})
    assert result["intent"] == "opt_out"
    assert result["confidence"] == 1.0
    assert result["classifier"] == "safety"


@pytest.mark.asyncio
async def test_unknown_intent_abstains_with_predefined_rules():
    result = await workflow._classify_node({"text": "Can you help me with this parcel?"})
    assert result["intent"] == "unknown"
    assert result["rationale"] == "multilingual_rule_classifier"
    assert result["classifier"] == "rules"


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Please deliver tomorrow morning", "reattempt"),
        ("कल सुबह डिलीवरी चाहिए", "reattempt"),
        ("நாளை காலை டெலிவரி வேண்டும்", "reattempt"),
        ("address galat hai, 12 MG Road 110001", "address_update"),
        ("முகவரி தவறு, 12 MG Road 600001", "address_update"),
        ("STOP", "opt_out"),
        ("ऑनलाइन भुगतान करना है", "prepaid"),
    ],
)
def test_predefined_intent_rules_cover_supported_languages(message, expected):
    assert classify(message) == expected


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
