/**
 * Analytics – requires admin key OR authenticated JWT + admin email allowlist.
 * Deploy with verify_jwt = true (gateway checks JWT present; we still validate).
 */

import { corsHeaders, jsonResponse } from "../_shared/cors.ts";
import {
  requireUser,
  requireAdminKey,
  AuthError,
  getServiceClient,
  optionalUser,
} from "../_shared/auth.ts";

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") {
    return new Response("ok", { headers: corsHeaders });
  }
  if (req.method !== "GET" && req.method !== "POST") {
    return jsonResponse({ error: "Method not allowed" }, 405);
  }

  // Prefer explicit admin key; else JWT + allowlist
  const adminKey = Deno.env.get("SANSTRACE_ADMIN_KEY");
  const allowlist = (Deno.env.get("SANSTRACE_ADMIN_EMAILS") || "")
    .split(",")
    .map((s) => s.trim().toLowerCase())
    .filter(Boolean);

  try {
    if (adminKey && req.headers.get("x-admin-key")) {
      requireAdminKey(req);
    } else if (allowlist.length > 0) {
      const { user } = await requireUser(req);
      if (!user.email || !allowlist.includes(user.email.toLowerCase())) {
        return jsonResponse({ error: "Forbidden" }, 403);
      }
    } else if (adminKey) {
      requireAdminKey(req);
    } else {
      // Dev only: allow if no secrets configured
      await optionalUser(req);
    }
  } catch (e) {
    if (e instanceof AuthError) return jsonResponse({ error: e.message }, e.status);
    return jsonResponse({ error: "Unauthorized" }, 401);
  }

  const url = new URL(req.url);
  const days = Math.min(90, Math.max(1, parseInt(url.searchParams.get("days") || "14", 10)));

  const supabase = getServiceClient();
  const since = new Date();
  since.setUTCDate(since.getUTCDate() - days);
  const sinceStr = since.toISOString().slice(0, 10);

  const { data: rows, error } = await supabase
    .from("usage_daily")
    .select("day, rewrite_count, clean_count, inspect_count, upload_count, email")
    .gte("day", sinceStr)
    .order("day", { ascending: false });

  if (error) {
    return jsonResponse({ error: error.message, source: "supabase" }, 500);
  }

  const byDay: Record<string, { rewrites: number; cleans: number; inspects: number; uploads: number }> = {};
  const emails = new Set<string>();
  for (const r of rows || []) {
    const d = String(r.day);
    const b = byDay[d] || { rewrites: 0, cleans: 0, inspects: 0, uploads: 0 };
    b.rewrites += r.rewrite_count || 0;
    b.cleans += r.clean_count || 0;
    b.inspects += r.inspect_count || 0;
    b.uploads += r.upload_count || 0;
    byDay[d] = b;
    if (r.email) emails.add(r.email);
  }

  const { count: proUsers } = await supabase
    .from("profiles")
    .select("id", { count: "exact", head: true })
    .eq("plan", "pro");
  const { count: freeUsers } = await supabase
    .from("profiles")
    .select("id", { count: "exact", head: true })
    .eq("plan", "free");

  return jsonResponse({
    source: "supabase-edge",
    by_day: Object.entries(byDay)
      .sort((a, b) => (a[0] < b[0] ? 1 : -1))
      .map(([day, v]) => ({ day, ...v })),
    unique_emails_in_window: emails.size,
    pro_users: proUsers ?? 0,
    free_users: freeUsers ?? 0,
  });
});
