"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { useCurrentUser, useLogout } from "@/hooks/useAuth";
import { ApiError } from "@/services/api";

const NAV: { href: string; label: string; soon?: string }[] = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/email-connections", label: "Email Connections" },
  { href: "/inbox", label: "Inbox Preview" },
  { href: "/documents", label: "Documents" },
  { href: "/settings", label: "Account Settings" },
];

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { data: user, error, isPending } = useCurrentUser();
  const logout = useLogout();

  useEffect(() => {
    if (error instanceof ApiError && error.status === 401) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    }
  }, [error, pathname, router]);

  return (
    <div className="flex min-h-screen">
      <aside className="hidden w-64 shrink-0 flex-col border-r border-slate-200 bg-white px-4 py-6 md:flex">
        <p className="px-3 text-lg font-semibold tracking-tight text-indigo-600">Mail2Ledger AI</p>
        <nav className="mt-8 space-y-1" aria-label="Main">
          {NAV.map((item) =>
            item.soon ? (
              <span
                key={item.href}
                className="flex items-center justify-between rounded-lg px-3 py-2 text-sm text-slate-400"
                title={`Available from ${item.soon}`}
              >
                {item.label}
                <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium uppercase">Soon</span>
              </span>
            ) : (
              <Link
                key={item.href}
                href={item.href}
                aria-current={pathname === item.href ? "page" : undefined}
                className={`block rounded-lg px-3 py-2 text-sm font-medium ${
                  pathname === item.href ? "bg-indigo-50 text-indigo-700" : "text-slate-700 hover:bg-slate-100"
                }`}
              >
                {item.label}
              </Link>
            ),
          )}
        </nav>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center justify-between border-b border-slate-200 bg-white px-6">
          <span className="font-semibold text-indigo-600 md:hidden">Mail2Ledger AI</span>
          <div className="ml-auto flex items-center gap-4">
            <span className="text-sm text-slate-600">{isPending ? "…" : user?.email}</span>
            <Button variant="secondary" onClick={() => logout.mutate()} loading={logout.isPending}>
              Log out
            </Button>
          </div>
        </header>
        <main className="flex-1 px-6 py-8">
          {isPending ? (
            <p className="text-sm text-slate-500">Loading…</p>
          ) : user ? (
            children
          ) : (
            <p className="text-sm text-slate-500">Redirecting to log in…</p>
          )}
        </main>
      </div>
    </div>
  );
}
