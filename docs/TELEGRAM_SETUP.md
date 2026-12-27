# Telegram bot setup

The Telegram channel is an optional adapter inside the FastAPI service. It uses long polling, so no public Telegram webhook URL or certificate is required.

## Configure

1. In Telegram, open **@BotFather**, run `/newbot`, choose a display name and username, and copy the bot token.
2. Set `TELEGRAM_BOT_TOKEN=<token>` in the backend environment. Do not put the token in the frontend or commit it.
3. Ensure `TMS_API_KEY` is configured for sandbox shipment lookup.
4. Deploy/restart the backend. `GET /health` reports whether Telegram is enabled.
5. In Telegram, send `/start DLV-DEMO-001` or send `DLV-DEMO-001` directly.

## Supported behavior

- Each Telegram chat is linked to a backend conversation and AWB.
- Messages use the shared LangGraph intent classification and deterministic recovery policy.
- STOP and /stop opt out through the shared suppression path.
- Operator takeover pauses automated replies; operator replies from the operations console are sent to the linked Telegram chat.
- Reattempt, address, prepaid and return requests still require the same agent confirmation and TMS validation.

## Production safety

The current bot adapter accepts a tracking ID to start a conversation. Do not expose real customer shipments to a public bot until customer ownership is verified (for example, matching a verified phone/contact to the phone on the shipment) and the live TMS action policy is approved. Use synthetic sandbox AWBs for the initial pilot. Store the token as a backend secret only.
