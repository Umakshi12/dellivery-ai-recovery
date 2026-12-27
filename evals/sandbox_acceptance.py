"""Live TMS sandbox acceptance for M2 (integration) and M4 (write-back).

Runs the checklist in docs/TMS_SANDBOX_CHECKLIST.md against the real sandbox
using the project's own TMSClient, so it exercises the adapter's rate limiter,
retries, pagination, idempotency keys and reconciliation - not a mock.

    python evals/sandbox_acceptance.py                 # creates a tenant key
    TMS_API_KEY=... python evals/sandbox_acceptance.py # uses an existing key

Writes a report to evals/SANDBOX_ACCEPTANCE.md. Requires network access.
"""
from __future__ import annotations
import asyncio, json, os, sys, time, uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# The sandbox enforces its rules against the IST day; compute dates from the
# same clock the app uses (see app.agent.business_today).
os.environ.setdefault("BUSINESS_DATE", datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat())

import httpx
from app.agent import business_today
from app.tms import TMSClient

BASE = os.getenv("TMS_BASE_URL", "https://d2fx6o52qv8n2b.cloudfront.net").rstrip("/")
SERVICEABLE_PIN = "560038"     # verified serviceable in the sandbox
NOT_SERVICEABLE_PIN = "560001"  # verified not serviceable

results: list[tuple[str, bool, str]] = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS  " if ok else "FAIL  ") + name + (" :: " + str(detail) if detail else ""))


async def fresh_ndr(client: TMSClient, http: httpx.AsyncClient, reason="CUSTOMER_NOT_REACHABLE", lang="hinglish"):
    r = await http.post(f"{BASE}/v1/sandbox/ndr",
                        headers={"Authorization": f"Bearer {client.key}"},
                        json={"reason_code": reason, "language": lang, "customer_name": "Acceptance"})
    r.raise_for_status()
    await asyncio.sleep(2.1)
    return r.json()


