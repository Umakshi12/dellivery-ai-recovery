# LLM, conversation memory and PII controls

## Model configuration

The default provider is the **hosted Mistral API**. It requires no local model download, Ollama daemon, or dedicated local GPU/RAM. Configure:

```env
NDR_LLM_PROVIDER=mistral
NDR_LLM_BASE_URL=https://api.mistral.ai/v1
MISTRAL_API_KEY=your_secret_api_key
NDR_LLM_MODEL=mistral-small-latest
NDR_LLM_TIMEOUT=30
```

Create the API key in the Mistral platform and store it only in your local `.env` and the Render backend environment variables. Never commit it or place it in frontend variables. For optional local Ollama hosting, use `NDR_LLM_PROVIDER=ollama`, `NDR_LLM_BASE_URL=http://localhost:11434/v1`, and `NDR_LLM_MODEL=mistral`. For another OpenAI-compatible hosted endpoint, use `NDR_LLM_PROVIDER=openai_compatible`, `NDR_LLM_BASE_URL`, `NDR_LLM_API_KEY`, and `NDR_LLM_MODEL`. The provider must expose OpenAI-compatible chat completions and structured output / JSON schema support. Every ordinary customer message is classified LLM-first. Mandatory STOP and abuse safety overrides remain deterministic and bypass the model. If the model is unavailable or the call fails, the backend falls back to the deterministic classifier; the classification audit records whether the result came from the LLM, a safety override or fallback. The endpoint `GET /api/llm/status` actively probes the configured model and returns provider reachability without exposing credentials.

## Historical case matching

Set `NDR_CASES_PATH` to a ZIP containing `sample_conversations.jsonl` or a JSONL file with the labelled conversation records. The retriever ranks up to three examples using message token overlap plus language and NDR-reason agreement. Example transcripts are PII-masked before they enter the model prompt. If the file is missing, the agent remains operational without retrieved examples. Never include the current evaluation case among its own retrieval examples; use a held-out split or leave-one-out evaluation to avoid label leakage.

A Render deployment should use the hosted Mistral API (or another separately hosted model endpoint); do not assume an Ollama daemon exists on the web service. Configure the provider URL/key as Render backend environment variables. Do not put keys in the frontend or commit them.

## Memory

LangGraph checkpoints are keyed by `conversation_id` in SQLite (`NDR_CHECKPOINT_DB`). The checkpoint stores a masked recent-turn history, turn count and last classified intent. The application's existing conversation context table separately stores the pending action and the details needed to finish a confirmation flow (for example requested day/slot or corrected address). Pending context is encrypted at rest with Fernet using `PII_ENCRYPTION_KEY`; the key must remain stable across restarts and must be backed up separately. Legacy plaintext context rows are encrypted during startup when the key is configured. This lets a conversation continue after an API turn or process restart when the configured disk/database is durable. Memory is conversation-scoped; it is not shared between different AWBs/customers.

For a single-instance pilot, keep the database on a persistent Render disk. For multiple instances, replace SQLite checkpointing and the SQLite store with PostgreSQL-backed persistence.

## PII minimisation

Before LLM inference and checkpoint persistence, `mask_pii()` redacts common Indian phone numbers, email addresses, Aadhaar/PAN-like identifiers, payment-card-like numbers, six-digit PINs and address-bearing messages. The transcript and audit stores also redact address-bearing turns, explicit name declarations and identifiers. TMS operation results omit nested customer/address/payment-link fields. A corrected address is retained only in the pending confirmation context because the backend needs it for PIN validation and the confirmed TMS update; it is cleared after confirmation or decline. Phone-based opt-out matching uses a keyed HMAC (`OPTOUT_HASH_SECRET`, falling back to the TMS key in configured environments) and checks legacy SHA-256 records during migration. The original inbound text remains request-local for deterministic extraction and TMS validation; it is not written to the LLM prompt or transcript.

This is defence-in-depth, not a certified DLP system. Test with representative multilingual messages before production. Keep raw request bodies out of logs, restrict operator access, encrypt disks/backups, define retention/deletion, and use a secrets manager for provider/TMS credentials. PII must not be added to analytics or evaluation artifacts.
