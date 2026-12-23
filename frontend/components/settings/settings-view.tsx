"use client";

import { Card } from "@/components/ui/card";
import Link from "next/link";
import { StatusBadge } from "@/components/connections/status-badge";
import { useCurrentUser } from "@/hooks/useAuth";
import { useConnections } from "@/hooks/useConnections";
import { ChangePasswordForm } from "./change-password-form";
import { ProfileForm } from "./profile-form";

export function SettingsView() {
  const { data: user } = useCurrentUser();
  const { data: connections } = useConnections();
  if (!user) return null;
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <h1 className="text-2xl font-semibold text-slate-900">Account settings</h1>
      <Card title="Profile" description="Your name as shown in Mail2Ledger AI.">
        <ProfileForm user={user} />
      </Card>
      <Card title="Security" description="Change the password you use to log in to Mail2Ledger AI.">
        <ChangePasswordForm />
      </Card>
      <Card title="Connected accounts" description="Gmail accounts linked to Mail2Ledger AI.">
        {connections && connections.length > 0 ? (
          <ul className="divide-y divide-slate-100">
            {connections.map((c) => (
              <li key={c.id} className="flex items-center justify-between py-2 text-sm">
                <span className="text-slate-800">{c.email_address}</span>
                <StatusBadge status={c.status} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-slate-500">No email accounts connected.</p>
        )}
        <Link
          href="/email-connections"
          className="mt-4 inline-block text-sm font-medium text-indigo-600 hover:text-indigo-700"
        >
          Manage or disconnect accounts
        </Link>
      </Card>
    </div>
  );
}
