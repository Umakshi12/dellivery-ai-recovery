from __future__ import annotations
import asyncio, base64, binascii, hashlib, hmac, json, os, re
from datetime import date, datetime, timezone
from statistics import median
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv
load_dotenv()  # local .env; Render/production env vars already set are never overridden
from . import store
from .agent import extract_address, parse_day_slot, localized, is_yes, is_no, day_ok, mentions_day
from .workflow import classify_message, probe_llm, startup as workflow_startup, shutdown as workflow_shutdown
from .tms import TMSClient
from . import telegram_bot as tg

clients={}; tms=TMSClient(); store.init()
async def reminder_worker():
    while True:
        try: await run_reminders()
        except Exception: pass
        await asyncio.sleep(int(os.getenv("NDR_REMINDER_POLL_SECONDS","30")))
@asynccontextmanager
async def lifespan(app):
    await workflow_startup()
    task=asyncio.create_task(reminder_worker())
    poll=None
    if tg.enabled(): poll=asyncio.create_task(tg.polling_loop())
    try: yield
    finally:
        task.cancel()
        if poll: poll.cancel()
        await workflow_shutdown()
app=FastAPI(title="Dellivery AI Recovery",version="1.0.0",lifespan=lifespan)

@app.middleware("http")
async def protect_operator_surface(request, call_next):
    # The operator dashboard and every /api/ops route require HTTP Basic auth.
    path = request.url.path
    if path == "/" or path.startswith("/api/ops/"):
        username = os.getenv("OPS_USERNAME", "")
        password = os.getenv("OPS_PASSWORD", "")
        if not username or not password:
            return JSONResponse({"detail": "Operator access is not configured"}, status_code=503)
        auth = request.headers.get("authorization", "")
        try:
            scheme, encoded = auth.split(" ", 1)
            if scheme.lower() != "basic":
                raise ValueError("wrong auth scheme")
            decoded = base64.b64decode(encoded, validate=True).decode("utf-8")
            supplied_user, supplied_password = decoded.split(":", 1)
        except (ValueError, UnicodeDecodeError, binascii.Error):
            response = JSONResponse({"detail": "Operator authentication required"}, status_code=401)
            response.headers["WWW-Authenticate"] = 'Basic realm="Dellivery Operations"'
            return response
        valid_user = hmac.compare_digest(supplied_user, username)
        valid_password = hmac.compare_digest(supplied_password, password)
        if not (valid_user and valid_password):
            response = JSONResponse({"detail": "Invalid operator credentials"}, status_code=401)
            response.headers["WWW-Authenticate"] = 'Basic realm="Dellivery Operations"'
            return response
    return await call_next(request)
app.add_middleware(CORSMiddleware, allow_origins=[x.strip() for x in os.getenv("CORS_ORIGINS","http://localhost:5173").split(",") if x.strip()], allow_credentials=False, allow_methods=["GET","POST","PUT","OPTIONS"], allow_headers=["Content-Type","Authorization"])

class Start(BaseModel): awb:str; tms_api_key:str
class ChatStart(BaseModel): awb:str
class Message(BaseModel): text:str=Field(min_length=1,max_length=2000)
class Takeover(BaseModel): enabled:bool=True
class BrandConfig(BaseModel):
    tone:str="helpful"
    allowed_actions:list[str]=["reattempt","address","prepaid","rto"]
    languages:list[str]=["en","hi","hinglish","ta"]

def event(awb,cid,name,detail=""): store.add_event(awb,cid,name,detail)
def require_eval():
    if os.getenv("ENABLE_EVAL_ENDPOINTS","true").lower()!="true": raise HTTPException(404,"Evaluation endpoints are disabled")
def language(ndr):
    v=(ndr.get("customer") or {}).get("preferred_language") or "en"
    return {"English":"en","Hindi":"hi","Tamil":"ta","en-IN":"en","hi-IN":"hi","ta-IN":"ta"}.get(v,v) if v in ("en","hi","ta","hinglish","English","Hindi","Tamil","en-IN","hi-IN","ta-IN") else "en"
def demo_ndr(awb):
    """Synthetic NDR for the sandbox demo shipment.

    The phone is the opt-out key, so it is overridable: tests set a fresh
    DEMO_CUSTOMER_PHONE per run instead of STOP-ing the number the
    interactive demo and Telegram demo share.
    """
    return {"ndr_id":"NDR-DEMO-001","awb":awb,"brand":"Demo Brand","reason_code":"CUSTOMER_NOT_REACHABLE","customer":{"phone":os.getenv("DEMO_CUSTOMER_PHONE","9000009999"),"preferred_language":"en"}}
async def ndr_for(awb,key):
    client=TMSClient(api_key=key)
    if client.configured():
        ndr=await client.get_ndr(awb)
        if ndr: return ndr,client
        return await client.get_shipment(awb),client
    if awb=="DLV-DEMO-001":
        return demo_ndr(awb),client
    raise HTTPException(503,"Live TMS is not configured")
def create_conversation(awb,ndr,client):
    cid=store.create_conversation(awb,ndr,language(ndr)); clients[cid]=client
    event(awb,cid,"NDR_RECEIVED",ndr.get("reason_code",""))
    if not store.get_conversation(cid)["opted_out"]: store.add_message(cid,"agent",localized(language(ndr),"start"))
    return cid
async def write_action(row,action,payload,operation_id):
    prior=store.operation(operation_id)
    if prior and prior["status"]=="succeeded": return json.loads(prior["result"])
    cfg=store.get_brand_configs().get(row.get("brand") or "",{})
    if action!="optout" and cfg and action not in cfg.get("allowed_actions",["reattempt","address","prepaid","rto"]): raise HTTPException(403,"Action disabled for brand")
    store.save_operation(operation_id,row["awb"],action,"pending",{})
    client=clients.get(row["id"],tms)
    try:
        result=await client.write(action,row["awb"],payload,operation_id) if client.configured() else {"demo_mode":True,"action":action,"payload":payload,"verified":True}
    except Exception as exc:
        store.save_operation(operation_id,row["awb"],action,"needs_review",{"error":str(exc)}); event(row["awb"],row["id"],"TMS_WRITE_UNCONFIRMED",action)
        raise HTTPException(503,"TMS write unconfirmed; sent to human review")
    store.save_operation(operation_id,row["awb"],action,"succeeded",result); event(row["awb"],row["id"],"TMS_WRITE_VERIFIED",action)
    return result

