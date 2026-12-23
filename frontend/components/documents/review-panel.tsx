"use client";

import Link from "next/link";
import { useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  useExtraction,
  useSaveExtraction,
  useSetCountry,
} from "@/hooks/useDocuments";
import { ApiError } from "@/services/api";
import type {
  DocType,
  ExtractedData,
  Extraction,
  LineItem,
  TaxIdStatus,
  TaxLine,
} from "@/types/api";

export const DOC_TYPE_LABEL: Record<DocType, string> = {
  purchase_invoice: "Purchase invoice",
  sales_invoice: "Sales invoice",
  invoice: "Invoice",
  payment_receipt: "Payment receipt",
  other: "Other",
};

// L4: taxes are a list of tax lines; the old CGST / SGST / IGST / Cess columns are filled from it
// by the server, and one tax ID per party replaces the GSTIN fields (a GSTIN is one kind of tax ID).
type TextKey =
  | "number"
  | "date"
  | "due_date"
  | "seller_name"
  | "seller_tax_id"
  | "buyer_name"
  | "buyer_tax_id"
  | "place_of_supply"
  | "currency"
  | "against_invoice"
  | "payment_mode"
  | "payment_reference";
type AmountKey = "taxable_value" | "round_off" | "total";
type Form = Record<TextKey | AmountKey, string> & {
  doc_type: DocType;
  line_items: ItemForm[];
  tax_lines: TaxForm[];
};
type ItemForm = Record<keyof LineItem, string>;
type TaxForm = Record<"type" | "label" | "rate" | "base" | "amount", string> & {
  included: boolean;
};

const TEXT_FIELDS: {
  key: TextKey;
  label: string;
  receipt?: boolean;
  invoice?: boolean;
  wide?: boolean;
}[] = [
  { key: "number", label: "Number" },
  { key: "date", label: "Date" },
  { key: "due_date", label: "Due date", invoice: true },
  { key: "seller_name", label: "Seller", wide: true },
  { key: "seller_tax_id", label: "Seller tax ID" },
  { key: "buyer_name", label: "Buyer", wide: true },
  { key: "buyer_tax_id", label: "Buyer tax ID" },
  { key: "place_of_supply", label: "Place of supply", invoice: true },
  { key: "currency", label: "Currency" },
  { key: "against_invoice", label: "Against invoice", receipt: true },
  { key: "payment_mode", label: "Payment mode", receipt: true },
  { key: "payment_reference", label: "Payment reference", receipt: true },
];
const AMOUNT_FIELDS: { key: AmountKey; label: string; invoice?: boolean }[] = [
  { key: "taxable_value", label: "Net / taxable value", invoice: true },
  { key: "round_off", label: "Round off", invoice: true },
  { key: "total", label: "Total" },
];
const ITEM_COLUMNS: { key: keyof LineItem; label: string; number?: boolean }[] =
  [
    { key: "description", label: "Description" },
    { key: "hsn", label: "HSN/SAC" },
    { key: "qty", label: "Qty", number: true },
    { key: "rate", label: "Rate", number: true },
    { key: "gst_rate", label: "GST %", number: true },
    { key: "amount", label: "Amount", number: true },
  ];
const TAX_COLUMNS: {
  key: "label" | "rate" | "base" | "amount";
  label: string;
  number?: boolean;
}[] = [
  { key: "label", label: "As printed" },
  { key: "rate", label: "Rate %", number: true },
  { key: "base", label: "On amount", number: true },
  { key: "amount", label: "Tax amount", number: true },
];
const EMPTY_TAX: TaxForm = {
  type: "VAT",
  label: "",
  rate: "",
  base: "",
  amount: "",
  included: false,
};

const str = (v: string | number | null | undefined) =>
  v === null || v === undefined ? "" : String(v);

/** "1,234.50" -> 1234.5; empty -> null; not a number -> NaN (shown as an error). */
export function toNumber(text: string): number | null {
  const t = text.replace(/[₹,\s]/g, "");
  if (!t) return null;
  return /^-?\d*\.?\d+$/.test(t) ? Number(t) : NaN;
}

