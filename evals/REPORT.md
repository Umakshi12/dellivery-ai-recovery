# Pilot evaluation snapshot — 2026-12-26

## Dataset profile
- 2,000 NDR events across 10 brands.
- NDR reasons: 757 customer not reachable; 462 address issue; 270 future delivery requested; 266 customer refused; 245 COD not ready.
- 300 gold-labelled conversations: 94 English, 88 Hinglish, 69 Hindi, 49 Tamil.
- Gold outcomes: 97 reattempt; 55 address update; 31 prepaid; 26 RTO; 21 no reply; 20 close politely; 18 redirect; 17 no promise; 15 opt out.

## Results
| Check | Result | Interpretation |
|---|---:|---|
| First-turn intent baseline | 300/300 (100%) | Offline policy classification on the supplied gold cases. |
| Multi-turn local state-machine simulation | 300/300 (100%) | Supplied transcripts passed local demo-TMS behavior checks. |
| Unit/API tests | 18 passed | Local tests for API shape, policy, address parsing, opt-out, stable idempotency key, the Telegram channel and end-to-end regression flows. |
| Live TMS sandbox acceptance | 20/20 checks passed | Live reads, all five write actions, idempotency, server-side date rules, pincode serviceability, 429/`Retry-After`, lost-response reconciliation — [SANDBOX_ACCEPTANCE.md](SANDBOX_ACCEPTANCE.md). |

These are not production success rates and do not demonstrate generalization beyond the supplied sample. The 300-case rows are local; the acceptance row is live but runs hand-built scenarios, not the 300-conversation replay (still open).

## Live sandbox findings (2026-12-26)

The live run caught two adapter guesses that were wrong before any customer traffic could have hit them:

1. **Pagination**: the adapter sent `limit=50` and followed a `next` key; the sandbox uses `per_page` and `next_page` (null at the end).
2. **Prepaid payload**: the adapter sent `{"payment_mode":"PREPAID"}` and was rejected with 400 `BAD_MODE`; the documented schema is `{"mode":"prepaid"}` → `payment_mode=PREPAID_PENDING`.

Also corrected against evidence: the 429 handler capped `Retry-After` at 30s while the sandbox sends up to ~50s (now honoured to 60s), and lost-response reconciliation matched substrings such as `address` that exist on *every* shipment body — it now verifies by value (`next_attempt.date`, `address_updated` timeline event, `payment_mode` prefix, `RTO_CONFIRMED`, `opted_out: true`). A definitive 4xx now raises immediately instead of being reconciled into a false success.

Evidence: `docs/TMS_SANDBOX_CHECKLIST.md` (checklist with the confirmed contract) and `evals/sandbox_acceptance.py` (re-runnable harness).
