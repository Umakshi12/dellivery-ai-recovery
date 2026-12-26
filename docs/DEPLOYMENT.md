# Deployment

The app is a single stateful FastAPI process (SQLite + an asyncio reminder worker +
an optional Telegram polling loop), so it needs a container/service platform with a
persistent disk — Render, Fly.io or a VM. **Vercel is not suitable**: its filesystem
is ephemeral per invocation and it does not run long-lived background loops.

## Render (recommended, blueprint in `render.yaml`)

1. Push `main` to GitHub (repo must be public for the blueprint, or use a private
   Render mirror).
2. Render → **New → Blueprint** → select the repository. `render.yaml` creates:
   - a Python web service, `uvicorn app.main:app` on `$PORT`,
   - health check at `/health`,
   - a 1 GB disk mounted at `/var/data` with `DATABASE_PATH=/var/data/dellivery.db`.
3. Set the secrets in the service's **Environment** tab:
   | Variable | Purpose |
   |---|---|
   | `TMS_API_KEY` | sandbox tenant key (`POST /v1/sandbox/tenants`); without it the app runs in demo mode with `DLV-DEMO-001` only |
   | `TELEGRAM_BOT_TOKEN` | from @BotFather; leave empty to keep the Telegram channel off |
   | `ENABLE_EVAL_ENDPOINTS` | `"true"` only on a private instance — the eval hooks expose conversation content |
   | `BUSINESS_DATE` | optional `YYYY-MM-DD` override for the business day; unset means today |
4. Deploy. Smoke-test in order:
   ```
   GET /health                 -> {"status":"ok","tms_configured":true,"telegram":false}
   GET /                       -> operations console renders, metrics load
   GET /chat                   -> customer chat renders
   POST /api/chat/start {"awb":"DLV-DEMO-001"}  (demo mode) or a sandbox AWB
   GET /docs                   -> interactive API docs
   ```
5. Optional Telegram: set the token, redeploy, confirm `/health` shows
   `"telegram": true`, then message the bot `/start <AWB>`.

### Plan caveats

- **Disks require a paid plan.** On free, remove the `disk:` block and accept that
  SQLite resets on each deploy, or point `DATABASE_PATH` at a mounted volume you manage.
- The service is single-instance by design: the reminder worker, the Telegram poller
  and SQLite locking assume one process. Do not scale it horizontally without moving
  to PostgreSQL and a real queue (see the master document's hardening section).

## Docker (local or any VM)

```
docker build -t dellivery .
docker run -p 8000:8000 -e TMS_API_KEY=... -v dellivery-data:/data dellivery
```

The image sets `DATABASE_PATH=/data/dellivery.db`; override anything else with `-e`.

## Local development

```
python -m venv .venv && .venv\Scripts\pip install -r requirements.txt
copy .env.example .env      # now actually read at startup (python-dotenv)
.venv\Scripts\uvicorn app.main:app --reload
```

`.env` is gitignored; environment variables already set (e.g. by Render) are never
overridden by it.
