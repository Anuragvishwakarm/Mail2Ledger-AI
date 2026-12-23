"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { DOCUMENTS_KEY, useMessagePreview } from "@/hooks/useDocuments";
import { ApiError } from "@/services/api";
import { documentsService } from "@/services/documents";
import type { ImportResult, MessagePreview, MessageSummary } from "@/types/api";

export interface Choice {
  parts: string[];
  body: boolean;
}

/** Ticked by default: every readable attachment not saved yet; the email text only when it has no readable files. */
export function defaultChoice(preview: MessagePreview): Choice {
  const parts = preview.attachments.filter((a) => a.supported && !a.imported).map((a) => a.part_id);
  const hasFiles = preview.attachments.some((a) => a.supported);
  const body = !hasFiles && preview.body.available && !preview.body.imported;
  return { parts, body };
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

type Outcome = { messageId: string; subject: string; result?: ImportResult; error?: string };

export function ImportPanel({
  connectionId,
  messages,
  onClose,
  onDone,
}: {
  connectionId: string;
  messages: MessageSummary[];
  onClose: () => void;
  onDone: () => void;
}) {
  const qc = useQueryClient();
  const [choices, setChoices] = useState<Record<string, Choice>>({});
  const [running, setRunning] = useState(false);
  const [outcomes, setOutcomes] = useState<Outcome[] | null>(null);

  const total = Object.values(choices).reduce((n, c) => n + c.parts.length + (c.body ? 1 : 0), 0);

  async function runImport() {
    setRunning(true);
    const results: Outcome[] = [];
    for (const m of messages) {
      const choice = choices[m.message_id];
      if (!choice || (choice.parts.length === 0 && !choice.body)) continue;
      try {
        const result = await documentsService.importFiles({
          connection_id: connectionId,
          message_id: m.message_id,
          part_ids: choice.parts,
          include_body: choice.body,
        });
        results.push({ messageId: m.message_id, subject: m.subject, result });
      } catch (err) {
        results.push({
          messageId: m.message_id,
          subject: m.subject,
          error: err instanceof ApiError ? err.message : "Import failed. Please try again.",
        });
      }
    }
    setOutcomes(results);
    setRunning(false);
    await qc.invalidateQueries({ queryKey: DOCUMENTS_KEY });
    await qc.invalidateQueries({ queryKey: ["message-preview"] });
  }

  if (outcomes) {
    const imported = outcomes.reduce((n, o) => n + (o.result?.imported ?? 0), 0);
    return (
      <section aria-label="Import results" className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
        <h2 className="text-lg font-semibold text-slate-900">
          {imported === 1 ? "1 file saved" : `${imported} files saved`}
        </h2>
        <ul className="space-y-3 text-sm">
          {outcomes.map((o) => (
            <li key={o.messageId}>
              <p className="font-medium text-slate-800">{o.subject || "(no subject)"}</p>
              {o.error ? (
                <p className="text-red-700">{o.error}</p>
              ) : (
                <ul className="mt-1 space-y-0.5">
                  {o.result!.items.map((item) => (
                    <li key={item.part_id} className="text-slate-600">
                      <span className={item.result === "imported" ? "text-emerald-700" : "text-amber-700"}>
                        {item.result === "imported" ? "Saved" : item.result === "duplicate" ? "Already saved" : "Skipped"}
                      </span>
                      {": "}
                      {item.filename || "attachment"}
                      {item.reason && item.result !== "imported" ? ` (${item.reason})` : ""}
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ul>
        <div className="flex gap-2">
          <Link
            href="/documents"
            className="inline-flex items-center rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
          >
            Go to Documents
          </Link>
          <Button variant="secondary" onClick={onDone}>
            Back to inbox
          </Button>
        </div>
      </section>
    );
  }

  return (
    <section aria-label="Choose files to read" className="space-y-4 rounded-xl border border-indigo-200 bg-white p-5">
      <div>
        <h2 className="text-lg font-semibold text-slate-900">Choose files to read</h2>
        <p className="mt-1 text-sm text-slate-500">
          Tick the invoices and receipts to save. PDF and image files can be read. Files are saved encrypted, and the
          same file is never saved twice.
        </p>
      </div>
      <div className="space-y-3">
        {messages.map((m) => (
          <MessageChoices
            key={m.message_id}
            connectionId={connectionId}
            message={m}
            choice={choices[m.message_id]}
            onChange={(c) => setChoices((all) => ({ ...all, [m.message_id]: c }))}
          />
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        <Button onClick={runImport} loading={running} disabled={total === 0}>
          {total === 1 ? "Save 1 file" : `Save ${total} files`}
        </Button>
        <Button variant="secondary" onClick={onClose} disabled={running}>
          Cancel
        </Button>
      </div>
    </section>
  );
}

function MessageChoices({
  connectionId,
  message,
  choice,
  onChange,
}: {
  connectionId: string;
  message: MessageSummary;
  choice: Choice | undefined;
  onChange: (c: Choice) => void;
}) {
  const { data, error, isPending } = useMessagePreview(connectionId, message.message_id);

  useEffect(() => {
    if (data && !choice) onChange(defaultChoice(data));
  }, [data, choice, onChange]);

  const current = choice ?? { parts: [], body: false };

  function togglePart(partId: string, on: boolean) {
    onChange({
      ...current,
      parts: on ? [...current.parts, partId] : current.parts.filter((p) => p !== partId),
    });
  }

  return (
    <div className="rounded-lg border border-slate-200 p-4">
      <p className="text-sm font-medium text-slate-900">{message.subject || "(no subject)"}</p>
      <p className="text-xs text-slate-500">{message.sender}</p>
      {isPending ? (
        <p className="mt-2 text-sm text-slate-500">Loading attachments…</p>
      ) : error ? (
        <p className="mt-2 text-sm text-red-700">
          {error instanceof ApiError ? error.message : "Could not open this email."}
        </p>
      ) : data ? (
        <ul className="mt-3 space-y-2">
          {data.attachments.length === 0 && <li className="text-sm text-slate-500">No attachments.</li>}
          {data.attachments.map((a) => {
            const id = `att-${message.message_id}-${a.part_id}`;
            const disabled = !a.supported || a.imported;
            return (
              <li key={a.part_id} className="flex items-start gap-2 text-sm">
                <input
                  id={id}
                  type="checkbox"
                  className="mt-0.5 size-4"
                  disabled={disabled}
                  checked={!disabled && current.parts.includes(a.part_id)}
                  onChange={(e) => togglePart(a.part_id, e.target.checked)}
                />
                <label htmlFor={id} className={disabled ? "text-slate-400" : "text-slate-800"}>
                  {a.filename} <span className="text-slate-400">({formatSize(a.size)})</span>
                  {a.imported && <span className="ml-2 text-emerald-700">Already saved</span>}
                  {!a.supported && <span className="block text-xs text-slate-500">{a.reason}</span>}
                </label>
              </li>
            );
          })}
          {data.body.available && (
            <li className="flex items-start gap-2 border-t border-slate-100 pt-2 text-sm">
              <input
                id={`body-${message.message_id}`}
                type="checkbox"
                className="mt-0.5 size-4"
                disabled={data.body.imported}
                checked={!data.body.imported && current.body}
                onChange={(e) => onChange({ ...current, body: e.target.checked })}
              />
              <label
                htmlFor={`body-${message.message_id}`}
                className={data.body.imported ? "text-slate-400" : "text-slate-800"}
              >
                Also read the email text (for invoices written inside the email)
                {data.body.imported && <span className="ml-2 text-emerald-700">Already saved</span>}
              </label>
            </li>
          )}
        </ul>
      ) : null}
      {data && !data.attachments.some((a) => a.supported) && !data.body.available && (
        <Alert tone="info">Nothing in this email can be read.</Alert>
      )}
    </div>
  );
}
