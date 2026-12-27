"""Regressions for defects found while running the pilot flows end to end.

Each test drives the real HTTP API (demo TMS) the same way the customer chat
and the evaluation hooks do, so a fix cannot silently regress behind a unit
mock.
"""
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
    return TestClient(app)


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
    assert "opt out" in reply.lower()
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