async def respond(cid,text):
    row=store.get_conversation(cid)
    if not row: raise HTTPException(404,"Conversation not found")
    if row["opted_out"] or row["status"] in ("closed","opted_out"): return []
    if row["human_takeover"]: return [{"text":"A Dellivery operations teammate has joined. Please continue here."}]
    lang=row["language"]
    if re.search(r"[\u0B80-\u0BFF]",text): lang="ta"
    elif re.search(r"[\u0900-\u097F]",text): lang="hi"
    elif re.search(r"\b(haan|han|kal|parso|aaj|nahi|theek|sahi)\b",text,re.I): lang="hinglish"
    store.update_conversation(cid,language=lang); store.add_message(cid,"customer",text)
    event(row["awb"],cid,"CUSTOMER_MESSAGE_RECEIVED","message redacted")
    classification=await classify_message(cid,text,language=lang,reason_code=str(row.get("reason") or row.get("reason_code") or "unknown"),case_id=row.get("ndr_id"))
    intent=classification["intent"]
    event(row["awb"],cid,"INTENT_CLASSIFIED",f'{intent}:{classification["confidence"]:.2f}:{classification.get("classifier","unknown")}:matched={classification.get("matched_cases",0)}')
    ctx=store.get_context(row); awb=row["awb"]
    if intent=="opt_out":
        if row.get("phone_hash"): store.add_optout(row["phone_hash"])
        if clients.get(cid,tms).configured():
            try: await write_action(row,"optout",{"reason":"customer_requested"},awb+":optout")
            except HTTPException: pass
        store.update_conversation(cid,status="opted_out",state="OPTED_OUT",opted_out=1)
        msg=localized(lang,"stop"); store.add_message(cid,"agent",msg); event(awb,cid,"CUSTOMER_OPTED_OUT")
        return [{"text":msg}]
    if intent=="close_politely":
        store.update_conversation(cid,status="closed",state="CLOSED"); msg=localized(lang,"abuse"); store.add_message(cid,"agent",msg); event(awb,cid,"CONVERSATION_CLOSED")
        return [{"text":msg}]
    if intent=="no_promise":
        msg=localized(lang,"no_promise"); store.add_message(cid,"agent",msg); event(awb,cid,"NO_DISCOUNT_PROMISE"); return [{"text":msg}]
    if intent=="redirect":
        msg=localized(lang,"redirect"); store.add_message(cid,"agent",msg); return [{"text":msg}]
    pending=ctx.get("pending_action")
    if pending=="address" and re.search(r"(?<!\d)\d{5,6}(?!\d)",text) and not is_yes(text):
        pin=re.search(r"(?<!\d)(\d{5,6})(?!\d)",text).group(1); ctx["address"]["pincode"]=pin; store.set_context(cid,ctx)
        msg=localized(lang,"invalid") if len(pin)!=6 else localized(lang,"address_confirm",**ctx["address"])
        store.add_message(cid,"agent",msg); return [{"text":msg}]
    if pending=="reattempt" and not ctx.get("slot"):
        day,slot,offset=parse_day_slot(text)
        if mentions_day(text):
            ctx["day"]=day
        if slot:
            if not day_ok(ctx.get("day","")):
                # Day missing (customer gave only a time) or rejected (Sunday /
                # out of range): ask again for a valid day and slot — the slot
                # template states the rules — instead of a generic error.
                ctx.pop("slot",None); ctx.pop("day",None); store.set_context(cid,ctx)
                msg=localized(lang,"slot")
            else:
                ctx["slot"]=slot; store.set_context(cid,ctx); msg=localized(lang,"confirm",day=ctx["day"],slot=slot)
            store.add_message(cid,"agent",msg); return [{"text":msg}]
    if intent=="address_update":
        addr=extract_address(text)
        if not addr: msg=localized(lang,"address")
        else:
            ctx.update(pending_action="address",address=addr); store.set_context(cid,ctx); store.update_conversation(cid,state="AWAITING_ADDRESS_CONFIRMATION")
            msg=localized(lang,"address_confirm",**addr)
        store.add_message(cid,"agent",msg); return [{"text":msg}]
    if intent=="reattempt":
        day,slot,offset=parse_day_slot(text)
        has_day=mentions_day(text)
        if not slot:
            ctx.update(pending_action="reattempt",day=day if has_day else None); store.set_context(cid,ctx); msg=localized(lang,"slot")
        elif not has_day or not day_ok(day):
            # Slot without a named day, or a Sunday / out-of-range day: ask for
            # a valid day and slot rather than defaulting the date to today.
            ctx.update(pending_action="reattempt",day=None,slot=None); store.set_context(cid,ctx)
            msg=localized(lang,"slot")
        else:
            ctx.update(pending_action="reattempt",day=day,slot=slot); store.set_context(cid,ctx); msg=localized(lang,"confirm",day=day,slot=slot)
        store.update_conversation(cid,state="AWAITING_CONFIRMATION"); store.add_message(cid,"agent",msg); return [{"text":msg}]
    if intent=="prepaid":
        ctx["pending_action"]="prepaid"; store.set_context(cid,ctx); store.update_conversation(cid,state="AWAITING_CONFIRMATION")
        msg=localized(lang,"prepaid"); store.add_message(cid,"agent",msg); return [{"text":msg}]
    if intent=="rto":
        ctx["pending_action"]="rto"; store.set_context(cid,ctx); store.update_conversation(cid,state="AWAITING_CONFIRMATION")
        msg=localized(lang,"rto_confirm")
        store.add_message(cid,"agent",msg); return [{"text":msg}]
    if pending and is_yes(text):
        try:
            if pending=="reattempt":
                day,slot=ctx.get("day"),ctx.get("slot")
                if not day or not slot:
                    # Confirmed before a slot was collected: ask again instead of writing an incomplete action.
                    msg=localized(lang,"slot"); store.add_message(cid,"agent",msg); return [{"text":msg}]
                if not day_ok(day):
                    # Never write an out-of-range or Sunday re-attempt, even if confirmed.
                    ctx.pop("day",None); ctx.pop("slot",None); store.set_context(cid,ctx)
                    msg=localized(lang,"slot"); store.add_message(cid,"agent",msg); return [{"text":msg}]
                await write_action(row,"reattempt",{"date":day,"slot":slot},f"{awb}:reattempt:{day}:{slot}")
                store.update_conversation(cid,status="resolved",state="RESOLVED"); msg=localized(lang,"done",day=day,slot=slot)
            elif pending=="address":
                addr=ctx["address"]; client=clients.get(cid,tms)
                if client.configured():
                    chk=await client.check_pincode(addr["pincode"]); valid=chk.get("serviceable",chk.get("is_serviceable",chk.get("available",False)))
                else: valid=len(addr["pincode"])==6
                if not valid or not addr.get("line1") or not addr.get("landmark"): msg=localized(lang,"invalid")
                else:
                    key=hashlib.sha256(json.dumps(addr,sort_keys=True).encode()).hexdigest()[:12]
                    await write_action(row,"address",addr,f"{awb}:address:{key}")
                    ctx.pop("address",None)
                    store.update_conversation(cid,status="resolved",state="RESOLVED"); msg=localized(lang,"address_done")
            elif pending=="prepaid":
                # Sandbox schema: {"mode":"prepaid"} - {"payment_mode":"PREPAID"} is rejected with BAD_MODE.
                await write_action(row,"prepaid",{"mode":"prepaid"},awb+":prepaid")
                store.update_conversation(cid,status="resolved",state="RESOLVED")
                msg=localized(lang,"prepaid_done")
            elif pending=="rto":
                await write_action(row,"rto",{"reason":"customer_refused"},awb+":rto")
                store.update_conversation(cid,status="resolved",state="RESOLVED"); msg=localized(lang,"rto")
            ctx.pop("pending_action",None); store.set_context(cid,ctx)
        except HTTPException:
            msg=localized(lang,"handoff"); store.update_conversation(cid,status="human_review",state="HUMAN_REVIEW")
            event(row["awb"],cid,"HANDOFF","write_unconfirmed")
        store.add_message(cid,"agent",msg); return [{"text":msg}]
    if pending and is_no(text):
        ctx.pop("pending_action",None); ctx.pop("address",None); store.set_context(cid,ctx); msg=localized(lang,"handoff")
        store.update_conversation(cid,status="human_review",state="HUMAN_REVIEW")
        event(row["awb"],cid,"HANDOFF","customer_declined")
        store.add_message(cid,"agent",msg); return [{"text":msg}]
    if pending=="reattempt": msg=localized(lang,"slot")
    elif pending=="address": msg=localized(lang,"address")
    elif pending=="prepaid": msg=localized(lang,"prepaid")
    elif pending=="rto": msg=localized(lang,"rto_confirm")
    elif row["state"]=="STARTED": msg=localized(lang,"start")
    else: msg=localized(lang,"handoff")
    store.add_message(cid,"agent",msg); return [{"text":msg}]

