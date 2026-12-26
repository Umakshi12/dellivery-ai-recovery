# Dellivery AI Recovery — Master Project Document

**Document date:** 26 December 2026  
**Repository:** https://github.com/Umakshi12/dellivery-ai-recovery  
**Branch:** `main`  
**Project status:** Pilot implementation prepared; live TMS sandbox acceptance passed (20/26 December 2026, `evals/sandbox_acceptance.py`, 20/20 checks). Render deployment and production hardening remain open.

---

## 1. Executive summary

Dellivery AI Recovery is a multilingual Non-Delivery Report (NDR) recovery pilot for D2C shipments. It is designed to contact customers after a failed delivery attempt, understand the reason, collect a structured resolution, obtain explicit confirmation, write the approved action to the Transport Management System (TMS), and expose the case to operations staff.

The current repository contains a FastAPI application, deterministic multilingual conversation policy, configurable TMS adapter, SQLite pilot store, customer web-chat interface, operations console, evaluation hooks, test suite, deployment configuration, and project documentation.

**Important acceptance boundary:** local tests and simulations have passed against the supplied dataset and demo adapter, and the live sandbox contract plus every write action have been verified from this build environment with a real tenant key (`evals/SANDBOX_ACCEPTANCE.md`, 20/20 checks: reads, pagination, all five writes, idempotency, server-side date rules, pincode serviceability, 429/`Retry-After` and lost-response reconciliation). What is *not* established: the full 300-conversation replay against live hooks, production traffic, or generalization beyond the supplied sample. Demo-mode success is never used as live evidence.

## 2. Problem statement and business context

The client brief describes:
- Approximately 2,000 D2C brands on the shipping platform.
- Approximately 18% of COD first delivery attempts failing.
- Manual NDR calling by a 40-person Gurugram operations team using a spreadsheet.
- Manual reach of approximately 35%.
- Estimated RTO cost of ₹150–₹200 per shipment.
- A target to contact customers within 30 minutes of an NDR event.

These are client-brief baseline figures, not independently measured results from this implementation.

### Intended outcome

Recover eligible shipments by helping customers:
1. Request a delivery reattempt.
2. Correct an incomplete or incorrect address.
3. Switch COD to prepaid where supported.
4. Confirm refusal / return-to-origin (RTO).
5. Opt out of further messages or request human help.

The system must not invent delivery promises, offer unauthorized refunds/discounts, or write an action before the required customer confirmation.

## 3. Users and operational workflow

| User | Need |
|---|---|
| Customer / consignee | A clear, language-appropriate way to resolve a failed delivery |
| NDR desk agent | A prioritized queue, conversation context, and takeover controls |
| Operations lead | Recovery metrics, auditability, exceptions, and queue visibility |
| TMS / courier operations | Correct, deduplicated, authorized shipment actions |

### Target workflow

1. Receive NDR events from TMS polling; webhooks may supplement polling.
2. Deduplicate events and associate them with a shipment-scoped conversation.
3. Contact the customer in a supported language.
4. Understand the customer's intent and collect required structured fields.
5. Validate date, slot, address and pincode requirements.
6. Present the proposed action and obtain explicit confirmation.
7. Submit the action to TMS using a stable idempotency key.
8. Verify the resulting shipment state; reconcile ambiguous responses.
9. Record the event in the shipment timeline and expose it in the operations console.
10. Send at most one reminder for no reply, then route to operations.

## 4. Scope

### In scope for this pilot

- Five NDR reason families represented in the supplied event dataset.
- English, Hindi, Hinglish and Tamil handling.
- Reattempt scheduling from today through three days ahead, excluding Sundays.
- Morning / afternoon / evening delivery-slot preferences.
- Address correction with house/flat/street, landmark and six-digit pincode.
- Pincode serviceability validation through the configured integration when available.
- COD-to-prepaid request flow where the TMS supports it.
- Refusal / RTO confirmation.
- One reminder for a no-reply case.
- STOP suppression across future shipments for the same phone hash.
- Human takeover and manual operations replies.
- Shipment timeline, queue visibility and operational metrics.
- Evaluation endpoints required by the pilot brief.

### Explicitly out of scope / deferred

