/**
 * Supabase Edge Function: Dodo Payments webhook
 * Deploy: supabase functions deploy dodo-webhook --no-verify-jwt
 * Secrets: DODO_PAYMENTS_WEBHOOK_KEY
 * URL to set in Dodo dashboard:
 *   https://<project-ref>.supabase.co/functions/v1/dodo-webhook
 */

import { createClient } from "https://esm.sh/@supabase/supabase-js@2.45.0";
import { corsHeaders, jsonResponse } from "../_shared/cors.ts";
import { verifyDodoWebhook } from "../_shared/dodo_verify.ts";

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") {
    return new Response("ok", { headers: corsHeaders });
  }
  if (req.method !== "POST") {
    return jsonResponse({ error: "Method not allowed" }, 405);
  }

  const secret = Deno.env.get("DODO_PAYMENTS_WEBHOOK_KEY") || Deno.env.get("DODO_WEBHOOK_KEY");
  if (!secret) {
    return jsonResponse({ error: "Webhook secret not configured" }, 500);
  }

  const rawBody = await req.text();

  let payload: Record<string, unknown>;
  try {
    payload = await verifyDodoWebhook(rawBody, req.headers, secret);
  } catch (e) {
    const msg = e instanceof Error ? e.message : "Verification failed";
    return jsonResponse({ error: msg }, 401);
  }

  const supabaseUrl = Deno.env.get("SUPABASE_URL")!;
  const serviceKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
  const supabase = createClient(supabaseUrl, serviceKey);

  const eventType =
    (payload.type as string) ||
    (payload.event_type as string) ||
    (payload.event as string) ||
    "unknown";

  const data = (payload.data as Record<string, unknown>) || payload;
  const customer = (data.customer as Record<string, unknown>) || {};
  const email = (
    (customer.email as string) ||
    (data.customer_email as string) ||
    (data.email as string) ||
    ""
  )
    .trim()
    .toLowerCase();
  const customerId =
    (customer.customer_id as string) ||
    (data.customer_id as string) ||
    null;
  const subscriptionId =
    (data.subscription_id as string) || (data.id as string) || null;

  // Audit log
  await supabase.from("webhook_events").insert({
    provider: "dodo",
    event_type: eventType,
    webhook_id: req.headers.get("webhook-id"),
    payload,
    processed: false,
  });

  const activateTypes = ["payment.succeeded", "subscription.active", "subscription.renewed"];
  const cancelTypes = ["subscription.cancelled"];

  let action = "ignored";

  if (activateTypes.includes(eventType) && email) {
    const row = {
      email,
      plan: "pro",
      plan_updated_at: new Date().toISOString(),
      dodo_customer_id: customerId,
      dodo_subscription_id: subscriptionId,
      updated_at: new Date().toISOString(),
    };
    const { error } = await supabase.from("profiles").upsert(row, { onConflict: "email" });
    if (error) {
      // try update-only if upsert fails (e.g. no unique on email without id)
      await supabase.from("profiles").update(row).eq("email", email);
    }
    action = "activate_pro";
  } else if (cancelTypes.includes(eventType) && email) {
    await supabase
      .from("profiles")
      .update({
        plan: "free",
        plan_updated_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      })
      .eq("email", email);
    action = "deactivate_pro";
  }

  await supabase
    .from("webhook_events")
    .update({ processed: true })
    .eq("webhook_id", req.headers.get("webhook-id"))
    .order("created_at", { ascending: false })
    .limit(1);

  return jsonResponse({
    received: true,
    event_type: eventType,
    action,
    email: email || null,
  });
});
