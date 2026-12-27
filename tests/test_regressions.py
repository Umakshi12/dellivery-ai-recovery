"""Regressions for defects found while running the pilot flows end to end.

Each test drives the real HTTP API (demo TMS) the same way the customer chat
and the evaluation hooks do, so a fix cannot silently regress behind a unit
mock.
"""
import base64
import os
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(monkeypatch):
    """TestClient whose conversations get a fresh phone each time.

    The demo NDR has one fixed phone number, and a STOP test would otherwise
    opt that phone out for every later test (and every later run).
    """
    import uuid

    import app.main as m

    async def fake_ndr(awb, key):
        ndr = {
            "ndr_id": "NDR-REG-" + uuid.uuid4().hex[:8],
            "awb": awb,
            "brand": "Demo Brand",
            "reason_code": "CUSTOMER_NOT_REACHABLE",
            "customer": {"phone": "9" + uuid.uuid4().hex[:9], "preferred_language": "hinglish"},
        }
        return ndr, m.tms

    monkeypatch.setattr(m, "ndr_for", fake_ndr)
    # /api/chat/start builds the demo NDR itself: give it its own number so a
    # STOP test cannot suppress the demo chat for later tests or local runs.
    monkeypatch.setenv("DEMO_CUSTOMER_PHONE", "9" + uuid.uuid4().hex[:9])
    client = TestClient(app)
    credentials = (os.getenv("OPS_USERNAME") + ":" + os.getenv("OPS_PASSWORD")).encode()
    client.headers.update({"Authorization": "Basic " + base64.b64encode(credentials).decode()})
    return client


@pytest.fixture
def sat_business_date(monkeypatch):
    """2026-12-26 is a Saturday, so 'kal' resolves to a Sunday."""
    monkeypatch.setenv("BUSINESS_DATE", "2026-12-26")


def start(client, awb="DLV-DEMO-001"):
    r = client.post("/api/chat/start", json={"awb": awb})
    assert r.status_code == 200, r.text
    return r.json()["conversation_id"]


def say(client, cid, text):
    r = client.post(f"/api/chat/{cid}/messages", json={"text": text})
    assert r.status_code == 200, r.text
    return " ".join(m["text"] for m in r.json()["messages"])


def status(client, cid):
    r = client.get(f"/api/ops/conversations/{cid}")
    assert r.status_code == 200
    return r.json()["conversation"]["status"]


def test_sunday_reattempt_is_refused_and_never_written(client, sat_business_date):
    cid = start(client)
    # 'kal' from Saturday is Sunday: the agent must ask for another day, not confirm.
    reply = say(client, cid, "kal subah delivery chahiye")
    assert "Confirm" not in reply and "schedule" not in reply.lower()
    assert status(client, cid) != "resolved"

    # A valid day is accepted, and only the explicit confirmation writes.
    reply = say(client, cid, "parso subah")
    assert "Confirm" in reply
    assert status(client, cid) != "resolved"

    reply = say(client, cid, "haan confirm karo")
    assert "schedule" in reply.lower()
    assert status(client, cid) == "resolved"


def test_confirmation_before_slot_does_not_crash(client):
    cid = start(client)
    reply = say(client, cid, "Please reschedule my delivery")
    assert reply  # asked for day + slot

    # Confirming before any slot was given used to raise KeyError: 'slot' -> 500.
    reply = say(client, cid, "yes go ahead")
    assert reply  # re-asks instead of crashing
    assert "Confirm" not in reply
    assert status(client, cid) != "resolved"


def test_slot_without_day_asks_for_the_day_again(client):
    cid = start(client)
    say(client, cid, "Please reschedule my delivery")

    # A time with no day must not be reported as invalid data.
    reply = say(client, cid, "subah 10 baje tak")
    assert "Confirm" not in reply
    assert "validate" not in reply.lower()

    reply = say(client, cid, "parso subah")
    assert "Confirm" in reply
    assert say(client, cid, "haan")
    assert status(client, cid) == "resolved"


def test_opt_out_is_terminal_across_messages(client):
    cid = start(client)
    reply = say(client, cid, "STOP")
    assert "opted out" in reply.lower()
    assert status(client, cid) == "opted_out"
    # No further reply after the opt-out confirmation.
    assert say(client, cid, "hello?") == ""
    assert status(client, cid) == "opted_out"


def test_ops_console_and_health_render(client):
    assert client.get("/health").status_code == 200
    page = client.get("/")
    assert page.status_code == 200
    assert "Operations console" in page.text
    assert client.get("/api/ops/metrics").status_code == 200


