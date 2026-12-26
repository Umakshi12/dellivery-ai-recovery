# TMS sandbox verification checklist — verified

Status: **all items verified against the live sandbox on 2026-12-26** using the project's
own adapter. Re-run any time with:

```
python evals/sandbox_acceptance.py                  # creates a throwaway tenant key
TMS_API_KEY=<key> python evals/sandbox_acceptance.py
```

which writes `evals/SANDBOX_ACCEPTANCE.md` (20/20 checks at the last run).

1. ✅ Tenant created with `POST /v1/sandbox/tenants` → `{tenant_id, api_key, ndr_events}`.
   Auth is `Authorization: Bearer <key>` (default header/scheme in the adapter).
2. ✅ Auth confirmed; a missing/invalid key returns 401, no env overrides needed.
3. ✅ NDR list is `GET /v1/ndr?page=&per_page=` with envelope
   `{data,page,per_page,total,next_page}` — **`next_page` (not `next`) is the pager**.
   The adapter previously sent `limit=` and followed a `next` key; both fixed here.
   `?awb=` filters by tracking ID. 50–100 rows per page verified to the end of the list.
4. ✅ Shipment lookup, reattempt, address, payment-mode, RTO, opt-out and pincode paths all
   confirmed under `/v1/shipments/{awb}/...` and `/v1/pincodes/{pincode}`.
5. ✅ Exact fields confirmed by probing each write:
   - reattempt `{date, slot, note?}` → `REATTEMPT_SCHEDULED`; server rejects **Sunday**
     and dates outside today..+3 (IST) with 422 `BAD_DATE`.
   - address `{line1, landmark?, city?, pincode}` — `city` optional (server keeps the old
     city if omitted); rejects non-serviceable pincodes with 422 `NOT_SERVICEABLE`.
   - payment-mode is **`{"mode":"prepaid"}`** → `payment_mode=PREPAID_PENDING`;
     the adapter's old `{"payment_mode":"PREPAID"}` was rejected with 400 `BAD_MODE` (fixed).
   - rto `{reason}` → `RTO_CONFIRMED`; opt-out `{}`/`{reason}` → `opted_out: true`.
   - pincodes return `{pincode, valid, serviceable}` — `560038` serviceable,
     `560001` valid but not serviceable.
6. ✅ One disposable shipment per write action, created via `POST /v1/sandbox/ndr`.
7. ✅ Lost write response: the write is replayed with the same `Idempotency-Key` and the
   timeline shows exactly one `REATTEMPT_SCHEDULED`. A *failed* write (422) is now raised
   as a definitive 4xx instead of being reconciled into a false success.
8. ✅ Evaluation hooks return only after `write()` resolves — either the POST succeeded or
   `_reconciled()` proved the state change by value (never by substring match: the keys
   `address`, `payment_mode` and `opted_out` exist on every shipment body).
9. ✅ No demo-mode success is used as evidence: demo mode (`tms_configured: false`) never
   reaches `TMSClient`, and the acceptance run uses a real tenant key.

Also confirmed live: 30 requests/minute returns **429 with `Retry-After` (observed 44–50s)**;
the adapter now honours the header up to 60s instead of capping at 30, and its token-bucket
rate limiter defaults to 28 rpm to stay under the limit.

The sandbox is flaky by design (retryable 5xx): the adapter already retries with backoff.
