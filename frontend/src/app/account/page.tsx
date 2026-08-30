"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useAuth } from "@/lib/auth";

export default function AccountPage() {
  const { user, loading, logout, upgradeToPro } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) router.replace("/login?next=/account");
  }, [user, loading, router]);

  if (loading || !user) {
    return (
      <main className="max-w-lg mx-auto px-4 py-16 text-center text-[var(--muted)]">
        Loading…
      </main>
    );
  }

  return (
    <main className="max-w-lg mx-auto px-4 py-12 space-y-8">
      <h1 className="text-3xl font-bold tracking-tight">Account</h1>

      <div className="bg-[var(--card)] border border-[var(--border)] rounded-2xl p-6 space-y-4">
        <div>
          <p className="text-xs text-[var(--muted)]">Email</p>
          <p className="font-medium">{user.email}</p>
        </div>
        {user.name && (
          <div>
            <p className="text-xs text-[var(--muted)]">Name</p>
            <p className="font-medium">{user.name}</p>
          </div>
        )}
        <div>
          <p className="text-xs text-[var(--muted)]">Plan</p>
          <p className="font-medium capitalize flex items-center gap-2">
            {user.plan}
            {user.plan === "pro" && (
              <span className="text-[10px] uppercase bg-[var(--accent)] text-white px-1.5 py-0.5 rounded">
                Active
              </span>
            )}
          </p>
        </div>
      </div>

      {user.plan === "free" ? (
        <div className="bg-[var(--accent-soft)] border border-[var(--accent)]/30 rounded-2xl p-6 space-y-3">
          <h2 className="font-semibold">Upgrade to Pro — $9/mo</h2>
          <ul className="text-sm space-y-1 text-[var(--ink)]">
            <li>• Unlimited rewrites</li>
            <li>• File uploads & higher limits</li>
            <li>• History of past runs</li>
          </ul>
          <button
            onClick={upgradeToPro}
            className="w-full py-2.5 rounded-lg bg-[var(--accent)] text-white text-sm font-medium"
          >
            Upgrade now
          </button>
          <p className="text-xs text-[var(--muted)]">
            Demo: activates Pro locally. Production will redirect to Dodo Payments checkout.
          </p>
        </div>
      ) : (
        <div className="bg-[var(--card)] border border-[var(--border)] rounded-2xl p-6 text-sm text-[var(--muted)]">
          You are on Pro. Manage billing in production via the customer portal (Dodo Payments).
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        <Link
          href="/history"
          className="px-4 py-2 rounded-lg border border-[var(--border)] text-sm hover:bg-[var(--accent-soft)]"
        >
          View history
        </Link>
        <button
          onClick={() => {
            logout();
            router.push("/");
          }}
          className="px-4 py-2 rounded-lg text-sm text-[var(--muted)] hover:text-[var(--ink)]"
        >
          Log out
        </button>
      </div>
    </main>
  );
}
