# Production refactor milestone tracker

Updated: 27 December 2026
Branch: refactor/production-agent-architecture
Baseline: main

| Milestone | Scope | Status |
|---|---|---|
| M0 Repository audit | Inspect committed tree, identify package/deployment mismatch and UI coupling | Complete |
| M1 Architecture foundation | LangGraph/LangChain modules, frontend boundary, validation and templates | Foundation committed; integration pending |
| M2 PostgreSQL foundation | SQLAlchemy models, Alembic environment, initial and operational migrations, local Postgres/Redis compose | Foundation committed; migration execution and SQLite data migration pending |
| M3 Intent intelligence | Structured LangChain intent classification with deterministic fallback | Wired into live FastAPI message lifecycle; real-model evaluation with provider credentials pending |
| M4 LangGraph conversation | Conversation-scoped LangGraph workflow and durable SQLite checkpoints | Wired into live FastAPI message lifecycle; checkpoint tests added; operational PostgreSQL migration/cutover remains pending |
| M5 Ingestion | CSV/XLSX parser, typed import contract and LangGraph validation/quarantine graph | Foundation implemented; tenant-aware DB upsert, dedupe and worker pending |
| M6 Customer verification | Phone/name/PIN format validation and OTP schema | Foundation only; OTP provider, rate limiting and end-to-end verification pending |
| M7 Frontend separation | React operations workspace, customer chat, API client, responsive UI, CORS and separate Render static service | Implemented against existing pilot APIs; frontend CI and backend regression suite passing; auth/RBAC still required |
| M8 Production hardening | Tenant isolation/RLS, outbox worker, monitoring, backup/restore, security and load tests | Open |
| M9 Release | Staging deployment, sandbox replay, operator acceptance and explicit traffic approval | Open |

## Frontend delivered in this branch

- Dedicated React + TypeScript + Vite application.
- Operations KPI cards, live queue refresh, filters, AWB/brand/reason/language search.
- Conversation detail, message transcript, event timeline, takeover/resume and operator reply.
- Customer chat start and send flow using the existing backend contract.
- Read-only brand configuration screen.
- FastAPI no longer serves the previous embedded HTML pages.
- CORS allowlist configuration and a separate Render static-site service.
- Frontend CI workflow runs typecheck and production build.

## Safety and data rules

- LLM output is never action authorization.
- STOP/opt-out and safety gates run before model calls.
- Phone syntax is not phone ownership verification; OTP is required.
- PIN format is not postal existence or carrier serviceability.
- Shipment state comes from TMS, not conversational memory.
- Predefined, approved messages are used for customer-facing commitments.
- PII must be encrypted/tokenized, redacted in logs/traces, tenant-scoped and governed by retention.

## Validation status

GitHub Actions passed: frontend TypeScript typecheck + Vite production build, and 30 backend tests. No Render deployment, production database migration or live customer-channel activation has been performed. Backend authentication and tenant isolation remain blockers for public operator access.
