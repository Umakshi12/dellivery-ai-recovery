# Dellivery AI Recovery — Final Completion Checklist

**Last updated:** 26 December 2026  
**Repository:** https://github.com/Umakshi12/dellivery-ai-recovery

This checklist is the execution tracker. The full project context, architecture, requirements, evaluation interpretation, demo and risks are in [PROJECT_MASTER_DOCUMENT.md](PROJECT_MASTER_DOCUMENT.md).

## Current verified status

- [x] Repository contains the pilot application and supporting docs.
- [x] Local automated tests: 18 passed.
- [x] Supplied 300-case first-turn intent baseline: 300/300.
- [x] Supplied 300-case multi-turn local simulation: 300/300.
- [x] Live TMS integration verified. (2026-12-26, `evals/sandbox_acceptance.py`)
- [x] Live sandbox write-back verified for every action.
- [x] Lost-response / duplicate-write test passed against live TMS.
- [ ] Replay of the 300 conversations through live evaluation hooks completed.
- [ ] Render staging deployment completed.
- [ ] Operator and customer-channel acceptance completed.
- [ ] Production hardening completed.

## Priority 0 — Required to claim sandbox integration

- [x] Obtain current TMS sandbox OpenAPI/specification or documentation. (live docs host reached 2026-12-26)
- [x] Confirm auth header and scheme. (`Authorization: Bearer <key>`)
- [x] Confirm NDR feed route, pagination and response schema. (`GET /v1/ndr?page=&per_page=`, `{data,page,per_page,total,next_page}`)
- [x] Confirm shipment lookup route. (`GET /v1/shipments/{awb}`)
- [x] Confirm reattempt write route and payload. (`{date,slot,note?}`; Sunday and >+3 days → 422)
- [x] Confirm address update route and payload. (non-serviceable pincode → 422 `NOT_SERVICEABLE`)
- [x] Confirm prepaid/payment-mode route and payload. (`{"mode":"prepaid"}` — the previous `{"payment_mode":"PREPAID"}` was wrong)
- [x] Confirm RTO/refusal route and payload.
- [x] Confirm pincode serviceability route and response. (`{pincode,valid,serviceable}`)
- [x] Configure verified routes and field mappings. (adapter fixes committed)
- [x] Create sandbox tenant; keep key outside Git and chat. (keys are disposable tenants created per run; never committed — do not paste live keys into public issues or PRs)
- [x] Verify each write against returned shipment state. (value-based reconciliation, not substring match)
- [x] Test rate limit, Retry-After, transient errors and pagination. (429 with `Retry-After: 44` observed; adapter honours it up to 60s)
- [x] Simulate lost response and prove idempotent recovery. (exactly one `REATTEMPT_SCHEDULED`; failed writes are not reported as reconciled)
- [ ] Replay the complete 300 conversations through live evaluation hooks.
- [x] Save sanitized evidence and update evaluation report. (`evals/SANDBOX_ACCEPTANCE.md`, `docs/TMS_SANDBOX_CHECKLIST.md`, `evals/REPORT.md`)

## Priority 1 — Staging deployment and operational readiness

- [ ] Connect repository to Render.
- [ ] Configure secrets and environment variables in Render.
- [ ] Configure persistent disk/database and backups.
- [ ] Set evaluation endpoint access appropriately.
- [ ] Deploy staging and pass health/API smoke tests.
- [ ] Run sandbox acceptance from deployed staging.
- [ ] Test restore and rollback.
- [ ] Review operator permissions, case filters and human takeover.
- [ ] Agree on pilot cohort, escalation owner and operating hours.
- [ ] Obtain written approval before customer traffic is enabled.

## Priority 2 — Production hardening

- [ ] PostgreSQL migration.
- [ ] Durable job queue and transactional outbox.
- [ ] Monitoring, alerting and structured operational metrics.
- [ ] Load, concurrency and failure-injection tests.
- [ ] Privacy, retention, security and access-control review.
- [ ] Document support and incident response procedures.
- [ ] Validate cost per verified rescue using actual provider costs.

## Deferred product work

- [ ] WhatsApp Business integration and provider approval.
- [ ] Voice calling.
- [ ] Further unseen-language and adversarial evaluation.
- [ ] Any additional brand-specific actions after allowlist and contract review.

## Owner inputs required

- [ ] Share the current TMS API docs/OpenAPI spec (not the private API key).
- [ ] Add the sandbox tenant key directly to a secure secret manager.
- [ ] Authorize/connect Render and configure its secrets.
- [ ] Approve pilot cohort and customer-contact activation.

## Release gates

| Gate | Pass condition | Current status |
|---|---|---|
| Local technical | Local tests and supplied-data simulation pass | **Passed** |
| TMS sandbox | Live reads/writes and reconciliation verified | **Passed** (2026-12-26, 20/20) |
| Staging | Deployed and smoke-tested with secrets configured | **Open** |
| Operations | Operator sign-off and escalation coverage | **Open** |
| Production | Hardening, security, backup/restore and explicit approval | **Open** |



- [x] Protect operator dashboard and `/api/ops/*` with server-side HTTP Basic authentication; add sign-in UI and fail-closed behavior when credentials are missing.
- [x] Encrypt pending address context at rest with Fernet; migrate legacy plaintext context rows when a stable `PII_ENCRYPTION_KEY` is configured.
- [x] Restrict public browser chat to synthetic `DLV-DEMO-001`; live AWBs cannot be initiated by unauthenticated users.
- [x] Disable unauthenticated TMS webhooks by default; require a shared-secret header and use authenticated NDR polling until webhook auth semantics are verified.

## 27 Dec 2026 — LLM, memory, PII, frontend and release update

- [x] Add configurable Mistral/open-weight model support through Ollama locally and hosted Mistral/OpenAI-compatible endpoints.
- [x] Wire LangChain structured intent classification into the LangGraph conversation workflow; deterministic Python policy remains authoritative for shipment actions.
- [x] Add conversation-scoped LangGraph SQLite checkpoint memory; verify checkpoint state survives a close/reopen cycle.
- [x] Mask explicit name declarations, phone numbers, emails, government-ID-like values, payment-card-like values, PIN codes and address-bearing messages before model prompts and transcript/timeline storage.
- [x] Redact PII from operation audit results; use keyed HMAC for opt-out phone lookup and retain compatibility with legacy opt-out hashes.
- [x] Merge backend Mistral/LangGraph/memory/PII work into `main` via PR #1. Backend CI: 39 tests passed on the current code commit.
- [x] Merge React/Vite operations console, customer chat, frontend CI and separate Render static site into `main` via PR #5. Frontend type-check/build and backend tests passed on the PR head.
- [x] Update Render Blueprint with persistent backend/checkpoint disk, hosted Mistral configuration, secret placeholders, frontend static site and CORS origin.
- [x] Update README and deployment guide.
- [ ] Add live `MISTRAL_API_KEY`, `TMS_API_KEY`, `OPTOUT_HASH_SECRET` and frontend `VITE_API_BASE_URL` in Render.
- [ ] Create/confirm the Render Blueprint services and deploy.
- [ ] Verify hosted model connectivity, live TMS read/write reconciliation, browser-to-API integration and deployed smoke tests.
- [ ] Run full 300-case evaluation through the live evaluation hooks; local simulations and the previous 20-case sandbox acceptance are not equivalent.
- [ ] Approve messaging provider integration and customer-contact activation separately.

**Current release status:** source changes are merged; staging deployment and live end-to-end validation are still open. Do not describe this as production-ready until the remaining release gates pass.
