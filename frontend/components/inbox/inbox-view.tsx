"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { ImportPanel } from "@/components/inbox/import-panel";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useConnections, useMessages, useStartGmailConnect } from "@/hooks/useConnections";
import { ApiError } from "@/services/api";
import type { MessageSummary } from "@/types/api";

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

/** "Name <a@b.com>" -> "Name" ; "a@b.com" -> "a@b.com" */
export function displayName(address: string): string {
  const match = address.match(/^\s*"?([^"<]+?)"?\s*<[^>]+>\s*$/);
  return match ? match[1] : address;
}

/** Gmail search words for "has a PDF or image attachment" ({...} means OR). */
export const ATTACHMENT_FILTER =
  "has:attachment {filename:pdf filename:jpg filename:jpeg filename:png filename:tif filename:tiff filename:webp}";

export function buildQuery(query: string, onlyAttachments: boolean): string {
  return [query, onlyAttachments ? ATTACHMENT_FILTER : ""].filter(Boolean).join(" ");
}

export function InboxView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const { data: connections, isPending: loadingConnections } = useConnections();
  const reconnect = useStartGmailConnect();

  const usable = (connections ?? []).filter((c) => c.status !== "disconnected");
  const selectedId = params.get("connection") ?? usable.find((c) => c.status === "connected")?.id ?? usable[0]?.id;
  const selected = usable.find((c) => c.id === selectedId);

  // Gmail pages are cursors: keep the tokens we have seen so Previous works.
  const [tokens, setTokens] = useState<(string | undefined)[]>([undefined]);
  const [searchInput, setSearchInput] = useState("");
  const [query, setQuery] = useState("");
  const [onlyAttachments, setOnlyAttachments] = useState(false);
  const [picked, setPicked] = useState<MessageSummary[]>([]);
  const [importing, setImporting] = useState(false);
  const pageToken = tokens.at(-1);
  const { data, error, isFetching, isPending } = useMessages(
    selected?.id,
    pageToken,
    buildQuery(query, onlyAttachments),
  );

  function selectAccount(id: string) {
    setTokens([undefined]);
    setPicked([]);
    setImporting(false);
    router.replace(`${pathname}?connection=${id}`);
  }

  function togglePick(message: MessageSummary, on: boolean) {
    setPicked((list) =>
      on ? [...list, message] : list.filter((m) => m.message_id !== message.message_id),
    );
  }

  function onSearch(e: FormEvent) {
    e.preventDefault();
    setTokens([undefined]);
    setQuery(searchInput.trim());
  }

  if (loadingConnections) return <p className="text-sm text-slate-500">Loading…</p>;

  if (usable.length === 0) {
    return (
      <div className="mx-auto max-w-5xl space-y-4">
        <h1 className="text-2xl font-semibold text-slate-900">Inbox preview</h1>
        <Alert tone="info">
          Connect a Gmail account first on the{" "}
          <Link href="/email-connections" className="font-medium underline">
            Email Connections
          </Link>{" "}
          page.
        </Alert>
      </div>
    );
  }

  const apiError = error instanceof ApiError ? error : null;
  const mustReconnect = apiError?.status === 409;

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Inbox preview</h1>
        <p className="mt-1 text-sm text-slate-500">
          Tick the emails with invoices or payment receipts, then press Read selected. Nothing is changed in your
          Gmail.
        </p>
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <div className="sm:w-72">
          <label htmlFor="account" className="block text-sm font-medium text-slate-700">
            Account
          </label>
          <select
            id="account"
            value={selected?.id ?? ""}
            onChange={(e) => selectAccount(e.target.value)}
            className="mt-1.5 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            {usable.map((c) => (
              <option key={c.id} value={c.id}>
                {c.email_address}
              </option>
            ))}
          </select>
        </div>
        <form onSubmit={onSearch} className="flex flex-1 gap-2" role="search">
          <label htmlFor="search" className="sr-only">
            Search emails
          </label>
          <input
            id="search"
            type="search"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Search, e.g. invoice or from:vendor@example.com"
            className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          />
          <Button type="submit" variant="secondary">
            Search
          </Button>
        </form>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            className="size-4"
            checked={onlyAttachments}
            onChange={(e) => {
              setTokens([undefined]);
              setOnlyAttachments(e.target.checked);
            }}
          />
          Only emails with PDF or image attachments
        </label>
        <div className="flex items-center gap-2">
          {picked.length > 0 && (
            <>
              <span className="text-sm text-slate-600">{picked.length} selected</span>
              <Button variant="ghost" onClick={() => setPicked([])} disabled={importing}>
                Clear
              </Button>
            </>
          )}
          <Button onClick={() => setImporting(true)} disabled={picked.length === 0 || importing}>
            Read selected
          </Button>
        </div>
      </div>

      {importing && selected && (
        <ImportPanel
          connectionId={selected.id}
          messages={picked}
          onClose={() => setImporting(false)}
          onDone={() => {
            setImporting(false);
            setPicked([]);
          }}
        />
      )}

      {mustReconnect && selected ? (
        <Alert tone="error">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <span>{apiError?.message}</span>
            <Button loading={reconnect.isPending} onClick={() => reconnect.mutate(selected.id)}>
              {apiError?.code === "authorization_required" ? "Allow Gmail access" : "Reconnect"}
            </Button>
          </div>
        </Alert>
      ) : apiError ? (
        <Alert tone="error">{apiError.message}</Alert>
      ) : error ? (
        <Alert tone="error">Could not load emails. Please try again.</Alert>
      ) : null}

      {!error && (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
          {isPending ? (
            <p className="p-6 text-sm text-slate-500">Loading emails…</p>
          ) : data && data.results.length > 0 ? (
            <ul className={`divide-y divide-slate-100 ${isFetching ? "opacity-60" : ""}`}>
              {data.results.map((m) => (
                <li
                  key={m.message_id}
                  className="grid grid-cols-[1.5rem_1fr] gap-x-3 gap-y-1 px-5 py-3 sm:grid-cols-[1.5rem_14rem_1fr_9rem] sm:gap-4"
                >
                  <input
                    type="checkbox"
                    className="mt-0.5 size-4"
                    aria-label={`Select email: ${m.subject || "(no subject)"}`}
                    checked={picked.some((p) => p.message_id === m.message_id)}
                    onChange={(e) => togglePick(m, e.target.checked)}
                    disabled={importing}
                  />
                  <span
                    className={`truncate text-sm ${m.is_unread ? "font-semibold text-slate-900" : "text-slate-700"}`}
                    title={m.sender}
                  >
                    {displayName(m.sender) || "(no sender)"}
                  </span>
                  <span className="col-start-2 min-w-0 truncate text-sm sm:col-start-auto">
                    {m.has_attachments && (
                      <span className="mr-1" role="img" aria-label="Has attachments" title="Has attachments">
                        📎
                      </span>
                    )}
                    <span className={m.is_unread ? "font-semibold text-slate-900" : "text-slate-800"}>
                      {m.subject || "(no subject)"}
                    </span>
                    <span className="text-slate-500"> — {m.snippet}</span>
                  </span>
                  <span className="col-start-2 text-sm text-slate-500 sm:col-start-auto sm:text-right">
                    {m.received_at ? dateFormat.format(new Date(m.received_at)) : ""}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="p-6 text-sm text-slate-500">{query ? "No emails match your search." : "No emails found."}</p>
          )}
        </div>
      )}

      {!error && (
        <div className="flex items-center justify-between">
          <span className="text-sm text-slate-500">Page {tokens.length}</span>
          <div className="flex gap-2">
            <Button
              variant="secondary"
              disabled={tokens.length <= 1 || isFetching}
              onClick={() => setTokens((t) => t.slice(0, -1))}
            >
              Previous
            </Button>
            <Button
              variant="secondary"
              disabled={!data?.next_page_token || isFetching}
              onClick={() => data?.next_page_token && setTokens((t) => [...t, data.next_page_token!])}
            >
              Next
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