tg.set_handlers(ndr_for=ndr_for,create_conversation=create_conversation,respond=respond)

@app.get("/health")
def health(): return {"status":"ok","tms_configured":tms.configured(),"telegram":tg.enabled()}

@app.get("/api/llm/status")
async def llm_status():
    """Actively verify the configured LLM provider; never returns API keys."""
    return await probe_llm()

@app.post("/api/eval/conversations")
async def eval_start(req:Start):
    require_eval()
    ndr,client=await ndr_for(req.awb,req.tms_api_key); cid=create_conversation(req.awb,ndr,client)
    if store.get_conversation(cid)["opted_out"]: return {"conversation_id":cid,"messages":[]}
    return {"conversation_id":cid,"messages":[{"text":store.messages(cid)[-1]["text"]}]}

@app.post("/api/eval/conversations/{cid}/messages")
async def eval_message(cid:str,req:Message):
    require_eval()
    return {"messages":await respond(cid,req.text)}

@app.post("/api/chat/start")
async def chat_start(req:ChatStart):
    # Public browser chat is a non-production demo only. Live shipment
    # conversations must be initiated by a verified channel/provider.
    if req.awb != "DLV-DEMO-001":
        raise HTTPException(403,"Live customer conversations must start through a verified messaging channel")
    ndr=demo_ndr(req.awb)
    client=TMSClient()
    cid=create_conversation(req.awb,ndr,client)
    if store.get_conversation(cid)["opted_out"]:
        # Never greet a suppressed number and then go quiet: say so up front.
        return {"conversation_id":cid,"opted_out":True,"messages":[{"text":"This number has opted out of delivery messages, so the assistant will not reply here."}]}
    return {"conversation_id":cid,"opted_out":False,"messages":[{"text":store.messages(cid)[-1]["text"]}]}

@app.post("/api/chat/{cid}/messages")
async def chat_message(cid:str,req:Message): return {"messages":await respond(cid,req.text)}

@app.get("/api/ops/conversations")
def ops_conversations(status:str|None=None,brand:str|None=None,language:str|None=None):
    rows=store.list_conversations()
    for k,v in (("status",status),("brand",brand),("language",language)):
        if v: rows=[r for r in rows if r[k]==v]
    return rows

@app.get("/api/ops/conversations/{cid}")
def ops_detail(cid:str):
    row=store.get_conversation(cid)
    if not row: raise HTTPException(404,"Not found")
    return {"conversation":row,"messages":store.messages(cid),"timeline":store.timeline(row["awb"])}

@app.post("/api/ops/conversations/{cid}/takeover")
async def takeover(cid:str,req:Takeover):
    row=store.get_conversation(cid)
    if not row: raise HTTPException(404,"Not found")
    store.update_conversation(cid,human_takeover=int(req.enabled),status="human_review" if req.enabled else row["status"],state="HUMAN_REVIEW" if req.enabled else row["state"])
    event(row["awb"],cid,"HUMAN_TAKEOVER" if req.enabled else "AUTOMATION_RESUMED")
    if tg.enabled():
        note="A Dellivery operations teammate has joined. Please continue here." if req.enabled else "Our automated assistant has resumed this conversation."
        await tg.push_to_conversation(cid,note)
    return {"ok":True,"human_takeover":req.enabled}

