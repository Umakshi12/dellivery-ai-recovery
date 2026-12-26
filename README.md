# Dellivery AI Recovery

Multilingual NDR recovery pilot for D2C shipments. FastAPI service with a deterministic conversation state machine, configurable TMS adapter, idempotent write ledger, customer web chat and operations console.

## Project documentation

Start with **[docs/PROJECT_MASTER_DOCUMENT.md](docs/PROJECT_MASTER_DOCUMENT.md)** for the complete project record: problem statement, requirements, architecture, scope, safety, evaluation results, milestone status, deployment, demo walkthrough, risks, and definition of done.

Use **[docs/FINAL_COMPLETION_CHECKLIST.md](docs/FINAL_COMPLETION_CHECKLIST.md)** as the live execution checklist. Supporting technical notes: [discovery](docs/discovery.md), [architecture](docs/architecture.md), [safety](docs/safety.md), [evaluation](docs/evaluation.md), [TMS sandbox checklist](docs/TMS_SANDBOX_CHECKLIST.md), and [demo walkthrough](docs/walkthrough.md).

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://localhost:8000` for the ops console, `/chat` for customer chat and `/docs` for API docs. Copy `.env.example` to `.env` and configure a sandbox tenant key before live TMS testing. Without live credentials, only `DLV-DEMO-001` is available and writes are simulated.

## Required evaluation hooks

- `POST /api/eval/conversations` body `{"awb":"...","tms_api_key":"..."}`
- `POST /api/eval/conversations/{conversation_id}/messages` body `{"text":"..."}`

Both return `messages: [{"text":"..."}]`.

## Telegram channel (optional)

Set `TELEGRAM_BOT_TOKEN` (from @BotFather) to enable it; leave it empty to disable. The bot long-polls Telegram and maps each chat to a shipment conversation, then reuses the same agent, TMS write-back, safety rules and human takeover as the web chat:

- `/start <AWB>` or just sending a tracking ID opens the shipment's conversation.
- `/stop` and `STOP` opt the customer out; later messages are ignored.
- While an operator has taken over, the agent stays silent and the customer's messages appear in the ops console; operator replies are pushed to Telegram.

`GET /health` reports `telegram: true|false`. The token is read from the environment only — never commit it.

## Reliability

The TMS adapter uses a conservative 28 RPM limit, bounded retries/backoff, `Retry-After`, pagination, stable `Idempotency-Key` values and read-after-ambiguous-write reconciliation. Exact sandbox endpoint paths and payload schemas must be verified against the current sandbox docs before live evaluation.

## Evaluation snapshot

The recorded local results are 17 passing tests, 300/300 first-turn classifications, and 300/300 local multi-turn simulations on the supplied dataset. These do not prove live TMS writes or generalization beyond the supplied sample. See [evals/REPORT.md](evals/REPORT.md).

## Pilot limitations

- Live TMS API paths, payloads, authentication and serviceability behavior are not yet verified.
- Customer channel is web chat, not WhatsApp Business.
- SQLite and the in-process reminder worker are single-instance pilot choices; production should use PostgreSQL and a durable worker/outbox.
- No external LLM is called; this keeps action decisions deterministic but limits unseen-phrase coverage.
- Cost per rescue remains unmeasured until channel/provider costs are connected.
- Render deployment scaffolding is prepared; staging deployment has not been completed.
