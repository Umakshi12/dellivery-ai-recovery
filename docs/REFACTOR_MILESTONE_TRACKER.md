# Production refactor milestone tracker

Updated: 27 December 2026  
Branch: refactor/production-agent-architecture  
Baseline: main

| Milestone | Scope | Status |
|---|---|---|
| M0 Repository audit | Inspect committed tree, identify package/deployment mismatch and UI coupling | Complete |
| M1 Architecture foundation | LangGraph/LangChain modules, frontend boundary, validation and templates | Foundation committed; integration pending |
| M2 PostgreSQL foundation | SQLAlchemy models, Alembic environment, initial and operational migrations, local Postgres/Redis compose | Foundation committed; migration execution and SQLite data migration pending |
| M3 Intent intelligence | Structured LangChain intent schema/classifier | Implemented as module; API lifecycle wiring and real-model evaluation pending |
| M4 LangGraph conversation | State, classification and deterministic policy graph, Postgres checkpoint helper | Foundation implemented; current FastAPI flow still uses legacy policy |
| M5 Ingestion | CSV/XLSX parser, typed import contract, LangGraph normalization/validation/quarantine graph | Foundation implemented; tenant-aware DB upsert, dedupe and worker pending |
| M6 Customer verification | Phone normalization, name and PIN format validation; OTP schema | Foundation only; OTP provider, rate limiting and end-to-end verification pending |
| M7 Frontend separation | React/Vite frontend shell and explicit API boundary | Shell created; extract legacy chat/ops UI and implement API client/auth pending |
| M8 Production hardening | Tenant isolation/RLS, outbox worker, monitoring, backup/restore, security and load tests | Open |
| M9 Release | Staging deployment, sandbox replay, operator acceptance and explicit traffic approval | Open |

## Safety and data rules

- LLM output is never action authorization.
- STOP/opt-out and safety gates run before model calls.
- A valid phone format does not verify possession; OTP is required for ownership.
- A six-digit PIN format does not prove postal existence or TMS serviceability.
- Shipment state comes from TMS, not conversational memory.
- Predefined, approved templates are used for customer-facing commitments.
- PII must be encrypted or tokenized, redacted in logs/traces, tenant-scoped and governed by retention.

## Verification status

The GitHub connector was used to create this branch and add the foundation files. No local dependency installation, unit-test run, database migration execution, frontend build, or Render deployment has been performed in this environment. GitHub Actions must validate the branch before merge.
