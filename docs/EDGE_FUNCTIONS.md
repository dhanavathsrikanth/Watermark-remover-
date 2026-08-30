# Supabase Edge Functions + DB triggers

## Database triggers (migration `002_triggers_and_security.sql`)

| Trigger | Purpose |
|---------|---------|
| `profiles_set_updated_at` | Auto `updated_at` on profile changes |
| `profiles_log_plan_change` | Writes `plan_audit` when plan changes |
| `profiles_protect_plan` | Blocks authenticated users from self-setting `plan` (billing/webhooks only) |
| `profiles_normalize_email` | Lowercases email |
| `on_auth_user_created` | Creates profile on signup (from 001) |

Also:

- RLS on `plan_audit`, `usage_*` for own rows  
- RPC `get_my_plan()` for authenticated clients  

Run:

```bash
# SQL Editor: paste 001 then 002
# or
supabase db push
```

## Edge Functions security model

| Function | `verify_jwt` | Auth logic |
|----------|--------------|------------|
| `dodo-webhook` | **false** | Dodo HMAC signature only |
| `create-checkout` | **true** | Requires `Authorization: Bearer <user JWT>` |
| `me-plan` | **true** | Requires user JWT; returns plan |
| `analytics-summary` | **true** | Admin key **or** JWT email in `SANSTRACE_ADMIN_EMAILS` |

### Shared auth (`_shared/auth.ts`)

- `requireUser(req)` – validates JWT via `auth.getUser(token)`  
- `requireAdminKey(req)` – `x-admin-key` header  
- `getServiceClient()` – service role for DB writes  

## Deploy

```bash
supabase secrets set DODO_PAYMENTS_WEBHOOK_KEY=whsec_...
supabase secrets set DODO_CHECKOUT_URL=https://...
supabase secrets set SANSTRACE_ADMIN_KEY=...
supabase secrets set SANSTRACE_ADMIN_EMAILS=you@company.com

supabase functions deploy dodo-webhook --no-verify-jwt
supabase functions deploy create-checkout
supabase functions deploy me-plan
supabase functions deploy analytics-summary
```

Gateway JWT check is controlled by `supabase/config.toml` (`verify_jwt = true/false`).

## Client calls (with JWT)

```ts
const { data: { session } } = await supabase.auth.getSession();
const token = session?.access_token;

// Checkout
await fetch(`${SUPABASE_URL}/functions/v1/create-checkout`, {
  method: "POST",
  headers: {
    Authorization: `Bearer ${token}`,
    apikey: ANON_KEY,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({ return_url: window.location.origin + "/account" }),
});

// My plan
await fetch(`${SUPABASE_URL}/functions/v1/me-plan`, {
  headers: { Authorization: `Bearer ${token}`, apikey: ANON_KEY },
});
```

## Why webhook has no JWT

Dodo servers call your URL with `webhook-id` / `webhook-signature` / `webhook-timestamp`. They do not have a Supabase user JWT. Security is HMAC verification + service role for DB updates.

## Plan upgrade path (secure)

1. User JWT → `create-checkout`  
2. User pays on Dodo  
3. Dodo → `dodo-webhook` (signature verified)  
4. Service role sets `profiles.plan = 'pro'`  
5. Trigger logs row in `plan_audit`  
6. `protect_plan` prevents the user from forging plan via client API  
