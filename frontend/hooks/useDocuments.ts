"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError } from "@/services/api";
import { documentsService, type DocumentFilters } from "@/services/documents";
import type { ExtractedData } from "@/types/api";

export const DOCUMENTS_KEY = ["documents"] as const;

const BUSY = ["waiting", "reading"];

export function useDocuments(filters: DocumentFilters) {
  return useQuery({
    queryKey: [...DOCUMENTS_KEY, filters],
    queryFn: () => documentsService.list(filters),
    placeholderData: keepPreviousData,
    // Keep the list live while the worker is reading.
    refetchInterval: (q) => (q.state.data?.results.some((d) => BUSY.includes(d.status)) ? 3000 : false),
  });
}

export function useDocument(id: string) {
  return useQuery({
    queryKey: [...DOCUMENTS_KEY, "one", id],
    queryFn: () => documentsService.get(id),
    refetchInterval: (q) => (q.state.data && BUSY.includes(q.state.data.status) ? 3000 : false),
  });
}

export function useDocumentText(id: string, status: string | undefined) {
  return useQuery({
    queryKey: [...DOCUMENTS_KEY, "text", id, status],
    queryFn: () => documentsService.text(id),
    enabled: Boolean(status),
  });
}

/** A page picture as a private blob: URL. Made once per page per visit (pictures do not change). */
export function usePageImage(id: string, page: number, enabled: boolean) {
  return useQuery({
    queryKey: ["page-image", id, page],
    queryFn: async () => URL.createObjectURL(await documentsService.pageImage(id, page)),
    enabled,
    staleTime: Infinity,
    gcTime: Infinity,
  });
}

export function useExtraction(id: string, status: string | undefined) {
  return useQuery({
    queryKey: [...DOCUMENTS_KEY, "extraction", id, status],
    queryFn: () => documentsService.extraction(id),
    enabled: status === "needs_review" || status === "approved",
  });
}

export function useSaveExtraction(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ data, approve }: { data: ExtractedData; approve: boolean }) =>
      documentsService.saveExtraction(id, data, approve),
    onSuccess: (saved) => qc.setQueryData([...DOCUMENTS_KEY, "extraction", id, saved.status], saved),
    onSettled: () => qc.invalidateQueries({ queryKey: DOCUMENTS_KEY }),
  });
}

export function useSetCountry(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (country: string) => documentsService.setCountry(id, country),
    onSuccess: (saved) => qc.setQueryData([...DOCUMENTS_KEY, "extraction", id, saved.status], saved),
    onSettled: () => qc.invalidateQueries({ queryKey: DOCUMENTS_KEY }),
  });
}

export function useApproveMany() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: documentsService.approveMany,
    onSettled: () => qc.invalidateQueries({ queryKey: DOCUMENTS_KEY }),
  });
}

export function useRetryDocument() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: documentsService.retry,
    onSettled: () => qc.invalidateQueries({ queryKey: DOCUMENTS_KEY }),
  });
}

export function useDeleteDocument() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: documentsService.remove,
    onSettled: () => qc.invalidateQueries({ queryKey: DOCUMENTS_KEY }),
  });
}

export function useMessagePreview(connectionId: string, messageId: string) {
  return useQuery({
    queryKey: ["message-preview", connectionId, messageId],
    queryFn: () => documentsService.messagePreview(connectionId, messageId),
    staleTime: 60_000,
    retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 1,
  });
}

export function useDashboard(month: string) {
  return useQuery({
    queryKey: [...DOCUMENTS_KEY, "dashboard", month],
    queryFn: () => documentsService.dashboard(month),
    placeholderData: keepPreviousData,
  });
}

export function useAutoImport() {
  return useQuery({ queryKey: ["auto-import"], queryFn: documentsService.autoImport });
}

export function useSaveAutoImport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: documentsService.saveAutoImport,
    onSuccess: (saved) => qc.setQueryData(["auto-import"], saved),
  });
}

export function useRunAutoImport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: documentsService.runAutoImport,
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["auto-import"] });
      qc.invalidateQueries({ queryKey: DOCUMENTS_KEY });
    },
  });
}
