"use client";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useAutoImport, useRunAutoImport, useSaveAutoImport } from "@/hooks/useDocuments";
import { ApiError } from "@/services/api";
import type { AutoImportResult } from "@/types/api";

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
const DAYS = [7, 30, 90, 180];

export function resultText(r: Partial<AutoImportResult>): string {
  if (r.error) return r.error;
  if (r.checked === undefined) return "";
  if (r.checked === 0) return "No new invoice emails found.";
  const parts = [`Checked ${r.checked} new email${r.checked === 1 ? "" : "s"}`, `imported ${r.imported ?? 0} file(s)`];
  if (r.duplicates) parts.push(`${r.duplicates} already imported`);
  return parts.join(", ") + ".";
}

/** Find invoice emails in Gmail and import their PDFs and scans, so nobody ticks each email. */
export function AutoImportCard() {
  const { data: setting, error } = useAutoImport();
  const save = useSaveAutoImport();
  const run = useRunAutoImport();
  const days = setting?.days_back ?? 30;

  const last = run.data ?? setting?.last_result;
  const lastText = last ? resultText(last) : "";
  const runError = run.error instanceof ApiError ? run.error.message : run.error ? "Could not check Gmail." : "";

  return (
    <section aria-label="Auto-import" className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Auto-import invoice emails</h2>
          <p className="text-sm text-slate-500">
            Finds emails about invoices, bills and receipts in your connected Gmail and reads their PDFs and scans.
            Read-only: nothing in Gmail is changed.
          </p>
        </div>
        <label className="flex items-center gap-2 text-sm font-medium text-slate-700">
          <input
            type="checkbox"
            role="switch"
            aria-label="Auto-import on"
            checked={setting?.enabled ?? false}
            disabled={!setting || save.isPending}
            onChange={(e) => save.mutate({ enabled: e.target.checked, days_back: days })}
            className="size-4"
          />
          {setting?.enabled ? "On: checks every 15 minutes while the worker runs" : "Off"}
        </label>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm font-medium text-slate-700">
          Look back
          <select
            value={days}
            disabled={!setting}
            onChange={(e) => save.mutate({ enabled: setting?.enabled ?? false, days_back: Number(e.target.value) })}
            className="mt-1.5 block rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal"
          >
            {DAYS.map((d) => (
              <option key={d} value={d}>
                Last {d} days
              </option>
            ))}
          </select>
        </label>
        <Button loading={run.isPending} onClick={() => run.mutate()}>
          Find invoices now
        </Button>
        {run.isPending && <span className="pb-2 text-sm text-slate-500">Checking Gmail… this can take a minute.</span>}
      </div>
      {(lastText || setting?.last_run_at) && !run.isPending && (
        <p className={`text-sm ${last?.error ? "text-red-700" : "text-slate-600"}`} aria-live="polite">
          {lastText}
          {setting?.last_run_at && !run.data ? ` (last check ${dateFormat.format(new Date(setting.last_run_at))})` : ""}
        </p>
      )}
      {(runError || error) && <Alert tone="error">{runError || "Could not load the auto-import setting."}</Alert>}
    </section>
  );
}
