import type { ReactNode } from "react";

export function AuthCard({ title, subtitle, children, footer }: { title: string; subtitle?: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="w-full max-w-md">
      <div className="mb-8 text-center">
        <p className="text-lg font-semibold tracking-tight text-indigo-600">Mail2Ledger AI</p>
        <h1 className="mt-4 text-2xl font-semibold text-slate-900">{title}</h1>
        {subtitle && <p className="mt-2 text-sm text-slate-500">{subtitle}</p>}
      </div>
      <div className="rounded-xl border border-slate-200 bg-white p-8 shadow-sm">{children}</div>
      {footer && <div className="mt-6 text-center text-sm text-slate-600">{footer}</div>}
    </div>
  );
}
