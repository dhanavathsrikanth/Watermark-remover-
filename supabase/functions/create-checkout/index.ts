/**
 * Secure checkout session helper – requires user JWT.
 * Deploy: supabase functions deploy create-checkout
 * (verify_jwt = true in config)
 */

import { corsHeaders, jsonResponse } from "../_shared/cors.ts";
import { requireUser, AuthError, getServiceClient } from "../_shared/auth.ts";

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") {
    return new Response("ok", { headers: corsHeaders });
  }
  if (req.method !== "POST") {
    return jsonResponse({ error: "Method not allowed" }, 405);
  }

  let user;
  try {
    ({ user } = await requireUser(req));
  } catch (e) {
    if (e instanceof AuthError) return jsonResponse({ error: e.message }, e.status);
    return jsonResponse({ error: "Unauthorized" }, 401);
  }

  let body: Record<string, unknown> = {};
  try {
    body = await req.json();
  } catch {
    /* empty */
  }

  const email = (user.email || (body.email as string) || "").toLowerCase();
  const returnUrl =
    (body.return_url as string) ||
    Deno.env.get("DODO_PAYMENTS_RETURN_URL") ||
    "http://localhost:3000/account";

  // Ensure profile exists
  const admin = getServiceClient();
  await admin.from("profiles").upsert(
    {
      id: user.id,
      email,
      updated_at: new Date().toISOString(),
    },
    { onConflict: "id" },
  );

  const staticUrl = Deno.env.get("DODO_CHECKOUT_URL") || Deno.env.get("NEXT_PUBLIC_DODO_CHECKOUT_URL");
  if (staticUrl) {
    const url = new URL(staticUrl);
    if (email) url.searchParams.set("email", email);
    return jsonResponse({
      checkout_url: url.toString(),
      mode: "static_link",
      user_id: user.id,
      email,
    });
  }

  const apiKey = Deno.env.get("DODO_PAYMENTS_API_KEY");
  if (!apiKey) {
    return jsonResponse(
      { error: "Configure DODO_CHECKOUT_URL or DODO_PAYMENTS_API_KEY", email },
      400,
    );
  }

  try {
    const res = await fetch("https://api.dodopayments.com/checkouts", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${apiKey}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        product_cart: [{ product_id: Deno.env.get("DODO_PRO_PRODUCT_ID"), quantity: 1 }],
        customer: { email },
        return_url: returnUrl,
        metadata: { supabase_user_id: user.id },
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      return jsonResponse({ error: "Dodo API error", details: data }, res.status);
    }
    return jsonResponse({
      checkout_url: data.checkout_url || data.url || data.payment_link,
      mode: "api",
      user_id: user.id,
      email,
    });
  } catch (e) {
    return jsonResponse(
      { error: e instanceof Error ? e.message : "Checkout failed" },
      500,
    );
  }
});
