"""Telegram channel: mapping, takeover and opt-out behaviour.

The Telegram network is never touched — dispatch() is exercised directly with
the same handlers main.py injects at import time.
"""
import asyncio
import uuid

import pytest

from app import main as m
from app import store
from app import telegram_bot as tg


@pytest.fixture
def stub_tms(monkeypatch):
    """Give each test a fresh demo NDR with a unique phone (no opt-out carry-over)."""
    original = tg._handlers["ndr_for"]

    async def fake_ndr(awb, key):
        phone = "9" + uuid.uuid4().hex[:9]
        ndr = {
            "ndr_id": "NDR-TG-" + uuid.uuid4().hex[:8],
            "awb": awb,
            "brand": "Demo Brand",
            "reason_code": "CUSTOMER_NOT_REACHABLE",
            "customer": {"phone": phone, "preferred_language": "hinglish"},
        }
        return ndr, m.tms

    tg.set_handlers(ndr_for=fake_ndr)
    yield
    tg.set_handlers(ndr_for=original)


def chat_id():
    return "tg-test-" + uuid.uuid4().hex[:10]


def test_start_without_awb_asks_for_tracking_id():

    replies = asyncio.run(tg.dispatch(chat_id(), "/start"))
    assert replies and "tracking ID" in replies[0]


def test_full_conversation_flow(stub_tms):

    cid = chat_id()

    greeting = asyncio.run(tg.dispatch(cid, "/start DLV-DEMO-001"))
    assert greeting and "delivery" in greeting[0].lower()

    confirm = asyncio.run(tg.dispatch(cid, "parso subah delivery chahiye"))
    assert confirm and "Confirm" in confirm[0]

    done = asyncio.run(tg.dispatch(cid, "haan confirm karo"))
    assert done and "schedule" in done[0].lower()

    link = store.tg_link(cid)
    assert link and link["conversation_id"]
    row = store.get_conversation(link["conversation_id"])
    assert row["status"] == "resolved"


def test_unlinked_chat_gets_guidance():

    replies = asyncio.run(tg.dispatch(chat_id(), "hello there"))
    assert replies and "tracking ID" in replies[0]


def test_human_takeover_silences_the_agent(stub_tms):

    cid = chat_id()
    asyncio.run(tg.dispatch(cid, "/start DLV-DEMO-001"))
    link = store.tg_link(cid)
    assert link and link["conversation_id"]
    store.update_conversation(link["conversation_id"], human_takeover=1, status="human_review", state="HUMAN_REVIEW")

    replies = asyncio.run(tg.dispatch(cid, "mere number par call karo"))
    assert replies == []
    stored = store.messages(link["conversation_id"])
    assert any(x["role"] == "customer" and "call karo" in x["text"] for x in stored)


def test_stop_opts_out_and_stays_silent(stub_tms):

    cid = chat_id()
    asyncio.run(tg.dispatch(cid, "/start DLV-DEMO-001"))
    link = store.tg_link(cid)

    # The opt-out itself is confirmed once...
    stop_reply = asyncio.run(tg.dispatch(cid, "STOP"))
    assert stop_reply and "opt out" in stop_reply[0].lower()
    row = store.get_conversation(link["conversation_id"])
    assert row["opted_out"] == 1 and row["status"] == "opted_out"

    # ...but every later message in the same chat must produce no reply at all.
    assert asyncio.run(tg.dispatch(cid, "hello?")) == []


def test_slash_stop_maps_to_opt_out(stub_tms):

    cid = chat_id()
    asyncio.run(tg.dispatch(cid, "/start DLV-DEMO-001"))
    link = store.tg_link(cid)
    reply = asyncio.run(tg.dispatch(cid, "/stop"))
    assert reply and "opt out" in reply[0].lower()
    assert store.get_conversation(link["conversation_id"])["opted_out"] == 1
    assert asyncio.run(tg.dispatch(cid, "aur message")) == []
