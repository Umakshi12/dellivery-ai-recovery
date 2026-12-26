# Dellivery AI Recovery — Final Completion Checklist

**Last updated:** 26 December 2026  
**Repository:** https://github.com/Umakshi12/dellivery-ai-recovery

This checklist is the execution tracker. The full project context, architecture, requirements, evaluation interpretation, demo and risks are in [PROJECT_MASTER_DOCUMENT.md](PROJECT_MASTER_DOCUMENT.md).

## Current verified status

- [x] Repository contains the pilot application and supporting docs.
- [x] Local automated tests: 17 passed.
- [x] Supplied 300-case first-turn intent baseline: 300/300.
- [x] Supplied 300-case multi-turn local simulation: 300/300.
- [ ] Live TMS integration verified.
- [ ] Live sandbox write-back verified for every action.
- [ ] Lost-response / duplicate-write test passed against live TMS.
- [ ] Render staging deployment completed.
- [ ] Operator and customer-channel acceptance completed.
- [ ] Production hardening completed.

## Priority 0 — Required to claim sandbox integration

- [ ] Obtain current TMS sandbox OpenAPI/specification or documentation.
- [ ] Confirm auth header and scheme.
- [ ] Confirm NDR feed route, pagination and response schema.
- [ ] Confirm shipment lookup route.
- [ ] Confirm reattempt write route and payload.
- [ ] Confirm address update route and payload.
- [ ] Confirm prepaid/payment-mode route and payload.
- [ ] Confirm RTO/refusal route and payload.
- [ ] Confirm pincode serviceability route and response.
- [ ] Configure verified routes and field mappings.
- [ ] Create sandbox tenant; keep key outside Git and chat.
- [ ] Verify each write against returned shipment state.
- [ ] Test rate limit, Retry-After, transient errors and pagination.
- [ ] Simulate lost response and prove idempotent recovery.
- [ ] Replay the complete 300 conversations through live evaluation hooks.
- [ ] Save sanitized evidence and update evaluation report.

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
| TMS sandbox | Live reads/writes and reconciliation verified | **Open** |
| Staging | Deployed and smoke-tested with secrets configured | **Open** |
| Operations | Operator sign-off and escalation coverage | **Open** |
| Production | Hardening, security, backup/restore and explicit approval | **Open** |
