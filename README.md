# Dellivery AI Recovery

Multilingual NDR recovery pilot for D2C shipments. FastAPI service with a LangChain intent classifier, LangGraph conversation orchestration and durable thread memory, deterministic action policy, configurable TMS adapter, idempotent write ledger, customer web chat and operations console.

## Project documentation

Start with **[docs/PROJECT_MASTER_DOCUMENT.md](docs/PROJECT_MASTER_DOCUMENT.md)** for the complete project record: problem statement, requirements, architecture, scope, safety, evaluation results, milestone status, deployment, demo walkthrough, risks, and definition of done.

Use **[docs/FINAL_COMPLETION_CHECKLIST.md](docs/FINAL_COMPLETION_CHECKLIST.md)** as the live execution checklist. Supporting technical notes: [discovery](docs/discovery.md), [architecture](docs/architecture.md), [safety](docs/safety.md), [evaluation](docs/evaluation.md), [TMS sandbox checklist](docs/TMS_SANDBOX_CHECKLIST.md), [deployment](docs/DEPLOYMENT.md), and [demo walkthrough](docs/walkthrough.md).

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://localhost:8000` for the ops console, `/chat` for customer chat and `/docs` for API docs. Copy `.env.example` to `.env` (read at startup) and configure a sandbox tenant key before live TMS testing. Without live credentials, only `DLV-DEMO-001` is available and writes are simulated.

## Operations console

`GET /` is the operator's screen: live rescue metrics (NDRs, contacted, resolved, rescued %, human review, opt-outs), a searchable conversation list with status/language filters, and a case view with the full transcript, TMS timeline, a takeover toggle and a reply composer. Customer text is HTML-escaped before rendering. Auto-refreshes every 8 seconds.

## Deployment

See **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**: Render blueprint (`render.yaml`, disk-backed SQLite, health check), Docker, environment variables and smoke tests. The app is a single stateful process — do not scale it horizontally without PostgreSQL and a durable queue.

## Required evaluation hooks

- `POST /api/eval/conversations` body `{"awb":"...","tms_api_key":"..."}`
- `POST /api/eval/conversations/{conversation_id}/messages` body `{"text":"..."}`

Both return `messages: [{"text":"..."}]`.

## LangChain, LangGraph and conversation memory\n\nCustomer turns pass through `backend/app/app/workflow.py`. LangGraph checkpoints conversation state by `conversation_id` in a separate SQLite file (`NDR_CHECKPOINT_DB`, default derived from `DATABASE_PATH`). LangChain uses `ChatOpenAI` structured output when `OPENAI_API_KEY` is configured; set `NDR_LLM_MODEL` (default `gpt-4o-mini`) and `NDR_INTENT_MIN_CONFIDENCE` (default `0.70`) as needed. Without a key or if the model call fails, the workflow falls back to the existing deterministic classifier. Known policy matches, especially STOP/opt-out, always override model output. The LLM only classifies intent; it cannot execute TMS writes, approve actions, bypass pincode validation, or bypass customer confirmation.\n\nThe frontend is intentionally isolated on `frontend/react-operations-console`; backend work is on `backend/langgraph-agent`. Keep frontend commits off the backend branch.\n\n## Telegram channel (optional)

Set `TELEGRAM_BOT_TOKEN` (from @BotFather) to enable it; leave it empty to disable. The bot long-polls Telegram and maps each chat to a shipment conversation, then reuses the same agent, TMS write-back, safety rules and human takeover as the web chat:

- `/start <AWB>` or just sending a tracking ID opens the shipment's conversation.
- `/stop` and `STOP` opt the customer out; later messages are ignored.
- While an operator has taken over, the agent stays silent and the customer's messages appear in the ops console; operator replies are pushed to Telegram.

`GET /health` reports `telegram: true|false`. The token is read from the environment only — never commit it.

## Reliability

The TMS adapter uses a conservative 28 RPM limit, bounded retries/backoff, `Retry-After` (honoured to 60s; the sandbox sends up to ~50s), pagination following `next_page`, stable `Idempotency-Key` values and read-after-ambiguous-write reconciliation that verifies state by value rather than substring. Endpoint paths and payload schemas were verified against the live sandbox on 2026-12-26 ([docs/TMS_SANDBOX_CHECKLIST.md](docs/TMS_SANDBOX_CHECKLIST.md)).

## Evaluation snapshot

The recorded local results are 18 passing tests, 300/300 first-turn classifications, and 300/300 local multi-turn simulations on the supplied dataset, plus 20/20 live sandbox acceptance checks ([evals/SANDBOX_ACCEPTANCE.md](evals/SANDBOX_ACCEPTANCE.md)). These do not prove generalization beyond the supplied sample. See [evals/REPORT.md](evals/REPORT.md).

## Pilot limitations

- The full 300-conversation replay through the live evaluation hooks is still open; the 20/20 acceptance run covers hand-built scenarios, not the whole set.
- Customer channels are web chat and (optionally) Telegram; WhatsApp Business integration is deferred pending provider approval.
- SQLite and the in-process reminder worker are single-instance pilot choices; production should use PostgreSQL and a durable worker/outbox.
- No external LLM is called; this keeps action decisions deterministic but limits unseen-phrase coverage.
- Cost per rescue remains unmeasured until channel/provider costs are connected.
- Render deployment scaffolding and docs are prepared; staging deployment has not been completed yet.
