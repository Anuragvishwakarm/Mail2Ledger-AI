"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError } from "@/services/api";
import { connectionsService } from "@/services/connections";

export const CONNECTIONS_KEY = ["connections"] as const;
export const SUMMARY_KEY = ["connections", "summary"] as const;

export function useConnections() {
  return useQuery({ queryKey: CONNECTIONS_KEY, queryFn: connectionsService.list, select: (d) => d.results });
}

export function useConnectionSummary() {
  return useQuery({ queryKey: SUMMARY_KEY, queryFn: connectionsService.summary });
}

/** Navigates the whole page to Google's sign-in. */
export function redirectTo(url: string) {
  window.location.assign(url);
}

export function useStartGmailConnect() {
  return useMutation({
    mutationFn: (connectionId?: string) => connectionsService.startGmailConnect(connectionId),
    onSuccess: ({ authorization_url }) => redirectTo(authorization_url),
  });
}

export function useDisconnect() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: connectionsService.disconnect,
    onSettled: () => qc.invalidateQueries({ queryKey: CONNECTIONS_KEY }),
  });
}

export function useRefreshConnection() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: connectionsService.refresh,
    onSettled: () => qc.invalidateQueries({ queryKey: CONNECTIONS_KEY }),
  });
}

export function useMessages(connectionId: string | undefined, pageToken: string | undefined, q: string) {
  return useQuery({
    queryKey: ["messages", connectionId, pageToken ?? "", q],
    queryFn: () => connectionsService.messages(connectionId!, { pageToken, q }),
    enabled: Boolean(connectionId),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
    retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 1,
  });
}
