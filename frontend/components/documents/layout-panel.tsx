"use client";

import { useState } from "react";
import type { Box, PageLayout, PageText } from "@/types/api";

export type Highlight = { key: Box | null; value: Box | null } | null;
type Tab = "fields" | "tables" | "text";

/** What the layout step found: label/value pairs, tables, and the text in reading order. */
export function LayoutPanel({
  page,
  onHighlight,
}: {
  page: PageText;
  onHighlight: (h: Highlight) => void;
}) {
  const layout: PageLayout = page.layout ?? {};
  const fields = layout.fields ?? [];
  const tables = layout.tables ?? [];
  const [tab, setTab] = useState<Tab>(fields.length ? "fields" : "text");

  const tabs: { id: Tab; label: string }[] = [
    { id: "fields", label: `Labels and values (${fields.length})` },
    { id: "tables", label: `Tables (${tables.length})` },
    { id: "text", label: "Text" },
  ];

  return (
    <div className="space-y-3">
      <div role="tablist" aria-label="What was found" className="flex flex-wrap gap-1 border-b border-slate-200">
        {tabs.map((t) => (
          <button
            key={t.id}
            role="tab"
            type="button"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${
              tab === t.id
                ? "border-indigo-600 text-indigo-700"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "fields" &&
        (fields.length ? (
          <div className="max-h-[70vh] overflow-auto rounded-xl border border-slate-200 bg-white">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-3 py-2 font-medium">Label</th>
                  <th className="px-3 py-2 font-medium">Value</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {fields.map((f, i) => (
                  <tr
                    key={i}
                    data-testid="field-row"
                    className="cursor-default align-top hover:bg-indigo-50"
                    onMouseEnter={() => onHighlight({ key: f.key_box, value: f.value_box })}
                    onMouseLeave={() => onHighlight(null)}
                    onFocus={() => onHighlight({ key: f.key_box, value: f.value_box })}
                    onBlur={() => onHighlight(null)}
                    tabIndex={0}
                  >
                    <td className="px-3 py-2 text-slate-600">{f.key}</td>
                    <td className="whitespace-pre-line px-3 py-2 font-medium text-slate-900">{f.value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty>No labels with values were found on this page.</Empty>
        ))}

      {tab === "tables" &&
        (tables.length ? (
          <div className="space-y-4">
            {tables.map((t, ti) => (
              <div
                key={ti}
                className="overflow-auto rounded-xl border border-slate-200 bg-white"
                onMouseEnter={() => onHighlight({ key: t.box, value: null })}
                onMouseLeave={() => onHighlight(null)}
              >
                <table className="w-full text-left text-xs" aria-label={`Table ${ti + 1}`}>
                  <thead className="bg-slate-50 text-slate-600">
                    <tr>
                      {t.header.map((h, k) => (
                        <th key={k} className="whitespace-nowrap px-2 py-2 font-semibold">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {t.rows.map((r, ri) => (
                      <tr key={ri}>
                        {t.header.map((_, k) => (
                          <td key={k} className="px-2 py-1.5 text-slate-800">
                            {r[k] ?? ""}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </div>
        ) : (
          <Empty>No table was found on this page.</Empty>
        ))}

      {tab === "text" && (
        <pre className="max-h-[70vh] overflow-auto whitespace-pre rounded-xl border border-slate-200 bg-white p-4 font-mono text-xs leading-5 text-slate-800">
          {page.text}
        </pre>
      )}
    </div>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="rounded-xl border border-dashed border-slate-300 p-4 text-sm text-slate-500">{children}</p>;
}