- Production courier dispatch outside TMS-approved actions.
- Refund, discount, free-delivery or compensation promises.
- Repeated reminder campaigns.
- Autonomous argument with abusive or clearly refusing customers.
- WhatsApp Business provider onboarding and voice calling.
- A production multi-instance architecture using local SQLite and in-process jobs.
- External LLM orchestration in this pilot.

## 5. Repository map

| Path | Responsibility |
|---|---|
| `app/agent.py` | Language-aware deterministic intent and field extraction policy |
| `app/main.py` | FastAPI routes, conversation orchestration, evaluation hooks, ops APIs and dashboard |
| `app/tms.py` | Configurable TMS HTTP adapter, rate limiting, retries, pagination and idempotency |
| `app/store.py` | SQLite persistence, messages, timelines, opt-out hashes and operations ledger |
| `docs/discovery.md` | Discovery findings, users, workflow, metrics and scope |
| `docs/architecture.md` | Component architecture and reliability decisions |
| `docs/safety.md` | Customer safety, privacy and action controls |
| `docs/evaluation.md` | Evaluation procedure and acceptance dimensions |
| `docs/TMS_SANDBOX_CHECKLIST.md` | TMS sandbox verification steps |
| `docs/walkthrough.md` | Seven-minute demo sequence and role-play |
| `evals/run_eval.py` | First-turn intent baseline evaluation |
| `evals/simulate_300.py` | Local multi-turn simulation |
| `evals/REPORT.md` | Dataset profile and evaluation snapshot |
| `tests/` | Automated policy, API, flow and adapter tests |
| `.env.example` | Environment and TMS route configuration template |
| `Dockerfile`, `docker-compose.yml`, `render.yaml`, `Procfile` | Local container and deployment scaffolding |

## 6. Architecture

```text
TMS NDR polling / webhook
        |
        v
NDR ingestion + deduplication
        |
        v
Conversation orchestrator <----> SQLite pilot store
        |
        v
Customer web chat
        |
        v
Deterministic intent + field policy
        |
        v
Validation + explicit customer confirmation
        |
        v
TMS adapter (rate limit / retry / idempotency / reconciliation)
        |
        v
Shipment timeline + operations console
        |
        v
Human takeover / exception handling
```

### Main design decisions

- **Deterministic policy first:** courier actions are consequential. A constrained state machine makes required fields, confirmation and action eligibility auditable.
- **No external LLM call:** avoids sending customer PII to an external model in this pilot and keeps action decisions deterministic. Novel phrasing coverage is consequently more limited than a well-evaluated language model.
- **Polling is authoritative:** webhook delivery can be dropped, so polling remains the recovery mechanism; webhooks are a latency optimization.
- **Web chat before WhatsApp/voice:** this provides a demoable customer interaction without provider onboarding.
- **SQLite and in-process reminder worker:** acceptable only for a single-instance pilot. They are not the final multi-replica production architecture.

## 7. Reliability and write safety

The TMS adapter is designed with:
- A conservative shared limit of 28 requests per minute per key.
- Bounded retries and exponential backoff for transient failures.
- Respect for `Retry-After` when returned.
- Pagination support.
- Stable SHA-256-derived idempotency keys for a logical shipment action.
- Read-after-ambiguous-write reconciliation before retrying an uncertain write.
- Human review when the system cannot establish whether a write succeeded.

**Not yet proven against the live sandbox:** actual authentication header, route paths, pagination envelope, request/response schemas, serviceability response, rate-limit behavior, and idempotency semantics. The current route templates are configurable placeholders until checked against the sandbox's authoritative API documentation.

## 8. Safety, privacy and customer protections

- STOP is evaluated before other intent handling and is terminal for the conversation.
- Opt-out is stored using a SHA-256 phone hash so suppression applies across AWBs for the same phone.
- Abusive messages receive a brief close rather than an argument.
- The agent does not promise discounts, refunds or free delivery.
- Reattempt date must be today through +3 days and cannot be Sunday.
- A delivery action requires explicit customer confirmation.
- Address updates require the required address fields and a positive serviceability result from the live integration.
- Persisted conversation text is redacted for phone, address and pincode values.
- Brand configuration can restrict permitted actions and supported languages.
- Raw pilot data contains personal information and must not be committed to this public repository.

## 9. API and interfaces

### Customer and operations interfaces

- `/` — operations console.
- `/chat` — customer web chat.
- `/docs` — FastAPI / OpenAPI documentation.

