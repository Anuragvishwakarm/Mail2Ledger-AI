import type { Metadata } from "next";
import { Suspense } from "react";
import { ConnectionsView } from "@/components/connections/connections-view";

export const metadata: Metadata = { title: "Email connections" };

export default function EmailConnectionsPage() {
  return (
    <Suspense>
      <ConnectionsView />
    </Suspense>
  );
}
