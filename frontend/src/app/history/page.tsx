"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useAuth } from "@/lib/auth";

interface HistoryItem {
  id: string;
  date: string;
  preview: string;
  similarity?: number;
  tokenChange?: number;
  mode?: string;
}

const STORAGE_KEY = "sanstrace-history";

export function saveToHistory(item: Omit<HistoryItem, "id" | "date">) {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    const list: HistoryItem[] = raw ? JSON.parse(raw) : [];
    list.unshift({
      id: "h_" + Date.now(),
      date: new Date().toISOString(),
      ...item,
    });
    localStorage.setItem(STORAGE_KEY, JSON.stringify(list.slice(0, 50)));
  } catch {}
}

export default function HistoryPage() {
  const { user, loading } = useAuth();
  const router = useRouter();
  const [items, setItems] = useState<HistoryItem[]>([]);

  useEffect(() => {
    if (!loading && !user) router.replace("/login?next=/history");
  }, [user, loading, router]);

  useEffect(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) setItems(JSON.parse(raw));
    } catch {}
  }, []);

  const clear = () => {
    localStorage.removeItem(STORAGE_KEY);
    setItems([]);
  };

  if (loading || !user) {
    return (
      <main className="max-w-2xl mx-auto px-4 py-16 text-center text-[var(--muted)]">
        Loading…
      </main>
    );
  }

  return (
    <main className="max-w-2xl mx-auto px-4 py-12 space-y-6">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-3xl font-bold tracking-tight">History</h1>
        {items.length > 0 && (
          <button onClick={clear} className="text-xs text-[var(--muted)] hover:text-[var(--ink)]">
            Clear all
          </button>
        )}
      </div>

      {user.plan === "free" && (
        <div className="text-sm bg-[var(--accent-soft)] border border-[var(--accent)]/20 rounded-xl px-4 py-3">
          History is available on Free for demo. In production it can be Pro-only.{" "}
          <Link href="/pricing" className="text-[var(--accent)] font-medium">
            View plans
          </Link>
        </div>
      )}

      {items.length === 0 ? (
        <div className="text-center py-16 text-[var(--muted)] space-y-3">
          <p>No runs yet.</p>
          <Link href="/" className="text-[var(--accent)] font-medium">
            Go to the tool →
          </Link>
        </div>
      ) : (
        <ul className="space-y-3">
          {items.map((item) => (
            <li
              key={item.id}
              className="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 space-y-1"
            >
              <div className="flex justify-between text-xs text-[var(--muted)]">
                <span>{new Date(item.date).toLocaleString()}</span>
                {item.mode && <span className="capitalize">{item.mode}</span>}
              </div>
              <p className="text-sm line-clamp-2">{item.preview}</p>
              {(item.similarity != null || item.tokenChange != null) && (
                <div className="text-xs text-[var(--muted)] flex gap-3">
                  {item.similarity != null && (
                    <span>Similarity {(item.similarity * 100).toFixed(0)}%</span>
                  )}
                  {item.tokenChange != null && (
                    <span>Change {(item.tokenChange * 100).toFixed(0)}%</span>
                  )}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