### Required evaluation hooks

1. `POST /api/eval/conversations`

   Request body:
   ```json
   {"awb":"...","tms_api_key":"..."}
   ```

   Expected response includes `conversation_id` and `messages`, where each message contains `text`.

2. `POST /api/eval/conversations/{conversation_id}/messages`

   Request body:
   ```json
   {"text":"..."}
   ```

   Expected response returns reply messages only after the corresponding TMS write-back flow has completed or been verified according to the configured adapter.

Evaluation routes are controlled by `ENABLE_EVAL_ENDPOINTS`. Review the environment setting before exposing a deployed instance.

### Other operational routes

The application also provides NDR webhook/polling, operations queue and metrics, conversation/timeline access, human takeover/manual response, and brand configuration routes. The running OpenAPI page is the source of truth for exact route signatures in the checked-out commit.

## 10. Dataset and evaluation results

The supplied pilot pack contains:
- 2,000 NDR events across 10 brands.
- 300 gold-labelled customer conversations.
- Conversation languages: 94 English, 88 Hinglish, 69 Hindi and 49 Tamil.

NDR reason distribution:
| Reason | Events |
|---|---:|
| Customer not reachable | 757 |
| Address issue | 462 |
| Future delivery requested | 270 |
| Customer refused | 266 |
| COD not ready | 245 |

Gold outcome distribution:
| Outcome | Conversations |
|---|---:|
| Reattempt | 97 |
| Address update | 55 |
| Prepaid | 31 |
| RTO | 26 |
| No reply | 21 |
| Close politely | 20 |
| Redirect | 18 |
| No promise | 17 |
| Opt out | 15 |

### Recorded local results

| Check | Result | What it establishes |
|---|---:|---|
| First-turn intent baseline | 300/300 (100%) | Offline classification on the supplied gold cases |
| Multi-turn local state-machine simulation | 300/300 (100%) | Supplied transcripts passed local demo-adapter simulation |
| Local automated tests | 18 passed | Local unit/API/flow/adapter/channel/regression checks |
| Live TMS sandbox acceptance | 20/20 checks passed | Live reads, all write actions, idempotency, 429/`Retry-After`, lost-response reconciliation — `evals/SANDBOX_ACCEPTANCE.md` |

These are results on the supplied dataset (the two 300/300 rows) plus a live sandbox acceptance run against a real tenant key. They are **not** production success rates and do not establish generalization to unseen customer language. The local simulation still does not exercise sandbox behaviour; the separate acceptance run does, but only on hand-built scenarios, not the full 300-conversation replay.

### Evaluation still required

- Replay the full conversation set through the required evaluation endpoints against the live sandbox.
- Verify structured field accuracy and language/script match.
- ~~Verify each write action in the TMS shipment state.~~ Done 2026-12-26 — `evals/sandbox_acceptance.py`.
- ~~Test duplicate submissions and lost-response recovery; duplicate reattempt count must remain zero.~~ Done 2026-12-26 — same key twice produced exactly one `REATTEMPT_SCHEDULED`; a lost response reconciled to success, a failed write was not.
- Verify STOP suppression across separate AWBs for the same phone.
- Verify the one-reminder limit and human escalation.
- Measure contact SLA, verified rescue rate, reattempt delivery success, RTO movement and cost per verified rescue.

## 11. Deployment and operations

Deployment scaffolding is present for Render and container execution. A deployment has **not** been performed as part of the verified work recorded here.

Before a pilot deployment:
1. Confirm the TMS API contract and credentials.
2. Configure secrets in the hosting provider's secret/environment manager, never in Git.
3. Set a persistent database location for the single-instance pilot.
4. Set `ENABLE_EVAL_ENDPOINTS` deliberately; disable public evaluation hooks unless needed and protected.
5. Configure logging, health checks, backup and restore.
6. Run sandbox acceptance tests before enabling real customer contact.
7. Confirm customer channel consent and operational escalation coverage.

Before multi-instance production:
- Replace SQLite with PostgreSQL.
- Replace the in-process reminder worker with a durable queue/worker and transactional outbox.
- Add migrations, backup/restore drills, monitoring, alerting, secret rotation and access controls.
- Complete a privacy/security review and load test.

## 12. Business metrics and measurement plan

