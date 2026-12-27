import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties, type FormEvent, type PointerEvent as ReactPointerEvent } from "react";
import { api, type Conversation, type ConversationDetail, type MetricSummary } from "./api";

type ChatMessage = { text: string; mine?: boolean };
type View = "operations" | "customer";

const statusLabel: Record<string, string> = {
  active: "Active", resolved: "Resolved", human_review: "Needs review",
  opted_out: "Opted out", closed: "Closed",
};

function formatDuration(seconds: number) {
  if (seconds < 60) return seconds < 1 ? "<1s" : `${seconds}s`;
  if (seconds < 3600) return `${Math.round(seconds / 60)} min`;
  return `${(seconds / 3600).toFixed(1)} h`;
}

function Metric({ label, value, detail, bar, active, onClick }: {
  label: string; value: string | number; detail?: string;
  bar?: number; active?: boolean; onClick?: () => void;
}) {
  return <button type="button" className={active ? "metric-card selected" : "metric-card"} onClick={onClick} aria-pressed={active}>
    <span>{label}</span>
    <strong>{value ?? "—"}</strong>
    {detail && <small className="metric-detail">{detail}</small>}
    {bar !== undefined && <i className="metric-bar" aria-hidden><b style={{ width: `${Math.max(2, Math.round(bar))}%` }} /></i>}
  </button>;
}

