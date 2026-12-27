# TMS sandbox bootstrap and first NDR inspection

This is the first safe live-integration step for the Dellivery pilot.

## What it does

1. Creates a disposable sandbox tenant using `POST /v1/sandbox/tenants`.
2. Saves the returned API key to the local `.env` file.
3. Fetches page 1 of open NDRs using `GET /v1/ndr?status=open&page=1&per_page=10`.
4. Prints a redacted summary of up to three NDR events.
5. Fetches the first NDR's shipment using `GET /v1/shipments/{awb}` and prints status and timeline event names.

It does **not** perform shipment writes, send customer messages, register a webhook, or print the API key.

## Run

From the `backend/app` directory:

```bash
python -m pip install -r ../../requirements.txt
python evals/bootstrap_tms.py
```

If dependencies are already installed, run only the second command.

The script writes `.env` in the current directory. Keep it private and verify that `.env` is git-ignored. Do not paste the key into chat, issues, commits, logs, or screenshots.

## Expected evidence

- tenant ID (not the API key)
- open NDR count and pagination metadata
- redacted sample NDR fields
- shipment status and timeline event names

## Important

A successful tenant creation and NDR read prove authentication and read connectivity only. They do not prove webhook delivery, customer messaging, or write-back. Those are separate acceptance steps.
