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
The sandbox host was not reachable from the build runtime. Route templates and auth header/scheme are configurable in `.env.example`; confirm exact paths, pagination shape and write payloads in live docs before sandbox acceptance. Demo-mode writes are not live TMS evidence.
