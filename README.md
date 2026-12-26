# Dellivery AI Recovery

Multilingual NDR recovery pilot for D2C shipments. FastAPI service with a deterministic conversation state machine, configurable TMS adapter, idempotent write ledger, customer web chat and operations console.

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

## Reliability

The TMS adapter uses a conservative 28 RPM limit, bounded retries/backoff, `Retry-After`, pagination, stable `Idempotency-Key` values and read-after-ambiguous-write reconciliation. Exact sandbox endpoint paths and payload schemas must be verified against the current sandbox docs before live evaluation; see `.env.example` and `docs/TMS_SANDBOX_CHECKLIST.md`.

## Evaluation

Run `pytest -q`. Run `python evals/run_eval.py /path/to/dellivery_pack_v1.1.zip` for first-turn intent classification. The checked-in report distinguishes local simulation from live sandbox verification. The original pilot pack contains PII and must not be committed to this public repository.

See `docs/discovery.md`, `docs/architecture.md`, `docs/safety.md`, `docs/evaluation.md` and `docs/walkthrough.md`.

## Pilot limitations

- The sandbox host could not be reached from the authoring runtime, so exact endpoint paths/payloads require confirmation in live docs.
- Customer channel is web chat, not WhatsApp Business.
- SQLite and the in-process reminder worker are single-instance pilot choices; production should use PostgreSQL and a durable worker/outbox.
- No external LLM is called; this avoids sending PII to third-party model logs and keeps operations deterministic.
- Cost per rescue remains unmeasured until channel/provider costs are connected.
