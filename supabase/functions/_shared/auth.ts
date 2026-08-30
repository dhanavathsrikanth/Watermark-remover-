/**
 * JWT verification for Supabase Edge Functions.
 * Uses the user access token from Authorization: Bearer <jwt>
 * and validates via supabase.auth.getUser().
 */

import { createClient, SupabaseClient, User } from "https://esm.sh/@supabase/supabase-js@2.45.0";

export function getServiceClient(): SupabaseClient {
  return createClient(
    Deno.env.get("SUPABASE_URL")!,
    Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!,
  );
}

export function getAnonClient(authHeader: string | null): SupabaseClient {
  return createClient(
    Deno.env.get("SUPABASE_URL")!,
    Deno.env.get("SUPABASE_ANON_KEY") || Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!,
    {
      global: {
        headers: authHeader ? { Authorization: authHeader } : {},
      },
    },
  );
}

export async function requireUser(req: Request): Promise<{ user: User; token: string }> {
  const authHeader = req.headers.get("Authorization");
  if (!authHeader?.startsWith("Bearer ")) {
    throw new AuthError("Missing or invalid Authorization header");
  }
  const token = authHeader.slice("Bearer ".length).trim();
  if (!token) throw new AuthError("Empty bearer token");

  const supabase = getAnonClient(authHeader);
  const { data, error } = await supabase.auth.getUser(token);
  if (error || !data?.user) {
    throw new AuthError(error?.message || "Invalid or expired JWT");
  }
  return { user: data.user, token };
}

export async function optionalUser(req: Request): Promise<User | null> {
  try {
    const { user } = await requireUser(req);
    return user;
  } catch {
    return null;
  }
}

export function requireAdminKey(req: Request): void {
  const expected = Deno.env.get("SANSTRACE_ADMIN_KEY");
  if (!expected) return; // not configured = open (dev only)
  const provided = req.headers.get("x-admin-key") || "";
  if (provided !== expected) {
    throw new AuthError("Invalid admin key");
  }
}

export class AuthError extends Error {
  status = 401;
  constructor(message: string) {
    super(message);
    this.name = "AuthError";
  }
}
