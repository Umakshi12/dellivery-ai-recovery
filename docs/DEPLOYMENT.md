# Deployment

The repository now deploys as two separate Render services from one Blueprint:

1. **API** — FastAPI/Python web service.
2. **Frontend** — static React + TypeScript + Vite site.

This keeps browser presentation separate from backend business rules, persistence and TMS credentials.

## Render Blueprint

1. Push the refactor branch and open Render → New → Blueprint → select the repository.
2. Review the two services created from render.yaml:
   - dellivery-ai-recovery-api
   - dellivery-ai-recovery-frontend
3. Configure API environment variables:
   - TMS_API_KEY: sandbox tenant key.
   - FRONTEND_ORIGINS: exact frontend URL, e.g. https://dellivery-ai-recovery-frontend.onrender.com (no trailing slash).
   - TELEGRAM_BOT_TOKEN: optional; leave unset to keep Telegram disabled.
   - ENABLE_EVAL_ENDPOINTS=false for the deployed instance.
4. Configure frontend build environment:
   - VITE_API_BASE_URL: exact API URL, e.g. https://dellivery-ai-recovery-api.onrender.com (no trailing slash).
5. Deploy both services. The frontend build compiles the React app and publishes frontend/dist; the API starts Uvicorn from backend/app.

## Smoke tests

API:
- GET /health returns service health.
- GET / returns JSON service metadata (not an HTML dashboard).
- GET /docs opens FastAPI documentation.

Frontend:
- Open the frontend URL. Operations should load metrics and conversations from the API.
- Open Customer chat and start the sandbox conversation using DLV-DEMO-001 if demo mode is enabled.
- Select a conversation, inspect transcript/timeline, enable human takeover and test operator reply only in the approved sandbox.

## Local development

Run the API from repository root:

~~~bash
python -m venv .venv
pip install -r requirements.txt
PYTHONPATH=backend/app uvicorn app.main:app --reload
~~~

In another terminal:

~~~bash
cd frontend
npm install
cp .env.example .env
npm run dev
~~~

Set VITE_API_BASE_URL=http://localhost:8000 in frontend/.env. The API defaults FRONTEND_ORIGINS to http://localhost:5173 for local development.

## Important production caveats

- The pilot API still uses SQLite and an in-process reminder worker. It is single-instance only; do not scale horizontally.
- The operations API currently lacks operator authentication and tenant authorization. CORS does not protect API endpoints from direct requests. Do not expose the operator console publicly until auth/RBAC and tenant isolation are implemented.
- PostgreSQL migration, durable background jobs/outbox, backup/restore, monitoring and end-to-end production verification remain release gates.
- Do not enable real customer messaging or production TMS writes without explicit approval and sandbox acceptance.
