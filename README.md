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
- [LLM, memory and PII controls](docs/LLM_MEMORY_PII.md)

## Backend quick start

Run these commands from the repository root:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
cp .env.example .env
ollama pull mistral
ollama serve
```

In a second terminal, from the repository root:

```bash
uvicorn app.main:app --app-dir backend/app --reload
```

API docs are at `http://localhost:8000/docs`. On Windows PowerShell, use `Copy-Item .env.example .env` instead of `cp`.

## Open-weight LLM

The default configuration uses **Mistral via Ollama**. Install Ollama and run:

```bash
ollama pull mistral
ollama serve
```

Keep `NDR_LLM_PROVIDER=ollama`, `NDR_LLM_BASE_URL=http://localhost:11434/v1`, and `NDR_LLM_MODEL=mistral` in `.env`. A hosted Mistral API or another OpenAI-compatible open-weight model endpoint can be selected through environment variables; see [.env.example](.env.example) and [LLM/memory/PII documentation](docs/LLM_MEMORY_PII.md). If the model is unavailable, the agent falls back to deterministic classification and safe clarification/handoff.

## Agent memory and PII

LangGraph checkpoints masked recent turns per `conversation_id` in SQLite. Application conversation context separately stores the pending action and details needed to complete a confirmation flow. PII is masked before model inference, checkpointing, transcript persistence and timeline detail storage. Raw request text is used only in request-local deterministic extraction and validation; it is not added to model prompts or stored transcripts.

For a Render deployment, mount persistent storage for both SQLite files. For multiple instances, use PostgreSQL-backed application storage and checkpointing. Do not expose model or TMS keys to the browser.

## Frontend

The React + Vite operations console is now included on `main`. From `frontend`:

```bash
npm install
npm run dev
```

Set `VITE_API_BASE_URL=http://localhost:8000` in `frontend/.env` for local development. Build with `npm run build`.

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

The LLM classifies intent only. Python enforces STOP/opt-out, allowed action policy, confirmation, reattempt date/slot constraints, PIN serviceability and TMS write verification. The model cannot directly call TMS write endpoints or promise a delivery outcome. TMS operations use idempotency keys and read-after-ambiguous-write reconciliation.

## Known pilot limitations

- Live TMS credentials and webhook delivery must be configured and verified in the deployment environment.
- WhatsApp Business integration requires a provider account and webhook credentials; web chat and optional Telegram are separate channels.
- SQLite and the in-process reminder worker are single-instance pilot choices.
- A full 300-case replay through the live evaluation hooks is not yet proven; local simulations and smaller sandbox acceptance runs must not be represented as equivalent.
- Render deployment and model-host connectivity must be smoke-tested after credentials and persistent storage are configured.
