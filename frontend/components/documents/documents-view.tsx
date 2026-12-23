"use client";

import Link from "next/link";
import { useState } from "react";
import { displayName } from "@/components/inbox/inbox-view";
import { formatSize } from "@/components/inbox/import-panel";
import { AutoImportCard } from "@/components/documents/auto-import-card";
import { ExportBar } from "@/components/documents/export-bar";
import { DOC_TYPE_LABEL } from "@/components/documents/review-panel";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  useDeleteDocument,
  useDocuments,
  useRetryDocument,
} from "@/hooks/useDocuments";
import { ApiError } from "@/services/api";
import { documentsService } from "@/services/documents";
import type {
  DocType,
  DocumentItem,
  DocumentStatus,
  FileKind,
} from "@/types/api";

const dateFormat = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "short",
});
const PAGE_SIZE = 20;

export const STATUS_STYLE: Record<DocumentStatus, string> = {
  waiting: "bg-slate-100 text-slate-700",
  reading: "bg-sky-100 text-sky-800",
  text_ready: "bg-indigo-100 text-indigo-800",
  needs_review: "bg-amber-100 text-amber-800",
  approved: "bg-emerald-100 text-emerald-800",
  failed: "bg-red-100 text-red-800",
};

const KIND_LABEL: Record<FileKind, string> = {
  pdf: "PDF",
  image: "Image",
  email_body: "Email text",
};

