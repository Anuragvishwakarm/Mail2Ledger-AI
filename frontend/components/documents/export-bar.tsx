"use client";

import { useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/services/api";
import { documentsService } from "@/services/documents";
import type { ExportOptions } from "@/types/api";

const FORMATS: Record<string, { label: string; options: ExportOptions }> = {
  xlsx: {
    label: "Excel (.xlsx): documents, line items and tax lines sheets",
    options: { file: "xlsx" },
  },
  csv: {
    label: "CSV: one row per document",
    options: { file: "csv", table: "documents" },
  },
  csv_items: {
    label: "CSV: one row per line item",
    options: { file: "csv", table: "items" },
  },
  csv_taxes: {
    label: "CSV: one row per tax line",
    options: { file: "csv", table: "taxes" },
  },
};

/** Download every value found (all documents, or only approved ones) as Excel or CSV. */
export function ExportBar() {
  const [format, setFormat] = useState("xlsx");
  const [onlyApproved, setOnlyApproved] = useState(false);
  const [documentType, setDocumentType] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function download() {
    setBusy(true);
    setError("");
    try {
      await documentsService.exportFile({
        ...FORMATS[format].options,
        only_approved: onlyApproved,
        document_type: documentType || undefined,
      });
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Download failed. Please try again.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      aria-label="Download extracted data"
      className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
    >
      <div>
        <h2 className="text-base font-semibold text-slate-900">
          Download extracted data
        </h2>
        <p className="text-sm text-slate-500">
          Invoice and receipt values from all your documents, ready for Excel.
          Values you corrected are used.
        </p>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm font-medium text-slate-700">
          Format
          <select
            value={format}
            onChange={(e) => setFormat(e.target.value)}
            className="mt-1.5 block rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal"
          >
            {Object.entries(FORMATS).map(([value, f]) => (
              <option key={value} value={value}>
                {f.label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm font-medium text-slate-700">
          Type
          <select
            value={documentType}
            onChange={(e) => setDocumentType(e.target.value)}
            className="mt-1.5 block rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal"
          >
            <option value="">All types</option>
            <option value="purchase_invoice">Purchase invoices</option>
            <option value="sales_invoice">Sales invoices</option>
            <option value="invoice">
              Invoices (purchase or sales not known)
            </option>
            <option value="payment_receipt">Payment receipts</option>
          </select>
        </label>
        <label className="flex items-center gap-2 pb-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={onlyApproved}
            onChange={(e) => setOnlyApproved(e.target.checked)}
          />
          Only approved
        </label>
        <Button loading={busy} onClick={download}>
          Download data
        </Button>
      </div>
      {error && <Alert tone="error">{error}</Alert>}
    </section>
  );
}
