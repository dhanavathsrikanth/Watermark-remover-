"use client";

import Link from "next/link";
import { useAuth } from "@/lib/auth";

export default function PricingPage() {
  const { user, upgradeToPro } = useAuth();

  return (
    <main className="max-w-4xl mx-auto px-4 py-12 space-y-10">
      <div className="text-center space-y-2">
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">Simple pricing</h1>
        <p className="text-[var(--muted)]">Start free. Upgrade when you need more.</p>
      </div>

      <div className="grid sm:grid-cols-2 gap-6">
        {/* Free */}
        <div className="bg-[var(--card)] border border-[var(--border)] rounded-2xl p-6 space-y-4">
          <div>
            <h2 className="text-lg font-semibold">Free</h2>
            <p className="text-3xl font-bold mt-1">$0</p>
            <p className="text-sm text-[var(--muted)]">No card required</p>
          </div>
          <ul className="text-sm space-y-2 text-[var(--ink)]">
            <li>✓ 3 rewrites per day</li>
            <li>✓ Inspect invisible characters</li>
            <li>✓ Unicode cleaner</li>
            <li>✓ Paste text (up to ~5k words)</li>
            <li className="text-[var(--muted)]">— File uploads</li>
            <li className="text-[var(--muted)]">— Multipass / aggressive unlimited</li>
          </ul>
          <Link
            href="/"
            className="block text-center py-2.5 rounded-lg border border-[var(--border)] text-sm font-medium hover:bg-[var(--accent-soft)] transition"
          >
            Start free
          </Link>
        </div>

        {/* Pro */}
        <div className="bg-[var(--card)] border-2 border-[var(--accent)] rounded-2xl p-6 space-y-4 relative">
          <span className="absolute -top-3 left-1/2 -translate-x-1/2 text-xs bg-[var(--accent)] text-white px-3 py-0.5 rounded-full">
            Most popular
          </span>
          <div>
            <h2 className="text-lg font-semibold">Pro</h2>
            <p className="text-3xl font-bold mt-1">
              $9<span className="text-base font-normal text-[var(--muted)]">/mo</span>
            </p>
            <p className="text-sm text-[var(--muted)]">Cancel anytime</p>
          </div>
          <ul className="text-sm space-y-2">
            <li>✓ Unlimited rewrites</li>
            <li>✓ Aggressive + multipass modes</li>
            <li>✓ File uploads (.docx, .pdf, .txt)</li>
            <li>✓ Higher word limits (~50k)</li>
            <li>✓ History of past runs</li>
            <li>✓ Priority processing</li>
          </ul>
          {user?.plan === "pro" ? (
            <button disabled className="w-full py-2.5 rounded-lg bg-gray-200 dark:bg-stone-700 text-sm font-medium opacity-70">
              Current plan
            </button>
          ) : (
            <button
              onClick={() => {
                if (!user) {
                  window.location.href = "/login?next=/pricing";
                  return;
                }
                upgradeToPro();
              }}
              className="w-full py-2.5 rounded-lg bg-[var(--accent)] text-white text-sm font-medium hover:opacity-90 transition"
            >
              {user ? "Upgrade to Pro" : "Sign in to upgrade"}
            </button>
          )}
        </div>
      </div>

      <p className="text-center text-xs text-[var(--muted)] max-w-lg mx-auto">
        Billing is handled by Dodo Payments in production. The upgrade button
        currently simulates Pro activation for demo purposes.
      </p>
    </main>
  );
}