export function DocumentsView() {
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");
  const [kind, setKind] = useState("");
  const { data, error, isPending, isFetching } = useDocuments({
    page,
    status,
    kind,
  });
  const remove = useDeleteDocument();
  const retry = useRetryDocument();
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [actionError, setActionError] = useState("");

  const pages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1;

  async function download(doc: DocumentItem) {
    setActionError("");
    try {
      await documentsService.download(doc);
    } catch (err) {
      setActionError(
        err instanceof ApiError
          ? err.message
          : "Download failed. Please try again.",
      );
    }
  }

  function doDelete(id: string) {
    setActionError("");
    remove.mutate(id, {
      onSuccess: () => setConfirmId(null),
      onError: (err) =>
        setActionError(
          err instanceof ApiError ? err.message : "Delete failed.",
        ),
    });
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Documents</h1>
        <p className="mt-1 text-sm text-slate-500">
          Files you chose in{" "}
          <Link href="/inbox" className="font-medium text-indigo-600 underline">
            Inbox Preview
          </Link>
          . They are stored encrypted and read in the background by the worker
          (keep{" "}
          <code className="rounded bg-slate-100 px-1">
            python manage.py run_worker
          </code>{" "}
          running). Open a file to check and approve its values.
        </p>
      </div>

      <AutoImportCard />
      <ExportBar />

      <div className="flex flex-wrap gap-3">
        <div>
          <label
            htmlFor="status"
            className="block text-sm font-medium text-slate-700"
          >
            Status
          </label>
          <select
            id="status"
            value={status}
            onChange={(e) => {
              setPage(1);
              setStatus(e.target.value);
            }}
            className="mt-1.5 block rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="">All</option>
            <option value="waiting">Waiting</option>
            <option value="reading">Reading</option>
            <option value="text_ready">Text ready</option>
            <option value="needs_review">Needs review</option>
            <option value="approved">Approved</option>
            <option value="failed">Failed</option>
          </select>
        </div>
        <div>
          <label
            htmlFor="kind"
            className="block text-sm font-medium text-slate-700"
          >
            File type
          </label>
          <select
            id="kind"
            value={kind}
            onChange={(e) => {
              setPage(1);
              setKind(e.target.value);
            }}
            className="mt-1.5 block rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="">All</option>
            <option value="pdf">PDF</option>
            <option value="image">Image</option>
            <option value="email_body">Email text</option>
          </select>
        </div>
      </div>

      {actionError && <Alert tone="error">{actionError}</Alert>}
      {error && (
        <Alert tone="error">
          {error instanceof ApiError
            ? error.message
            : "Could not load documents."}
        </Alert>
      )}

      {!error && (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
          {isPending ? (
            <p className="p-6 text-sm text-slate-500">Loading documents…</p>
          ) : data && data.results.length > 0 ? (
            <table
              className={`w-full text-left text-sm ${isFetching ? "opacity-60" : ""}`}
            >
              <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3 font-medium">File</th>
                  <th className="px-4 py-3 font-medium">Values found</th>
                  <th className="px-4 py-3 font-medium">From email</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Added</th>
                  <th className="px-4 py-3 font-medium">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.results.map((d) => (
                  <tr key={d.id}>
                    <td className="max-w-64 px-4 py-3">
                      <Link
                        href={`/documents/${d.id}`}
                        className="block truncate font-medium text-indigo-700 hover:underline"
                        title={d.filename}
                      >
                        {d.filename}
                      </Link>
                      <p className="text-xs text-slate-500">
                        {KIND_LABEL[d.kind]} · {formatSize(d.size_bytes)}
                        {d.page_count
                          ? ` · ${d.page_count} page${d.page_count > 1 ? "s" : ""}`
                          : ""}
                      </p>
                    </td>
                    <td className="max-w-60 px-4 py-3">
                      <Summary doc={d} />
                    </td>
                    <td className="max-w-56 px-4 py-3">
                      <p
                        className="truncate text-slate-800"
                        title={d.email_subject}
                      >
                        {d.email_subject || "(no subject)"}
                      </p>
                      <p
                        className="truncate text-xs text-slate-500"
                        title={d.email_from}
                      >
                        {displayName(d.email_from)} · {d.account_email}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_STYLE[d.status]}`}
                      >
                        {d.status_label}
                      </span>
                      {d.error_message && (
                        <p className="mt-1 max-w-56 text-xs text-red-700">
                          {d.error_message}
                        </p>
                      )}
                      {d.note && (
                        <p className="mt-1 max-w-56 text-xs text-slate-500">
                          {d.note}
                        </p>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-slate-500">
                      {dateFormat.format(new Date(d.created_at))}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {confirmId === d.id ? (
                        <span className="inline-flex flex-col items-end gap-2 xl:flex-row">
                          <Button
                            variant="secondary"
                            onClick={() => setConfirmId(null)}
                            disabled={remove.isPending}
                          >
                            Cancel
                          </Button>
                          <Button
                            className="bg-red-600 hover:bg-red-700"
                            onClick={() => doDelete(d.id)}
                            loading={remove.isPending}
                          >
                            Confirm delete
                          </Button>
                        </span>
                      ) : (
                        <span className="inline-flex flex-col items-end gap-2 xl:flex-row">
                          {d.can_retry && (
                            <Button
                              onClick={() => retry.mutate(d.id)}
                              loading={
                                retry.isPending && retry.variables === d.id
                              }
                            >
                              {d.status === "failed" ? "Retry" : "Read again"}
                            </Button>
                          )}
                          <Button
                            variant="secondary"
                            onClick={() => download(d)}
                          >
                            Download
                          </Button>
                          <Button
                            variant="ghost"
                            onClick={() => setConfirmId(d.id)}
                          >
                            Delete
                          </Button>
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="p-6 text-sm text-slate-500">
              {status || kind ? (
                "No documents match these filters."
              ) : (
                <>
                  No documents yet. Go to{" "}
                  <Link
                    href="/inbox"
                    className="font-medium text-indigo-600 underline"
                  >
                    Inbox Preview
                  </Link>
                  , tick emails with invoices, and press Read selected.
                </>
              )}
            </div>
          )}
        </div>
      )}

      {data && data.count > PAGE_SIZE && (
        <div className="flex items-center justify-between">
          <span className="text-sm text-slate-500">
            Page {page} of {pages} · {data.count} documents
          </span>
          <div className="flex gap-2">
            <Button
              variant="secondary"
              disabled={page <= 1 || isFetching}
              onClick={() => setPage((p) => p - 1)}
            >
              Previous
            </Button>
            <Button
              variant="secondary"
              disabled={page >= pages || isFetching}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

const money = new Intl.NumberFormat("en-IN", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

function Summary({ doc }: { doc: DocumentItem }) {
  const s = doc.summary;
  if (!s) return <span className="text-xs text-slate-400">Not yet</span>;
  return (
    <div className="text-xs">
      <p className="font-medium text-slate-800">
        {DOC_TYPE_LABEL[doc.document_type as DocType] ??
          doc.document_type_label}
        {s.number ? ` ${s.number}` : ""}
      </p>
      <p className="truncate text-slate-500" title={s.party ?? ""}>
        {[s.party, s.date].filter(Boolean).join(" · ")}
      </p>
      {s.total !== null && (
        <p className="text-slate-800">
          {s.currency === "INR" || !s.currency ? "₹" : `${s.currency} `}
          {money.format(s.total)}
        </p>
      )}
      {s.duplicate && (
        <p className="font-medium text-amber-800">Possible duplicate</p>
      )}
      {s.warnings > 0 && (
        <p className="text-amber-700">
          {s.warnings} warning{s.warnings > 1 ? "s" : ""} to check
        </p>
      )}
    </div>
  );
}
