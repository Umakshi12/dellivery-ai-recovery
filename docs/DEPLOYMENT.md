# Deployment

The pilot runs as one stateful FastAPI process with SQLite application storage, LangGraph SQLite checkpoints and an in-process reminder worker. Keep it single-instance. Render is the prepared target.

## Render Blueprint

After the frontend PR is merged:

1. Open Render → **New → Blueprint** and connect `Umakshi12/dellivery-ai-recovery`, branch `main`.
2. Render reads `render.yaml` and provisions:
   - `dellivery-ai-recovery`: FastAPI web service, health check `/health`, persistent 1 GB disk at `/var/data`.
   - `dellivery-ai-recovery-frontend`: static React/Vite site built from `frontend/`.
3. In the backend service's Environment tab, set:
   | Variable | Value |
   |---|---|
   | `TMS_API_KEY` | Key created by `POST /v1/sandbox/tenants` |
   | `MISTRAL_API_KEY` | Hosted Mistral API key |
   | `OPTOUT_HASH_SECRET` | Long random secret; keep stable across deploys |
   | `PII_ENCRYPTION_KEY` | Fernet key used to encrypt pending address context at rest; keep stable across deploys |
   | `OPS_USERNAME` | Operator console username |
   | `OPS_PASSWORD` | Long random operator password; never commit or paste into chat |
   | `NDR_LLM_PROVIDER` | `mistral` |
   | `NDR_LLM_MODEL` | `open-mistral-nemo` |
   | `ENABLE_EVAL_ENDPOINTS` | `false` for a public deployment |
   | `CORS_ORIGINS` | Exact frontend `https://...` Render URL |
4. In the frontend static site's Environment tab, set `VITE_API_BASE_URL` to the backend URL, e.g. `https://dellivery-ai-recovery.onrender.com`.
5. Deploy the Blueprint. Do not put TMS or Mistral keys in frontend variables or source control.

Generate a Fernet key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and set it as `PII_ENCRYPTION_KEY` in Render. Never rotate it without a planned data re-encryption/migration. The operator dashboard and `/api/ops/*` routes require HTTP Basic credentials. Public browser chat is restricted to the synthetic `DLV-DEMO-001` shipment; live AWBs must enter through a verified customer channel. TMS webhooks fail closed until a shared-secret header is configured and verified; use authenticated operator NDR polling meanwhile.

## Deployment smoke test

Run only after both services are deployed and health is green:

1. `GET <backend>/health` must return `status=ok` and `tms_configured=true`.
2. Open the frontend URL. Confirm the customer demo loads. Select Operations, sign in with `OPS_USERNAME` / `OPS_PASSWORD`, and confirm the dashboard loads without CORS or network errors. Verify `/api/ops/metrics` returns 401 without credentials.
3. Use a known sandbox AWB to start a customer chat.
4. In the public customer demo, verify only `DLV-DEMO-001` can start; a real AWB must be rejected. Live shipment tests must use the private evaluation hook or a verified messaging provider.
5. Test a multi-turn reattempt request in the private sandbox flow and verify the TMS shipment timeline reflects the write.
6. Test an address correction with an unserviceable PIN and confirm no address write occurs.
7. Test `STOP`; verify opt-out is persisted and later messages do not trigger automation.
8. Test operator takeover and reply; ensure the agent remains silent while takeover is active.
9. Inspect logs and database-backed transcript/timeline records to confirm PII redaction.
10. Check the Mistral model is actually selected and responding; if the model is unavailable, confirm safe deterministic fallback.

Do not send real customer messages during this smoke test. Use sandbox data only. Do not enable the eval endpoints on a public deployment because they expose conversation content.

## Local development

### Windows PowerShell (recommended Python 3.12)

The backend dependency installation and server must use the **same virtual-environment interpreter**. The error `No module named 'langgraph.checkpoint.sqlite'` commonly occurs when the SQLite checkpointer dependency was not fully installed or was installed under a different Python than the one starting Uvicorn. The project pins Render to Python 3.12.2; use Python 3.12 locally for parity.

From the repository root:

```powershell
# Confirm Python 3.12 is installed and listed
py -0p

# Create and activate a clean project-local environment
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install into that exact interpreter; avoid filling pip's cache
python -m pip install --upgrade pip
python -m pip install --no-cache-dir -r requirements.txt

# Verify both interpreter and the required LangGraph module
python -c "import sys; print(sys.executable); from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver; print('LangGraph SQLite checkpointer: OK')"

# Start Uvicorn through the same interpreter
python -m uvicorn app.main:app --app-dir backend/app --reload
```

If activation is blocked for the current PowerShell window:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

If disk space is low, first close running Python processes and remove only pip's disposable download cache:

```powershell
py -3.12 -m pip cache purge
```

Then free disk space in Windows and rerun the install command. Do not delete the repository database or project files to fix a pip cache issue. If Python 3.12 is not installed, install it and confirm it appears in `py -0p`; do not mix Python 3.13/3.15 global packages with this project's virtual environment.

### macOS / Linux

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --no-cache-dir -r requirements.txt
cp .env.example .env
python -m uvicorn app.main:app --app-dir backend/app --reload
```

## Important pilot limits

- Render persistent disks require a paid plan.
- One backend instance only; do not scale horizontally with SQLite and the in-process reminder worker.
- WhatsApp Business delivery is not included just because the chat UI works. A messaging provider and verified webhooks are a separate integration.
- A successful CI run does not prove live Mistral or TMS connectivity. Keep those as explicit deployment checks.
