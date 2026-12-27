# Production architecture refactor

## Repository review (27 December 2026)

The pilot was a single FastAPI module with deterministic keyword classification and SQLite persistence. The Python package is nested at `backend/app/app`, while root Docker/Render commands expected `app.main` from the repository root. The operator UI and customer chat were served from the backend module; no committed frontend application existed. Evaluation assets were inside the backend application tree.

The deterministic action policy and TMS adapter are valuable and must be retained as policy/integration components while orchestration and persistence are upgraded.

## Target boundaries

- `frontend/`: React presentation only. Customer chat and operator console call authenticated APIs; no TMS credentials, database access, or action authorization.
- `backend/app/app/api/`: FastAPI transport and request validation.
- `backend/app/app/agents/`: LangGraph workflow, state and routing.
- `backend/app/app/intelligence/`: LangChain intent classification and structured extraction.
- `backend/app/app/database/`: SQLAlchemy models, sessions and repositories.
- `backend/app/app/integrations/`: TMS and channel adapters.
- `backend/app/app/messaging/`: approved, versioned response templates.
- `backend/app/app/validation/`: phone, identity, address and PIN validation.
- `backend/app/app/ingestion/`: import contracts, normalization and batch ingestion.
- `evals/`: offline evaluation datasets, runners and reports.
- `infra/`: container and deployment assets.

## Agent flow

1. Load tenant-scoped customer, shipment and conversation records.
2. Load LangGraph checkpoint by a server-generated conversation thread ID.
3. Apply deterministic opt-out and security checks before model calls.
4. Classify the latest message with LangChain structured output and recent context.
5. Extract candidate fields into typed schemas.
6. Validate phone syntax, OTP ownership, address fields and PIN format.
7. Verify postal data and carrier serviceability using authoritative integrations.
8. Apply deterministic policy and require explicit confirmation for every consequential action.
9. Execute TMS writes through the existing idempotent adapter and reconcile resulting state.
10. Render an approved template, persist redacted message/audit records and enqueue delivery through an outbox.

LLM output is never authorization. It cannot establish phone ownership, PIN serviceability, shipment state, consent, or permission to write to TMS.

## Memory model

- Short-term working memory: LangGraph PostgreSQL checkpoint, scoped to a tenant + conversation thread.
- Durable conversation history: relational messages table, redacted and access-controlled.
- Long-term customer preferences: explicit, minimal, consent-aware `customer_memory` records with expiry.
- Shipment truth: TMS is authoritative; model memory is never a source of shipment state.

## Data ingestion

CSV/Excel/TMS ingestion should be a separate pipeline: upload → file/type/size guard → schema parse → normalize → deduplicate by tenant + AWB/source event → quarantine invalid rows → transactional upsert → ingestion report. LangGraph is appropriate for branching, retries and human review; deterministic parsing belongs in worker code, not a customer request.

## PII and verification

Phone parsing is not OTP verification. PIN syntax is not postal existence or carrier serviceability. The validation module deliberately keeps these stages separate. Raw PII must not appear in logs, traces, prompts unless necessary, or evaluation fixtures. Encrypt sensitive fields, use keyed hashes for lookup, and apply retention/deletion policy.

## Production database

PostgreSQL is the intended durable application store. SQLAlchemy 2.x models, pooled sessions and Alembic scaffolding are introduced. Before production, complete migrations, tenant-scoped repository filters/RLS, transactional outbox, backup/restore, encryption-key management and data migration from SQLite. LangGraph checkpoints must use PostgreSQL in deployed environments; in-memory checkpoints are test-only.

## Rollout status

This branch introduces target modules and a frontend boundary. It does not yet replace legacy FastAPI orchestration, migrate SQLite records, wire LangGraph into request lifecycle, complete OTP delivery, finish ingestion workers, or switch Render to PostgreSQL. Do not represent these as completed.