export default function App() {
  const [view, setView] = useState<View>("customer");
  const [operatorReady, setOperatorReady] = useState(false);
  const [operatorUser, setOperatorUser] = useState("");
  const [operatorPassword, setOperatorPassword] = useState("");
  const [loginBusy, setLoginBusy] = useState(false);
  const [rows, setRows] = useState<Conversation[]>([]);
  const [metrics, setMetrics] = useState<MetricSummary | null>(null);
  const [selected, setSelected] = useState<ConversationDetail | null>(null);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("all");
  const [language, setLanguage] = useState("all");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [reply, setReply] = useState("");
  const [awb, setAwb] = useState("DLV-DEMO-001");
  const [conversationId, setConversationId] = useState("");
  const [chat, setChat] = useState<ChatMessage[]>([]);
  const [chatBusy, setChatBusy] = useState(false);
  const [wizardAction, setWizardAction] = useState("");
  const [timelineOpen, setTimelineOpen] = useState(false);
  const [kpisExpanded, setKpisExpanded] = useState(false);
  const [chatSuppressed, setChatSuppressed] = useState(false);
  const [queueHidden, setQueueHidden] = useState(false);
  const [queueWidth, setQueueWidth] = useState(380);
  const queueRef = useRef<HTMLElement>(null);
  const kpiRef = useRef<HTMLElement>(null);
  const workspaceRef = useRef<HTMLElement>(null);

  // Keep the sticky KPI block and the two work panels sharing the viewport:
  // the workspace height is derived from the live KPI height (it grows on expand).
  useEffect(() => {
    const grid = kpiRef.current;
    if (!grid || typeof ResizeObserver === "undefined") return;
    const apply = () => {
      const height = grid.getBoundingClientRect().height;
      if (height > 0) document.documentElement.style.setProperty("--kpi-offset", `${Math.round(345 + (height - 124))}px`);
    };
    apply();
    const observer = new ResizeObserver(apply);
    observer.observe(grid);
    return () => observer.disconnect();
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [list, summary] = await Promise.all([api.conversations(), api.metrics()]);
      setRows(list);
      setMetrics(summary);
      setError("");
    } catch (e) {
      setError((e as Error).message || "Could not reach the API");
    }
  }, []);

  const openConversation = useCallback(async (id: string) => {
    try {
      const detail = await api.detail(id);
      setSelected(detail);
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    if (view !== "operations" || !operatorReady) return;
    void refresh();
    const timer = window.setInterval(() => void refresh(), 8000);
    return () => window.clearInterval(timer);
  }, [view, refresh]);

  useEffect(() => {
    if (!timelineOpen) return;
    const onKeyDown = (event: KeyboardEvent) => { if (event.key === "Escape") setTimelineOpen(false); };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [timelineOpen]);

  const filtered = useMemo(() => rows.filter((row) => {
    const q = query.trim().toLowerCase();
    const matchesQuery = !q || [row.awb, row.brand, row.reason, row.ndr_id]
      .some((v) => String(v ?? "").toLowerCase().includes(q));
    return matchesQuery && (status === "all" || row.status === status)
      && (language === "all" || row.language === language);
  }), [rows, query, status, language]);

  const total = metrics?.total ?? 0;
  const share = (n?: number) => (total > 0 && n != null ? (n / total) * 100 : 0);

  // Clicking a KPI scopes the recovery queue to that segment (the status
  // dropdown stays in sync) and brings the queue into view.
  function focusQueue(key: string) {
    setStatus((current) => (key !== "all" && current === key ? "all" : key));
    setQueueHidden(false);
    // Wait a tick so the panel is rendered again before scrolling to it.
    window.setTimeout(() => queueRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
  }

  // Drag the divider between the queue and the case panel to resize them.
  function startQueueResize(event: ReactPointerEvent<HTMLDivElement>) {
    event.preventDefault();
    const startX = event.clientX;
    const startWidth = queueWidth;
    const workspace = workspaceRef.current;
    const max = Math.max(360, Math.min(780, (workspace?.clientWidth ?? 1240) - 480));
    const onMove = (move: PointerEvent) => {
      setQueueWidth(Math.max(300, Math.min(max, startWidth + (move.clientX - startX))));
    };
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      document.body.classList.remove("resizing");
    };
    document.body.classList.add("resizing");
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  }

  async function toggleTakeover() {
    if (!selected) return;
    setLoading(true);
    try {
      await api.takeover(selected.conversation.id, !selected.conversation.human_takeover);
      await openConversation(selected.conversation.id);
      await refresh();
    } catch (e) { setError((e as Error).message); }
    finally { setLoading(false); }
  }

  async function sendOperatorReply() {
    if (!selected || !reply.trim()) return;
    setLoading(true);
    try {
      // The backend rejects operator replies unless the case is taken over,
      // so the first reply takes over automatically instead of 409-ing.
      if (!selected.conversation.human_takeover) await api.takeover(selected.conversation.id, true);
      await api.operatorReply(selected.conversation.id, reply.trim());
      setReply("");
      await openConversation(selected.conversation.id);
      await refresh();
    } catch (e) { setError((e as Error).message); }
    finally { setLoading(false); }
  }

  async function startChat() {
    setChatBusy(true); setError("");
    try {
      const result = await api.start(awb.trim());
      setConversationId(result.conversation_id);
      setChat(result.messages ?? []);
      setChatSuppressed(Boolean(result.opted_out));
      setWizardAction("");
    } catch (e) { setError((e as Error).message); }
    finally { setChatBusy(false); }
  }

  async function sendCustomerText(text: string) {
    if (!conversationId || !text.trim() || chatBusy) return;
    setReply("");
    setChat((old) => [...old, { text: text.trim(), mine: true }]);
    setChatBusy(true);
    try {
      const result = await api.send(conversationId, text.trim());
      const replies = result.messages ?? [];
      if (replies.length === 0) {
        // Opted-out or closed conversations are suppressed server-side; say so
        // instead of leaving the customer staring at an unanswered message.
        setChatSuppressed(true);
        setChat((old) => [...old, { text: "This conversation has opted out or been closed, so the assistant will not reply again." }]);
      } else {
        setChat((old) => [...old, ...replies]);
      }
    } catch (e) { setError((e as Error).message); }
    finally { setChatBusy(false); }
  }

  async function sendCustomerMessage() {
    if (!reply.trim()) return;
    await sendCustomerText(reply.trim());
  }

  const lastAgentText = [...chat].reverse().find((message) => !message.mine)?.text.toLowerCase() ?? "";
  const awaitingSlot = wizardAction === "reattempt" && /(which day|what day|day and time|slot|कौन सा दिन|किस दिन|எந்த நாள்)/i.test(lastAgentText);
  const awaitingConfirmation = /(confirm|shall i|should i|proceed|continue|पुष्टि|உறுதிப்படுத்த|தொடரலாமா)/i.test(lastAgentText);
  const quickReplies = awaitingSlot
    ? ["Tomorrow morning", "Tomorrow afternoon", "Tomorrow evening"]
    : (awaitingConfirmation && wizardAction ? ["Yes, confirm", "No, cancel"] : []);

  async function handleOperatorLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoginBusy(true); setError("");
    try {
      await api.authenticate(operatorUser.trim(), operatorPassword);
      setOperatorReady(true); setOperatorPassword("");
      await refresh();
    } catch (e) {
      api.clearOperatorCredentials();
      setError((e as Error).message || "Operator sign-in failed");
    } finally { setLoginBusy(false); }
  }

  function handleOperatorLogout() {
    api.clearOperatorCredentials();
    setOperatorReady(false); setSelected(null); setRows([]); setMetrics(null);
    setOperatorPassword(""); setTimelineOpen(false);
  }

  return <div className="app-shell">
    <header className="topbar">
      <a className="brand" href="#"><span className="brand-mark">D</span><span>Dellivery <em>AI Recovery</em></span></a>
      <div className="topbar-right">
        <span className="live-indicator"><i /> Pilot workspace</span>
        <nav>
          <button className={view === "operations" ? "nav-button active" : "nav-button"} onClick={() => { setView("operations"); setReply(""); setTimelineOpen(false); }}>Operations</button>
          <button className={view === "customer" ? "nav-button active" : "nav-button"} onClick={() => { setView("customer"); setReply(""); setTimelineOpen(false); }}>Customer demo</button>
          {operatorReady && <button className="nav-button" onClick={handleOperatorLogout}>Sign out</button>}
        </nav>
      </div>
    </header>

    {error && <div className="alert" role="alert"><span>{error}</span><button onClick={() => setError("")}>Dismiss</button></div>}

    {view === "operations" && !operatorReady ? <section className="operator-login panel">
      <p className="eyebrow">RESTRICTED AREA</p><h1>Operator sign in</h1>
      <p className="subheading">Enter the operator credentials configured in the backend environment.</p>
      <form onSubmit={handleOperatorLogin}>
        <label>Username<input autoComplete="username" value={operatorUser} onChange={(e) => setOperatorUser(e.target.value)} required /></label>
        <label>Password<input type="password" autoComplete="current-password" value={operatorPassword} onChange={(e) => setOperatorPassword(e.target.value)} required /></label>
        <button className="button primary" type="submit" disabled={loginBusy || !operatorUser.trim() || !operatorPassword}>{loginBusy ? "Signing in…" : "Sign in to operations"}</button>
      </form>
    </section> : view === "operations" ? <>
      <section className="page-heading">
        <div><p className="eyebrow">CONTROL ROOM / NDR RECOVERY</p><h1>Operations overview</h1><p className="subheading">Monitor failed deliveries, conversations and recovery outcomes.</p></div>
        <div className="page-heading-actions">
          <button className={kpisExpanded ? "button secondary active" : "button secondary"} onClick={() => setKpisExpanded((open) => !open)} aria-expanded={kpisExpanded}>{kpisExpanded ? "▴ Collapse KPIs" : "▾ Expand KPIs"}</button>
          {queueHidden && <button className="button secondary" onClick={() => setQueueHidden(false)}>☰ Show recovery queue</button>}
          <button className="button secondary" onClick={() => void refresh()} disabled={loading}>↻ Refresh data</button>
        </div>
      </section>

      <section className={kpisExpanded ? "metrics-grid expanded" : "metrics-grid"} ref={kpiRef}>
        <Metric label="NDR conversations" value={metrics?.total ?? "—"}
          detail={kpisExpanded && metrics ? `${metrics.contacted} contacted · ${metrics.reply_rate_pct ?? 0}% reply rate` : undefined}
          bar={kpisExpanded ? 100 : undefined} active={status === "all"} onClick={() => focusQueue("all")} />
        <Metric label="Contacted" value={metrics?.contacted ?? "—"}
          detail={kpisExpanded && metrics ? `${metrics.reply_rate_pct ?? 0}% reply rate · reattempt success ${metrics.reattempt_success_pct ?? 0}%` : undefined}
          bar={kpisExpanded ? share(metrics?.contacted) : undefined} onClick={() => focusQueue("all")} />
        <Metric label="Resolved" value={metrics?.resolved ?? "—"}
          detail={kpisExpanded && metrics ? `${metrics.rescued_pct ?? 0}% rescued · median resolve ${metrics.time_to_resolve_seconds != null ? formatDuration(metrics.time_to_resolve_seconds) : "—"}` : undefined}
          bar={kpisExpanded ? share(metrics?.resolved) : undefined} active={status === "resolved"} onClick={() => focusQueue("resolved")} />
        <Metric label="Human review" value={metrics?.human_review ?? "—"}
          detail={kpisExpanded && metrics ? `${metrics.escalations ?? 0} escalations need an operator` : undefined}
          bar={kpisExpanded ? share(metrics?.human_review) : undefined} active={status === "human_review"} onClick={() => focusQueue("human_review")} />
        <Metric label="Opted out" value={metrics?.opted_out ?? "—"}
          detail={kpisExpanded ? "No further agent messages" : undefined}
          bar={kpisExpanded ? share(metrics?.opted_out) : undefined} active={status === "opted_out"} onClick={() => focusQueue("opted_out")} />
      </section>

      <main className={`workspace${kpisExpanded ? " kpis-expanded" : ""}${queueHidden ? " queue-hidden" : ""}`} ref={workspaceRef} style={{ "--queue-w": `${queueWidth}px` } as CSSProperties}>
        <section className="panel queue-panel" ref={queueRef}>
          <div className="panel-heading"><div><p className="eyebrow">INBOX</p><h2>Recovery queue <span className="count">{filtered.length}</span></h2></div><div className="panel-heading-right"><span className="refresh-note">Auto refresh · 8 sec</span><button className="text-button" onClick={() => setQueueHidden(true)} title="Hide the recovery queue">Hide ⇥</button></div></div>
          <label className="search-box"><span>⌕</span><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search AWB, brand, NDR…" /></label>
          <div className="filters">
            <select aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="all">All statuses</option><option value="active">Active</option><option value="resolved">Resolved</option><option value="human_review">Needs review</option><option value="opted_out">Opted out</option><option value="closed">Closed</option>
            </select>
            <select aria-label="Filter by language" value={language} onChange={(e) => setLanguage(e.target.value)}>
              <option value="all">All languages</option><option value="en">English</option><option value="hi">Hindi</option><option value="hinglish">Hinglish</option><option value="ta">Tamil</option>
            </select>
          </div>
          <div className="queue-list">
            {filtered.length === 0 ? <div className="empty-state"><span>◎</span><b>No conversations found</b><small>Try changing the filters or search query.</small></div> :
              filtered.map((row) => <button key={row.id} className={selected?.conversation.id === row.id ? "queue-item selected" : "queue-item"} onClick={() => void openConversation(row.id)}>
                <span className="queue-item-top"><b>{row.awb}</b><span className={`status-tag ${row.status}`}>{statusLabel[row.status] ?? row.status}</span></span>
                <span className="queue-item-meta">{row.brand || "Unbranded"} <i>·</i> {row.language || "en"} <i>·</i> {row.reason || "NDR"}</span>
                <span className="queue-item-bottom">{row.human_takeover ? "● Operator handling" : "Agent handling"}<time>{new Date(row.updated_at).toLocaleString()}</time></span>
              </button>)}
          </div>
        </section>

        {!queueHidden && <div className="panel-resizer" role="separator" aria-orientation="vertical" aria-label="Drag to resize the recovery queue"
          onPointerDown={startQueueResize}
          onKeyDown={(e) => {
            if (e.key === "ArrowLeft") { e.preventDefault(); setQueueWidth((w) => Math.max(300, w - 24)); }
            if (e.key === "ArrowRight") { e.preventDefault(); setQueueWidth((w) => Math.min(780, w + 24)); }
          }} />}

        <section className="panel detail-panel">
          {!selected ? <div className="empty-state detail-empty"><span>↖</span><b>Select a shipment</b><small>Choose a case from the queue to inspect its conversation; open the timeline from the case header.</small></div> : <>
            <div className="detail-heading">
              <div><p className="eyebrow">SHIPMENT CASE</p><h2>{selected.conversation.awb}</h2><p className="detail-meta">{selected.conversation.brand || "Unbranded"} · {selected.conversation.reason || "NDR"} · {selected.conversation.language || "en"}</p></div>
              <div className="detail-heading-actions">
                <button className={timelineOpen ? "button secondary case-timeline-toggle active" : "button secondary case-timeline-toggle"} onClick={() => setTimelineOpen((open) => !open)} aria-expanded={timelineOpen}>◷ Timeline <span>{selected.timeline.length}</span></button>
                <span className={`status-tag ${selected.conversation.status}`}>{statusLabel[selected.conversation.status] ?? selected.conversation.status}</span>
              </div>
            </div>
            <div className="case-facts"><div><small>NDR ID</small><b>{selected.conversation.ndr_id || "—"}</b></div><div><small>Conversation state</small><b>{selected.conversation.state || "—"}</b></div><div><small>Updated</small><b>{new Date(selected.conversation.updated_at).toLocaleString()}</b></div></div>
            <div className="transcript-heading"><b>Conversation</b><span>PII is redacted in stored history</span></div>
            <div className="transcript">
              {selected.messages.map((message) => <div key={message.id} className={message.role === "customer" ? "message inbound" : "message outbound"}><span>{message.role === "customer" ? "Customer" : "Assistant"}</span><p>{message.text}</p><time>{new Date(message.created_at).toLocaleTimeString()}</time></div>)}
            </div>
            <div className="operator-controls">
              <button className={selected.conversation.human_takeover ? "button secondary" : "button warning"} onClick={() => void toggleTakeover()} disabled={loading}>{selected.conversation.human_takeover ? "Resume automation" : "Take over conversation"}</button>
              <div className="reply-composer">
                <input value={reply} onChange={(e) => setReply(e.target.value)} onKeyDown={(e) => e.key === "Enter" && void sendOperatorReply()}
                  placeholder={selected.conversation.human_takeover ? "Write an operator response…" : "Reply as operator — your first message takes over from the agent…"} />
                <button className="button primary" onClick={() => void sendOperatorReply()} disabled={loading || !reply.trim()}>Send</button>
              </div>
              {!selected.conversation.human_takeover && <small className="composer-hint">Sending takes over this conversation from the agent</small>}
            </div>
          </>}
        </section>
      </main>

      {timelineOpen && selected && <>
        <div className="drawer-backdrop" onClick={() => setTimelineOpen(false)} />
        <aside className="timeline-drawer" role="dialog" aria-label="Shipment timeline">
          <div className="timeline-drawer-head">
            <div><p className="eyebrow">SHIPMENT</p><h3>Timeline</h3></div>
            <button className="drawer-close" onClick={() => setTimelineOpen(false)} aria-label="Close timeline">✕</button>
          </div>
          <div className="timeline-drawer-meta"><span>{selected.conversation.awb}</span><span>{selected.timeline.length} events</span></div>
          <div className="timeline-drawer-body">
            {selected.timeline.length === 0 ? <div className="empty-state"><span>◎</span><b>No events yet</b><small>Shipment events appear here as the case progresses.</small></div> :
              selected.timeline.map((event) => <div className="timeline-event" key={event.id}><i /><div><b>{event.event.replace(/_/g, " ")}</b><small>{event.detail || "Event recorded"}</small></div><time>{new Date(event.created_at).toLocaleTimeString()}</time></div>)}
          </div>
        </aside>
      </>}
    </> : <section className="customer-demo panel">
      <div className="demo-intro"><p className="eyebrow">CUSTOMER EXPERIENCE / SANDBOX</p><h1>Delivery recovery chat</h1><p className="subheading">Test the multilingual recovery conversation against a shipment in your configured TMS.</p></div>
      {!conversationId ? <div className="demo-start"><label>Shipment AWB<input value={awb} onChange={(e) => setAwb(e.target.value)} placeholder="Enter AWB" /></label><button className="button primary" onClick={() => void startChat()} disabled={chatBusy || !awb.trim()}>Start conversation</button><small>Demo AWB works only when demo mode is enabled; live AWBs require TMS credentials on the backend.</small></div> : <>
        <div className="chat-topline"><span>Shipment <b>{awb}</b></span><button className="text-button" onClick={() => { setConversationId(""); setChat([]); setReply(""); setWizardAction(""); setChatSuppressed(false); }}>Start new chat</button></div>
        <div className="customer-transcript">{chat.map((message, i) => <div key={i} className={message.mine ? "message outbound" : "message inbound"}><span>{message.mine ? "You" : "Dellivery assistant"}</span><p>{message.text}</p></div>)}</div>
        {!wizardAction ? <div className="chat-wizard">
          <p className="wizard-label">HOW CAN WE HELP WITH YOUR DELIVERY?</p>
          <div className="wizard-options">
            <button disabled={chatBusy || chatSuppressed} onClick={() => { setWizardAction("reattempt"); void sendCustomerText("I want to reschedule delivery tomorrow"); }}>Reschedule delivery</button>
            <button disabled={chatBusy || chatSuppressed} onClick={() => { setWizardAction("address"); void sendCustomerText("I need to update my delivery address"); }}>Update address</button>
            <button disabled={chatBusy || chatSuppressed} onClick={() => { setWizardAction("prepaid"); void sendCustomerText("I want to pay online"); }}>Pay online</button>
            <button disabled={chatBusy || chatSuppressed} onClick={() => { setWizardAction("rto"); void sendCustomerText("I want to return it"); }}>Return parcel</button>
          </div>
          {chatSuppressed && <p className="wizard-help">This number is suppressed from further agent messages, so the guided options are disabled. Start a new chat to test with another conversation.</p>}
        </div> : <div className="chat-wizard">
          <div className="wizard-heading"><span className="wizard-label">GUIDED RECOVERY</span><button className="text-button" onClick={() => setWizardAction("")}>Change request</button></div>
          {wizardAction === "address" && <p className="wizard-help">Enter house or flat number, street, nearby landmark and 6-digit PIN code. The address is checked before any update.</p>}
          {quickReplies.length > 0 && <div className="wizard-options quick-replies">{quickReplies.map((choice) => <button key={choice} disabled={chatBusy || chatSuppressed} onClick={() => void sendCustomerText(choice)}>{choice}</button>)}</div>}
        </div>}
        <div className="reply-composer"><input value={reply} onChange={(e) => setReply(e.target.value)} onKeyDown={(e) => e.key === "Enter" && void sendCustomerMessage()} disabled={chatSuppressed} placeholder={chatSuppressed ? "Replies are suppressed for this conversation…" : (wizardAction === "address" ? "Enter address, landmark and PIN…" : "Or type in English, Hindi, Hinglish or Tamil…")} /><button className="button primary" onClick={() => void sendCustomerMessage()} disabled={chatBusy || chatSuppressed || !reply.trim()}>Send</button></div>
      </>}
    </section>}
    <footer><span>Dellivery AI Recovery</span><span>Human control · Verified TMS actions · PII minimisation</span></footer>
  </div>;
}
