# Dellivery AI Recovery

Multilingual NDR recovery pilot for D2C shipments. FastAPI backend, LangChain + LangGraph agent, durable conversation memory, PII minimisation, deterministic shipment-action policy, idempotent TMS write-back and a separate React operations console.

## Project documentation

- [Project master document](docs/PROJECT_MASTER_DOCUMENT.md)
- [Completion checklist](docs/FINAL_COMPLETION_CHECKLIST.md)
- [Architecture](docs/architecture.md)
- [Safety](docs/safety.md)
- [TMS sandbox checklist](docs/TMS_SANDBOX_CHECKLIST.md)
- [TMS sandbox bootstrap](docs/TMS_BOOTSTRAP.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Windows local setup and troubleshooting](docs/WINDOWS_LOCAL_SETUP.md)
- [LLM, memory and PII controls](docs/LLM_MEMORY_PII.md)

## Backend quick start (Windows PowerShell)

Use **one Python interpreter and one virtual environment** for both installation and startup. The project and Render are configured for Python 3.12. Do not install packages globally.

From the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install --no-cache-dir -r requirements.txt
Copy-Item .env.example .env
```

If PowerShell blocks activation, run this once in the current terminal:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Verify that the interpreter and LangGraph SQLite checkpointer are installed in the same environment:

```powershell
python -c "import sys; print(sys.executable); from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver; print('LangGraph SQLite checkpointer: OK')"
```

Start the backend using the active environment's Python (not a global `uvicorn.exe`):

```powershell
python -m uvicorn app.main:app --app-dir backend/app --reload
```

Open API docs at `http://localhost:8000/docs`. Check actual model connectivity at `http://localhost:8000/api/llm/status`; this endpoint sends a small test prompt to the configured provider.

If Python 3.12 is not installed, install Python 3.12 first, then confirm it is visible with `py -0p`. See [Windows local setup](docs/WINDOWS_LOCAL_SETUP.md) for disk-space and interpreter troubleshooting.

## Backend quick start (macOS / Linux)

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --no-cache-dir -r requirements.txt
cp .env.example .env
python -m uvicorn app.main:app --app-dir backend/app --reload
```

## Multilingual predefined conversation engine

The pilot uses deterministic multilingual intent rules and predefined, reviewed response templates. It does not call Mistral, Ollama, or any `/v1/models` endpoint, so a model API key is not required and model availability cannot interrupt a customer conversation. LangGraph remains responsible for conversation-scoped state and memory; Python policy validation remains responsible for every shipment action.

Predefined responses currently cover **English, Hindi, Hinglish and Tamil** for greeting, re-attempt scheduling, address correction, prepaid requests, return-to-origin, confirmation, opt-out, clarification and human handoff. The intent rules recognise common phrases in these languages. This is a controlled pilot approach, not unrestricted natural-language understanding: unrecognised wording should receive a clarification or human handoff rather than trigger a shipment write.

The former `/api/llm/status` route is retained for compatibility and reports `provider: predefined_rules`; it does not make an outbound model request. Remove Mistral API credentials from local and hosted environments. Do not put secrets in `.env.example`.

## Agent memory and PII

LangGraph checkpoints masked recent turns per `conversation_id` in SQLite. Application conversation context separately stores the pending action and details needed to complete a confirmation flow. PII is masked before model inference, checkpointing, transcript persistence and timeline detail storage. Raw request text is used only in request-local deterministic extraction and validation; it is not added to model prompts or stored transcripts.

For a Render deployment, mount persistent storage for both SQLite files. For multiple instances, use PostgreSQL-backed application storage and checkpointing. Do not expose model or TMS keys to the browser.

## Frontend

The React + Vite operations console is included on `main`. From `frontend`:

```bash
npm install
npm run dev
```

For local development, Vite automatically proxies `/api/*` to `http://127.0.0.1:8000`, so no `frontend/.env` file is required. The browser opens the Customer demo first; use the Operations tab for the authenticated console. Start FastAPI in a separate terminal before testing the chat. Build with `npm run build`.

## Telegram bot

The Telegram adapter is included in the FastAPI backend and reuses the same conversation agent, memory, policy checks, opt-out handling, TMS write-back and operator takeover as the web chat.

1. Create a bot with Telegram's **@BotFather** and copy its token.
2. Set `TELEGRAM_BOT_TOKEN` in your local `.env` or the Render backend environment. Never commit the token.
3. Start the backend. When the token is present, the API process starts Telegram long polling automatically.
4. Open the bot and send `/start DLV-DEMO-001` (or send the demo AWB directly) to test the sandbox conversation.

Telegram is a separate customer channel from the browser chat. The browser chat remains a demo wizard. Before allowing real customer shipments through a public bot, add customer identity/phone verification and confirm the live TMS authorization policy; an AWB alone should not be treated as proof of shipment ownership.

## Required evaluation hooks

- `POST /api/eval/conversations` body `{"awb":"...","tms_api_key":"..."}`
- `POST /api/eval/conversations/{conversation_id}/messages` body `{"text":"..."}`

Both return `messages: [{"text":"..."}]`.

## Safety boundary

The deterministic multilingual rules classify intent; no model API is called. Python enforces STOP/opt-out, allowed action policy, confirmation, reattempt date/slot constraints, PIN serviceability and TMS write verification. Predefined templates handle supported English, Hindi, Hinglish and Tamil flows; unknown or ambiguous messages must clarify or hand off. TMS operations use idempotency keys and read-after-ambiguous-write reconciliation.

## Known pilot limitations

- Live TMS credentials and webhook delivery must be configured and verified in the deployment environment.
- WhatsApp Business integration requires a provider account and webhook credentials; web chat and optional Telegram are separate channels.
- SQLite and the in-process reminder worker are single-instance pilot choices.
- A full 300-case replay through the live evaluation hooks is not yet proven; local simulations and smaller sandbox acceptance runs must not be represented as equivalent.
- Render deployment and model-host connectivity must be smoke-tested after credentials and persistent storage are configured.
