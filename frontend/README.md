# Dellivery AI Recovery frontend

React + TypeScript + Vite operations console and customer-chat demo. This is maintained on the separate `frontend/react-operations-console` branch.

## Local development

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

The Vite app runs at `http://localhost:5173`. Set `VITE_API_BASE_URL=http://localhost:8000` in `.env`; run the FastAPI backend separately.

## Build

```bash
npm run build
npm run preview
```

The production bundle is written to `frontend/dist`.

## Render static site

The repository Blueprint includes a separate static site named `dellivery-ai-recovery-frontend`. Set its `VITE_API_BASE_URL` environment variable to the deployed FastAPI service URL. The backend's `CORS_ORIGINS` must include the static site's exact `https://...onrender.com` origin (the Blueprint includes the expected origin and localhost for development).

The frontend contains no TMS or LLM secrets. All TMS requests, LLM calls, policy checks and PII handling stay on the backend.
