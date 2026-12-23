"use client";

import { useSearchParams } from "next/navigation";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useConnections, useStartGmailConnect } from "@/hooks/useConnections";
import { ApiError } from "@/services/api";
import { CallbackMessage } from "./callback-message";
import { ConnectionRow } from "./connection-row";

export function ConnectionsView() {
  const params = useSearchParams();
  const { data: connections, isPending, error } = useConnections();
  const connect = useStartGmailConnect();

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Email connections</h1>
          <p className="mt-1 text-sm text-slate-500">
            Connect Gmail with Google&apos;s own sign-in. We never see or store your Gmail password.
          </p>
        </div>
        <Button onClick={() => connect.mutate(undefined)} loading={connect.isPending}>
          Connect Gmail
        </Button>
      </div>

      <CallbackMessage result={params.get("result")} />
      {connect.error && (
        <Alert tone="error">
          {connect.error instanceof ApiError ? connect.error.message : "Could not start Google sign-in."}
        </Alert>
      )}

      <Card title="Connected accounts">
        {isPending ? (
          <p className="text-sm text-slate-500">Loading…</p>
        ) : error ? (
          <Alert tone="error">Could not load your connections. Please refresh the page.</Alert>
        ) : connections && connections.length > 0 ? (
          <ul className="divide-y divide-slate-100">
            {connections.map((c) => (
              <ConnectionRow key={c.id} connection={c} />
            ))}
          </ul>
        ) : (
          <p className="text-sm text-slate-500">No Gmail accounts connected yet. Press Connect Gmail to add one.</p>
        )}
      </Card>
    </div>
  );
}
