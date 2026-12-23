"use client";

import Link from "next/link";
import { useState } from "react";
import { Alert } from "@/components/ui/alert";
import { useCurrentUser } from "@/hooks/useAuth";
import { useConnectionSummary } from "@/hooks/useConnections";
import { useDashboard } from "@/hooks/useDocuments";
import { ApiError } from "@/services/api";
import type { DashboardData } from "@/types/api";

// Categorical slots 1 and 2 of the validated reference palette (blue, orange): identity, not good/bad.
const PURCHASES = "#257de0";
const SALES = "#f47230";

const money = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
const short = new Intl.NumberFormat("en-IN", { notation: "compact", maximumFractionDigits: 1 });

export function thisMonth(now = new Date()): string {
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

export function monthLabel(month: string, style: "long" | "short" = "long"): string {
  const [y, m] = month.split("-").map(Number);
  return new Intl.DateTimeFormat("en-IN", { month: style, year: style === "long" ? "numeric" : undefined }).format(
    new Date(y, m - 1, 1),
  );
}

export function DashboardSummary() {
  const { data: user } = useCurrentUser();
  const { data: connections } = useConnectionSummary();
  const [month, setMonth] = useState(thisMonth());
  const { data, error, isPending } = useDashboard(month);

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Welcome, {user?.full_name}</h1>
          <p className="mt-1 text-sm text-slate-500">
            Totals from your invoices and receipts. {connections ? `${connections.active} Gmail connected.` : ""}
          </p>
        </div>
        <label className="text-sm font-medium text-slate-700">
          Month
          <input
            type="month"
            value={month}
            max={thisMonth()}
            onChange={(e) => e.target.value && setMonth(e.target.value)}
            className="mt-1.5 block rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          />
        </label>
      </div>

      {error && (
        <Alert tone="error">{error instanceof ApiError ? error.message : "Could not load the dashboard."}</Alert>
      )}
      {isPending && <p className="text-sm text-slate-500">Loading…</p>}
      {data && <Dashboard data={data} />}
    </div>
  );
}

