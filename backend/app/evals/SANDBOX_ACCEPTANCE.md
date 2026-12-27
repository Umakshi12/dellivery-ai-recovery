# Live TMS sandbox acceptance

- Run: 2026-12-26
- Base: `https://d2fx6o52qv8n2b.cloudfront.net`
- Result: **20/20 checks passed**

| Check | Result | Detail |
|---|---|---|
| NDR list envelope {data,page,per_page,total,next_page} | PASS | ['data', 'page', 'per_page', 'total', 'next_page'] |
| NDR pagination param per_page honoured | PASS | per_page=50 rows=50 |
| Pagination follows next_page to the end | PASS | 25 pages, 1250 rows, last next_page=26 |
| Shipment lookup returns status/timeline/next_attempt | PASS | NDR |
| NDR filter by awb | PASS |  |
| Pincode serviceability true case | PASS | {'pincode': '560038', 'valid': True, 'serviceable': True} |
| Pincode serviceability false case | PASS | {'pincode': '560001', 'valid': True, 'serviceable': False} |
| Reattempt write accepted | PASS | REATTEMPT_SCHEDULED |
| Duplicate write with same Idempotency-Key does not double-book | PASS | 1 REATTEMPT_SCHEDULED events |
| Sunday re-attempt rejected | PASS | Client error '422 Unprocessable Entity' for url 'https://d2fx6o52qv8n2b.cloudfront.net/v1/shipments/DLVS82C7EEFB/reattem |
| Out-of-range date rejected | PASS | Client error '422 Unprocessable Entity' for url 'https://d2fx6o52qv8n2b.cloudfront.net/v1/shipments/DLVS82C7EEFB/reattem |
| Address write accepted (serviceable pincode) | PASS | NDR |
| Address write rejected (not serviceable) | PASS | Client error '422 Unprocessable Entity' for url 'https://d2fx6o52qv8n2b.cloudfront.net/v1/shipments/DLVSF3667A93/address |
| Prepaid switch accepted with {mode:prepaid} | PASS | PREPAID_PENDING |
| RTO write accepted | PASS | RTO_CONFIRMED |
| Opt-out write accepted | PASS | True |
| Lost write response reconciled to success | PASS | {'verified_by_reconciliation': True, 'shipment': {'awb': 'DLVSC418FEC0', 'brand': 'Wakefit', 'status': 'REATTEMPT_SCHEDU |
| Failed write is not reported as reconciled | PASS |  |
| Rate limit returns 429 with Retry-After | PASS | Retry-After=44 |
| Adapter waits out Retry-After instead of failing | PASS | waited 44.4s |