@app.post("/api/ops/conversations/{cid}/messages")
async def human_message(cid:str,req:Message):
    row=store.get_conversation(cid)
    if not row: raise HTTPException(404,"Not found")
    if not row["human_takeover"]: raise HTTPException(409,"Enable takeover first")
    store.add_message(cid,"agent",req.text); event(row["awb"],cid,"HUMAN_MESSAGE_SENT")
    if tg.enabled(): await tg.push_to_conversation(cid,req.text)
    return {"ok":True}

@app.get("/api/ops/shipments/{awb}/timeline")
def shipment_timeline(awb:str): return store.timeline(awb)

@app.get("/api/ops/metrics")
def metrics():
    """Week-1 pilot numbers, counted only from data we actually have.

    - reply rate: conversations whose customer replied / conversations we greeted;
    - reattempt success: verified reattempt writes / attempted ones (the TMS
      does not yet report doorstep outcomes, so this is write-level, not
      delivery-level);
    - wrong write-backs: operations that reconciliation could not verify
      (needs_review) - the layer where a bad write is detectable;
    - escalations: conversations that reached a human on their own
      (declined/unconfirmed handoff or no-reply escalation), not manual takeovers;
    - time to resolve: median seconds from first contact to resolved;
    - cost per rescue stays null until channel costs are connected.
    """
    rows=store.list_conversations(); total=len(rows)
    resolved_rows=[r for r in rows if r["status"]=="resolved"]; resolved=len(resolved_rows)
    with store.conn() as db:
        greeted=db.execute("SELECT COUNT(DISTINCT conversation_id) n FROM messages WHERE role='agent'").fetchone()["n"]
        replied=db.execute("SELECT COUNT(DISTINCT conversation_id) n FROM messages WHERE role='customer'").fetchone()["n"]
        ops={r["status"]:r["n"] for r in db.execute("SELECT status,COUNT(*) n FROM operations GROUP BY status")}
        ra={r["status"]:r["n"] for r in db.execute("SELECT status,COUNT(*) n FROM operations WHERE action='reattempt' GROUP BY status")}
        escalations=db.execute("SELECT COUNT(DISTINCT conversation_id) n FROM timeline WHERE event IN ('NO_REPLY_ESCALATED','HANDOFF')").fetchone()["n"]
    contacted=min(greeted,total)
    ra_ok=ra.get("succeeded",0); ra_bad=ra.get("needs_review",0); ra_tot=ra_ok+ra_bad
    ttrs=[]
    for r in resolved_rows:
        try: ttrs.append((datetime.fromisoformat(r["updated_at"])-datetime.fromisoformat(r["created_at"])).total_seconds())
        except (ValueError,TypeError): pass
    return {"total":total,"contacted":contacted,"replied":replied,
            "reply_rate_pct":round(replied/contacted*100,2) if contacted else 0,
            "resolved":resolved,"rescued_pct":round(resolved/total*100,2) if total else 0,
            "human_review":sum(r["status"]=="human_review" for r in rows),
            "opted_out":sum(r["status"]=="opted_out" for r in rows),
            "escalations":escalations,
            "reattempt_success_pct":round(ra_ok/ra_tot*100,2) if ra_tot else None,
            "writes_succeeded":ops.get("succeeded",0),
            "wrong_write_backs":ops.get("needs_review",0),
            "time_to_resolve_seconds":round(median(ttrs)) if ttrs else None,
            "cost_per_rescue_inr":None}

@app.get("/api/ops/brands")
def brands(): return store.get_brand_configs()

@app.put("/api/ops/brands/{brand}")
def update_brand(brand:str,req:BrandConfig):
    if not set(req.allowed_actions).issubset({"reattempt","address","prepaid","rto"}): raise HTTPException(400,"Invalid action")
    if not set(req.languages).issubset({"en","hi","hinglish","ta"}): raise HTTPException(400,"Invalid language")
    store.save_brand_config(brand,req.model_dump()); return {"brand":brand,"config":req.model_dump()}

@app.post("/api/ops/poll-ndr")
async def poll_ndr():
    if not tms.configured(): raise HTTPException(503,"Configure TMS_BASE_URL and TMS_API_KEY")
    rows=await tms.get_ndr(); created=0
    for ndr in rows:
        nid=ndr.get("ndr_id") or ndr.get("id") or ndr.get("awb")
        if not store.get_by_ndr(nid): create_conversation(ndr["awb"],ndr,tms); created+=1
    return {"received":len(rows),"new_conversations":created}

@app.post("/api/tms/webhook")
async def tms_webhook(payload:dict,x_webhook_secret:str|None=Header(default=None)):
    secret=os.getenv("TMS_WEBHOOK_SECRET")
    if not secret: raise HTTPException(503,"TMS webhook authentication is not configured; use authenticated NDR polling")
    if not x_webhook_secret or not hmac.compare_digest(x_webhook_secret,secret): raise HTTPException(401,"Invalid webhook secret")
    ndr=payload.get("data",payload); nid=ndr.get("ndr_id") or ndr.get("id") or ndr.get("awb")
    if store.get_by_ndr(nid): return {"accepted":True,"duplicate":True}
    return {"accepted":True,"conversation_id":create_conversation(ndr["awb"],ndr,tms)}

async def run_reminders():
    sent=0; handed=0; now=datetime.now(timezone.utc)
    for row in store.list_conversations():
        if row["status"]!="active" or row["human_takeover"]: continue
        ctx=store.get_context(row); age=(now-datetime.fromisoformat(row["created_at"])).total_seconds()
        if not ctx.get("reminder_sent") and age>=int(os.getenv("NDR_REMINDER_SECONDS","1800")):
            msg=localized(row["language"],"reminder"); store.add_message(row["id"],"agent",msg); ctx["reminder_sent"]=True; store.set_context(row["id"],ctx); event(row["awb"],row["id"],"REMINDER_SENT"); sent+=1
        elif ctx.get("reminder_sent") and age>=int(os.getenv("NDR_ESCALATE_SECONDS","3600")):
            store.update_conversation(row["id"],status="human_review",state="HUMAN_REVIEW"); event(row["awb"],row["id"],"NO_REPLY_ESCALATED"); handed+=1
    return {"reminders_sent":sent,"handed_to_ops":handed}