async def main():
    key = os.getenv("TMS_API_KEY", "").strip()
    if not key:
        async with httpx.AsyncClient(timeout=30) as http:
            r = await http.post(f"{BASE}/v1/sandbox/tenants", json={"name": "dellivery-acceptance"})
            r.raise_for_status()
            key = r.json()["api_key"]
            print("created tenant key:", key[:14] + "...")
    os.environ["TMS_API_KEY"] = key
    client = TMSClient(base_url=BASE, api_key=key)

    async with httpx.AsyncClient(timeout=30) as http:
        auth = {"Authorization": f"Bearer {key}"}

        # --- reads -------------------------------------------------------
        page1 = await client.request("GET", "/v1/ndr", params={"page": 1, "per_page": 50})
        rows = page1.get("data", [])
        check("NDR list envelope {data,page,per_page,total,next_page}",
              all(k in page1 for k in ("data", "page", "per_page", "total", "next_page")),
              list(page1.keys()))
        check("NDR pagination param per_page honoured", page1.get("per_page") == 50 and len(rows) == 50,
              f"per_page={page1.get('per_page')} rows={len(rows)}")

        # Walk pages until next_page is null; prove the loop terminates on the
        # documented key instead of the old 'next' guess.
        page, seen, pages = 1, 0, 0
        while True:
            data = await client.request("GET", "/v1/ndr", params={"page": page, "per_page": 100})
            n = len(data.get("data", []))
            seen += n; pages += 1
            if not data.get("next_page") or pages >= 25:
                break
            page += 1
        check("Pagination follows next_page to the end",
              pages >= 2 and (data.get("next_page") is None or pages == 25),
              f"{pages} pages, {seen} rows, last next_page={data.get('next_page')}")

        awb = rows[0]["awb"]
        shipment = await client.get_shipment(awb)
        check("Shipment lookup returns status/timeline/next_attempt",
              shipment.get("awb") == awb and "timeline" in shipment, shipment.get("status"))

        ndr = await client.get_ndr(awb=awb)
        check("NDR filter by awb", bool(ndr) and ndr.get("awb") == awb)

        # --- pincode serviceability -------------------------------------
        svc = await client.check_pincode(SERVICEABLE_PIN)
        uns = await client.check_pincode(NOT_SERVICEABLE_PIN)
        check("Pincode serviceability true case", svc.get("serviceable") is True, svc)
        check("Pincode serviceability false case", uns.get("serviceable") is False, uns)

        # --- writes: fresh shipment per scenario -------------------------
        ndr1 = await fresh_ndr(client, http)
        a1 = ndr1["awb"]

        # reattempt + duplicate with the same idempotency key (2 days out, never Sunday)
        d1 = business_today() + timedelta(days=2)
        if d1.weekday() == 6:
            d1 += timedelta(days=1)
        op = f"{a1}:reattempt:{d1.isoformat()}:morning"
        r1 = await client.write("reattempt", a1, {"date": d1.isoformat(), "slot": "morning"}, op)
        check("Reattempt write accepted", r1.get("status") == "REATTEMPT_SCHEDULED", r1.get("status"))
        r2 = await client.write("reattempt", a1, {"date": d1.isoformat(), "slot": "morning"}, op)
        st = await client.get_shipment(a1)
        events = [t for t in st.get("timeline", []) if t.get("event") == "REATTEMPT_SCHEDULED"]
        check("Duplicate write with same Idempotency-Key does not double-book",
              len(events) == 1, f"{len(events)} REATTEMPT_SCHEDULED events")

        # server-side date rules
        t0 = business_today()
        sunday = (t0 + timedelta(days=(6 - t0.weekday()) % 7 or 7)).isoformat()
        try:
            await client.write("reattempt", a1, {"date": sunday, "slot": "morning"}, f"{a1}:sunday")
            check("Sunday re-attempt rejected", False, "write succeeded")
        except Exception as exc:
            check("Sunday re-attempt rejected", "422" in str(exc) or "SUNDAY" in str(exc), str(exc)[:120])
        try:
            await client.write("reattempt", a1, {"date": (business_today() + timedelta(days=9)).isoformat(), "slot": "morning"}, f"{a1}:far")
            check("Out-of-range date rejected", False, "write succeeded")
        except Exception as exc:
            check("Out-of-range date rejected", "422" in str(exc) or "BAD_DATE" in str(exc), str(exc)[:120])

        # address: serviceable accepted, non-serviceable rejected
        ndr2 = await fresh_ndr(client, http, reason="ADDRESS_ISSUE")
        a2 = ndr2["awb"]
        r = await client.write("address", a2, {"line1": "Flat 302, Shanti Apartments", "landmark": "SBI ATM", "pincode": SERVICEABLE_PIN}, f"{a2}:address")
        check("Address write accepted (serviceable pincode)", r.get("status") is not None, r.get("status"))
        try:
            await client.write("address", a2, {"line1": "x", "landmark": "y", "pincode": NOT_SERVICEABLE_PIN}, f"{a2}:address:bad")
            check("Address write rejected (not serviceable)", False, "write succeeded")
        except Exception as exc:
            check("Address write rejected (not serviceable)", "422" in str(exc) or "NOT_SERVICEABLE" in str(exc), str(exc)[:120])

        # prepaid: documented schema {"mode":"prepaid"}
        ndr3 = await fresh_ndr(client, http, reason="COD_NOT_READY")
        a3 = ndr3["awb"]
        r = await client.write("prepaid", a3, {"mode": "prepaid"}, f"{a3}:prepaid")
        check("Prepaid switch accepted with {mode:prepaid}", str(r.get("payment_mode", "")).startswith("PREPAID"), r.get("payment_mode"))

        # rto + opt-out
        ndr4 = await fresh_ndr(client, http, reason="CUSTOMER_REFUSED")
        a4 = ndr4["awb"]
        r = await client.write("rto", a4, {"reason": "customer_refused"}, f"{a4}:rto")
        check("RTO write accepted", r.get("status") == "RTO_CONFIRMED", r.get("status"))
        r = await client.write("optout", a4, {"reason": "customer_requested"}, f"{a4}:optout")
        check("Opt-out write accepted", r.get("opted_out") is True, r.get("opted_out"))

        # --- lost-response reconciliation (the eval harness's TMS quirk) --
        ndr5 = await fresh_ndr(client, http)
        a5 = ndr5["awb"]
        real_request = client.request

        async def lost_response(method, path, **kw):
            out = await real_request(method, path, **kw)  # write really happens
            if method == "POST":
                raise httpx.TimeoutException("simulated lost response")
            return out

        client.request = lost_response
        try:
            res = await client.write("reattempt", a5, {"date": "2026-12-29", "slot": "evening"}, f"{a5}:lost")
            check("Lost write response reconciled to success", res.get("verified_by_reconciliation") is True,
                  str(res)[:120])
        except Exception as exc:
            check("Lost write response reconciled to success", False, str(exc)[:160])
        finally:
            client.request = real_request

        # and a lost response where nothing happened must NOT be claimed as success
        client.request = lost_response
        try:
            await client.write("address", a5, {"line1": "nope", "landmark": "nope", "pincode": NOT_SERVICEABLE_PIN}, f"{a5}:lost-bad")
            check("Failed write is not reported as reconciled", False, "no exception raised")
        except Exception:
            check("Failed write is not reported as reconciled", True)
        finally:
            client.request = real_request

        # --- rate limiting evidence --------------------------------------
        codes = {}
        for _ in range(32):
            try:
                r = await http.get(f"{BASE}/v1/ndr", headers=auth, params={"page": 1, "per_page": 1})
            except Exception:
                continue
            codes[r.status_code] = codes.get(r.status_code, 0) + 1
            if r.status_code == 429:
                check("Rate limit returns 429 with Retry-After", bool(r.headers.get("Retry-After")),
                      f"Retry-After={r.headers.get('Retry-After')}")
                break
        else:
            check("Rate limit returns 429 with Retry-After", codes.get(429, 0) > 0, f"codes={codes}")
        # Prove the adapter itself survives a 429: exhaust the limit, then make
        # the adapter do a read and confirm it waits out Retry-After and succeeds.
        if codes.get(429):
            t0 = time.monotonic()
            try:
                await client.request("GET", "/v1/ndr", params={"page": 1, "per_page": 1})
                waited = time.monotonic() - t0
                check("Adapter waits out Retry-After instead of failing", waited > 1,
                      f"waited {waited:.1f}s")
            except Exception as exc:
                check("Adapter waits out Retry-After instead of failing", False, str(exc)[:160])

    passed = sum(1 for _, ok, _ in results if ok)
    summary = {"checks": len(results), "passed": passed, "failed": len(results) - passed}
    lines = ["# Live TMS sandbox acceptance", "",
             f"- Run: {business_today().isoformat()}",
             f"- Base: `{BASE}`",
             f"- Result: **{passed}/{len(results)} checks passed**", "",
             "| Check | Result | Detail |", "|---|---|---|"]
    for name, ok, detail in results:
        lines.append(f"| {name} | {'PASS' if ok else 'FAIL'} | {str(detail).replace('|', '/')} |")
    Path("evals/SANDBOX_ACCEPTANCE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
