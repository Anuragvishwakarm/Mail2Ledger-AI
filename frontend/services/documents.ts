import type {
  AutoImportResult,
  AutoImportSetting,
  DashboardData,
  DocumentItem,
  ExportOptions,
  ExtractedData,
  Extraction,
  ImportInput,
  ImportResult,
  MessagePreview,
  PageText,
  Paginated,
} from "@/types/api";
import { apiBlob, apiDownload, apiFetch } from "./api";

const BASE = "/documents";

export interface DocumentFilters {
  page?: number;
  status?: string;
  kind?: string;
}

export const documentsService = {
  list: (filters: DocumentFilters = {}) => {
    const search = new URLSearchParams({ page: String(filters.page ?? 1) });
    if (filters.status) search.set("status", filters.status);
    if (filters.kind) search.set("kind", filters.kind);
    return apiFetch<Paginated<DocumentItem>>(`${BASE}/?${search.toString()}`);
  },
  get: (id: string) => apiFetch<DocumentItem>(`${BASE}/${id}/`),
  text: (id: string) => apiFetch<PageText[]>(`${BASE}/${id}/text/`),
  retry: (id: string) => apiFetch<DocumentItem>(`${BASE}/${id}/retry/`, { method: "POST" }),
  pageImage: async (id: string, page: number) => (await apiBlob(`${BASE}/${id}/pages/${page}/image/`)).blob,
  remove: (id: string) => apiFetch<void>(`${BASE}/${id}/`, { method: "DELETE" }),
  download: (doc: Pick<DocumentItem, "id" | "filename">) => apiDownload(`${BASE}/${doc.id}/file/`, doc.filename),
  messagePreview: (connectionId: string, messageId: string) => {
    const search = new URLSearchParams({ connection_id: connectionId, message_id: messageId });
    return apiFetch<MessagePreview>(`${BASE}/email-message/?${search.toString()}`);
  },
  extraction: (id: string) => apiFetch<Extraction>(`${BASE}/${id}/extraction/`),
  setCountry: (id: string, country: string) =>
    apiFetch<Extraction>(`${BASE}/${id}/country/`, { method: "PUT", body: { country } }),
  saveExtraction: (id: string, data: ExtractedData, approve: boolean) =>
    apiFetch<Extraction>(`${BASE}/${id}/extraction/`, { method: "PUT", body: { data, approve } }),
  approveMany: (ids: string[]) =>
    apiFetch<{ approved: number }>(`${BASE}/approve/`, { method: "POST", body: { ids } }),
  exportFile: (options: ExportOptions) => {
    const search = new URLSearchParams({ file: options.file });
    if (options.table) search.set("table", options.table);
    if (options.only_approved) search.set("only_approved", "true");
    if (options.document_type) search.set("document_type", options.document_type);
    return apiDownload(`${BASE}/export/?${search.toString()}`, `mail2ledger-export.${options.file}`);
  },
  dashboard: (month?: string) =>
    apiFetch<DashboardData>(`${BASE}/dashboard/${month ? `?month=${encodeURIComponent(month)}` : ""}`),
  autoImport: () => apiFetch<AutoImportSetting>(`${BASE}/auto-import/`),
  saveAutoImport: (input: { enabled: boolean; days_back: number }) =>
    apiFetch<AutoImportSetting>(`${BASE}/auto-import/`, { method: "PUT", body: input }),
  runAutoImport: () => apiFetch<AutoImportResult>(`${BASE}/auto-import/run/`, { method: "POST" }),
  importFiles: (input: ImportInput) => apiFetch<ImportResult>(`${BASE}/import/`, { method: "POST", body: input }),
};
