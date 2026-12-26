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
| Unit/API tests | 17 passed | Local tests for API shape, policy, address parsing, opt-out and stable idempotency key. |
| Live TMS write verification | Not run | Requires tenant key and exact live API contract. |

These are not production success rates and do not demonstrate generalization beyond the supplied sample. Local simulation does not exercise the sandbox's random 500s, actual rate limits, pincode serviceability, or lost-response behavior. The TMS adapter includes retry/backoff, 28 RPM limiting, pagination, idempotency headers and reconciliation, but exact endpoint paths/payloads must be verified before claiming M2/M4 live acceptance.
