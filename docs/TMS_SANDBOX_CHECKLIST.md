# TMS sandbox verification checklist

The sandbox documentation host could not be reached from the build runtime. The adapter routes are configurable rather than treating guessed routes as verified.

1. Create a sandbox tenant with `POST /v1/sandbox/tenants` and store the returned key securely.
2. Confirm auth header/scheme; set `TMS_AUTH_HEADER` and `TMS_AUTH_SCHEME`.
3. Confirm NDR list route, pagination params and response envelope; set `TMS_NDR_PATH`.
4. Confirm shipment lookup, reattempt, address, payment-mode, RTO, opt-out and pincode serviceability paths.
5. Confirm exact request and response fields; update adapter mapping if needed.
6. Test one disposable shipment for each write action.
7. Simulate a lost write response; verify same Idempotency-Key is reused and only one reattempt is created.
8. Confirm evaluation hooks return only after write verification.
9. Never use demo-mode success as evidence of live TMS update.