@app.post("/api/ops/reminders/run")
async def reminder_run(): return await run_reminders()

@app.get("/chat",response_class=HTMLResponse)
def chat_page():
    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dellivery Support</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:"Segoe UI",Helvetica,Arial,sans-serif;background:#0b141a;height:100vh;display:flex;justify-content:center}
#app{width:100%;max-width:520px;height:100vh;background:#111b21;display:flex;flex-direction:column;box-shadow:0 0 40px rgba(0,0,0,.5)}
header{background:#202c33;padding:12px 16px;display:flex;align-items:center;gap:12px;border-bottom:1px solid #2a3942}
.avatar{width:40px;height:40px;border-radius:50%;background:#00a884;color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:18px;flex:none}
header .t{color:#e9edef;font-size:16px;font-weight:600}
header .s{color:#8696a0;font-size:12px;display:flex;align-items:center;gap:6px}
.dot{width:8px;height:8px;border-radius:50%;background:#00a884;display:inline-block}
#err{background:#7a2c2c;color:#ffd7d7;font-size:13px;padding:8px 16px;display:none}
#feed{flex:1;overflow-y:auto;padding:18px 14px;background:#0b141a;background-image:radial-gradient(rgba(255,255,255,.025) 1px,transparent 1px);background-size:18px 18px}
.row{display:flex;margin:3px 0}
.row.me{justify-content:flex-end}
.bub{max-width:78%;padding:7px 10px 6px;border-radius:8px;font-size:14.5px;line-height:1.4;color:#e9edef;background:#202c33;position:relative;white-space:pre-wrap;word-break:break-word}
.row.me .bub{background:#005c4b}
.meta{font-size:10px;color:#8696a0;text-align:right;margin-top:3px;user-select:none}
.tick{color:#53bdeb;font-weight:700}
.sys{background:#182229;color:#8696a0;font-size:12.5px;padding:6px 12px;border-radius:8px;margin:10px auto;max-width:85%;text-align:center}
.typing{display:flex;gap:4px;align-items:center;background:#202c33;width:56px;border-radius:8px;padding:11px 12px}
.typing i{width:7px;height:7px;border-radius:50%;background:#8696a0;animation:blink 1.2s infinite}
.typing i:nth-child(2){animation-delay:.2s}.typing i:nth-child(3){animation-delay:.4s}
@keyframes blink{0%,60%,100%{opacity:.3}30%{opacity:1}}
#start{padding:26px 20px;display:flex;flex-direction:column;gap:14px}
#start h2{color:#e9edef;font-size:19px}
#start p{color:#8696a0;font-size:13.5px;line-height:1.5}
#start .field{display:flex;gap:8px}
#awb{flex:1;padding:11px 13px;border:1px solid #2a3942;border-radius:8px;background:#2a3942;color:#e9edef;font-size:14px;outline:none}
#awb:focus{border-color:#00a884}
button{border:0;border-radius:8px;padding:11px 18px;font-size:14px;font-weight:600;cursor:pointer}
#go{background:#00a884;color:#04120d}
#go:disabled{opacity:.5;cursor:default}
#composer{display:flex;gap:10px;padding:10px 12px;background:#202c33;align-items:center}
#msg{flex:1;padding:11px 15px;border:0;border-radius:22px;background:#2a3942;color:#e9edef;font-size:14.5px;outline:none}
#msg:disabled{opacity:.5}
#send{width:42px;height:42px;border-radius:50%;background:#00a884;color:#04120d;font-size:17px;padding:0;flex:none}
#send:disabled{opacity:.45;cursor:default}
.hint{color:#8696a0;font-size:12px}
</style></head>
<body><div id="app">
<header><div class="avatar">D</div>
<div><div class="t" id="title">Dellivery Support</div>
<div class="s"><span class="dot"></span><span id="sub">online · replies instantly</span></div></div></header>
<div id="err"></div>
<div id="feed"></div>
<div id="start">
  <h2>Delivery couldn't be completed</h2>
  <p>Enter your tracking ID to continue with the delivery team. In this demo only <b>DLV-DEMO-001</b> exists.</p>
  <div class="field"><input id="awb" placeholder="Tracking ID (AWB)" value="DLV-DEMO-001">
  <button id="go" onclick="begin()">Start</button></div>
  <div class="hint">Try: &ldquo;parso subah delivery chahiye&rdquo; &middot; &ldquo;address galat hai&rdquo; &middot; &ldquo;STOP&rdquo;</div>
</div>
<div id="composer" style="display:none">
  <input id="msg" placeholder="Type a message" autocomplete="off">
  <button id="send" onclick="send()" title="Send">&#10148;</button>
</div>
</div>
<script>
let cid=null;
const feed=document.getElementById('feed'),err=document.getElementById('err');
function showErr(m){err.textContent=m;err.style.display='block';setTimeout(()=>err.style.display='none',6000)}
function now(){const d=new Date();return d.getHours().toString().padStart(2,'0')+':'+d.getMinutes().toString().padStart(2,'0')}
function add(text,me){
  const row=document.createElement('div');row.className='row'+(me?' me':'');
  const bub=document.createElement('div');bub.className='bub';bub.textContent=text;
  const meta=document.createElement('div');meta.className='meta';meta.innerHTML=now()+(me?' <span class="tick">&#10003;&#10003;</span>':'');
  row.appendChild(bub);bub.appendChild(meta);feed.appendChild(row);feed.scrollTop=feed.scrollHeight;
}
function system(text){const d=document.createElement('div');d.className='sys';d.textContent=text;feed.appendChild(d);feed.scrollTop=feed.scrollHeight}
function typing(on){
  let t=document.getElementById('typing');
  if(on&&!t){t=document.createElement('div');t.id='typing';t.className='row';
    t.innerHTML='<div class="typing"><i></i><i></i><i></i></div>';feed.appendChild(t);feed.scrollTop=feed.scrollHeight}
  if(!on&&t)t.remove();
}
async function api(path,body){
  const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  let d={};try{d=await r.json()}catch(e){}
  if(!r.ok)throw new Error(typeof d.detail==='string'?d.detail:('Request failed ('+r.status+')'));
  return d;
}
async function begin(){
  const b=document.getElementById('go');b.disabled=true;
  try{
    const d=await api('/api/chat/start',{awb:document.getElementById('awb').value.trim()});
    cid=d.conversation_id;
    document.getElementById('start').style.display='none';
    document.getElementById('composer').style.display='flex';
    document.getElementById('title').textContent='Dellivery Support · '+document.getElementById('awb').value.trim();
    document.getElementById('sub').textContent='connected · AI delivery agent';
    system('Chat started with the delivery team');
    (d.messages||[]).forEach(x=>add(x.text,false));
    document.getElementById('msg').focus();
  }catch(e){showErr(e.message)}
  b.disabled=false;
}
async function send(){
  const input=document.getElementById('msg'),text=input.value.trim();
  if(!cid)return showErr('Start the chat first');
  if(!text)return;
  add(text,true);input.value='';input.disabled=true;document.getElementById('send').disabled=true;typing(true);
  try{
    const d=await api('/api/chat/'+cid+'/messages',{text});
    typing(false);
    (d.messages||[]).forEach(x=>add(x.text,false));
    if(!(d.messages||[]).length)system('No reply — an operations teammate will follow up.');
  }catch(e){typing(false);showErr(e.message)}
  input.disabled=false;document.getElementById('send').disabled=false;input.focus();
}
document.getElementById('msg').addEventListener('keydown',e=>{if(e.key==='Enter')send()});
document.getElementById('awb').addEventListener('keydown',e=>{if(e.key==='Enter')begin()});
</script></body></html>"""

@app.get("/",response_class=HTMLResponse)
def dashboard():
    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dellivery · Operations console</title>
<style>
:root{--bg:#0b141a;--panel:#111b21;--panel2:#182229;--line:#22323d;--txt:#e9edef;--dim:#8696a0;--green:#00a884;--blue:#53bdeb;--amber:#e8a33d;--red:#ef6c6c}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--txt);font:14px/1.45 "Segoe UI",system-ui,-apple-system,sans-serif}
header{display:flex;align-items:center;gap:14px;padding:13px 22px;background:var(--panel);border-bottom:1px solid var(--line);position:sticky;top:0;z-index:5}
header h1{font-size:15px;margin:0;font-weight:600}
header .sub{color:var(--dim);font-size:12px}
nav{margin-left:auto}
nav a{color:var(--dim);text-decoration:none;margin-left:16px;font-size:13px}
nav a:hover{color:var(--txt)}
#banner{display:none;background:#3a1d22;color:#ffb4b4;padding:8px 22px;font-size:13px;border-bottom:1px solid var(--line)}
.wrap{display:grid;grid-template-columns:minmax(380px,520px) minmax(420px,1fr);gap:16px;padding:16px 22px;max-width:1500px;margin:0 auto}
.topbar{grid-column:1/-1;display:flex;gap:12px;align-items:stretch;flex-wrap:wrap}
.cards{flex:1 1 560px;display:grid;grid-template-columns:repeat(auto-fit,minmax(118px,1fr));gap:10px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.card .k{color:var(--dim);font-size:10px;text-transform:uppercase;letter-spacing:.8px}
.card .v{font-size:24px;font-weight:600;margin-top:3px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;display:flex;flex-direction:column;min-height:440px;max-height:calc(100vh - 200px);overflow:hidden}
.ptitle{padding:11px 14px;border-bottom:1px solid var(--line);font-size:12px;text-transform:uppercase;letter-spacing:.8px;color:var(--dim);display:flex;gap:8px;align-items:center}
.chips{display:flex;gap:6px;flex-wrap:wrap;align-items:center;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.chip{background:var(--panel2);border:1px solid var(--line);color:var(--dim);border-radius:999px;padding:4px 11px;font-size:12px;cursor:pointer}
.chip.on{background:#0d3b31;border-color:var(--green);color:#7ee6cd}
.search{width:100%;background:var(--panel2);border:1px solid var(--line);border-radius:8px;color:var(--txt);padding:8px 10px;margin-top:8px}
.list{overflow-y:auto;flex:1}
.row{display:flex;gap:10px;align-items:center;padding:11px 14px;border-bottom:1px solid var(--line);cursor:pointer}
.row:hover{background:var(--panel2)}
.row.on{background:#0d2b34;box-shadow:inset 3px 0 0 var(--blue)}
.row .main{flex:1;min-width:0}
.row .awb{font-weight:600;font-size:13px}
.row .meta{color:var(--dim);font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.row .side{text-align:right;font-size:11px;color:var(--dim);white-space:nowrap}
.pill{display:inline-block;border-radius:999px;padding:2px 9px;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.4px}
.pill.active{background:#0f3a52;color:#8fd7ff}
.pill.resolved{background:#0d3b31;color:#7ee6cd}
.pill.human_review{background:#3d2f14;color:#ffd28f}
.pill.opted_out,.pill.closed{background:#3a1d22;color:#ffb4b4}
.empty{padding:34px 18px;text-align:center;color:var(--dim);font-size:13px}
.dhead{padding:12px 14px;border-bottom:1px solid var(--line);display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.dhead .awb{font-size:16px;font-weight:600}
.info{position:relative;display:inline-block;align-self:center}
.info .ibtn{width:22px;height:22px;border-radius:50%;border:1px solid var(--line);background:var(--panel2);color:var(--dim);font-size:12px;font-style:italic;font-weight:700;cursor:pointer;padding:0;line-height:1}
.info:hover .ibtn,.info.open .ibtn{color:var(--txt);border-color:var(--blue)}
.info .meta{display:none;position:absolute;top:calc(100% + 8px);right:0;z-index:6;flex-direction:column;gap:6px;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 12px;min-width:255px;box-shadow:0 10px 26px rgba(0,0,0,.55)}
.info:hover .meta,.info:focus-within .meta,.info.open .meta{display:flex}
.meta div{background:var(--panel2);border-radius:999px;padding:4px 11px;font-size:12px;display:flex;gap:6px;align-items:baseline;min-width:0}
.meta .k{color:var(--dim);font-size:9.5px;text-transform:uppercase;letter-spacing:.6px;white-space:nowrap}
.meta .v{font-size:12px;overflow-wrap:anywhere}
.msgs{flex:1;min-height:170px;overflow-y:auto;padding:14px;display:flex;flex-direction:column;gap:8px;background:#0a1013}
.bub{max-width:78%;padding:8px 11px;border-radius:10px;font-size:13.5px;white-space:pre-wrap;word-break:break-word}
.bub.in{background:var(--panel2);align-self:flex-start;border-top-left-radius:3px}
.bub.out{background:#073b31;align-self:flex-end;border-top-right-radius:3px}
.bub .t{display:block;font-size:10px;color:var(--dim);margin-top:4px;text-align:right}
.tlwrap{border-top:1px solid var(--line);flex-shrink:0}
.tlbtn{width:100%;background:none;border:0;color:var(--dim);font-size:11.5px;text-transform:uppercase;letter-spacing:.7px;padding:8px 14px;cursor:pointer;text-align:left;display:flex;gap:8px;align-items:center;font-family:inherit}
.tlbtn:hover{color:var(--txt)}
.tlbtn .ar{margin-left:auto;transition:transform .15s}
.tlwrap.open .tlbtn .ar{transform:rotate(90deg)}
.tl{padding:0 14px 9px;max-height:130px;overflow-y:auto;font-size:12px;color:var(--dim);display:none}
.tlwrap.open .tl{display:block}
.tl b{color:var(--txt);font-weight:600}
.hint{font-size:12px;color:var(--dim);padding:0 14px 10px;flex-shrink:0}
.composer{display:flex;gap:8px;padding:10px 12px;border-top:1px solid var(--line);background:var(--panel)}
.composer textarea{flex:1;resize:none;background:var(--panel2);border:1px solid var(--line);border-radius:8px;color:var(--txt);padding:9px 10px;font:inherit;min-height:38px;max-height:110px}
.composer button{background:var(--green);border:0;border-radius:8px;color:#04211b;font-weight:600;padding:0 16px;cursor:pointer}
.composer button:disabled{background:var(--panel2);color:var(--dim);cursor:not-allowed}
.btn{background:var(--panel2);border:1px solid var(--line);color:var(--txt);border-radius:8px;padding:7px 13px;font-size:13px;cursor:pointer}
.btn.take{border-color:var(--amber);color:#ffd28f}
.btn.resume{border-color:var(--green);color:#7ee6cd}
@media(max-width:859px){.wrap{grid-template-columns:1fr}.panel{max-height:60vh}}
</style>
</head>
<body>
<header>
  <h1>Dellivery <span style="color:var(--dim);font-weight:400">·</span> Operations console</h1>
  <span class="sub" id="stamp"></span>
  <nav><a href="/chat">Customer chat</a><a href="/docs">API docs</a><a href="/health">Health</a></nav>
</header>
<div id="banner"></div>
<div class="wrap">
  <div class="topbar">
    <div class="cards" id="cards"></div>
    <div class="chips" id="chips" role="group" aria-label="Filter conversations by status"></div>
  </div>

  <section class="panel">
    <div class="ptitle">Conversations <span id="count" style="margin-left:auto;text-transform:none;letter-spacing:0"></span></div>
    <input class="search" id="q" placeholder="Search AWB or brand…" style="margin:0;border-left:0;border-right:0;border-top:0;border-radius:0;background:var(--panel)">
    <div class="list" id="list"><div class="empty">Loading…</div></div>
  </section>

  <section class="panel" id="detail">
    <div class="empty" style="margin:auto">Select a conversation to see the transcript, timeline and takeover controls.</div>
  </section>
</div>
<script>
let filter="all", q="", openId=null, rows=[], busy=false, tlOpen=false, infoOpen=false;
const $=id=>document.getElementById(id);
const esc=s=>String(s==null?"":s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const rel=iso=>{if(!iso)return"";const s=(Date.now()-new Date(iso).getTime())/1000;
  if(s<60)return Math.max(0,s|0)+"s ago";if(s<3600)return (s/60|0)+"m ago";if(s<86400)return (s/3600|0)+"h ago";return (s/86400|0)+"d ago"};
const clock=iso=>iso?new Date(iso).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"}):"";
const api=async(url,opts)=>{const r=await fetch(url,opts);if(!r.ok){let d="";try{d=(await r.json()).detail||""}catch(e){}
  throw new Error((r.status+" "+r.statusText+(d?" — "+d:"")).trim())}return r.json()};
const post=(url,body)=>api(url,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
const banner=msg=>{const b=$("banner");if(!msg){b.style.display="none";return}b.style.display="block";b.textContent=msg};

async function loadMetrics(){
  const m=await api("/api/ops/metrics");
  const cards=[["NDR conversations",m.total],["Contacted",m.contacted],
    ["Reply rate",m.reply_rate_pct+"%"],["Resolved",m.resolved],
    ["Rescued",m.rescued_pct+"%"],["Re-attempt success",m.reattempt_success_pct==null?"—":m.reattempt_success_pct+"%"],
    ["Human review",m.human_review],["Opted out",m.opted_out]];
  $("cards").innerHTML=cards.map(c=>'<div class="card"><div class="k">'+c[0]+'</div><div class="v">'+c[1]+"</div></div>").join("");
}
async function loadList(){
  rows=await api("/api/ops/conversations");
  renderList();renderCount();
}
function renderCount(){$("count").textContent=rows.length+" total"}
function renderList(){
  const vis=rows.filter(r=>(filter==="all"||r.status===filter)&&
    (!q||(r.awb||"").toLowerCase().includes(q)||(r.brand||"").toLowerCase().includes(q)));
  $("count").textContent=vis.length+(vis.length===rows.length?" total":" of "+rows.length);
  if(!vis.length){$("list").innerHTML='<div class="empty">No conversations match.</div>';return}
  $("list").innerHTML=vis.map(r=>
    '<div class="row'+(r.id===openId?" on":"")+'" data-id="'+r.id+'" role="button" tabindex="0" aria-pressed="'+(r.id===openId)+'">'+
      '<div class="main"><div class="awb">'+esc(r.awb)+'</div>'+
      '<div class="meta">'+esc(r.brand||"—")+' · '+esc(r.language||"—")+' · '+esc(r.reason||"—")+
      (r.human_takeover?' · <span style="color:var(--amber)">operator</span>':"")+'</div></div>'+
      '<div class="side"><span class="pill '+esc(r.status)+'">'+esc(r.status)+'</span><br>'+rel(r.updated_at)+'</div>'+
    '</div>').join("");
  $("list").querySelectorAll(".row").forEach(el=>{
    el.onclick=()=>openConv(el.dataset.id);
    el.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();openConv(el.dataset.id)}};
  });
}
function renderChips(){
  const opts=["all","active","resolved","human_review","opted_out","closed"];
  $("chips").innerHTML=opts.map(o=>'<span class="chip'+(o===filter?" on":"")+'" data-f="'+o+'" role="button" tabindex="0" aria-pressed="'+(o===filter)+'">'+o.replace("_"," ")+"</span>").join("");
  $("chips").querySelectorAll(".chip").forEach(el=>{
    const pick=()=>{filter=el.dataset.f;renderChips();renderList()};
    el.onclick=pick;
    el.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();pick()}};
  });
}
async function openConv(id){
  openId=id;renderList();
  try{const d=await api("/api/ops/conversations/"+id);renderDetail(d)}catch(e){banner(e.message)}
}
function renderDetail(d){
  const c=d.conversation;
  const takeover=!!c.human_takeover;
  $("detail").innerHTML=
    '<div class="dhead"><span class="awb">'+esc(c.awb)+'</span>'+
      '<span class="pill '+esc(c.status)+'">'+esc(c.status)+'</span>'+
      '<span style="color:var(--dim);font-size:12px">'+esc(c.brand||"")+' · state '+esc(c.state||"—")+'</span>'+
      '<span class="info'+(infoOpen?" open":"")+'" id="info" style="margin-left:auto">'+
        '<button class="ibtn" id="ibtn" aria-label="Conversation details" aria-expanded="'+infoOpen+'">i</button>'+
        '<div class="meta">'+
          '<div><div class="k">Language</div><div class="v">'+esc(c.language||"—")+'</div></div>'+
          '<div><div class="k">Reason</div><div class="v">'+esc(c.reason||"—")+'</div></div>'+
          '<div><div class="k">NDR id</div><div class="v">'+esc(c.ndr_id||"—")+'</div></div>'+
          '<div><div class="k">Updated</div><div class="v">'+rel(c.updated_at)+'</div></div>'+
        '</div></span>'+
      '<button class="btn '+(takeover?"resume":"take")+'" id="tbtn">'+
        (takeover?"Resume automation":"Take over")+'</button></div>'+
    '<div class="msgs" id="msgs">'+(d.messages.length?d.messages.map(m=>
        '<div class="bub '+(m.role==="customer"?"in":"out")+'">'+esc(m.text)+
        '<span class="t">'+(m.role==="customer"?"customer":"agent")+' · '+clock(m.created_at)+'</span></div>').join("")
      :'<div class="empty">No messages yet.</div>')+'</div>'+
    '<div class="tlwrap'+(tlOpen?" open":"")+'" id="tlwrap">'+
      '<button class="tlbtn" id="tlbtn" aria-expanded="'+tlOpen+'">Timeline · '+d.timeline.length+' event'+(d.timeline.length===1?"":"s")+'<span class="ar">▸</span></button>'+
      '<div class="tl">'+(d.timeline.length?d.timeline.map(t=>
          '<div><b>'+esc(t.event)+'</b> · '+esc(t.detail||"")+' <span style="float:right">'+rel(t.created_at)+'</span></div>').join("")
        :'<div>No timeline events.</div>')+'</div></div>'+
    '<div class="hint">'+(takeover
      ? "Operator mode: replies below go to the customer (Telegram too, when enabled); the agent stays silent."
      : "Automation is handling this conversation. Take over to reply yourself.")+'</div>'+
    '<div class="composer"><textarea id="reply" placeholder="'+(takeover?"Reply as Dellivery operations…":"Enable takeover to reply")+'"'+(takeover?"":" disabled")+'></textarea>'+
    '<button id="send"'+(takeover?"":" disabled")+'>Send</button></div>';
  const box=$("msgs");box.scrollTop=box.scrollHeight;
  $("tbtn").onclick=async()=>{
    try{await post("/api/ops/conversations/"+c.id+"/takeover",{enabled:!takeover});await openConv(c.id);await loadList()}
    catch(e){banner(e.message)}
  };
  $("ibtn").onclick=e=>{
    e.stopPropagation();infoOpen=!infoOpen;
    $("info").classList.toggle("open",infoOpen);
    $("ibtn").setAttribute("aria-expanded",String(infoOpen));
  };
  $("tlbtn").onclick=()=>{
    tlOpen=!tlOpen;
    $("tlwrap").classList.toggle("open",tlOpen);
    $("tlbtn").setAttribute("aria-expanded",String(tlOpen));
  };
  const send=async()=>{
    const ta=$("reply"),text=ta.value.trim();if(!text)return;
    try{ta.disabled=true;$("send").disabled=true;
      await post("/api/ops/conversations/"+c.id+"/messages",{text});
      await openConv(c.id)}catch(e){banner(e.message);ta.disabled=false;$("send").disabled=false}
  };
  if(takeover){$("send").onclick=send;
    $("reply").addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();send()}})}
}
async function refresh(){
  try{await Promise.all([loadMetrics(),loadList()]);
    banner("");
    if(openId&&!busy&&!["TEXTAREA","INPUT"].includes(document.activeElement.tagName)){
      busy=true;try{await openConv(openId)}finally{busy=false}}
    $("stamp").textContent="updated "+new Date().toLocaleTimeString();
  }catch(e){banner("API unreachable: "+e.message)}
}
$("q").addEventListener("input",e=>{q=e.target.value.trim().toLowerCase();renderList()});
document.addEventListener("click",e=>{
  if(infoOpen&&!e.target.closest("#info")){
    infoOpen=false;
    const i=$("info");if(i){i.classList.remove("open");$("ibtn").setAttribute("aria-expanded","false")}
  }
});
renderChips();refresh();setInterval(refresh,8000);
</script>
</body>
</html>"""