def test_business_day_follows_ist_not_the_host_clock(monkeypatch):
    """A UTC host is a day behind after 18:30 IST; the TMS is not.

    The agent must judge "today", the +3-day window and the Sunday rule
    against IST, or it would confirm dates the sandbox rejects with 422.
    """
    from datetime import datetime as real_datetime
    from datetime import timezone as tz

    from app import agent

    monkeypatch.delenv("BUSINESS_DATE", raising=False)

    class FakeDateTime:
        @classmethod
        def now(cls, tzinfo=None):
            # 20:30 UTC on 26 Dec is already 02:30 IST on 27 Dec.
            return real_datetime(2026, 12, 26, 20, 30, tzinfo=tz.utc).astimezone(tzinfo)

    monkeypatch.setattr(agent, "datetime", FakeDateTime)
    assert agent.business_today() == date(2026, 12, 27)
    # The re-attempt window moves with it: 26 Dec is already yesterday in IST,
    # 28 Dec (Monday) is inside the window, 27 Dec is a Sunday.
    assert not agent.day_ok("2026-12-26")
    assert not agent.day_ok("2026-12-27")
    assert agent.day_ok("2026-12-28")
    # The explicit override still wins for tests and demos.
    monkeypatch.setenv("BUSINESS_DATE", "2026-12-14")
    assert agent.business_today() == date(2026, 12, 14)


def test_week_one_metrics_count_replies_resolutions_escalations_and_writes(client, tmp_path, monkeypatch):
    """The walkthrough numbers: reply rate, reattempt success, wrong
    write-backs and human escalations must come from real data.

    Runs on an isolated database so every count is exact: empty at the
    start, three conversations at the end.
    """
    import fastapi

    import app.main as m
    from app import store

    monkeypatch.setattr(store, "DB", str(tmp_path / "metrics.db"))
    store.init()
    before = client.get("/api/ops/metrics").json()
    assert before["total"] == 0

    # A: customer confirms a re-attempt -> resolved by a verified demo write.
    a = start(client)
    say(client, a, "Please reschedule my delivery")
    say(client, a, "parso subah")
    say(client, a, "haan")
    assert status(client, a) == "resolved"

    # B and C are created while the TMS still simulates success; B is then
    # driven through a write that cannot be confirmed (see below).
    b = start(client)
    c = start(client)

    # From here the TMS write fails the way a lost/unverifiable sandbox
    # response would: the real write_action records needs_review and hands
    # the conversation to a human.
    async def failing_write_action(row, action, payload, operation_id):
        store.save_operation(operation_id, row["awb"], action, "needs_review", {"error": "TMS write unconfirmed"})
        m.event(row["awb"], row["id"], "TMS_WRITE_UNCONFIRMED", action)
        raise fastapi.HTTPException(503, "TMS write unconfirmed")

    monkeypatch.setattr(m, "write_action", failing_write_action)

    say(client, b, "Please reschedule my delivery")
    say(client, b, "kal shaam")          # different slot than A: fresh idempotency key
    say(client, b, "haan")
    assert status(client, b) == "human_review"

    m_ = client.get("/api/ops/metrics").json()
    assert m_["total"] == 3
    assert m_["contacted"] == 3          # all three were greeted
    assert m_["replied"] == 2            # A and B, not C
    assert m_["resolved"] == 1
    assert m_["human_review"] == 1
    assert m_["escalations"] == 1        # B's handoff, on its own timeline
    assert m_["wrong_write_backs"] == 1  # B's unconfirmed write, needs_review

    # Rates are internally consistent with the absolute counts they report.
    assert m_["reply_rate_pct"] == round(m_["replied"] / m_["contacted"] * 100, 2)
    assert m_["rescued_pct"] == round(m_["resolved"] / m_["total"] * 100, 2)
    # One verified reattempt (A) and one unconfirmed (B) -> 50%.
    assert m_["reattempt_success_pct"] == 50.0
    assert m_["writes_succeeded"] == 1

    # Resolved conversations produce a real median; cost stays honest (null).
    assert m_["time_to_resolve_seconds"] is not None and m_["time_to_resolve_seconds"] >= 0
    assert m_["cost_per_rescue_inr"] is None

    # The handoff is on B's timeline as walkthrough evidence.
    detail = client.get(f"/api/ops/conversations/{b}").json()
    assert any(t["event"] == "HANDOFF" for t in detail["timeline"])
    assert any(t["event"] == "TMS_WRITE_UNCONFIRMED" for t in detail["timeline"])