function toForm(d: ExtractedData): Form {
  const form = {
    doc_type: d.doc_type ?? "other",
    line_items: [],
  } as unknown as Form;
  for (const f of TEXT_FIELDS) form[f.key] = str(d[f.key]);
  // Read before L4: only the GSTIN was kept.
  form.seller_tax_id ||= str(d.seller_gstin);
  form.buyer_tax_id ||= str(d.buyer_gstin);
  form.tax_lines = (d.tax_lines ?? []).map((t) => ({
    type: t.type,
    label: str(t.label),
    rate: str(t.rate),
    base: str(t.base),
    amount: str(t.amount),
    included: t.included,
  }));
  for (const f of AMOUNT_FIELDS) form[f.key] = str(d[f.key]);
  form.line_items = d.line_items.map((i) => ({
    description: str(i.description),
    hsn: str(i.hsn),
    qty: str(i.qty),
    rate: str(i.rate),
    gst_rate: str(i.gst_rate),
    amount: str(i.amount),
  }));
  return form;
}

function toData(form: Form): { data: ExtractedData; bad: string[] } {
  const bad: string[] = [];
  const num = (label: string, text: string) => {
    const n = toNumber(text);
    if (Number.isNaN(n)) bad.push(label);
    return Number.isNaN(n) ? null : n;
  };
  const data = {
    doc_type: form.doc_type,
    line_items: [],
  } as unknown as ExtractedData;
  const rec = data as unknown as Record<string, unknown>;
  for (const f of TEXT_FIELDS) rec[f.key] = form[f.key].trim() || null;
  for (const f of AMOUNT_FIELDS) rec[f.key] = num(f.label, form[f.key]);
  data.tax_lines = form.tax_lines.map(
    (t, n): TaxLine => ({
      type: t.type,
      label: t.label.trim() || null,
      rate: num(`Tax ${n + 1} Rate %`, t.rate),
      base: num(`Tax ${n + 1} On amount`, t.base),
      amount: num(`Tax ${n + 1} Tax amount`, t.amount),
      included: t.included,
    }),
  );
  data.line_items = form.line_items.map((i, n) => ({
    description: i.description.trim() || null,
    hsn: i.hsn.trim() || null,
    qty: num(`Line ${n + 1} Qty`, i.qty),
    rate: num(`Line ${n + 1} Rate`, i.rate),
    gst_rate: num(`Line ${n + 1} GST %`, i.gst_rate),
    amount: num(`Line ${n + 1} Amount`, i.amount),
  }));
  return { data, bad };
}

const LABELS: Record<string, string> = Object.fromEntries(
  [...TEXT_FIELDS, ...AMOUNT_FIELDS].map((f) => [f.key, f.label]),
);
const MUST_HAVE: (TextKey | AmountKey)[] = ["number", "date", "total"];

/**
 * Values the user should look at first: OCR was unsure (below 85%) and the user has not
 * changed them yet, or a must-have value was not found.
 */
export function valuesToCheck(
  form: Form,
  found: Extraction,
): { key: string; label: string; reason: string }[] {
  const out: { key: string; label: string; reason: string }[] = [];
  for (const key of MUST_HAVE) {
    if (!form[key].trim())
      out.push({
        key,
        label: LABELS[key],
        reason: "not found, please type it",
      });
  }
  for (const [key, c] of Object.entries(found.confidence ?? {})) {
    if (c >= 0.85 || out.some((o) => o.key === key)) continue;
    const machine = str(
      found.machine_data[key as keyof ExtractedData] as string | number | null,
    );
    if (form[key as TextKey]?.trim() !== machine) continue; // the user already corrected it
    out.push({
      key,
      label: LABELS[key] ?? key,
      reason: `the scan was hard to read (${Math.round(c * 100)}% sure)`,
    });
  }
  // L3: values that can be read more than one way (date order, number style, currency, country)
  for (const [key, reason] of Object.entries(found.uncertain ?? {})) {
    if (out.some((o) => o.key === key)) continue;
    if (key === "country") {
      if (!found.country) out.push({ key, label: "Country", reason });
      continue;
    }
    if (key in LABELS) {
      const machine = str(
        found.machine_data[key as keyof ExtractedData] as
          | string
          | number
          | null,
      );
      if (form[key as TextKey]?.trim() !== machine) continue; // the user already corrected it
    }
    out.push({ key, label: LABELS[key] ?? key, reason });
  }
  return out;
}

