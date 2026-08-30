# Supabase setup & migration steps

## 1. Create a Supabase project

1. Go to [https://supabase.com](https://supabase.com) → New project  
2. Copy **Project URL** and **service_role** key (Settings → API)  
   - Use **service_role** only on the backend (never in the browser)

## 2. Run the migration

**Option A – SQL Editor**

1. Open Supabase → SQL Editor  
2. Paste contents of `supabase/migrations/001_init.sql`  
3. Run  

**Option B – Supabase CLI**

```bash
npm i -g supabase
supabase login
supabase link --project-ref YOUR_REF
supabase db push
```

## 3. Environment variables

Backend (`.env` / docker-compose):

```bash
SUPABASE_URL=https://xxxx.supabase.co
SUPABASE_SERVICE_ROLE_KEY=eyJ...
SANSTRACE_ADMIN_KEY=long-random-string
DODO_PAYMENTS_WEBHOOK_KEY=whsec_...
GROQ_API_KEY=...
SANSTRACE_DEMO_PLANS=0   # production
```

Frontend:

```bash
NEXT_PUBLIC_API_URL=https://api.yourdomain.com
NEXT_PUBLIC_ADMIN_KEY=long-random-string   # same as SANSTRACE_ADMIN_KEY if dashboard is public to you only
NEXT_PUBLIC_DODO_CHECKOUT_URL=...
```

## 4. Auth (optional next step)

- Enable Email auth in Supabase  
- Replace `frontend/src/lib/auth.tsx` with `@supabase/supabase-js` client auth  
- On signup, `handle_new_user` trigger creates `profiles` row  

## 5. Verify

```bash
# After a rewrite with X-User-Email set:
curl -H "X-Admin-Key: $SANSTRACE_ADMIN_KEY" \
  "http://localhost:8000/analytics/summary?days=7"
```

Check tables: `profiles`, `usage_daily`, `usage_events`.

## 6. Dodo → Supabase plan upgrades

Webhook handler already calls `set_plan()`, which upserts `profiles.plan` when Supabase is configured.

## Rollback

Without Supabase env vars the app keeps using the JSON file store (`SANSTRACE_PLAN_STORE`). No code change required to fall back.
