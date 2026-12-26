from __future__ import annotations
import asyncio, hashlib, json, os, re
from datetime import date, datetime, timezone
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from . import store
from .agent import classify, extract_address, parse_day_slot, localized, is_yes, is_no, day_ok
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
    task=asyncio.create_task(reminder_worker())
    poll=None
    if tg.enabled(): poll=asyncio.create_task(tg.polling_loop())
    try: yield
    finally:
        task.cancel()
        if poll: poll.cancel()
app=FastAPI(title="Dellivery AI Recovery",version="1.0.0",lifespan=lifespan)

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
    intent=classify(text); ctx=store.get_context(row); awb=row["awb"]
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
        t=text.lower()
        day_words=["tomorrow","parso","day after tomorrow","today","aaj","kal","कल","परसों","आज","நாளை","நாளை மறுநாள்","இன்று"]
        if any(x in t for x in day_words) or re.search(r"\b\d{1,2}\s*(?:days?|din|दिन)\b",t):
            ctx["day"]=day
        if slot:
            if not day_ok(ctx.get("day","")):
                msg=localized(lang,"invalid")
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
        if not slot:
            ctx.update(pending_action="reattempt",day=day); store.set_context(cid,ctx); msg=localized(lang,"slot")
        elif not day_ok(day): msg=localized(lang,"invalid")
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
                    msg=localized(lang,"invalid"); store.add_message(cid,"agent",msg); return [{"text":msg}]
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
                await write_action(row,"prepaid",{"payment_mode":"PREPAID"},awb+":prepaid")
                store.update_conversation(cid,status="resolved",state="RESOLVED")
                msg=localized(lang,"prepaid_done")
            elif pending=="rto":
                await write_action(row,"rto",{"reason":"customer_refused"},awb+":rto")
                store.update_conversation(cid,status="resolved",state="RESOLVED"); msg=localized(lang,"rto")
            ctx.pop("pending_action",None); store.set_context(cid,ctx)
        except HTTPException:
            msg=localized(lang,"handoff"); store.update_conversation(cid,status="human_review",state="HUMAN_REVIEW")
        store.add_message(cid,"agent",msg); return [{"text":msg}]
    if pending and is_no(text):
        ctx.pop("pending_action",None); store.set_context(cid,ctx); msg=localized(lang,"handoff")
        store.update_conversation(cid,status="human_review",state="HUMAN_REVIEW"); store.add_message(cid,"agent",msg); return [{"text":msg}]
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
    rows=store.list_conversations(); total=len(rows); resolved=sum(r["status"]=="resolved" for r in rows)
    with store.conn() as db: contacted=db.execute("SELECT COUNT(DISTINCT conversation_id) n FROM messages WHERE role='customer'").fetchone()["n"]
    return {"total":total,"contacted":contacted,"resolved":resolved,"rescued_pct":round(resolved/total*100,2) if total else 0,"human_review":sum(r["status"]=="human_review" for r in rows),"opted_out":sum(r["status"]=="opted_out" for r in rows),"time_to_resolve_seconds":None,"cost_per_rescue_inr":None}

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
    return "<html><body><h1>Dellivery NDR Recovery</h1><p><a href='/chat'>Customer chat</a> | <a href='/docs'>API docs</a></p><div id='metrics'></div><table id='cases'></table><script>async function load(){let m=await fetch('/api/ops/metrics').then(r=>r.json());metrics.innerText='NDRs '+m.total+' · Contacted '+m.contacted+' · Resolved '+m.resolved+' · Rescued '+m.rescued_pct+'%';let a=await fetch('/api/ops/conversations').then(r=>r.json());cases.innerHTML=a.map(x=>'<tr><td>'+x.awb+'</td><td>'+x.brand+'</td><td>'+x.status+'</td><td><a href=/api/ops/conversations/'+x.id+'>View JSON</a></td></tr>').join('')}load();setInterval(load,8000)</script></body></html>"
