# Dellivery AI Recovery

Multilingual NDR recovery platform for D2C shipments. The pilot currently contains a FastAPI backend, deterministic safety/action policy, configurable TMS adapter, SQLite pilot persistence, Telegram adapter, evaluation suite and operational documentation.

## Architecture direction

Read docs/PRODUCTION_ARCHITECTURE_REFACTOR.md for the target architecture and docs/REFACTOR_MILESTONE_TRACKER.md for implementation status.

- **Frontend:** dedicated React application under frontend/. Browser code is presentation only; it must not access the database or TMS.
- **Backend:** FastAPI application under backend/app/app/, with explicit modules for API, agents, intelligence, database, integrations, messaging, validation and ingestion.
- **Agent:** LangGraph owns conversational orchestration and state transitions. LangChain performs structured intent classification and extraction. Deterministic policy gates authorize actions.
- **Database:** PostgreSQL + SQLAlchemy + Alembic is the production target. SQLite remains the legacy pilot store until data migration and repository cutover are complete.
- **Memory:** LangGraph checkpoints for short-term thread state, relational message history for conversation records, and minimal tenant-scoped customer memory with retention.
- **Messages:** customer-facing messages are selected from approved templates; an LLM must never invent shipment promises.
- **TMS:** remains the source of truth for shipment status and serviceability. All writes must be idempotent, confirmed and reconciled.

## Local pilot quick start

~~~bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=backend/app uvicorn app.main:app --reload
~~~

Open http://localhost:8000, /chat, and /docs. Copy .env.example to .env. The legacy pilot still uses its SQLite store; do not point it at production traffic.

## Frontend foundation

~~~bash
cd frontend
npm install
npm run dev
~~~

The frontend shell is a boundary foundation, not yet a replacement for the legacy HTML screens served by FastAPI. API integration must wait for authenticated customer/operator API contracts.

## Database foundation

Start local infrastructure with docker compose up -d postgres redis. PostgreSQL models, pooled SQLAlchemy sessions and Alembic migrations are in backend/app. The live FastAPI pilot has not yet been cut over from SQLite; run no production migration until tenant isolation, outbox, restore tests and data migration are completed.

## Evaluation and release status

See docs/FINAL_COMPLETION_CHECKLIST.md and docs/PROJECT_MASTER_DOCUMENT.md. Existing pilot acceptance results apply only to the supplied dataset and TMS sandbox. They do not establish production readiness.

## Security boundary

Never commit API keys, OTPs, raw customer PII, production exports or unredacted transcripts. Phone syntax is not phone ownership verification; PIN format is not postal validation or carrier serviceability. STOP/opt-out and deterministic business rules must run before model calls.
