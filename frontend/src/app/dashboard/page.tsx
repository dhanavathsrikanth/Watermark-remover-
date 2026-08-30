"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const ADMIN_KEY = process.env.NEXT_PUBLIC_ADMIN_KEY || "";

interface DayRow {
  day: string;
  rewrites: number;
  cleans: number;
  inspects: number;
  uploads: number;
}

interface Summary {
  source: string;
  by_day: DayRow[];
  unique_emails_in_window: number;
  pro_users: number;
  free_users: number;
  error?: string;
}

export default function DashboardPage() {
  const { user } = useAuth();
  const [data, setData] = useState<Summary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [days, setDays] = useState(14);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const headers: Record<string, string> = {};
        if (ADMIN_KEY) headers["X-Admin-Key"] = ADMIN_KEY;
        if (user?.email) headers["X-User-Email"] = user.email;
        const res = await fetch(`${API_BASE}/analytics/summary?days=${days}`, { headers });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || `Failed (${res.status})`);
        }
        const json = await res.json();
        if (!cancelled) setData(json);
      } catch (e: unknown) {
        if (!cancelled) setError(e instanceof Error ? e.message : "Failed to load");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [days, user]);

  const maxBar = Math.max(
    1,
    ...(data?.by_day || []).map((d) => d.rewrites + d.cleans + d.inspects + d.uploads)
  );

  return (
    <main className="max-w-5xl mx-auto px-4 py-10 space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Analytics</h1>
          <p className="text-sm text-[var(--muted)] mt-1">
            Usage overview · source: {data?.source || "—"}
          </p>
        </div>
        <div className="flex items-center gap-2 text-sm">
          <label className="text-[var(--muted)]">Window</label>
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="rounded-lg border border-[var(--border)] bg-[var(--card)] px-2 py-1.5"
          >
            <option value={7}>7 days</option>
            <option value={14}>14 days</option>
            <option value={30}>30 days</option>
            <option value={90}>90 days</option>
          </select>
        </div>
      </div>

      {loading && <p className="text-[var(--muted)]">Loading…</p>}
      {error && (
        <div className="bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-900 text-red-800 dark:text-red-200 rounded-xl px-4 py-3 text-sm">
          {error}
          <p className="text-xs mt-1 opacity-80">
            Set SANSTRACE_ADMIN_KEY on the API and NEXT_PUBLIC_ADMIN_KEY on the frontend if required.
          </p>
        </div>
      )}

      {data && !error && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {[
              { label: "Pro users", value: data.pro_users },
              { label: "Free users", value: data.free_users },
              { label: "Active emails", value: data.unique_emails_in_window },
              {
                label: "Rewrites (window)",
                value: data.by_day.reduce((s, d) => s + d.rewrites, 0),
              },
            ].map((c) => (
              <div
                key={c.label}
                className="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4"
              >
                <p className="text-xs text-[var(--muted)]">{c.label}</p>
                <p className="text-2xl font-semibold mt-1">{c.value}</p>
              </div>
            ))}
          </div>

          <div className="bg-[var(--card)] border border-[var(--border)] rounded-2xl p-5 space-y-4">
            <h2 className="font-semibold">Daily activity</h2>
            {data.by_day.length === 0 ? (
              <p className="text-sm text-[var(--muted)]">No usage yet.</p>
            ) : (
              <ul className="space-y-3">
                {data.by_day.map((d) => {
                  const total = d.rewrites + d.cleans + d.inspects + d.uploads;
                  const pct = Math.round((total / maxBar) * 100);
                  return (
                    <li key={d.day} className="text-sm">
                      <div className="flex justify-between mb-1">
                        <span className="text-[var(--muted)]">{d.day}</span>
                        <span>
                          {d.rewrites}rw · {d.cleans}cl · {d.inspects}in · {d.uploads}up
                        </span>
                      </div>
                      <div className="h-2 rounded-full bg-[var(--border)] overflow-hidden">
                        <div
                          className="h-full bg-[var(--accent)] rounded-full transition-all"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </>
      )}

      <p className="text-xs text-[var(--muted)]">
        <Link href="/" className="text-[var(--accent)]">
          ← Tool
        </Link>
        {" · "}
        Data from Supabase when configured; otherwise local file store.
      </p>
    </main>
  );
}
