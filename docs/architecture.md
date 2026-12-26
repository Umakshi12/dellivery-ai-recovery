# Architecture and reliability

TMS poller/webhook → NDR dedupe → conversation orchestrator → customer web chat → policy validation → TMS adapter → timeline → ops console.

- `app/agent.py`: language-aware deterministic intent and extraction policy. No TMS credentials or direct write calls.
- `app/main.py`: evaluation hooks, conversation state machine, customer chat, NDR webhook/polling, ops APIs and dashboard.
- `app/tms.py`: rate-limited HTTP adapter, pagination, retries/backoff, idempotency header and ambiguous-write reconciliation.
- `app/store.py`: SQLite pilot persistence, conversation/messages, phone-hash opt-out, operations ledger and timeline.

## Write safety
Each write gets a stable SHA-256 idempotency key derived from shipment, action and operation ID. Retries reuse that key. If a response is ambiguous, read shipment state before deciding whether the write succeeded. If state cannot be proven, route to human review rather than blindly booking another courier attempt.

## Persistence and deployment
SQLite and the in-process reminder worker are single-instance pilot choices. For multiple replicas, use PostgreSQL and a durable worker/outbox. Do not scale multiple instances against a local SQLite file.

## TMS contract status
The sandbox was reached from the build environment on 26 December 2026 and the contract was verified end to end (`docs/TMS_SANDBOX_CHECKLIST.md`, `evals/SANDBOX_ACCEPTANCE.md`): `Authorization: Bearer`, `GET /v1/ndr?page=&per_page=` with a `{data,page,per_page,total,next_page}` envelope, all `/v1/shipments/{awb}/...` write paths, and `/v1/pincodes/{pincode}`. Two adapter guesses were wrong and were fixed against the evidence: the pagination keys, and the payment-mode payload (`{"mode":"prepaid"}`, not `{"payment_mode":"PREPAID"}`). Demo-mode writes remain simulated and are never used as live evidence.
