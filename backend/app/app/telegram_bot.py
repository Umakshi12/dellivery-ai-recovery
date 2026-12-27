"""Telegram channel adapter.

Optional channel for the pilot: set TELEGRAM_BOT_TOKEN to enable it. The bot
long-polls Telegram, maps each chat to a shipment conversation, and reuses the
exact same agent pipeline as the web chat and the evaluation hooks:

    Telegram message -> dispatch() -> main.respond() -> TMS write-back -> reply

Nothing channel-specific lives in the agent. Human takeover and safety rules
(STOP, abuse close, no refund promises) apply unchanged.

The token is read from the environment only and must never be committed.
"""
from __future__ import annotations
import asyncio, logging, os
import httpx
from . import store

log = logging.getLogger("telegram")
API = "https://api.telegram.org"
MAX_LEN = 4000  # Telegram hard limit is 4096

_handlers: dict = {}


def set_handlers(**kw):
    """main.py injects ndr_for / create_conversation / respond here (avoids a circular import)."""
    _handlers.update(kw)


def token() -> str:
    return os.getenv("TELEGRAM_BOT_TOKEN", "").strip()


def enabled() -> bool:
    return bool(token())


async def send(chat_id, text: str) -> bool:
    """Best-effort outbound message. Never raises into the conversation pipeline."""
    if not enabled() or not text:
        return False
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                f"{API}/bot{token()}/sendMessage",
                json={"chat_id": chat_id, "text": text[:MAX_LEN]},
            )
            if r.status_code != 200:
                log.warning("telegram send failed chat=%s status=%s body=%s", chat_id, r.status_code, r.text[:200])
                return False
            return True
    except Exception:
        log.exception("telegram send error chat=%s", chat_id)
        return False


async def push_to_conversation(cid: str, text: str) -> bool:
    """Send an operator / system message to the linked Telegram chat, if any."""
    link = store.tg_link_by_conversation(cid)
    return bool(link and await send(link["chat_id"], text))


async def _begin(chat_id, awb: str) -> list[str]:
    try:
        ndr, client = await _handlers["ndr_for"](awb, os.getenv("TMS_API_KEY", ""))
        cid = _handlers["create_conversation"](awb, ndr, client)
    except Exception as exc:  # HTTPException(503/404) or transport failure
        detail = getattr(exc, "detail", None) or str(exc) or "tracking ID not found"
        return [f"Sorry, I couldn't open that shipment: {detail}. Send a valid tracking ID (AWB)."]
    store.tg_save(chat_id, conversation_id=cid, awb=awb)
    row = store.get_conversation(cid)
    if row["opted_out"]:
        return []
    return [store.messages(cid)[-1]["text"]]


async def dispatch(chat_id, text: str) -> list[str]:
    """Turn one inbound Telegram message into the replies to send back."""
    text = (text or "").strip()
    if not text:
        return []

    if text.lower().startswith("/start"):
        parts = text.split(None, 1)
        if len(parts) == 2 and parts[1].strip():
            return await _begin(chat_id, parts[1].strip())
        return ["Welcome to Dellivery delivery support. Please send your tracking ID (AWB) to continue."]

    if text.lower() in ("/stop", "/cancel"):
        text = "STOP"  # reuse the agent's terminal opt-out path

    link = store.tg_link(chat_id)
    if not link or not link.get("conversation_id"):
        # Not linked yet: accept the tracking ID directly (with or without /start).
        if " " not in text and len(text) >= 6:
            return await _begin(chat_id, text)
        return ["Please send your tracking ID (AWB), for example DLV-DEMO-001."]

    row = store.get_conversation(link["conversation_id"])
    if not row:
        store.tg_delete(chat_id)
        return ["This chat is no longer linked to a shipment. Send your tracking ID to start again."]

    if row["opted_out"] or row["status"] in ("closed", "opted_out"):
        return []  # suppressed: never message an opted-out customer

    if row["human_takeover"]:
        # A human owns this conversation: record the customer's words for the
        # ops console and stay silent so the operator replies, not the agent.
        store.add_message(row["id"], "customer", text)
        store.add_event(row["awb"], row["id"], "CUSTOMER_MESSAGE_RECEIVED", "message redacted")
        return []

    try:
        replies = await _handlers["respond"](row["id"], text)
    except Exception:
        log.exception("agent failure conversation=%s", row["id"])
        return ["Sorry, something went wrong on our side. Our operations team has been notified."]
    return [r.get("text", "") for r in replies or []]


async def polling_loop():
    """Long-poll getUpdates until cancelled. Started from the FastAPI lifespan."""
    offset = 0
    log.info("telegram polling started")
    async with httpx.AsyncClient(timeout=60) as client:
        while True:
            try:
                r = await client.get(
                    f"{API}/bot{token()}/getUpdates",
                    params={"timeout": 25, "offset": offset, "allowed_updates": ["message"]},
                )
                data = r.json()
                if not data.get("ok"):
                    log.warning("telegram getUpdates rejected: %s", str(data)[:300])
                    await asyncio.sleep(10)
                    continue
                for upd in data.get("result", []):
                    offset = upd.get("update_id", offset) + 1
                    msg = upd.get("message") or {}
                    chat_id = (msg.get("chat") or {}).get("id")
                    text = msg.get("text")
                    if chat_id is None or not text:
                        continue
                    try:
                        replies = await dispatch(chat_id, text)
                    except Exception:
                        log.exception("dispatch failure chat=%s", chat_id)
                        replies = ["Sorry, something went wrong on our side. Please try again."]
                    for reply in replies:
                        await send(chat_id, reply)
            except asyncio.CancelledError:
                log.info("telegram polling stopped")
                raise
            except Exception:
                log.exception("telegram polling error; retrying in 5s")
                await asyncio.sleep(5)
