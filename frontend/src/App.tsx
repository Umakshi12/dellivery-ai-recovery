import { useEffect, useState } from "react";
import { api } from "./api";

type Message = { text: string; mine?: boolean };
export default function App() {
  const [view,setView]=useState<"chat"|"ops">("chat");
  const [awb,setAwb]=useState("DLV-DEMO-001");
  const [cid,setCid]=useState("");
  const [messages,setMessages]=useState<Message[]>([]);
  const [draft,setDraft]=useState("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [rows,setRows]=useState<any[]>([]);
  const [selected,setSelected]=useState<any>(null);
  const [metrics,setMetrics]=useState<any>(null);

  async function start(){setBusy(true);setError("");try{const r=await api.start(awb.trim());setCid(r.conversation_id);setMessages(r.messages??[]);}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  async function send(){if(!cid||!draft.trim())return;const text=draft.trim();setDraft("");setMessages(m=>[...m,{text,mine:true}]);setBusy(true);try{const r=await api.send(cid,text);setMessages(m=>[...m,...(r.messages??[])]);}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  async function refreshOps(){try{const [r,m]=await Promise.all([api.conversations(),api.metrics()]);setRows(r);setMetrics(m);}catch(e){setError((e as Error).message);}}
  async function open(id:string){try{setSelected(await api.detail(id));}catch(e){setError((e as Error).message);}}
  useEffect(()=>{if(view==="ops"){void refreshOps();const t=setInterval(()=>void refreshOps(),8000);return()=>clearInterval(t);}},[view]);
  async function toggleTakeover(){if(!selected)return;await api.takeover(selected.conversation.id,!selected.conversation.human_takeover);await open(selected.conversation.id);await refreshOps();}
  async function replyAsOperator(){if(!selected||!draft.trim())return;await api.operatorReply(selected.conversation.id,draft.trim());setDraft("");await open(selected.conversation.id);}
  return <main className="shell">
    <header><div><b>Dellivery</b><span> AI Recovery</span></div><nav><button className={view==="chat"?"active":""} onClick={()=>setView("chat")}>Customer chat</button><button className={view==="ops"?"active":""} onClick={()=>setView("ops")}>Operations</button></nav></header>
    {error&&<p className="error">{error}</p>}
    {view==="chat"?<section className="chat panel"><h1>Delivery support</h1><p className="muted">Resolve a failed delivery with the recovery assistant.</p>
      {!cid?<div className="start"><input value={awb} onChange={e=>setAwb(e.target.value)} placeholder="Tracking ID / AWB"/><button disabled={busy} onClick={start}>Start conversation</button></div>:
      <><div className="transcript">{messages.map((m,i)=><div key={i} className={m.mine?"bubble mine":"bubble"}>{m.text}</div>)}</div><div className="composer"><input value={draft} onChange={e=>setDraft(e.target.value)} onKeyDown={e=>e.key==="Enter"&&void send()} placeholder="Type a message"/><button disabled={busy} onClick={send}>Send</button></div></>}
    </section>:<section className="ops"><div className="metrics">{metrics&&Object.entries({Conversations:metrics.total,Contacted:metrics.contacted,Resolved:metrics.resolved,"Human review":metrics.human_review,"Opted out":metrics.opted_out}).map(([k,v])=><article className="panel" key={k}><small>{k}</small><strong>{String(v)}</strong></article>)}</div><div className="columns"><section className="panel"><h2>Conversations</h2>{rows.map(r=><button className="case" key={r.id} onClick={()=>open(r.id)}><b>{r.awb}</b><span>{r.brand} · {r.status}</span></button>)}</section><section className="panel"><h2>Case details</h2>{selected?<><p><b>{selected.conversation.awb}</b> · {selected.conversation.status}</p><div className="transcript">{selected.messages.map((m:any)=><div className={m.role==="customer"?"bubble":"bubble mine"} key={m.id}>{m.text}</div>)}</div><button onClick={toggleTakeover}>{selected.conversation.human_takeover?"Resume automation":"Take over"}</button>{selected.conversation.human_takeover&&<div className="composer"><input value={draft} onChange={e=>setDraft(e.target.value)} placeholder="Operator reply"/><button onClick={replyAsOperator}>Send</button></div>}</>:<p className="muted">Choose a conversation.</p>}</section></div></section>}
  </main>;
}