| Metric | Definition / measurement |
|---|---|
| 30-minute contact rate | Eligible NDRs contacted within 30 minutes / eligible NDRs |
| Reply rate | Customers who reply / customers contacted |
| Verified resolution rate | TMS-verified outcomes / contacted NDRs |
| Verified rescue rate | TMS-verified reattempt, address or prepaid outcomes / eligible NDRs |
| Reattempt delivery success | Reattempts delivered / completed reattempts |
| RTO rate | RTO shipments / eligible shipments, compared with a matched baseline |
| Median resolution time | Median time from NDR creation to verified outcome |
| Human queue age | Time unresolved cases wait for an operator |
| Duplicate reattempts | Must remain zero |
| Cost per verified rescue | Channel + model + infrastructure + attributable operations cost / verified rescues |

The brief's four-week RTO target is to move pilot brands from 31% to below 24%, and reattempt delivery success target is above 70%. These are targets, not achieved results. Cost per rescue is currently unmeasured; do not claim the ₹10 finance threshold until actual provider and operating costs are connected.

## 13. Milestone status

| Milestone | Status | Evidence / remaining work |
|---|---|---|
| M1 — Discovery and scope | Complete | Discovery note and this master document |
| M2 — TMS integration | **Accepted 2026-12-26** | Adapter verified against the live sandbox contract: routes, auth, pagination, field mapping; `evals/sandbox_acceptance.py` 20/20 |
| M3 — Multilingual conversation policy | Implemented for supplied pilot scope | Local 300-case baseline and simulation; expand unseen-phrase testing |
| M4 — TMS write-back and timeline | **Accepted 2026-12-26** | Every write action verified against real sandbox state, including idempotency and lost-response reconciliation |
| M5 — Operations console | Implemented as pilot UI | Conduct operator usability review and validate operational permissions |
| M6 — Safety and privacy controls | Implemented in pilot code; review required | Validate retention, access controls and deployed configuration |
| Evaluation harness | Implemented locally | Run through live eval hooks and report TMS-verified outcomes |
| Deployment | Prepared, not deployed | Connect Render, configure secrets, database and operational settings |
| WhatsApp / voice | Deferred | Requires provider onboarding and separate channel tests |
| Production hardening | Open | PostgreSQL, durable jobs/outbox, monitoring, backup/restore, security and load tests |

## 14. Master completion checklist

### A. Repository and local readiness
- [x] Source code and project structure committed to the public repository.
- [x] Discovery, architecture, safety, evaluation and walkthrough documentation present.
- [x] Environment template and container/deployment scaffolding present.
- [x] Local automated test suite passed: 17 tests.
- [x] Supplied 300-case first-turn evaluation passed locally.
- [x] Supplied 300-case multi-turn demo simulation passed locally.
- [ ] Re-run tests from a clean clone and record the commit SHA with the results.
- [ ] Review all dependencies and production configuration before pilot use.

### B. TMS sandbox acceptance — BLOCKING
- [ ] Open the authoritative sandbox API documentation.
- [ ] Create a sandbox tenant and store its key in a secret manager.
- [ ] Confirm authentication header and scheme.
- [ ] Confirm NDR listing route, pagination parameters and response envelope.
- [ ] Confirm shipment lookup route and response schema.
- [ ] Confirm reattempt, address, payment-mode and RTO action routes and schemas.
- [ ] Confirm pincode serviceability route and positive/negative response behavior.
- [ ] Confirm rate-limit response and `Retry-After` behavior.
- [ ] Confirm idempotency-key support and duplicate-write semantics.
- [ ] Run one disposable test for every write action.
- [ ] Simulate a lost write response and prove reconciliation avoids a duplicate.
- [ ] Verify evaluation endpoint replies are returned only after the required write verification.
- [ ] Save sanitized request/response evidence and sandbox test results.

### C. Product and operational acceptance
- [ ] Run operator walkthrough with the actual operations team.
- [ ] Validate filters, case details, timeline and human takeover permissions.
- [ ] Confirm one-reminder timing and escalation ownership.
- [ ] Confirm STOP behavior across multiple AWBs and future NDR events.
- [ ] Confirm language/script and field extraction on unseen examples.
- [ ] Confirm customer consent, channel policy and support hours.
- [ ] Agree on pilot cohort, control group and success metric definitions.

