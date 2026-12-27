# Dellivery AI Recovery

NDR recovery platform for D2C shipments. The repository now has a strict application boundary: **React frontend** and **FastAPI backend** are independently built and deployed.

## Repository layout

~~~text
frontend/                 React + TypeScript + Vite application
backend/app/app/          FastAPI API, agent policy, TMS and persistence
backend/app/evals/         Evaluation and sandbox acceptance suites
docs/                     Architecture, deployment and release documentation
tests/                    Backend regression and policy tests
~~~

## Frontend

The standalone React application contains:
- Operations overview with live pilot metrics, queue filters, AWB/brand search and conversation details.
- Conversation transcript and event timeline.
- Human takeover / automation resume and operator reply.
- Customer-facing shipment chat using AWB.
- Read-only brand configuration view.

Run locally:

~~~bash
cd frontend
npm install
cp .env.example .env
npm run dev
~~~

Set `VITE_API_BASE_URL=http://localhost:8000` in `.env`.

## Backend

FastAPI exposes JSON APIs only. It no longer renders the customer chat or operations dashboard HTML.

~~~bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=backend/app uvicorn app.main:app --reload
~~~

API docs: http://localhost:8000/docs  
Health: http://localhost:8000/health

The existing pilot API routes and deterministic NDR/TMS action policy are preserved. The new React UI consumes the current contracts:
- `/api/ops/metrics`
- `/api/ops/conversations`
- `/api/ops/conversations/{id}`
- `/api/ops/conversations/{id}/takeover`
- `/api/ops/conversations/{id}/messages`
- `/api/chat/start`
- `/api/chat/{id}/messages`
- `/api/ops/brands`
- `/api/ops/poll-ndr`

## Local infrastructure and target architecture

The production refactor foundations (LangGraph, LangChain, PostgreSQL models/migrations, ingestion and checkpointing) are tracked in:
- `docs/PRODUCTION_ARCHITECTURE_REFACTOR.md`
- `docs/REFACTOR_MILESTONE_TRACKER.md`

The live FastAPI message lifecycle now calls `backend/app/app/workflow.py`: LangGraph maintains conversation-scoped checkpoints in a separate SQLite database (`NDR_CHECKPOINT_DB`, default derived from `DATABASE_PATH`). LangChain uses structured `ChatOpenAI` intent output when `OPENAI_API_KEY` is configured (`NDR_LLM_MODEL`, default `gpt-4o-mini`; confidence threshold `NDR_INTENT_MIN_CONFIDENCE`, default `0.70`). Without credentials or when the model call fails, the workflow abstains to `unknown`; deterministic policy matches, including STOP/opt-out, take precedence. The LLM classifies only: existing backend confirmation, validation, idempotency and TMS write gates remain authoritative. PostgreSQL operational models/migrations and ingestion foundations are still not cut over; SQLite remains the active operational store.

## Deployment

The Render Blueprint defines two separate services:
1. `dellivery-ai-recovery-api` (Python web service)
2. `dellivery-ai-recovery-frontend` (static React site)

Configure `VITE_API_BASE_URL` on the frontend to the API service URL. Configure `FRONTEND_ORIGINS` on the API to the exact frontend origin. See `docs/DEPLOYMENT.md`.

## Frontend validation

The frontend CI workflow passed TypeScript type-checking and the production Vite build. The backend regression suite passed all 30 tests after updating the root-route contract for the API-only backend.

## Production safety status

**Not production-ready for public operator access yet.** Current pilot operations endpoints do not enforce operator authentication or tenant-level authorization. CORS is not authentication. Implement and test authentication, authorization, tenant isolation, PostgreSQL cutover, durable workers, OTP ownership verification, retention and backup/restore before public exposure.

Do not commit API keys, OTPs, raw customer PII or unredacted transcripts. Customer-facing shipment commitments must continue to use approved backend messages and deterministic action gates.
