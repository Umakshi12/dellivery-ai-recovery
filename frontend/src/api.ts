export type Conversation = {
  id: string; awb: string; brand?: string; language?: string; reason?: string;
  status: string; state?: string; human_takeover?: number | boolean;
  opted_out?: number | boolean; created_at?: string; updated_at?: string; ndr_id?: string;
};
export type ChatMessage = { id?: number; role?: string; text: string; created_at?: string };
export type TimelineEvent = { event: string; detail?: string; created_at?: string };
export type ConversationDetail = { conversation: Conversation; messages: ChatMessage[]; timeline: TimelineEvent[] };
export type Metrics = {
  total: number; contacted: number; replied: number; reply_rate_pct: number; resolved: number; rescued_pct: number;
  reattempt_success_pct: number | null; human_review: number; opted_out: number;
  escalations: number; writes_succeeded: number; wrong_write_backs: number;
  time_to_resolve_seconds: number | null; cost_per_rescue_inr: number | null;
};
const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
export function apiUrl(path: string) { return API_BASE + path; }
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(apiUrl(path), {
    ...init, headers: { "Content-Type": "application/json", ...init?.headers },
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof body.detail === "string" ? body.detail : "Request failed (" + response.status + ")";
    throw new Error(detail);
  }
  return body as T;
}
export const api = {
  get: <T,>(path: string) => request<T>(path),
  post: <T,>(path: string, body: unknown = {}) => request<T>(path, { method: "POST", body: JSON.stringify(body) }),
  put: <T,>(path: string, body: unknown) => request<T>(path, { method: "PUT", body: JSON.stringify(body) }),
};
