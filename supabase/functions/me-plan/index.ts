/**
 * Return current user's plan – requires JWT.
 * Deploy: supabase functions deploy me-plan
 */

import { corsHeaders, jsonResponse } from "../_shared/cors.ts";
import { requireUser, AuthError, getServiceClient } from "../_shared/auth.ts";

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") {
    return new Response("ok", { headers: corsHeaders });
  }
  if (req.method !== "GET" && req.method !== "POST") {
    return jsonResponse({ error: "Method not allowed" }, 405);
  }

  let user;
  try {
    ({ user } = await requireUser(req));
  } catch (e) {
    if (e instanceof AuthError) return jsonResponse({ error: e.message }, e.status);
    return jsonResponse({ error: "Unauthorized" }, 401);
  }

  const supabase = getServiceClient();
  const { data, error } = await supabase
    .from("profiles")
    .select("plan, email, dodo_customer_id, dodo_subscription_id, plan_updated_at")
    .eq("id", user.id)
    .maybeSingle();

  if (error) {
    return jsonResponse({ error: error.message }, 500);
  }

  // Fallback by email if profile id not linked yet
  let profile = data;
  if (!profile && user.email) {
    const { data: byEmail } = await supabase
      .from("profiles")
      .select("plan, email, dodo_customer_id, dodo_subscription_id, plan_updated_at")
      .eq("email", user.email.toLowerCase())
      .maybeSingle();
    profile = byEmail;
  }

  return jsonResponse({
    user_id: user.id,
    email: user.email,
    plan: profile?.plan || "free",
    dodo_customer_id: profile?.dodo_customer_id || null,
    plan_updated_at: profile?.plan_updated_at || null,
  });
});
