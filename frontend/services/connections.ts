import type { ConnectionSummary, EmailConnection, MessagePage, Paginated } from "@/types/api";
import { apiFetch } from "./api";

const BASE = "/email-connections";

export const connectionsService = {
  list: () => apiFetch<Paginated<EmailConnection>>(`${BASE}/?page_size=100`),
  summary: () => apiFetch<ConnectionSummary>(`${BASE}/summary/`),
  /** Asks the backend for Google's sign-in URL. The browser then goes there. */
  startGmailConnect: (connectionId?: string) =>
    apiFetch<{ authorization_url: string }>(`${BASE}/gmail/connect/`, {
      method: "POST",
      body: connectionId ? { connection_id: connectionId } : {},
    }),
  refresh: (id: string) => apiFetch<EmailConnection>(`${BASE}/${id}/refresh/`, { method: "POST" }),
  disconnect: (id: string) => apiFetch<void>(`${BASE}/${id}/`, { method: "DELETE" }),
  messages: (id: string, params: { pageToken?: string; q?: string; pageSize?: number }) => {
    const search = new URLSearchParams({ page_size: String(params.pageSize ?? 20) });
    if (params.pageToken) search.set("page_token", params.pageToken);
    if (params.q) search.set("q", params.q);
    return apiFetch<MessagePage>(`${BASE}/${id}/messages/?${search.toString()}`);
  },
};
