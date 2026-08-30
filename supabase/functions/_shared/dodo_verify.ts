/**
 * Dodo Payments / Standard Webhooks signature verification (Deno).
 * signed content = `${webhook-id}.${webhook-timestamp}.${rawBody}`
 * HMAC-SHA256, secret often base64 (whsec_ prefix stripped).
 */

const TOLERANCE_SECONDS = 300;

function parseSignatures(header: string): string[] {
  const out: string[] = [];
  for (const part of header.trim().split(" ")) {
    const p = part.trim();
    if (!p) continue;
    if (p.includes(",")) {
      const [, sig] = p.split(",", 2);
      if (sig) out.push(sig.trim());
    } else {
      out.push(p);
    }
  }
  return out;
}

async function hmacSha256Base64(secretBytes: Uint8Array, message: string): Promise<string> {
  const key = await crypto.subtle.importKey(
    "raw",
    secretBytes,
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const sig = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(message));
  const bytes = new Uint8Array(sig);
  let binary = "";
  for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
  return btoa(binary);
}

function decodeSecret(secret: string): Uint8Array {
  let s = secret;
  if (s.startsWith("whsec_")) s = s.slice("whsec_".length);
  try {
    const bin = atob(s);
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  } catch {
    return new TextEncoder().encode(secret);
  }
}

export async function verifyDodoWebhook(
  rawBody: string,
  headers: Headers,
  secret: string,
): Promise<Record<string, unknown>> {
  const webhookId = headers.get("webhook-id") || headers.get("Webhook-Id") || "";
  const webhookTimestamp = headers.get("webhook-timestamp") || headers.get("Webhook-Timestamp") || "";
  const webhookSignature = headers.get("webhook-signature") || headers.get("Webhook-Signature") || "";

  if (!webhookId || !webhookTimestamp || !webhookSignature) {
    throw new Error("Missing webhook-id, webhook-timestamp, or webhook-signature");
  }

  const ts = parseInt(webhookTimestamp, 10);
  if (Number.isNaN(ts)) throw new Error("Invalid webhook-timestamp");
  const now = Math.floor(Date.now() / 1000);
  if (Math.abs(now - ts) > TOLERANCE_SECONDS) {
    throw new Error("Timestamp outside tolerance");
  }

  const signedContent = `${webhookId}.${webhookTimestamp}.${rawBody}`;
  const secretBytes = decodeSecret(secret);
  const expected = await hmacSha256Base64(secretBytes, signedContent);
  const candidates = parseSignatures(webhookSignature);

  let ok = false;
  for (const c of candidates) {
    if (c === expected) {
      ok = true;
      break;
    }
  }
  if (!ok) throw new Error("Invalid webhook signature");

  return JSON.parse(rawBody) as Record<string, unknown>;
}
