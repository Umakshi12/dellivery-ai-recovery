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

export const api = {
  start: (awb: string) => request<{conversation_id:string;messages:{text:string}[]}>("/api/chat/start", {method:"POST",body:JSON.stringify({awb})}),
  send: (id: string, text: string) => request<{messages:{text:string}[]}>(
    `/api/chat/${id}/messages`, {method:"POST",body:JSON.stringify({text})}),
  conversations: () => request<any[]>("/api/ops/conversations"),
  detail: (id: string) => request<any>(`/api/ops/conversations/${id}`),
  takeover: (id: string, enabled: boolean) => request<any>(`/api/ops/conversations/${id}/takeover`, {method:"POST",body:JSON.stringify({enabled})}),
  operatorReply: (id: string, text: string) => request<any>(`/api/ops/conversations/${id}/messages`, {method:"POST",body:JSON.stringify({text})}),
  metrics: () => request<any>("/api/ops/metrics"),
};