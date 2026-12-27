const API = import.meta.env.VITE_API_BASE_URL ?? "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail ?? `Request failed (${response.status})`);
  return body as T;
}

export type Conversation = {
  id: string; awb: string; ndr_id?: string; brand?: string; language?: string;
  reason?: string; status: string; state?: string; updated_at: string;
  human_takeover: boolean; opted_out?: boolean;
};
export type ConversationDetail = {
  conversation: Conversation;
  messages: { id: number; role: string; text: string; created_at: string }[];
  timeline: { id: number; event: string; detail?: string; created_at: string }[];
};
export type MetricSummary = {
  total: number; contacted: number; reply_rate_pct: number; resolved: number;
  rescued_pct: number; reattempt_success_pct?: number | null; human_review: number; opted_out: number;
};

export const api = {
  start: (awb: string) => request<{conversation_id:string;messages:{text:string}[]}>("/api/chat/start", {method:"POST",body:JSON.stringify({awb})}),
  send: (id: string, text: string) => request<{messages:{text:string}[]}>(`/api/chat/${encodeURIComponent(id)}/messages`, {method:"POST",body:JSON.stringify({text})}),
  conversations: () => request<Conversation[]>("/api/ops/conversations"),
  detail: (id: string) => request<ConversationDetail>(`/api/ops/conversations/${encodeURIComponent(id)}`),
  takeover: (id: string, enabled: boolean) => request<any>(`/api/ops/conversations/${encodeURIComponent(id)}/takeover`, {method:"POST",body:JSON.stringify({enabled})}),
  operatorReply: (id: string, text: string) => request<any>(`/api/ops/conversations/${encodeURIComponent(id)}/messages`, {method:"POST",body:JSON.stringify({text})}),
  metrics: () => request<MetricSummary>("/api/ops/metrics"),
};
