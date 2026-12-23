"use client";

import Link from "next/link";
import { useState } from "react";
import { STATUS_STYLE } from "@/components/documents/documents-view";
import { type Highlight, LayoutPanel } from "@/components/documents/layout-panel";
import { ReviewPanel } from "@/components/documents/review-panel";
import { displayName } from "@/components/inbox/inbox-view";
import { formatSize } from "@/components/inbox/import-panel";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useDocument, useDocumentText, usePageImage, useRetryDocument } from "@/hooks/useDocuments";
import { ApiError } from "@/services/api";
import { documentsService } from "@/services/documents";
import type { Box, PageText } from "@/types/api";

type Overlay = "words" | "blocks" | "tables" | "none";

export function DocumentDetail({ id }: { id: string }) {
  const { data: doc, error, isPending } = useDocument(id);
  const { data: pages } = useDocumentText(id, doc?.status);
  const retry = useRetryDocument();
  const [pageNumber, setPageNumber] = useState(1);
  const [overlay, setOverlay] = useState<Overlay>("words");
  const [highlight, setHighlight] = useState<Highlight>(null);

  if (isPending) return <p className="text-sm text-slate-500">Loading…</p>;
  if (error || !doc) {
    return (
      <div className="mx-auto max-w-6xl space-y-4">
        <Alert tone="error">{error instanceof ApiError ? error.message : "Could not load this document."}</Alert>
        <Link href="/documents" className="text-sm font-medium text-indigo-600 underline">
          Back to Documents
        </Link>
      </div>
    );
  }

  const hasPicture = doc.kind !== "email_body";
  const pageCount = doc.page_count ?? 1;
  const page = pages?.find((p) => p.page_number === pageNumber);

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <Link href="/documents" className="text-sm font-medium text-indigo-600 hover:underline">
            ← Documents
          </Link>
          <h1 className="mt-1 truncate text-2xl font-semibold text-slate-900" title={doc.filename}>
            {doc.filename}
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            {formatSize(doc.size_bytes)}
            {doc.page_count ? ` · ${doc.page_count} page${doc.page_count > 1 ? "s" : ""}` : ""} · from{" "}
            {displayName(doc.email_from)}: {doc.email_subject || "(no subject)"}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${STATUS_STYLE[doc.status]}`}>
            {doc.status_label}
          </span>
          <Button variant="secondary" onClick={() => documentsService.download(doc)}>
            Download
          </Button>
        </div>
      </div>

      {doc.status === "failed" && (
        <Alert tone="error">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <span>{doc.error_message || "Reading failed."}</span>
            <Button loading={retry.isPending} onClick={() => retry.mutate(doc.id)}>
              Retry
            </Button>
          </div>
        </Alert>
      )}
      {doc.note && doc.status !== "failed" && (
        <Alert tone="info">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <span>{doc.note}</span>
            {doc.can_retry && (
              <Button loading={retry.isPending} onClick={() => retry.mutate(doc.id)}>
                Read again
              </Button>
            )}
          </div>
        </Alert>
      )}
      {doc.status === "reading" && <Alert tone="info">Reading this document now…</Alert>}

      <div className={`grid gap-6 ${hasPicture ? "lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]" : ""}`}>
        {hasPicture && (
          <section aria-label="Page picture" className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              {pageCount > 1 ? (
                <div className="flex items-center gap-2">
                  <Button
                    variant="secondary"
                    disabled={pageNumber <= 1}
                    onClick={() => setPageNumber((n) => n - 1)}
                  >
                    Previous page
                  </Button>
                  <span className="text-sm text-slate-600">
                    Page {pageNumber} of {pageCount}
                  </span>
                  <Button
                    variant="secondary"
                    disabled={pageNumber >= pageCount}
                    onClick={() => setPageNumber((n) => n + 1)}
                  >
                    Next page
                  </Button>
                </div>
              ) : (
                <span className="text-sm text-slate-600">Page 1</span>
              )}
              {page?.method === "ocr" && overlay === "words" && (
                <span className="flex items-center gap-3 text-xs text-slate-500" aria-label="Box colours">
                  <span className="flex items-center gap-1">
                    <span className="inline-block size-3 border border-emerald-600 bg-emerald-400/20" /> sure
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="inline-block size-3 border border-amber-500 bg-amber-300/30" /> check
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="inline-block size-3 border border-red-600 bg-red-400/25" /> unsure
                  </span>
                </span>
              )}
              <label className="flex items-center gap-2 text-sm text-slate-700">
                Show on page
                <select
                  value={overlay}
                  onChange={(e) => setOverlay(e.target.value as Overlay)}
                  className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-sm"
                >
                  <option value="words">Words</option>
                  <option value="blocks">Blocks</option>
                  <option value="tables">Tables</option>
                  <option value="none">Nothing</option>
                </select>
              </label>
            </div>
            <PagePicture id={doc.id} page={page} pageNumber={pageNumber} overlay={overlay} highlight={highlight} />
          </section>
        )}

        <div className="min-w-0 space-y-6">
          <ReviewPanel id={doc.id} status={doc.status} />
          <section aria-label="Text found" className="space-y-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">What was found</h2>
            {page && (
              <p className="text-sm text-slate-500">
                {page.method_label}
                {page.words.length > 0 ? ` · ${page.words.length} words with positions` : ""}
                {page.method === "ocr" && page.mean_confidence !== null
                  ? ` · average confidence ${Math.round(page.mean_confidence * 100)}%`
                  : ""}
              </p>
            )}
          </div>
          {page && page.text ? (
            <LayoutPanel key={`${page.page_number}-${page.method}`} page={page} onHighlight={setHighlight} />
          ) : (
            <p className="rounded-xl border border-dashed border-slate-300 p-4 text-sm text-slate-500">
              {doc.text_method === "ocr_needed"
                ? "No text inside this file: it is a scan or photo. OCR is reading it now…"
                : doc.status === "failed"
                  ? "No text could be read."
                  : "No text yet. The worker reads documents in the background."}
            </p>
          )}
        </section>
        </div>
      </div>
    </div>
  );
}

const BOX_STYLE = {
  exact: "border-indigo-500/70 bg-indigo-400/10",
  sure: "border-emerald-600/80 bg-emerald-400/15",
  check: "border-amber-500 bg-amber-300/30",
  unsure: "border-red-600 bg-red-400/25",
};

/** Text read from a PDF is exact; OCR words are coloured by how sure the model is. */
export function confidenceLevel(method: string, c: number): keyof typeof BOX_STYLE {
  if (method !== "ocr") return "exact";
  if (c >= 0.85) return "sure";
  if (c >= 0.5) return "check";
  return "unsure";
}

function boxStyle(b: Box) {
  return {
    left: `${b[0] * 100}%`,
    top: `${b[1] * 100}%`,
    width: `${(b[2] - b[0]) * 100}%`,
    height: `${(b[3] - b[1]) * 100}%`,
  };
}

function PagePicture({
  id,
  page,
  pageNumber,
  overlay,
  highlight,
}: {
  id: string;
  page: PageText | undefined;
  pageNumber: number;
  overlay: Overlay;
  highlight: Highlight;
}) {
  const { data: url, error, isPending } = usePageImage(id, pageNumber, true);

  if (error) {
    return (
      <Alert tone="error">{error instanceof ApiError ? error.message : "Could not show this page."}</Alert>
    );
  }
  if (isPending || !url) {
    return <div className="aspect-[3/4] w-full animate-pulse rounded-xl bg-slate-100" aria-label="Loading page" />;
  }
  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
      {/* eslint-disable-next-line @next/next/no-img-element -- a private blob URL, not a public image */}
      <img src={url} alt={`Page ${pageNumber}`} className="block h-auto w-full" />
      {overlay === "blocks" &&
        page?.layout?.blocks?.map((b, i) => (
          <span
            key={`b${i}`}
            data-testid="block-box"
            className={`absolute border-2 ${b.kind === "table" ? "border-violet-500 bg-violet-400/10" : "border-sky-500/80 bg-sky-300/10"}`}
            style={boxStyle(b.box)}
          />
        ))}
      {overlay === "tables" &&
        page?.layout?.tables?.map((t, i) =>
          t.box ? (
            <span
              key={`t${i}`}
              data-testid="table-box"
              className="absolute border-2 border-violet-500 bg-violet-400/10"
              style={boxStyle(t.box)}
            />
          ) : null,
        )}
      {highlight?.key && (
        <span className="absolute z-10 border-2 border-indigo-600 bg-indigo-400/25" style={boxStyle(highlight.key)} />
      )}
      {highlight?.value && (
        <span
          data-testid="value-highlight"
          className="absolute z-10 border-2 border-emerald-600 bg-emerald-400/30"
          style={boxStyle(highlight.value)}
        />
      )}
      {overlay === "words" &&
        page?.words.map((w, i) => (
          <span
            key={i}
            title={`${w.t} (${Math.round(w.c * 100)}%)`}
            data-testid="word-box"
            data-confidence={confidenceLevel(page.method, w.c)}
            className={`absolute border ${BOX_STYLE[confidenceLevel(page.method, w.c)]}`}
            style={boxStyle(w.b)}
          />
        ))}
    </div>
  );
}
