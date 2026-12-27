# Dellivery AI Recovery frontend

Standalone React + TypeScript + Vite application. The browser application is intentionally separate from FastAPI and communicates only through HTTP API contracts.

## Screens

- **Operations**: live KPI cards, status filters, AWB/brand search, conversation queue, transcript, shipment timeline, human takeover and operator replies.
- **Customer chat**: AWB-based chat start and message exchange through the existing customer chat API.
- **Settings**: read-only view of brand-level configuration exposed by the pilot API.

## Local development

~~~bash
npm install
cp .env.example .env
npm run dev
~~~

Set `VITE_API_BASE_URL=http://localhost:8000` in `.env`. The FastAPI backend must be running separately.

## Production build

~~~bash
npm ci
npm run build
~~~

Deploy `dist/` as a static site. Configure `VITE_API_BASE_URL` to the deployed backend URL at build time and configure the backend's `FRONTEND_ORIGINS` to the exact static-site origin.

## Important pilot limitation

The existing operations endpoints currently do not enforce operator authentication or tenant authorization. This UI does not pretend otherwise. Do not expose the operations workspace to the public internet until backend authentication, authorization and tenant isolation are implemented.