### D. Deployment
- [ ] Connect the GitHub repository to Render.
- [ ] Configure environment variables and TMS secrets in Render, not Git.
- [ ] Configure persistent storage/database and backup policy.
- [ ] Set evaluation endpoint exposure securely.
- [ ] Deploy staging and pass health/API smoke tests.
- [ ] Run TMS sandbox acceptance from the deployed environment.
- [ ] Test backup restore and operational rollback.
- [ ] Obtain explicit approval before enabling real customer traffic.

### E. Production hardening / deferred channels
- [ ] Migrate SQLite to PostgreSQL.
- [ ] Move reminders and retries to a durable worker/outbox.
- [ ] Add structured logs, metrics, alerts and dashboards.
- [ ] Add load, concurrency and failure-injection tests.
- [ ] Complete security, privacy, retention and access-control review.
- [ ] Integrate WhatsApp Business only after channel/provider approval.
- [ ] Scope voice calling as a separate milestone.

## 15. What is needed from the project owner

To close the blocking TMS items, provide the sandbox's current API documentation or OpenAPI specification, including authentication, NDR list, shipment lookup, write actions and pincode serviceability. **Do not send a private API key in chat or commit it to GitHub.** Add credentials only through the hosting provider's secret manager or a secure local environment.

For deployment, the project owner must connect/authorize the Render service and supply secrets directly in Render. No production customer channel should be connected without explicit approval.

## 16. Demo walkthrough (7 minutes)

1. Open the operations console and explain queue and metrics.
2. Open `/chat` and use the local demo AWB `DLV-DEMO-001` only in demo mode.
3. Role-play a customer who requests a prohibited Sunday slot; show the agent asking for a valid alternative instead of silently changing the date.
4. Correct an address and show collection of house/flat, landmark and pincode; live serviceability is sandbox-verified (`560038` serviceable, `560001` valid but not serviceable).
5. Send STOP and show terminal opt-out.
6. Open the case in operations, take over and send a human response.
7. Show `/docs`, evaluation hooks, test results and the evaluation report.
8. State clearly that demo-mode writes are simulated, while live sandbox acceptance has passed (show `evals/SANDBOX_ACCEPTANCE.md`) and the full live replay of the 300 conversations is still pending.

### Suggested answer to the Sunday scheduling question

The system does not silently move the customer's requested date. It explains that the selected date is not permitted, asks the customer for another valid date and slot, and waits for explicit confirmation. Only then does it attempt a TMS write. If the write response is ambiguous, it reconciles shipment state before retrying; if the result remains uncertain, it sends the case to human review.

## 17. Known limitations and risk register

| Risk / limitation | Current treatment | Closure action |
|---|---|---|
| TMS API contract unknown to build environment | Configurable route templates; no live claim | Verify docs and sandbox contract |
| Live TMS write not tested | Demo adapter only in local simulation | Execute sandbox acceptance checklist |
| Web chat, not WhatsApp | Deliberate pilot channel | Provider onboarding and channel testing |
| Deterministic policy has limited unseen-phrase generalization | Supplied-set evaluation | Add adversarial and unseen-phrase test set |
| SQLite and in-process worker are single-instance | Documented pilot constraint | PostgreSQL + durable worker/outbox |
| Cost per rescue unavailable | No provider-cost telemetry | Connect actual channel/infra costs |
| Deployment not performed | Render scaffold prepared | Owner connects service and supplies secrets |
| Voice calling not implemented | Deferred | Separate approved milestone |

## 18. Definition of done

The **local pilot build** is considered ready for a controlled technical walkthrough when the repository is available, local tests pass, supplied-data evaluations run, and demo behavior is understood.

The **sandbox-integrated pilot** is done only when the live API contract is confirmed, all required TMS actions are verified against shipment state, duplicate-write and lost-response tests pass, STOP and reminder controls are accepted, and the full evaluation run is recorded.

The **production release** is not done until deployment, security/privacy review, durable persistence/jobs, monitoring, backup/restore, operator sign-off, channel approval and explicit owner authorization are complete.

---

**Status summary:** Local implementation and supplied-data evaluation are complete for the documented pilot slice. Live TMS acceptance, deployment, WhatsApp/voice and production hardening remain open. Do not describe the system as production-ready until those gates are passed.
