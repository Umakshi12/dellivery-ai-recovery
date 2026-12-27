import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { BrowserRouter, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { api, type ChatMessage, type Conversation, type ConversationDetail, type Metrics } from "./api";
import "./styles.css";

const statusLabels: Record<string, string> = {
  active: "Active", resolved: "Resolved", human_review: "Needs review",
  opted_out: "Opted out", closed: "Closed",
};
const dateTime = (value?: string) => value ? new Date(value).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—";
const relative = (value?: string) => {
  if (!value) return "—";
  const seconds = Math.max(0, (Date.now() - new Date(value).getTime()) / 1000);
  if (seconds < 60) return Math.floor(seconds) + "s ago";
  if (seconds < 3600) return Math.floor(seconds / 60) + "m ago";
  if (seconds < 86400) return Math.floor(seconds / 3600) + "h ago";
  return Math.floor(seconds / 86400) + "d ago";
};
const isOn = (value?: number | boolean) => value === true || value === 1;
function ErrorNotice({ message, onClose }: { message: string; onClose?: () => void }) {
  if (!message) return null;
  return <div className="notice error"><span>{message}</span>{onClose && <button className="icon-button" onClick={onClose} aria-label="Dismiss">×</button>}</div>;
}
function StatusPill({ status }: { status: string }) {
  return <span className={"status-pill " + status}>{statusLabels[status] || status.replaceAll("_", " ")}</span>;
}
function MetricCard({ label, value, hint, tone = "" }: { label: string; value: string | number; hint?: string; tone?: string }) {
  return <article className="metric-card"><div className="metric-top"><span>{label}</span><i className={tone}/></div><strong>{value}</strong>{hint && <small>{hint}</small>}</article>;
}
function AppShell() {
  const location = useLocation();
  const title = location.pathname.startsWith("/chat") ? "Customer chat" : location.pathname.startsWith("/settings") ? "Workspace settings" : "Operations";
  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand-lockup"><div className="brand-mark">D</div><div><b>Dellivery</b><span>AI RECOVERY</span></div></div>
      <div className="workspace-label">WORKSPACE</div>
      <nav className="side-nav">
        <NavLink to="/operations"><span className="nav-icon">▦</span>Overview</NavLink>
        <NavLink to="/chat"><span className="nav-icon">◉</span>Customer chat</NavLink>
        <NavLink to="/settings"><span className="nav-icon">⚙</span>Settings</NavLink>
      </nav>
      <div className="sidebar-bottom"><span className="online-dot"/> API-connected pilot <small>Single workspace · Sandbox</small></div>
    </aside>
    <main className="main-area">
      <header className="top-header"><div><div className="breadcrumb">DELLIVERY / WORKSPACE</div><h1>{title}</h1></div><div className="header-right"><span className="env-tag">PILOT ENVIRONMENT</span><a href="/docs" target="_blank" rel="noreferrer">API docs ↗</a></div></header>
      <Routes>
        <Route path="/" element={<OperationsPage/>}/>
        <Route path="/operations" element={<OperationsPage/>}/>
        <Route path="/chat" element={<CustomerChatPage/>}/>
        <Route path="/settings" element={<SettingsPage/>}/>
      </Routes>
    </main>
  </div>;
}

function OperationsPage() {
  const [rows, setRows] = useState<Conversation[]>([]);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [reply, setReply] = useState("");
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const transcriptRef = useRef<HTMLDivElement>(null);

  async function refresh(quiet = false) {
    if (!quiet) setLoading(true);
    try {
      const [list, stats] = await Promise.all([
        api.get<Conversation[]>("/api/ops/conversations"),
        api.get<Metrics>("/api/ops/metrics"),
      ]);
      setRows(list); setMetrics(stats); setLastUpdated(new Date()); setError("");
      if (selected) {
        const found = list.some((item) => item.id === selected);
        if (found) setDetail(await api.get<ConversationDetail>("/api/ops/conversations/" + selected));
        else { setSelected(null); setDetail(null); }
      }
    } catch (e) { setError(e instanceof Error ? e.message : "Unable to load operations data"); }
    finally { setLoading(false); }
  }
  useEffect(() => { void refresh(); const timer = window.setInterval(() => void refresh(true), 10000); return () => window.clearInterval(timer); }, [selected]);
  useEffect(() => { if (transcriptRef.current) transcriptRef.current.scrollTop = transcriptRef.current.scrollHeight; }, [detail]);
  const visible = useMemo(() => rows.filter((row) =>
    (filter === "all" || row.status === filter) &&
    (!query || [row.awb, row.brand, row.reason, row.language].some((v) => (v || "").toLowerCase().includes(query.toLowerCase())))
  ), [rows, filter, query]);

  async function openConversation(id: string) {
    setSelected(id); setBusy(true); setError("");
    try { setDetail(await api.get<ConversationDetail>("/api/ops/conversations/" + id)); }
    catch (e) { setError(e instanceof Error ? e.message : "Unable to load conversation"); }
    finally { setBusy(false); }
  }
  async function toggleTakeover() {
    if (!detail) return;
    const enabled = !isOn(detail.conversation.human_takeover);
    setBusy(true);
    try {
      await api.post("/api/ops/conversations/" + detail.conversation.id + "/takeover", { enabled });
      await openConversation(detail.conversation.id); await refresh(true);
    } catch (e) { setError(e instanceof Error ? e.message : "Takeover update failed"); }
    finally { setBusy(false); }
  }
  async function sendOperatorReply(event: FormEvent) {
    event.preventDefault(); if (!detail || !reply.trim()) return;
    const message = reply.trim(); setBusy(true);
    try {
      await api.post("/api/ops/conversations/" + detail.conversation.id + "/messages", { text: message });
      setReply(""); await openConversation(detail.conversation.id);
    } catch (e) { setError(e instanceof Error ? e.message : "Message could not be sent"); }
    finally { setBusy(false); }
  }
  async function pollNdr() {
    setBusy(true);
    try { const result = await api.post<{ created?: number }>("/api/ops/poll-ndr"); setError(""); await refresh(true); window.alert("NDR sync completed. New conversations: " + (result.created ?? "see queue")); }
    catch (e) { setError(e instanceof Error ? e.message : "NDR sync failed"); }
    finally { setBusy(false); }
  }

  return <div className="page-content">
    <div className="page-intro"><div><p className="eyebrow">LIVE WORKSPACE</p><h2>Delivery recovery overview</h2><p className="muted">Monitor NDR conversations, review customer responses and take over when automation needs help.</p></div><div className="toolbar"><span className="updated-label">{lastUpdated ? "Updated " + lastUpdated.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "Connecting…"}</span><button className="button secondary" onClick={() => void refresh()} disabled={loading}>↻ Refresh</button><button className="button primary" onClick={() => void pollNdr()} disabled={busy}>Sync NDRs</button></div></div>
    <ErrorNotice message={error} onClose={() => setError("")}/>
    <section className="metric-grid">
      <MetricCard label="Total conversations" value={metrics?.total ?? "—"} hint="NDR cases created"/>
      <MetricCard label="Customer reply rate" value={metrics ? metrics.reply_rate_pct + "%" : "—"} hint={(metrics?.replied ?? 0) + " customer replies"}/>
      <MetricCard label="Resolved" value={metrics?.resolved ?? "—"} hint={metrics ? metrics.rescued_pct + "% of total cases" : "Verified resolution"}/>
      <MetricCard label="Human review" value={metrics?.human_review ?? "—"} hint="Requires operator attention" tone="amber"/>
      <MetricCard label="Successful writes" value={metrics?.writes_succeeded ?? "—"} hint="TMS write confirmations"/>
      <MetricCard label="Unverified writes" value={metrics?.wrong_write_backs ?? "—"} hint="Must be reviewed" tone="red"/>
    </section>
    <section className="work-grid">
      <div className="surface queue-panel">
        <div className="surface-heading"><div><h3>Conversation queue</h3><p>{visible.length} of {rows.length} cases</p></div><span className="live-indicator"><i/> LIVE</span></div>
        <div className="queue-controls"><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search AWB, brand or reason…" aria-label="Search conversations"/><select value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter by status"><option value="all">All statuses</option><option value="active">Active</option><option value="human_review">Needs review</option><option value="resolved">Resolved</option><option value="opted_out">Opted out</option><option value="closed">Closed</option></select></div>
        <div className="conversation-list">
          {loading && !rows.length ? <div className="empty-state">Loading conversations…</div> : visible.length ? visible.map((row) =>
            <button key={row.id} className={"conversation-row " + (selected === row.id ? "selected" : "")} onClick={() => void openConversation(row.id)}>
              <div className="conversation-avatar">{(row.brand || row.awb || "D").slice(0, 1).toUpperCase()}</div>
              <div className="conversation-main"><div className="conversation-title"><b>{row.awb}</b><span>{relative(row.updated_at)}</span></div><p>{row.brand || "Unbranded shipment"} · {(row.language || "en").toUpperCase()}</p><small>{row.reason || "Delivery exception"}{isOn(row.human_takeover) ? " · Operator active" : ""}</small></div>
              <StatusPill status={row.status}/>
            </button>
          ) : <div className="empty-state"><b>No conversations found</b><span>Try another filter or sync new NDRs.</span></div>}
        </div>
      </div>
      <div className="surface detail-panel">
        {!detail ? <div className="detail-empty"><div className="empty-icon">▤</div><h3>Select a conversation</h3><p>Choose a case from the queue to inspect the transcript, shipment context and event history.</p></div> :
          <>
            <div className="detail-heading"><div><p className="eyebrow">SHIPMENT CASE</p><h3>{detail.conversation.awb}</h3><p>{detail.conversation.brand || "Unbranded"} · {detail.conversation.reason || "Delivery exception"}</p></div><StatusPill status={detail.conversation.status}/></div>
            <div className="detail-meta"><div><span>Language</span><b>{(detail.conversation.language || "en").toUpperCase()}</b></div><div><span>Agent state</span><b>{detail.conversation.state || "—"}</b></div><div><span>Last activity</span><b>{relative(detail.conversation.updated_at)}</b></div></div>
            <div className="transcript" ref={transcriptRef}>
              {detail.messages.length ? detail.messages.map((message, index) => <div key={message.id ?? index} className={"message-line " + (message.role === "customer" ? "incoming" : "outgoing")}><div className="message-bubble"><p>{message.text}</p><small>{message.role === "customer" ? "CUSTOMER" : "DELLIVERY"} · {dateTime(message.created_at)}</small></div></div>) : <div className="empty-state">No messages in this conversation.</div>}
            </div>
            <div className="timeline-block"><h4>Recent activity</h4><div className="timeline-list">{detail.timeline.slice(0, 8).map((item, index) => <div className="timeline-item" key={index}><i/><div><b>{item.event.replaceAll("_", " ")}</b><span>{item.detail || "Event recorded"} · {relative(item.created_at)}</span></div></div>)}</div></div>
            <div className="operator-controls"><div className="operator-state"><span className={isOn(detail.conversation.human_takeover) ? "state-dot amber" : "state-dot"}/><div><b>{isOn(detail.conversation.human_takeover) ? "Human takeover active" : "Automation active"}</b><small>{isOn(detail.conversation.human_takeover) ? "Operator messages go directly to the customer." : "Take over to send a manual customer reply."}</small></div></div><button className={"button " + (isOn(detail.conversation.human_takeover) ? "secondary" : "warning")} onClick={() => void toggleTakeover()} disabled={busy}>{isOn(detail.conversation.human_takeover) ? "Resume automation" : "Take over"}</button></div>
            <form className="operator-reply" onSubmit={sendOperatorReply}><textarea value={reply} onChange={(e) => setReply(e.target.value)} placeholder={isOn(detail.conversation.human_takeover) ? "Write a customer reply…" : "Enable human takeover to reply"} disabled={!isOn(detail.conversation.human_takeover) || busy}/><button className="button primary" disabled={!isOn(detail.conversation.human_takeover) || busy || !reply.trim()}>Send reply ↑</button></form>
          </>
        }
      </div>
    </section>
    <p className="footnote">Pilot metrics are based on the data currently stored by the backend. Delivery outcomes and cost per rescue are not inferred when source data is unavailable.</p>
  </div>;
}

function CustomerChatPage() {
  const [awb, setAwb] = useState("DLV-DEMO-001");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const feed = useRef<HTMLDivElement>(null);
  useEffect(() => { if (feed.current) feed.current.scrollTop = feed.current.scrollHeight; }, [messages]);
  async function start(event: FormEvent) {
    event.preventDefault(); if (!awb.trim()) return;
    setBusy(true); setError("");
    try {
      const result = await api.post<{ conversation_id: string; messages: ChatMessage[] }>("/api/chat/start", { awb: awb.trim() });
      setConversationId(result.conversation_id); setMessages(result.messages || []);
    } catch (e) { setError(e instanceof Error ? e.message : "Could not start chat"); }
    finally { setBusy(false); }
  }
  async function send(event: FormEvent) {
    event.preventDefault(); if (!conversationId || !message.trim()) return;
    const text = message.trim(); setMessage(""); setMessages((old) => [...old, { role: "customer", text }]); setBusy(true); setError("");
    try {
      const result = await api.post<{ messages: ChatMessage[] }>("/api/chat/" + conversationId + "/messages", { text });
      setMessages((old) => [...old, ...(result.messages || [])]);
    } catch (e) { setError(e instanceof Error ? e.message : "Message failed"); setMessage(text); }
    finally { setBusy(false); }
  }
  return <div className="page-content chat-page"><div className="page-intro"><div><p className="eyebrow">CUSTOMER EXPERIENCE</p><h2>Delivery support chat</h2><p className="muted">A separate customer-facing experience backed by the existing FastAPI chat endpoints.</p></div></div><ErrorNotice message={error} onClose={() => setError("")}/>
    <div className="chat-layout"><section className="chat-preview"><div className="chat-top"><div className="chat-brand-icon">D</div><div><b>Dellivery Support</b><span><i/> {conversationId ? "Connected · AI delivery agent" : "Online · Delivery assistance"}</span></div><span className="secure-tag">SUPPORT</span></div>
      {!conversationId ? <form className="chat-start" onSubmit={start}><div className="chat-illustration">↗</div><p className="eyebrow">DELIVERY EXCEPTION</p><h3>Let's get your delivery back on track.</h3><p>Enter your shipment tracking ID to connect with the delivery recovery assistant.</p><label htmlFor="awb">Tracking ID / AWB</label><input id="awb" value={awb} onChange={(e) => setAwb(e.target.value)} placeholder="e.g. DLV-DEMO-001"/><button className="button primary full" disabled={busy || !awb.trim()}>{busy ? "Connecting…" : "Start conversation"}</button><small>Demo shipment: DLV-DEMO-001</small></form> :
        <><div className="chat-context"><span>Shipment</span><b>{awb}</b><button onClick={() => { setConversationId(null); setMessages([]); }} className="text-button">New chat</button></div><div className="chat-feed" ref={feed}>{messages.map((item, index) => <div key={item.id ?? index} className={"chat-message " + (item.role === "customer" ? "mine" : "theirs")}><div>{item.text}<small>{item.role === "customer" ? "You" : "Dellivery Support"} · {dateTime(item.created_at)}</small></div></div>)}{busy && <div className="typing-label">Dellivery is responding…</div>}</div><form className="chat-compose" onSubmit={send}><input value={message} onChange={(e) => setMessage(e.target.value)} placeholder="Write your message…" disabled={busy}/><button className="button primary" disabled={busy || !message.trim()}>Send ↑</button></form></>}
    </section><aside className="chat-info"><p className="eyebrow">WHAT YOU CAN DO</p><h3>One place to resolve a delivery issue.</h3><div className="info-feature"><b>↻ Reschedule delivery</b><span>Choose a suitable day and delivery slot.</span></div><div className="info-feature"><b>⌖ Correct delivery address</b><span>Share updated address details for validation.</span></div><div className="info-feature"><b>₹ Switch to online payment</b><span>Request a prepaid payment option where supported.</span></div><div className="info-feature"><b>♧ Talk to operations</b><span>A human operator can take over when needed.</span></div><p className="privacy-note">Never share OTPs or payment credentials in chat. Shipment changes are confirmed by the delivery system.</p></aside></div>
  </div>;
}

function SettingsPage() {
  const [brands, setBrands] = useState<Record<string, { tone?: string; allowed_actions?: string[]; languages?: string[] }>>({});
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => { api.get<Record<string, { tone?: string; allowed_actions?: string[]; languages?: string[] }>>("/api/ops/brands").then(setBrands).catch((e) => setError(e instanceof Error ? e.message : "Unable to load brand settings")).finally(() => setLoading(false)); }, []);
  return <div className="page-content"><div className="page-intro"><div><p className="eyebrow">CONFIGURATION</p><h2>Workspace settings</h2><p className="muted">Brand-level agent configuration currently exposed by the pilot API.</p></div></div><ErrorNotice message={error}/><section className="surface settings-surface"><div className="surface-heading"><div><h3>Brand configurations</h3><p>Allowed actions and supported languages per brand.</p></div></div>{loading ? <div className="empty-state">Loading settings…</div> : Object.keys(brands).length ? Object.entries(brands).map(([brand, config]) => <div className="brand-setting" key={brand}><b>{brand}</b><span>Tone: {config.tone || "helpful"}</span><span>Actions: {(config.allowed_actions || []).join(", ") || "Default policy"}</span><span>Languages: {(config.languages || []).join(", ") || "Default"}</span></div>) : <div className="empty-state"><b>No brand overrides configured</b><span>The backend default policy is active until a brand-specific configuration is saved.</span></div>}</section><div className="notice warning-notice"><b>Security prerequisite before production</b><span>The current pilot API does not yet enforce operator authentication or tenant-level authorization. Do not expose the operations workspace publicly until backend auth and tenant isolation are implemented.</span></div></div>;
}

function App() {
  return <BrowserRouter><AppShell/></BrowserRouter>;
}
export default App;
