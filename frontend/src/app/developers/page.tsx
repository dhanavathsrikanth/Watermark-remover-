"use client";

import { useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth";
import { validateAccountEmail } from "@/lib/emailValidation";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function DevelopersPage() {
  const { user } = useAuth();
  const [keyName, setKeyName] = useState("Production");
  const [createdKey, setCreatedKey] = useState<string | null>(null);
  const [keys, setKeys] = useState<any[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [orgName, setOrgName] = useState("");
  const [orgResult, setOrgResult] = useState<any>(null);

  const email = user?.email || "";

  const createKey = async () => {
    if (!email) {
      setError("Sign in first so the key is tied to your email.");
      return;
    }
    setLoading(true);
    setError(null);
    setCreatedKey(null);
    try {
      const res = await fetch(`${API_BASE}/api-keys`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: keyName, email }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed");
      setCreatedKey(data.api_key);
      await refreshKeys();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Error");
    } finally {
      setLoading(false);
    }
  };

  const refreshKeys = async () => {
    if (!email) return;
    const res = await fetch(`${API_BASE}/api-keys?email=${encodeURIComponent(email)}`);
    const data = await res.json();
    setKeys(data.keys || []);
  };

  const createOrganization = async () => {
    if (!email || !orgName.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/orgs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: orgName, owner_email: email, plan: "team" }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed");
      setOrgResult(data.organization);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Error");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="max-w-3xl mx-auto px-4 py-12 space-y-10">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Developers & teams</h1>
        <p className="text-[var(--muted)] mt-2 text-sm">
          API keys, organizations, and programmatic access for power users.
        </p>
      </div>

      {!user && (
        <div className="rounded-xl border border-[var(--border)] bg-[var(--accent-soft)] px-4 py-3 text-sm">
          <Link href="/login?next=/developers" className="text-[var(--accent)] font-medium">
            Sign in
          </Link>{" "}
          to create API keys and organizations.
        </div>
      )}

      {error && (
        <div className="text-sm text-red-700 bg-red-50 dark:bg-red-950/40 rounded-lg px-3 py-2">{error}</div>
      )}

      {/* API keys */}
      <section className="bg-[var(--card)] border border-[var(--border)] rounded-2xl p-6 space-y-4">
        <h2 className="font-semibold text-lg">API keys</h2>
        <p className="text-sm text-[var(--muted)]">
          Use <code className="text-xs bg-[var(--bg)] px-1 rounded">Authorization: Bearer st_live_…</code> or{" "}
          <code className="text-xs bg-[var(--bg)] px-1 rounded">X-Api-Key</code> on{" "}
          <code className="text-xs">/v1/rewrite</code>, <code className="text-xs">/v1/clean</code>,{" "}
          <code className="text-xs">/v1/inspect</code>.
        </p>
        <div className="flex flex-wrap gap-2">
          <input
            value={keyName}
            onChange={(e) => setKeyName(e.target.value)}
            placeholder="Key name"
            className="px-3 py-2 rounded-lg border border-[var(--border)] bg-[var(--bg)] text-sm"
          />
          <button
            onClick={createKey}
            disabled={loading || !user}
            className="px-4 py-2 rounded-lg bg-[var(--accent)] text-white text-sm font-medium disabled:opacity-50"
          >
            Create key
          </button>
          <button
            onClick={refreshKeys}
            disabled={!user}
            className="px-4 py-2 rounded-lg border border-[var(--border)] text-sm disabled:opacity-50"
          >
            Refresh list
          </button>
        </div>
        {createdKey && (
          <div className="text-sm bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900 rounded-lg p-3 break-all">
            <p className="font-medium text-amber-900 dark:text-amber-200 mb-1">Copy now — shown once</p>
            <code className="text-xs">{createdKey}</code>
          </div>
        )}
        {keys.length > 0 && (
          <ul className="text-sm space-y-2">
            {keys.map((k) => (
              <li key={k.id} className="flex justify-between border-b border-[var(--border)] py-2">
                <span>
                  {k.name} · <code className="text-xs">{k.key_prefix}…</code>
                </span>
                <span className="text-[var(--muted)] text-xs">{(k.scopes || []).join(", ")}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Org */}
      <section className="bg-[var(--card)] border border-[var(--border)] rounded-2xl p-6 space-y-4">
        <h2 className="font-semibold text-lg">Organization</h2>
        <p className="text-sm text-[var(--muted)]">
          Team plan: shared limits, higher API volume, org-scoped keys (when linked).
        </p>
        <div className="flex flex-wrap gap-2">
          <input
            value={orgName}
            onChange={(e) => setOrgName(e.target.value)}
            placeholder="Agency or company name"
            className="px-3 py-2 rounded-lg border border-[var(--border)] bg-[var(--bg)] text-sm flex-1 min-w-[180px]"
          />
          <button
            onClick={createOrganization}
            disabled={loading || !user || !orgName.trim()}
            className="px-4 py-2 rounded-lg bg-[var(--accent)] text-white text-sm font-medium disabled:opacity-50"
          >
            Create org
          </button>
        </div>
        {orgResult && (
          <pre className="text-xs bg-[var(--bg)] rounded-lg p-3 overflow-auto">
            {JSON.stringify(orgResult, null, 2)}
          </pre>
        )}
      </section>

      {/* Example */}
      <section className="bg-[var(--card)] border border-[var(--border)] rounded-2xl p-6 space-y-3">
        <h2 className="font-semibold text-lg">Example</h2>
        <pre className="text-xs bg-[var(--bg)] rounded-lg p-4 overflow-auto leading-relaxed">{`curl -X POST ${API_BASE}/v1/rewrite \\
  -H "Authorization: Bearer st_live_YOUR_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"text": "Your draft here", "aggressive": false}'`}</pre>
        <p className="text-xs text-[var(--muted)]">
          Full API docs: <Link href={`${API_BASE}/docs`} className="text-[var(--accent)]">{API_BASE}/docs</Link>
        </p>
      </section>
    </main>
  );
}
