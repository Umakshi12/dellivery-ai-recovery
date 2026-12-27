# Dellivery AI Recovery frontend

This branch owns the React frontend independently from the FastAPI/LangGraph backend.

## Run locally

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Set `VITE_API_BASE_URL` to the FastAPI origin. The backend must allow this origin in `CORS_ORIGINS` (comma-separated origins; default is `http://localhost:5173`).

## Included

- Customer AWB entry and recovery chat using `/api/chat/*`.
- Operations conversation list, metrics, case transcript, takeover and operator reply using `/api/ops/*`.
- API calls isolated in `src/api.ts`; UI in `src/App.tsx`.

## Branch boundary

Frontend changes belong on `frontend/react-operations-console`. Backend API, LangChain, LangGraph, TMS and persistence changes belong on `backend/langgraph-agent`. Integrate through reviewed API contracts / pull requests, not by mixing commits across branches.

This is an initial functional scaffold, not a production UI sign-off. Add auth/session handling, pagination, loading/empty/error states, accessibility review and browser E2E coverage before production use.