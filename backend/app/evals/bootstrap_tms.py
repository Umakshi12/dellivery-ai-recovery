"""Create a disposable Dellivery sandbox tenant and inspect its first open NDR page.

Run from backend/app:
    python evals/bootstrap_tms.py

The API key is written to the local .env file (which must remain git-ignored).
No shipment writes or customer messages are sent by this script.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv, set_key

BASE_URL = os.getenv(
    "TMS_BASE_URL",
    "https://d2fx6o52qv8n2b.cloudfront.net",
).rstrip("/")
ENV_FILE = Path(os.getenv("TMS_ENV_FILE", ".env"))


def redact_ndr(row: dict) -> dict:
    customer = row.get("customer") or {}
    address = row.get("address") or {}
    return {
        "ndr_id": row.get("ndr_id"),
        "awb": row.get("awb"),
        "brand": row.get("brand"),
        "reason_code": row.get("reason_code"),
        "courier_remark": row.get("courier_remark"),
        "attempt_no": row.get("attempt_no"),
        "attempted_at": row.get("attempted_at"),
        "payment_mode": row.get("payment_mode"),
        "city": address.get("city"),
        "pincode": address.get("pincode"),
        "customer_name_present": bool(customer.get("name")),
        "customer_phone_present": bool(customer.get("phone")),
        "preferred_language": customer.get("preferred_language"),
        "item_count": len(row.get("items") or []),
    }


def main() -> int:
    load_dotenv(ENV_FILE)
    tenant_name = os.getenv("TMS_TENANT_NAME", "dellivery-ai-recovery-pilot")
    timeout = httpx.Timeout(25.0, connect=10.0)

    with httpx.Client(timeout=timeout) as client:
        created = client.post(
            f"{BASE_URL}/v1/sandbox/tenants",
            json={"name": tenant_name},
        )
        created.raise_for_status()
        tenant = created.json()
        api_key = tenant.get("api_key")
        if not api_key:
            raise RuntimeError(
                "Tenant response did not contain api_key; inspect the response schema."
            )

        # Store the secret locally. Never print it and never commit .env.
        ENV_FILE.parent.mkdir(parents=True, exist_ok=True)
        set_key(str(ENV_FILE), "TMS_BASE_URL", BASE_URL)
        set_key(str(ENV_FILE), "TMS_API_KEY", api_key)
        set_key(str(ENV_FILE), "TMS_RPM", "28")

        headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
        response = client.get(
            f"{BASE_URL}/v1/ndr",
            headers=headers,
            params={"status": "open", "page": 1, "per_page": 10},
        )
        response.raise_for_status()
        page = response.json()
        rows = page.get("data", []) if isinstance(page, dict) else page
        if not isinstance(rows, list):
            raise RuntimeError("Unexpected NDR response: expected data[] in response.")

        print("TMS tenant created and API key saved to local .env (key not displayed).")
        print(json.dumps({
            "tenant_id": tenant.get("tenant_id"),
            "tenant_name": tenant_name,
            "ndr_page": page.get("page") if isinstance(page, dict) else 1,
            "per_page": page.get("per_page") if isinstance(page, dict) else len(rows),
            "total": page.get("total") if isinstance(page, dict) else len(rows),
            "next_page": page.get("next_page") if isinstance(page, dict) else None,
            "open_ndr_count_returned": len(rows),
            "sample_ndrs_redacted": [redact_ndr(row) for row in rows[:3]],
        }, indent=2, ensure_ascii=False))

        if rows and rows[0].get("awb"):
            awb = rows[0]["awb"]
            shipment_response = client.get(
                f"{BASE_URL}/v1/shipments/{awb}",
                headers=headers,
            )
            shipment_response.raise_for_status()
            shipment = shipment_response.json()
            timeline = shipment.get("timeline") or shipment.get("event_history") or []
            print(json.dumps({
                "shipment_lookup": {
                    "awb": shipment.get("awb"),
                    "status": shipment.get("status"),
                    "brand": shipment.get("brand"),
                    "timeline_event_names": [
                        item.get("event") for item in timeline if isinstance(item, dict)
                    ],
                    "timeline_count": len(timeline),
                }
            }, indent=2, ensure_ascii=False))
        else:
            print("No open NDR rows returned for this new tenant.")

    print(f"Next: keep {ENV_FILE} private; run the backend with these environment variables.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