export const LANGUAGE_NAMES: Record<string, string> = {
  en: "English",
  de: "German",
  fr: "French",
  es: "Spanish",
  it: "Italian",
  nl: "Dutch",
};

/** Language (a hint) and country (from evidence on the invoice). The user can choose the country. */
function CountryBar({ id, found }: { id: string; found: Extraction }) {
  const setCountry = useSetCountry(id);
  const choices = found.country_choices ?? [];
  const name = choices.find((c) => c.code === found.country)?.name;
  const unsure = !found.country;
  return (
    <div
      className={`flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border p-3 text-sm ${unsure ? "border-amber-300 bg-amber-50" : "border-slate-200 bg-slate-50"}`}
      aria-label="Language and country"
    >
      <span>
        <span className="text-slate-500">Language:</span>{" "}
        <span className="font-medium">
          {LANGUAGE_NAMES[found.language] ?? (found.language || "Unknown")}
        </span>
      </span>
      <label className="flex items-center gap-2">
        <span className="text-slate-500">Country:</span>
        <select
          aria-label="Country"
          value={found.country}
          disabled={setCountry.isPending}
          onChange={(e) => setCountry.mutate(e.target.value)}
          className={`rounded-lg border px-2 py-1 text-sm ${unsure ? "border-amber-400 bg-white" : "border-slate-300 bg-white"}`}
        >
          <option value="">Not sure - please choose</option>
          {choices.map((c) => (
            <option key={c.code} value={c.code}>
              {c.name}
            </option>
          ))}
        </select>
      </label>
      <span className="text-xs text-slate-500">
        {found.country_by_user
          ? "Chosen by you."
          : name
            ? `Found from: ${found.country_reasons.slice(0, 3).join("; ")}`
            : "Not decided from the language alone. Please choose it."}
      </span>
      {setCountry.error && (
        <span className="text-xs text-red-700">
          {setCountry.error instanceof ApiError
            ? setCountry.error.message
            : "Could not save the country."}
        </span>
      )}
    </div>
  );
}

/** L5: English machine translation under a German description. The original stays the value. */
function Translated({
  text,
  translation,
  line,
}: {
  text: string;
  translation: Extraction["translation"];
  line: number;
}) {
  const english = translation?.texts[text.trim()];
  if (!english) return null;
  const differ = translation?.numbers_differ.includes(text.trim());
  return (
    <span
      className="mt-0.5 block text-xs text-slate-500"
      aria-label={`Line ${line} English`}
    >
      English (machine translation):{" "}
      <span className="text-slate-700">{english}</span>
      {differ && (
        <span className="block text-amber-700">
          The numbers differ from the original. The original is what counts.
        </span>
      )}
    </span>
  );
}

/** Offline tax ID check: format, check digit, and "official register: not checked". */
export function TaxIdBadge({
  status,
  changed,
}: {
  status?: TaxIdStatus;
  changed: boolean;
}) {
  if (changed)
    return (
      <p className="text-xs text-slate-500">Save to check this tax ID again.</p>
    );
  if (!status) return null;
  const ok = status.format && status.checksum === true;
  const parts =
    status.type === null
      ? ["format not known"]
      : [
          status.format ? "format OK" : "format wrong",
          status.checksum === null
            ? "check digit not tried"
            : status.checksum
              ? "check digit OK"
              : "check digit wrong",
        ];
  return (
    <p
      className={`text-xs ${ok ? "text-emerald-700" : "text-red-700"}`}
      aria-label="Tax ID check"
    >
      {status.type !== null && (
        <span className="font-medium">{status.name}: </span>
      )}
      {parts.join(" · ")} · official register not checked
    </p>
  );
}

export function ReviewPanel({ id, status }: { id: string; status: string }) {
  const { data: found, error, isPending } = useExtraction(id, status);
  if (status !== "needs_review" && status !== "approved") return null;
  if (isPending)
    return <p className="text-sm text-slate-500">Loading invoice values…</p>;
  if (error || !found) {
    return (
      <Alert tone="error">
        {error instanceof ApiError
          ? error.message
          : "Could not load the values."}
      </Alert>
    );
  }
  return <ReviewForm key={found.updated_at} id={id} found={found} />;
}

