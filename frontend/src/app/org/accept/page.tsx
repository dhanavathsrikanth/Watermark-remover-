"use client";

import { Suspense, useState } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useAuth } from "@/lib/auth";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

function AcceptForm() {
  const { user } = useAuth();
  const search = useSearchParams();
  const router = useRouter();
  const token = search.get("token") || "";
  const [status, setStatus] = useState<"idle" | "loading" | "ok" | "err">("idle");
  const [msg, setMsg] = useState("");

  const accept = async () => {
    if (!user?.email || !token) {
      setStatus("err");
      setMsg("Sign in with the invited email, and open a valid invite link.");
      return;
    }
    setStatus("loading");
    try {
      const res = await fetch(`${API_BASE}/orgs/invites/accept`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, email: user.email }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Accept failed");
      setStatus("ok");
      setMsg(`Joined organization as ${data.role}.`);
      setTimeout(() => router.push("/org"), 1500);
    } catch (e: unknown) {
      setStatus("err");
      setMsg(e instanceof Error ? e.message : "Error");
    }
  };

  return (
    <main className="max-w-md mx-auto px-4 py-16 space-y-6">
      <h1 className="text-2xl font-bold">Accept organization invite</h1>
      {!token && (
        <p className="text-sm text-red-600">Missing invite token in URL.</p>
      )}
      {!user ? (
        <p className="text-sm">
          <Link
            href={`/login?next=${encodeURIComponent("/org/accept?token=" + token)}`}
            className="text-[var(--accent)] font-medium"
          >
            Sign in
          </Link>{" "}
          with the email that received the invite.
        </p>
      ) : (
        <div className="space-y-4">
          <p className="text-sm text-[var(--muted)]">
            Signed in as <strong className="text-[var(--ink)]">{user.email}</strong>
          </p>
          <button
            onClick={accept}
            disabled={!token || status === "loading"}
            className="w-full py-2.5 rounded-lg bg-[var(--accent)] text-white text-sm font-medium disabled:opacity-50"
          >
            {status === "loading" ? "Accepting…" : "Accept invite"}
          </button>
        </div>
      )}
      {msg && (
        <p
          className={`text-sm ${
            status === "ok" ? "text-green-700" : status === "err" ? "text-red-600" : ""
          }`}
        >
          {msg}
        </p>
      )}
    </main>
  );
}

export default function AcceptInvitePage() {
  return (
    <Suspense fallback={<div className="p-12 text-center text-[var(--muted)]">Loading…</div>}>
      <AcceptForm />
    </Suspense>
  );
}
