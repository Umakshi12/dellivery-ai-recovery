# Walkthrough — 7-minute demo

## Demo sequence
1. Open the operations console and show queue/metrics.
2. Open `/chat`, enter a sandbox AWB (local demo AWB: `DLV-DEMO-001`).
3. Role-play a customer unavailable; propose a day/slot, confirm, and show the timeline.
4. Correct an address; collect house/flat, landmark and pincode; confirm; show serviceability validation.
5. Send STOP and show terminal opt-out.
6. Open the case in ops, take over and send a human reply.
7. Show `/docs`, the two evaluation hooks and `evals/REPORT.md`.

## Role-play: wrong reschedule
**Ops Head:** Customer asked for tomorrow evening. Why did the agent not book it?

**FDE:** The requested date was Sunday, which the pilot rules prohibit. We did not silently shift the request because that changes the customer's instruction. The agent explains the restriction, asks for the next valid date/slot, and waits for confirmation. The backend writes only after confirmation with a stable idempotency key. If the write response is lost, we reconcile shipment state before retrying. If we cannot prove whether the booking exists, it goes to human review rather than risking a duplicate courier booking.

## Scoping trade-offs
- Deterministic state machine before unconstrained LLM: dispatch actions must be auditable and schema-validated.
- Web chat before WhatsApp/voice: the brief permits a WhatsApp-style web chat and this avoids channel-provider onboarding.
- Polling is authoritative; webhooks supplement it because the TMS engineer said webhook events can drop.
- Voice is deferred until chat/write-back reliability is proven.
- SQLite/in-process worker keep the same-day pilot small; production multi-instance requires PostgreSQL and durable jobs.

## Week-one measures
Contact within 30 minutes; reply rate; verified rescue rate; reattempt delivery success; RTO rate vs matched baseline; median time to resolve; human-review queue age; duplicate reattempts (must be zero); ambiguous write/reconciliation rate; TMS errors/rate limits; STOP compliance; cost per verified rescue split by channel/model/infra/ops. Do not claim ₹10 cost target until actual provider costs are connected.

## Caveats
The local 300-case simulation is not live TMS proof; the separate sandbox acceptance run (`evals/SANDBOX_ACCEPTANCE.md`) is. The customer channel is web chat plus the optional Telegram bot. Cost per rescue is not populated until provider costs are connected.