function ReviewForm({ id, found }: { id: string; found: Extraction }) {
  const [form, setForm] = useState<Form>(() => {
    const f = toForm(found.data);
    // "Invoice" from the rules, but we already know whose GSTIN it is: show purchase / sales.
    if (
      f.doc_type === "invoice" &&
      (found.document_type === "purchase_invoice" ||
        found.document_type === "sales_invoice")
    ) {
      f.doc_type = found.document_type;
    }
    return f;
  });
  const [bad, setBad] = useState<string[]>([]);
  const save = useSaveExtraction(id);
  const isReceipt = form.doc_type === "payment_receipt";
  const approved = found.status === "approved";

  const set = (key: keyof Form, value: string) =>
    setForm((f) => ({ ...f, [key]: value }));
  const setTax = (n: number, key: keyof TaxForm, value: string | boolean) =>
    setForm((f) => ({
      ...f,
      tax_lines: f.tax_lines.map((t, k) =>
        k === n ? { ...t, [key]: value } : t,
      ),
    }));
  const taxTypes = found.tax_types ?? [];
  const savedTaxId = (side: "seller" | "buyer") =>
    str(found.data[`${side}_tax_id`] ?? found.data[`${side}_gstin`]);
  const setItem = (n: number, key: keyof LineItem, value: string) =>
    setForm((f) => ({
      ...f,
      line_items: f.line_items.map((i, k) =>
        k === n ? { ...i, [key]: value } : i,
      ),
    }));

  function submit(approve: boolean) {
    const { data, bad: wrong } = toData(form);
    setBad(wrong);
    if (wrong.length) return;
    save.mutate({ data, approve });
  }

  const visible = (f: { receipt?: boolean; invoice?: boolean }) =>
    isReceipt ? !f.invoice : !f.receipt;
  const checks = valuesToCheck(form, found);
  // The duplicate has its own box with a link; do not repeat it in the list.
  const warnings = found.warnings.filter(
    (w) => !(found.duplicate_of && w.startsWith("Possible duplicate")),
  );
  const flagged = new Set(checks.map((c) => c.key));

  return (
    <section
      aria-label="Invoice values"
      className="space-y-4 rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold text-slate-900">Invoice values</h2>
        {approved ? (
          <span className="rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-medium text-emerald-800">
            Approved
          </span>
        ) : (
          <span className="text-sm text-slate-500">
            Check the values, correct them, then approve.
          </span>
        )}
      </div>

      <CountryBar id={id} found={found} />

      {found.duplicate_of && (
        <div
          className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900"
          role="note"
          aria-label="Possible duplicate"
        >
          <span className="font-semibold">Possible duplicate.</span> The same
          seller, number and total are already in{" "}
          <Link
            href={`/documents/${found.duplicate_of.id}`}
            className="font-medium underline"
          >
            {found.duplicate_of.filename}
          </Link>
          . Nothing was deleted. Check both before you approve.
        </div>
      )}

      {(checks.length > 0 || warnings.length > 0) && (
        <div
          className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900"
          role="note"
        >
          <p className="font-semibold">
            Please check {checks.length > 0 ? "these values" : "this"}
          </p>
          <ul
            className="mt-1 list-disc space-y-1 pl-5"
            aria-label="Values to check"
          >
            {checks.map((c) => (
              <li key={c.key}>
                <span className="font-medium">{c.label}</span>: {c.reason}
              </li>
            ))}
            {warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      <label className="block space-y-1.5 text-sm font-medium text-slate-700">
        Type
        <select
          value={form.doc_type}
          onChange={(e) => set("doc_type", e.target.value)}
          className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal"
        >
          {Object.entries(DOC_TYPE_LABEL).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {TEXT_FIELDS.filter(visible).map((f) => (
          <div key={f.key} className="space-y-1">
            <Field
              label={f.label}
              value={form[f.key]}
              onChange={(v) => set(f.key, v)}
              placeholder={f.key.includes("date") ? "YYYY-MM-DD" : undefined}
              wide={f.wide}
              flag={flagged.has(f.key)}
              original={found.originals?.[f.key]}
            />
            {(f.key === "seller_tax_id" || f.key === "buyer_tax_id") &&
              form[f.key].trim() && (
                <TaxIdBadge
                  status={
                    found.tax_ids?.[
                      f.key === "seller_tax_id" ? "seller" : "buyer"
                    ]
                  }
                  changed={
                    form[f.key].replace(/[\s.\-/]/g, "").toUpperCase() !==
                    savedTaxId(f.key === "seller_tax_id" ? "seller" : "buyer")
                      .replace(/[\s.\-/]/g, "")
                      .toUpperCase()
                  }
                />
              )}
          </div>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {AMOUNT_FIELDS.filter(visible).map((f) => (
          <Field
            key={f.key}
            label={f.key === "total" && isReceipt ? "Amount" : f.label}
            value={form[f.key]}
            onChange={(v) => set(f.key, v)}
            inputMode="decimal"
            invalid={bad.includes(f.label)}
            flag={flagged.has(f.key)}
            original={found.originals?.[f.key]}
          />
        ))}
      </div>

      {!isReceipt && (
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-800">
              Taxes ({form.tax_lines.length})
            </h3>
            <Button
              variant="ghost"
              onClick={() =>
                setForm((f) => ({
                  ...f,
                  tax_lines: [...f.tax_lines, { ...EMPTY_TAX }],
                }))
              }
            >
              Add tax
            </Button>
          </div>
          {form.tax_lines.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-sm" aria-label="Tax lines">
                <thead>
                  <tr className="text-left text-xs text-slate-500">
                    <th className="px-1 py-1 font-medium">Tax</th>
                    {TAX_COLUMNS.map((c) => (
                      <th key={c.key} className="px-1 py-1 font-medium">
                        {c.label}
                      </th>
                    ))}
                    <th className="px-1 py-1 font-medium">
                      Included in prices
                    </th>
                    <th className="sr-only">Remove</th>
                  </tr>
                </thead>
                <tbody>
                  {form.tax_lines.map((t, n) => (
                    <tr key={n}>
                      <td className="px-1 py-0.5">
                        <select
                          aria-label={`Tax ${n + 1} type`}
                          value={t.type}
                          onChange={(e) => setTax(n, "type", e.target.value)}
                          className="rounded border border-slate-300 bg-white px-2 py-1"
                        >
                          {(taxTypes.some((x) => x.code === t.type)
                            ? taxTypes
                            : [{ code: t.type, name: t.type }, ...taxTypes]
                          ).map((x) => (
                            <option key={x.code} value={x.code} title={x.name}>
                              {x.code}
                            </option>
                          ))}
                        </select>
                      </td>
                      {TAX_COLUMNS.map((c) => (
                        <td key={c.key} className="px-1 py-0.5">
                          <input
                            aria-label={`Tax ${n + 1} ${c.label}`}
                            value={t[c.key]}
                            inputMode={c.number ? "decimal" : undefined}
                            onChange={(e) => setTax(n, c.key, e.target.value)}
                            className={`w-full rounded border px-2 py-1 ${c.key === "label" ? "min-w-40" : "min-w-16"} ${bad.includes(`Tax ${n + 1} ${c.label}`) ? "border-red-400" : "border-slate-300"}`}
                          />
                        </td>
                      ))}
                      <td className="px-1 py-0.5 text-center">
                        <input
                          type="checkbox"
                          aria-label={`Tax ${n + 1} included in prices`}
                          checked={t.included}
                          onChange={(e) =>
                            setTax(n, "included", e.target.checked)
                          }
                        />
                      </td>
                      <td className="px-1">
                        <button
                          type="button"
                          aria-label={`Remove tax ${n + 1}`}
                          className="rounded px-2 text-slate-500 hover:bg-slate-100 hover:text-red-600"
                          onClick={() =>
                            setForm((f) => ({
                              ...f,
                              tax_lines: f.tax_lines.filter((_, k) => k !== n),
                            }))
                          }
                        >
                          ×
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {!isReceipt && (
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-800">
              Line items ({form.line_items.length})
            </h3>
            {found.translation && !found.translation.available && (
              <span className="text-xs text-slate-500">
                No English translation. {found.translation.reason}
              </span>
            )}
            <Button
              variant="ghost"
              onClick={() =>
                setForm((f) => ({
                  ...f,
                  line_items: [
                    ...f.line_items,
                    {
                      description: "",
                      hsn: "",
                      qty: "",
                      rate: "",
                      gst_rate: "",
                      amount: "",
                    },
                  ],
                }))
              }
            >
              Add line
            </Button>
          </div>
          {form.line_items.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-xs text-slate-500">
                    {ITEM_COLUMNS.map((c) => (
                      <th key={c.key} className="px-1 py-1 font-medium">
                        {c.label}
                      </th>
                    ))}
                    <th className="sr-only">Remove</th>
                  </tr>
                </thead>
                <tbody>
                  {form.line_items.map((item, n) => (
                    <tr key={n}>
                      {ITEM_COLUMNS.map((c) => (
                        <td key={c.key} className="px-1 py-0.5">
                          <input
                            aria-label={`Line ${n + 1} ${c.label}`}
                            value={item[c.key]}
                            inputMode={c.number ? "decimal" : undefined}
                            onChange={(e) => setItem(n, c.key, e.target.value)}
                            className={`w-full rounded border px-2 py-1 ${c.key === "description" ? "min-w-48" : "min-w-16"} ${bad.includes(`Line ${n + 1} ${c.label}`) ? "border-red-400" : "border-slate-300"}`}
                          />
                          {c.key === "description" && (
                            <Translated
                              text={item.description}
                              translation={found.translation}
                              line={n + 1}
                            />
                          )}
                        </td>
                      ))}
                      <td className="px-1">
                        <button
                          type="button"
                          aria-label={`Remove line ${n + 1}`}
                          className="rounded px-2 text-slate-500 hover:bg-slate-100 hover:text-red-600"
                          onClick={() =>
                            setForm((f) => ({
                              ...f,
                              line_items: f.line_items.filter(
                                (_, k) => k !== n,
                              ),
                            }))
                          }
                        >
                          ×
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {bad.length > 0 && (
        <Alert tone="error">Please write a number in: {bad.join(", ")}.</Alert>
      )}
      {save.error && (
        <Alert tone="error">
          {save.error instanceof ApiError
            ? save.error.message
            : "Saving failed."}
        </Alert>
      )}

      <div className="flex flex-wrap gap-2">
        <Button
          loading={save.isPending && save.variables?.approve}
          onClick={() => submit(true)}
        >
          {approved ? "Save and keep approved" : "Approve"}
        </Button>
        <Button
          variant="secondary"
          loading={save.isPending && !save.variables?.approve}
          onClick={() => submit(false)}
        >
          {approved ? "Mark as not checked" : "Save without approving"}
        </Button>
        {found.edited && (
          <span className="self-center text-xs text-slate-500">
            You changed some values.
          </span>
        )}
      </div>
    </section>
  );
}

function Field({
  label,
  value,
  onChange,
  placeholder,
  inputMode,
  invalid,
  wide,
  flag,
  original,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  inputMode?: "decimal";
  invalid?: boolean;
  wide?: boolean;
  flag?: boolean;
  /** L5: the label and value exactly as printed on the invoice */
  original?: { label: string; value: string };
}) {
  return (
    <div className={`space-y-1 ${wide ? "sm:col-span-1" : ""}`}>
      <label className="block space-y-1 text-sm font-medium text-slate-700">
        {label}
        <input
          value={value}
          placeholder={placeholder}
          inputMode={inputMode}
          aria-invalid={invalid || undefined}
          data-check={flag || undefined}
          onChange={(e) => onChange(e.target.value)}
          className={`block w-full rounded-lg border px-3 py-1.5 text-sm font-normal text-slate-900 ${invalid ? "border-red-400 bg-white" : flag ? "border-amber-400 bg-amber-50" : "border-slate-300 bg-white"}`}
        />
      </label>
      {original && (original.label || original.value) && (
        <span
          className="block break-words text-xs text-slate-500"
          title={`${original.label}: ${original.value}`}
          aria-label={`${label} on the invoice`}
        >
          On the invoice:{" "}
          <span className="text-slate-700">
            {original.label ? `${original.label}: ` : ""}
            {original.value}
          </span>
        </span>
      )}
    </div>
  );
}
