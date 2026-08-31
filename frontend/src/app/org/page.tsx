"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth";
import { validateAccountEmail } from "@/lib/emailValidation";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function OrgPage() {
  const { user } = useAuth();
  const [orgs, setOrgs] = useState<any[]>([]);
  const [selected, setSelected] = useState<any>(null);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("member");
  const [invites, setInvites] = useState<any[]>([]);
  const [lastInviteLink, setLastInviteLink] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [billingPlan, setBillingPlan] = useState("team");

  const email = user?.email || "";

  const loadOrgs = async () => {
    if (!email) return;
    const res = await fetch(`${API_BASE}/orgs/mine?email=${encodeURIComponent(email)}`);
    const data = await res.json();
    setOrgs(data.organizations || []);
    if (data.organizations?.length && !selected) {
      setSelected(data.organizations[0]);
    }
  };

  const loadInvites = async (orgId: string) => {
    const res = await fetch(`${API_BASE}/orgs/${orgId}/invites`);
    const data = await res.json();
    setInvites(data.invites || []);
  };

  useEffect(() => {
    loadOrgs();
  }, [email]);

  useEffect(() => {
    if (selected?.id) loadInvites(selected.id);
  }, [selected?.id]);

  const sendInvite = async () => {
    if (!selected || !inviteEmail.trim()) return;
    setError(null);
    setMessage(null);
    const emailErr = validateAccountEmail(inviteEmail);
    if (emailErr) {
      setError(emailErr);
      return;
    }
    try {
      const res = await fetch(`${API_BASE}/orgs/invites`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          org_id: selected.id,
          email: inviteEmail.trim(),
          role: inviteRole,
          invited_by_email: email,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Invite failed");
      const link = `${window.location.origin}${data.accept_path}`;
      setLastInviteLink(link);
      setMessage("Invite created. Share the link with your teammate.");
      setInviteEmail("");
      loadInvites(selected.id);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Error");
    }
  };

  const openBilling = async () => {
    if (!selected || !email) return;
    setError(null);
    setMessage(null);
    try {
      const res = await fetch(`${API_BASE}/orgs/billing-portal`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          org_id: selected.id,
          owner_email: email,
          plan: billingPlan,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Billing failed");
      if (data.url) {
        window.location.href = data.url;
        return;
      }
      setMessage(data.message || `Plan: ${data.plan} (${data.mode})`);
      loadOrgs();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Error");
    }
  };

  if (!user) {
    return (
      <main className="max-w-lg mx-auto px-4 py-16 text-center">
        <p className="text-[var(--muted)] mb-4">Sign in to manage your organization.</p>
        <Link href="/login?next=/org" className="text-[var(--accent)] font-medium">
          Sign in
        </Link>
      </main>
    );
  }

  return (
    <main className="max-w-3xl mx-auto px-4 py-12 space-y-8">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Organization</h1>
        <p className="text-sm text-[var(--muted)] mt-1">
          Invites, team plan, and billing portal.
        </p>
      </div>

      {error && <div className="text-sm text-red-700 bg-red-50 rounded-lg px-3 py-2">{error}</div>}
      {message && <div className="text-sm text-green-800 bg-green-50 rounded-lg px-3 py-2">{message}</div>}

      {orgs.length === 0 ? (
        <div className="border border-[var(--border)] rounded-2xl p-6 text-sm space-y-3">
          <p>No organization yet.</p>
          <Link href="/developers" className="text-[var(--accent)] font-medium">
            Create one on the API / Developers page →
          </Link>
        </div>
      ) : (
        <>
          <div className="flex flex-wrap gap-2">
            {orgs.map((o) => (
              <button
                key={o.id}
                onClick={() => setSelected(o)}
                className={`px-3 py-1.5 rounded-lg text-sm border ${
                  selected?.id === o.id
                    ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                    : "border-[var(--border)]"
                }`}
              >
                {o.name} · {o.plan}
              </button>
            ))}
          </div>

          {selected && (
            <>
              {/* Billing */}
              <section className="bg-[var(--card)] border border-[var(--border)] rounded-2xl p-6 space-y-4">
                <h2 className="font-semibold">Billing portal</h2>
                <p className="text-sm text-[var(--muted)]">
                  Current plan: <strong className="text-[var(--ink)]">{selected.plan}</strong>
                  {selected.dodo_customer_id && (
                    <span className="ml-2 text-xs">Dodo customer linked</span>
                  )}
                </p>
                <div className="flex flex-wrap gap-2 items-center">
                  <select
                    value={billingPlan}
                    onChange={(e) => setBillingPlan(e.target.value)}
                    className="px-3 py-2 rounded-lg border border-[var(--border)] bg-[var(--bg)] text-sm"
                  >
                    <option value="team">Team</option>
                    <option value="business">Business</option>
                  </select>
                  <button
                    onClick={openBilling}
                    className="px-4 py-2 rounded-lg bg-[var(--accent)] text-white text-sm font-medium"
                  >
                    {selected.dodo_customer_id ? "Open customer portal" : "Upgrade via Dodo"}
                  </button>
                </div>
                <p className="text-xs text-[var(--muted)]">
                  Webhooks set <code>organizations.plan</code> when Dodo metadata includes{" "}
                  <code>org_id</code> and product Team/Business.
                </p>
              </section>

              {/* Roles */}
              <section className="bg-[var(--card)] border border-[var(--border)] rounded-2xl p-6 space-y-3">
                <h2 className="font-semibold">Role permissions</h2>
                <div className="grid sm:grid-cols-3 gap-3 text-xs">
                  <div className="border border-[var(--border)] rounded-lg p-3">
                    <p className="font-semibold mb-1">Owner</p>
                    <ul className="text-[var(--muted)] space-y-1 list-disc pl-4">
                      <li>Billing portal</li>
                      <li>Invite admins & members</li>
                      <li>API keys & analytics</li>
                      <li>Delete org</li>
                    </ul>
                  </div>
                  <div className="border border-[var(--border)] rounded-lg p-3">
                    <p className="font-semibold mb-1">Admin</p>
                    <ul className="text-[var(--muted)] space-y-1 list-disc pl-4">
                      <li>Invite members</li>
                      <li>Manage API keys</li>
                      <li>View analytics</li>
                      <li>No billing</li>
                    </ul>
                  </div>
                  <div className="border border-[var(--border)] rounded-lg p-3">
                    <p className="font-semibold mb-1">Member</p>
                    <ul className="text-[var(--muted)] space-y-1 list-disc pl-4">
                      <li>Use org tools</li>
                      <li>Use assigned API access</li>
                      <li>Read org info</li>
                    </ul>
                  </div>
                </div>
              </section>

              {/* Invites */}
              <section className="bg-[var(--card)] border border-[var(--border)] rounded-2xl p-6 space-y-4">
                <h2 className="font-semibold">Invite members</h2>
                <div className="flex flex-wrap gap-2">
                  <input
                    type="email"
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    placeholder="teammate@company.com"
                    className="px-3 py-2 rounded-lg border border-[var(--border)] bg-[var(--bg)] text-sm flex-1 min-w-[200px]"
                  />
                  <select
                    value={inviteRole}
                    onChange={(e) => setInviteRole(e.target.value)}
                    className="px-3 py-2 rounded-lg border border-[var(--border)] bg-[var(--bg)] text-sm"
                  >
                    <option value="member">Member</option>
                    <option value="admin">Admin</option>
                  </select>
                  <button
                    onClick={sendInvite}
                    className="px-4 py-2 rounded-lg bg-[var(--accent)] text-white text-sm font-medium"
                  >
                    Create invite
                  </button>
                </div>
                {lastInviteLink && (
                  <div className="text-xs break-all bg-[var(--bg)] rounded-lg p-3 border border-[var(--border)]">
                    <p className="font-medium mb-1">Accept link</p>
                    <a href={lastInviteLink} className="text-[var(--accent)]">
                      {lastInviteLink}
                    </a>
                  </div>
                )}
                {invites.length > 0 && (
                  <ul className="text-sm space-y-2">
                    {invites.map((inv) => (
                      <li
                        key={inv.id || inv.token}
                        className="flex justify-between border-b border-[var(--border)] py-2"
                      >
                        <span>{inv.email}</span>
                        <span className="text-[var(--muted)] text-xs">
                          {inv.role} · {inv.status}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </>
          )}
        </>
      )}
    </main>
  );
}
