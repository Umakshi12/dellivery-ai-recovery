# Discovery note — Dellivery NDR rescue pilot

## Users and current workflow
- **Customer/consignee:** receives a failed-delivery notification and needs to reschedule, correct address/landmark/pincode, switch COD to prepaid, or decline the parcel.
- **NDR desk agent:** 40-person Gurugram team currently calls customers manually from a spreadsheet.
- **Desk lead / Head of Last-Mile Operations:** needs queue visibility, human takeover, audit trail and recovery metrics.
- **TMS/courier operations:** system of record for NDR events and courier actions.

The client brief reports approximately 18% of COD first attempts fail, manual reach is about 35%, and each RTO costs brands ₹150–₹200. The desired contact SLA is within 30 minutes.

## Pilot workflow
1. Poll paginated TMS NDR feed (50/page); webhook may supplement but cannot be the only source because events can be dropped.
2. Deduplicate NDR and create shipment-scoped conversation.
3. Contact customer in preferred/detected language.
4. Collect and validate structured outcome: reattempt, corrected address (house/flat + landmark + serviceable pincode), prepaid, or confirmed RTO.
5. Write to TMS with stable idempotency key; reconcile ambiguous/lost responses before retrying.
6. Send one reminder for no reply, then hand to ops. STOP is terminal.
7. Maintain shipment timeline and ops console with takeover.

## Success metrics
- Contact rate within 30 minutes.
- Resolution rate = verified TMS outcomes / contacted NDRs.
- Rescue rate = verified reattempt/address/prepaid outcomes / eligible NDRs.
- RTO rate: four-week target from brief is pilot brands from 31% to below 24%.
- Reattempt delivery success target above 70%.
- Median time to resolve target below 2 hours.
- Cost per verified rescue; ops head wants a finance story if above ₹10.

## Scope / non-scope
In scope: five reason families, English/Hindi/Hinglish/Tamil, reattempt today through +3 days excluding Sundays, morning/afternoon/evening, address and pincode validation, prepaid, refusal/RTO, one reminder, human takeover, audit timeline and metrics.
Out of scope for first reliable slice: discounts/refunds/free delivery, repeated reminders, autonomous argument with refusal/abuse, voice calling and production courier dispatch outside TMS-approved actions.

## Risks and controls
- Dropped webhook: poll feed; webhook is latency optimization only.
- 30 RPM and transient 500s: shared per-key limiter, Retry-After and bounded exponential backoff.
- Lost write response: stable Idempotency-Key and read-after-ambiguous-write reconciliation; human review if state remains uncertain.
- Wrong pincode/date: validate serviceability and date horizon; reject Sunday.
- PII: no third-party LLM call in this pilot; redact phone/address/pincode from persisted conversation logs.
- STOP: store a hash of the phone and suppress future shipments for that customer.
- Brand promise risk: no discount/refund promises; configurable action allowlist.