function Dashboard({ data }: { data: DashboardData }) {
  const t = data.totals;
  const s = data.status_counts;
  const empty = Object.values(data.counts).every((n) => n === 0);
  const tiles = [
    { label: "Purchases", value: t.purchases, note: `${data.counts.purchase_invoice} invoice(s)`, swatch: PURCHASES },
    { label: "Sales", value: t.sales, note: `${data.counts.sales_invoice} invoice(s)`, swatch: SALES },
    { label: "GST paid on purchases", value: t.gst_paid, note: "input tax" },
    { label: "GST on sales", value: t.gst_collected, note: "output tax" },
    {
      label: t.net_gst >= 0 ? "GST to pay (sales − purchases)" : "GST credit (purchases − sales)",
      value: Math.abs(t.net_gst),
      note: "before other adjustments",
    },
  ];

  return (
    <>
      {s.needs_review > 0 && (
        <Alert tone="info">
          <span>
            {s.needs_review} document{s.needs_review === 1 ? "" : "s"} need{s.needs_review === 1 ? "s" : ""} your check.{" "}
            <Link href="/documents" className="font-medium text-indigo-700 underline">
              Review them
            </Link>{" "}
            so the totals are right.
          </span>
        </Alert>
      )}

      <section aria-label={`Totals for ${monthLabel(data.month)}`} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {tiles.map((tile) => (
          <div key={tile.label} className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <p className="flex items-center gap-1.5 text-sm text-slate-500">
              {tile.swatch && <span className="inline-block size-2.5 rounded-sm" style={{ background: tile.swatch }} />}
              {tile.label}
            </p>
            <p className="mt-2 text-2xl font-semibold tabular-nums text-slate-900">{money.format(tile.value)}</p>
            <p className="text-xs text-slate-500">{tile.note}</p>
          </div>
        ))}
      </section>

      {empty && (
        <p className="rounded-xl border border-dashed border-slate-300 p-4 text-sm text-slate-500">
          No invoices dated {monthLabel(data.month)} yet. Import some on the{" "}
          <Link href="/documents" className="font-medium text-indigo-600 underline">
            Documents
          </Link>{" "}
          page (try Find invoices now).
        </p>
      )}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <section aria-label="Last 6 months" className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-slate-900">Purchases and sales, last 6 months</h2>
            <div className="flex gap-4 text-xs text-slate-600" aria-hidden>
              <span className="flex items-center gap-1.5">
                <span className="inline-block size-2.5 rounded-sm" style={{ background: PURCHASES }} /> Purchases
              </span>
              <span className="flex items-center gap-1.5">
                <span className="inline-block size-2.5 rounded-sm" style={{ background: SALES }} /> Sales
              </span>
            </div>
          </div>
          <MonthChart months={data.months} />
          <details className="mt-2 text-sm">
            <summary className="cursor-pointer text-slate-500">Show as table</summary>
            <table className="mt-2 w-full text-left text-sm">
              <thead className="text-xs text-slate-500">
                <tr>
                  <th className="py-1 font-medium">Month</th>
                  <th className="py-1 text-right font-medium">Purchases</th>
                  <th className="py-1 text-right font-medium">Sales</th>
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {data.months.map((m) => (
                  <tr key={m.month} className="border-t border-slate-100">
                    <td className="py-1">{monthLabel(m.month)}</td>
                    <td className="py-1 text-right">{money.format(m.purchases)}</td>
                    <td className="py-1 text-right">{money.format(m.sales)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </section>

        <div className="space-y-6">
          <TopList title="Top vendors this month" rows={data.top_vendors} color={PURCHASES} empty="No purchases yet." />
          <TopList title="Top customers this month" rows={data.top_customers} color={SALES} empty="No sales yet." />
        </div>
      </div>

      <section aria-label="Documents" className="grid gap-4 sm:grid-cols-4">
        {[
          { label: "Need review", value: s.needs_review, href: "/documents" },
          { label: "Approved", value: s.approved },
          { label: "Being read", value: s.in_progress },
          { label: "Could not be read", value: s.failed },
        ].map((c) => (
          <div key={c.label} className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <p className="text-sm text-slate-500">{c.label}</p>
            <p className="mt-1 text-xl font-semibold tabular-nums text-slate-900">
              {c.href && c.value > 0 ? (
                <Link href={c.href} className="text-indigo-700 underline">
                  {c.value}
                </Link>
              ) : (
                c.value
              )}
            </p>
          </div>
        ))}
      </section>
    </>
  );
}

/** Grouped bars, one y-axis, thin bars with rounded tops, hover shows the exact amounts. */
export function MonthChart({ months }: { months: DashboardData["months"] }) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 600;
  const H = 220;
  const pad = { top: 12, right: 8, bottom: 28, left: 52 };
  const max = Math.max(1, ...months.flatMap((m) => [m.purchases, m.sales]));
  const nice = niceMax(max);
  const plotW = W - pad.left - pad.right;
  const plotH = H - pad.top - pad.bottom;
  const group = plotW / months.length;
  const bar = Math.min(22, group / 3);
  const y = (v: number) => pad.top + plotH - (v / nice) * plotH;
  const ticks = [0, nice / 2, nice];

  return (
    <div className="relative mt-3">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Purchases and sales by month">
        {ticks.map((v) => (
          <g key={v}>
            <line x1={pad.left} x2={W - pad.right} y1={y(v)} y2={y(v)} stroke="#e2e8f0" strokeWidth={1} />
            <text x={pad.left - 6} y={y(v) + 4} textAnchor="end" fontSize={11} fill="#64748b">
              {short.format(v)}
            </text>
          </g>
        ))}
        {months.map((m, i) => {
          const x0 = pad.left + i * group + group / 2;
          return (
            <g key={m.month}>
              <rect
                x={pad.left + i * group}
                y={pad.top}
                width={group}
                height={plotH}
                fill={hover === i ? "#f1f5f9" : "transparent"}
                onMouseEnter={() => setHover(i)}
                onMouseLeave={() => setHover(null)}
                data-testid="month-hit"
              />
              <Bar x={x0 - bar - 1} w={bar} top={y(m.purchases)} bottom={y(0)} color={PURCHASES} />
              <Bar x={x0 + 1} w={bar} top={y(m.sales)} bottom={y(0)} color={SALES} />
              <text x={x0} y={H - 8} textAnchor="middle" fontSize={11} fill="#64748b">
                {monthLabel(m.month, "short")}
              </text>
            </g>
          );
        })}
      </svg>
      {hover !== null && (
        <div
          role="tooltip"
          className="pointer-events-none absolute top-0 whitespace-nowrap rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-md"
          style={{
            left: `${((pad.left + (hover + 0.5) * group) / W) * 100}%`,
            transform: `translateX(${hover === 0 ? "-20%" : hover >= months.length - 2 ? "-90%" : "-50%"})`,
          }}
        >
          <p className="font-medium text-slate-900">{monthLabel(months[hover].month)}</p>
          <p className="text-slate-700">Purchases {money.format(months[hover].purchases)}</p>
          <p className="text-slate-700">Sales {money.format(months[hover].sales)}</p>
        </div>
      )}
    </div>
  );
}

function Bar({ x, w, top, bottom, color }: { x: number; w: number; top: number; bottom: number; color: string }) {
  const h = bottom - top;
  if (h <= 0) return null;
  const r = Math.min(4, h, w / 2);
  // Rounded top corners only; the bar stays anchored to the baseline.
  const d = `M${x},${bottom} V${top + r} Q${x},${top} ${x + r},${top} H${x + w - r} Q${x + w},${top} ${x + w},${top + r} V${bottom} Z`;
  return <path d={d} fill={color} pointerEvents="none" />;
}

function niceMax(v: number): number {
  const p = 10 ** Math.floor(Math.log10(v));
  for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= v) return m * p;
  return 10 * p;
}

function TopList({
  title,
  rows,
  color,
  empty,
}: {
  title: string;
  rows: { name: string; total: number }[];
  color: string;
  empty: string;
}) {
  const max = Math.max(1, ...rows.map((r) => r.total));
  return (
    <section aria-label={title} className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
      <h2 className="text-base font-semibold text-slate-900">{title}</h2>
      {rows.length === 0 ? (
        <p className="mt-2 text-sm text-slate-500">{empty}</p>
      ) : (
        <ul className="mt-3 space-y-2.5">
          {rows.map((r) => (
            <li key={r.name} className="text-sm">
              <div className="flex justify-between gap-3">
                <span className="truncate text-slate-800" title={r.name}>
                  {r.name}
                </span>
                <span className="shrink-0 tabular-nums text-slate-700">{money.format(r.total)}</span>
              </div>
              <div className="mt-1 h-2 rounded-r bg-slate-100">
                <div className="h-2 rounded-r" style={{ width: `${(r.total / max) * 100}%`, background: color }} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
