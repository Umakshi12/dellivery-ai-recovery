# Dellivery AI Recovery

Multilingual NDR recovery pilot for D2C shipments. FastAPI service with a deterministic conversation state machine, configurable TMS adapter, idempotent write ledger, ops APIs and lightweight operations dashboard.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://localhost:8000` and `/docs`. Copy `.env.example` to `.env` and configure a sandbox tenant key before live TMS testing. Without live TMS credentials the app runs in local demo mode; demo writes are not live sandbox writes.

## Required evaluation hooks

- `POST /api/eval/conversations` body `{"awb":"...","tms_api_key":"..."}`
- `POST /api/eval/conversations/{conversation_id}/messages` body `{"text":"..."}`

Both return `messages: [{"text":"..."}]`.

## Reliability

The TMS adapter uses a conservative 28 RPM limit, bounded retries/backoff, `Retry-After`, pagination, stable `Idempotency-Key` values and read-after-ambiguous-write reconciliation. Exact sandbox endpoint paths and payload schemas must be verified against the current sandbox docs before live evaluation; see `.env.example` and `docs/architecture.md`.

## Evaluation

Run `pytest -q`. Run `python evals/run_eval.py /path/to/dellivery_pack_v1.1.zip` for first-turn gold-label intent accuracy and `python evals/simulate_300.py /path/to/dellivery_pack_v1.1.zip` for a local multi-turn state-machine simulation. The latter uses a demo TMS adapter and does not claim live sandbox write verification.

See `docs/discovery.md`, `docs/architecture.md`, `docs/safety.md`, and `docs/evaluation.md`.

## Pilot limitations

- The sandbox host could not be reached from the authoring runtime, so exact endpoint paths/payloads require confirmation in the live API docs.
- Customer channel is a web-chat API surface, not WhatsApp Business.
- SQLite and the in-process reminder worker are single-instance pilot choices; production should use PostgreSQL and a durable worker/outbox.
- No external LLM is called; this keeps PII out of third-party model logs and operational actions deterministic.
- Cost per rescue remains unmeasured until channel/provider cost data is connected.