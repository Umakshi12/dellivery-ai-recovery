# Architecture and reliability

The application is split into two independently built applications:

- **Frontend (frontend/)**: React + TypeScript + Vite. It renders the operations workspace and customer chat. It calls JSON APIs only and contains no database access, TMS credentials or shipment-action authorization.
- **Backend (backend/app/app/)**: FastAPI JSON API, deterministic conversation policy, TMS adapter, persistence and channel integrations. The backend no longer serves the old inline HTML dashboard or customer chat.

## Frontend screens

- Operations overview: pilot KPIs, searchable/filterable conversation queue, conversation transcript, timeline, human takeover and operator reply.
- Customer chat: AWB-based chat start and customer message exchange.
- Settings: read-only view of brand-level configuration exposed by the current API.

## Backend modules in the pilot

- app/main.py: API routes, conversation lifecycle, NDR poll/webhook, metrics and operations endpoints.
- app/agent.py: language-aware deterministic intent and extraction policy. No TMS credentials or direct write calls.
- app/tms.py: rate-limited HTTP adapter, pagination, retries/backoff, idempotency header and ambiguous-write reconciliation.
- app/store.py: SQLite pilot persistence, conversation/messages, phone-hash opt-out, operations ledger and timeline.

## API boundary

The React application consumes the existing routes under /api/chat/* and /api/ops/*. Configure VITE_API_BASE_URL at frontend build time and FRONTEND_ORIGINS on FastAPI to the exact deployed frontend origin. CORS is a browser-origin policy, not authentication.

## Write safety

Each write gets a stable SHA-256 idempotency key derived from shipment, action and operation ID. Retries reuse that key. If a response is ambiguous, read shipment state before deciding whether the write succeeded. If state cannot be proven, route to human review rather than blindly booking another courier attempt.

## Persistence and deployment

SQLite and the in-process reminder worker are single-instance pilot choices. For multiple replicas, use PostgreSQL and a durable worker/outbox. Do not scale multiple instances against a local SQLite file.

## Target production architecture

The separate refactor modules introduce LangGraph workflow foundations, LangChain structured intent classification, PostgreSQL SQLAlchemy/Alembic foundations, ingestion validation and checkpoint support. These are not all connected to the current live FastAPI conversation path yet. See docs/PRODUCTION_ARCHITECTURE_REFACTOR.md and docs/REFACTOR_MILESTONE_TRACKER.md.

## TMS contract status

The sandbox contract was verified end to end (docs/TMS_SANDBOX_CHECKLIST.md, evals/SANDBOX_ACCEPTANCE.md): Authorization: Bearer, paginated GET /v1/ndr, shipment write paths and /v1/pincodes/{pincode}. The adapter uses the verified payment-mode payload {"mode":"prepaid"}. Demo-mode writes remain simulated and are never live evidence.

## Production access warning

The pilot operations endpoints currently do not enforce operator authentication or tenant-level authorization. Do not publicly expose the operations UI until backend authentication, authorization, tenant isolation and audit controls are implemented and tested.
