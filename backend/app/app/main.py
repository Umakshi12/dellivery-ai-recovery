from __future__ import annotations
import asyncio, hashlib, json, os, re
from datetime import date, datetime, timezone
from statistics import median
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv
load_dotenv()  # local .env; Render/production env vars already set are never overridden
from . import store
from .agent import extract_address, parse_day_slot, localized, is_yes, is_no, day_ok, mentions_day
from .workflow import classify_message, startup as workflow_startup, shutdown as workflow_shutdown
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
# Browser UI is a separate React application. Configure exact deployed origins.
_frontend_origins = [origin.strip() for origin in os.getenv("FRONTEND_ORIGINS", "http://localhost:5173").split(",") if origin.strip()]
app.add_middleware(CORSMiddleware, allow_origins=_frontend_origins,
                   allow_credentials=False, allow_methods=["GET", "POST", "PUT", "OPTIONS"],
                   allow_headers=["Content-Type", "Authorization"])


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
async def ndr_for(awb,key):
    client=TMSClient(api_key=key)
    if client.configured():
        ndr=await client.get_ndr(awb)
        if ndr: return ndr,client
        return await client.get_shipment(awb),client
    if awb=="DLV-DEMO-001":
        return {"ndr_id":"NDR-DEMO-001","awb":awb,"brand":"Demo Brand","reason_code":"CUSTOMER_NOT_REACHABLE","customer":{"phone":"9000000000","preferred_language":"en"}},client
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
    classification=await classify_message(cid,text)
    intent=classification["intent"]
    event(row["awb"],cid,"INTENT_CLASSIFIED",f'{intent}:{classification["confidence"]:.2f}')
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
        ctx.pop("pending_action",None); store.set_context(cid,ctx); msg=localized(lang,"handoff")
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
    ndr,client=await ndr_for(req.awb,os.getenv("TMS_API_KEY","")); cid=create_conversation(req.awb,ndr,client)
    if store.get_conversation(cid)["opted_out"]: return {"conversation_id":cid,"messages":[]}
    return {"conversation_id":cid,"messages":[{"text":store.messages(cid)[-1]["text"]}]}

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
    if secret and x_webhook_secret!=secret: raise HTTPException(401,"Invalid webhook secret")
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

@app.get("/")
def service_info():
    """Backend service metadata. The React frontend is deployed independently."""
    return {"service": "Dellivery AI Recovery API", "version": app.version,
            "docs": "/docs", "health": "/health"}
