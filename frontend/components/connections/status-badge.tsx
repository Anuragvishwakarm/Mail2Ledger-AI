import type { ConnectionStatus } from "@/types/api";

const STYLES: Record<ConnectionStatus, { label: string; className: string }> = {
  connected: { label: "Connected", className: "bg-emerald-50 text-emerald-700 ring-emerald-600/20" },
  authorization_required: { label: "Authorization required", className: "bg-amber-50 text-amber-800 ring-amber-600/20" },
  token_expired: { label: "Token expired", className: "bg-amber-50 text-amber-800 ring-amber-600/20" },
  access_revoked: { label: "Access revoked", className: "bg-red-50 text-red-700 ring-red-600/20" },
  connection_failed: { label: "Connection failed", className: "bg-red-50 text-red-700 ring-red-600/20" },
  disconnected: { label: "Disconnected", className: "bg-slate-100 text-slate-600 ring-slate-500/20" },
};

export function StatusBadge({ status }: { status: ConnectionStatus }) {
  const s = STYLES[status] ?? STYLES.connection_failed;
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${s.className}`}>
      {s.label}
    </span>
  );
}
