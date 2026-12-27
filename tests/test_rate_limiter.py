"""The shared TMS rate limiter must not let bulk sync delay live traffic.

The sandbox enforces one 30 rpm limit per API key, so the NDR poll (which
pages through the whole list - 40 calls for 2,000 events) and a customer
write share one token bucket. With FIFO ordering the write queued behind
whatever the poll had in flight; the limiter now grants interactive
requests first while keeping FIFO within a priority class.
"""
import asyncio

from app.tms import RateLimiter, TMSClient


def drained(rate=600):
    """A limiter whose bucket is empty (rate = 10 tokens/s in tests)."""
    return RateLimiter(rate=rate)


async def drain(limiter):
    while limiter.tokens >= 1:
        await limiter.acquire()


def test_write_jumps_ahead_of_a_queued_poll_page():
    async def run():
        limiter = drained()
        await drain(limiter)
        order = []

        async def grab(priority, name):
            await limiter.acquire(priority)
            order.append(name)

        poll = asyncio.create_task(grab(1, "poll-page"))
        await asyncio.sleep(0)          # the background waiter queues first
        write = asyncio.create_task(grab(0, "customer-write"))
        await asyncio.wait_for(asyncio.gather(poll, write), timeout=10)
        return order

    # Priority wins even though the poll page arrived first.
    assert asyncio.run(run()) == ["customer-write", "poll-page"]


def test_same_priority_stays_fifo():
    async def run():
        limiter = drained()
        await drain(limiter)
        order = []

        async def grab(name):
            await limiter.acquire(0)
            order.append(name)

        tasks = [asyncio.create_task(grab(n)) for n in ("first", "second", "third")]
        await asyncio.wait_for(asyncio.gather(*tasks), timeout=10)
        return order

    assert asyncio.run(run()) == ["first", "second", "third"]


def test_bulk_ndr_sync_runs_in_the_background_priority(monkeypatch):
    """get_ndr() without an awb is the poll; with an awb it is chat start."""
    client = TMSClient(base_url="http://tms.invalid", api_key="priority-test-key")
    seen = []

    async def fake_request(method, path, *, params=None, payload=None, idem=None, background=False):
        seen.append(background)
        return {"data": [], "next_page": None}

    monkeypatch.setattr(client, "request", fake_request)

    async def run():
        await client.get_ndr()                 # bulk sync -> background
        await client.get_ndr(awb="AWB-1")      # chat-start lookup -> interactive

    asyncio.run(run())
    assert seen == [True, False]


def test_writes_are_always_interactive(monkeypatch):
    """A write must take an interactive slot even when it reconciles."""
    client = TMSClient(base_url="http://tms.invalid", api_key="priority-test-key")
    seen = []

    async def fake_request(method, path, *, params=None, payload=None, idem=None, background=False):
        seen.append(background)
        return {"status": "REATTEMPT_SCHEDULED"}

    monkeypatch.setattr(client, "request", fake_request)

    asyncio.run(client.write("reattempt", "AWB-1", {"date": "2026-12-28", "slot": "morning"}, "op-1"))
    assert seen == [False]
