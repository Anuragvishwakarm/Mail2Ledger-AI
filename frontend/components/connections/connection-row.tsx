"use client";

import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { useDisconnect, useStartGmailConnect } from "@/hooks/useConnections";
import type { EmailConnection } from "@/types/api";
import { StatusBadge } from "./status-badge";

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export function ConnectionRow({ connection }: { connection: EmailConnection }) {
  const [confirming, setConfirming] = useState(false);
  const disconnect = useDisconnect();
  const reconnect = useStartGmailConnect();

  return (
    <li className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <p className="truncate font-medium text-slate-900">{connection.email_address}</p>
          <StatusBadge status={connection.status} />
        </div>
        <p className="mt-1 text-sm text-slate-500">
          {connection.provider_label} · connected {dateFormat.format(new Date(connection.connected_at))}
        </p>
        {connection.last_error && connection.status !== "connected" && (
          <p className="mt-1 text-sm text-amber-700">{connection.last_error}</p>
        )}
      </div>
      <div className="flex shrink-0 items-center gap-2">
        {connection.status === "connected" && (
          <Link
            href={`/inbox?connection=${connection.id}`}
            className="rounded-lg px-3 py-2 text-sm font-medium text-indigo-600 hover:bg-indigo-50"
          >
            View inbox
          </Link>
        )}
        {connection.needs_reconnect && (
          <Button variant="primary" loading={reconnect.isPending} onClick={() => reconnect.mutate(connection.id)}>
            {connection.status === "authorization_required" ? "Allow Gmail access" : "Reconnect"}
          </Button>
        )}
        {confirming ? (
          <>
            <span className="text-sm text-slate-600">Disconnect?</span>
            <Button
              variant="secondary"
              className="border-red-300 text-red-700 hover:bg-red-50"
              loading={disconnect.isPending}
              onClick={() => disconnect.mutate(connection.id)}
            >
              Yes, disconnect
            </Button>
            <Button variant="ghost" onClick={() => setConfirming(false)}>
              Cancel
            </Button>
          </>
        ) : (
          <Button variant="secondary" onClick={() => setConfirming(true)}>
            Disconnect
          </Button>
        )}
      </div>
    </li>
  );
}
