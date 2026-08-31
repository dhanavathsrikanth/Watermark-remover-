/** Client-side disposable email check (mirrors backend list subset). */

const DISPOSABLE = new Set([
  "10minutemail.com",
  "guerrillamail.com",
  "guerrillamail.net",
  "sharklasers.com",
  "grr.la",
  "mailinator.com",
  "mailinator.net",
  "maildrop.cc",
  "mailnesia.com",
  "tempmail.com",
  "temp-mail.org",
  "temp-mail.io",
  "throwaway.email",
  "trashmail.com",
  "yopmail.com",
  "yopmail.fr",
  "dispostable.com",
  "fakeinbox.com",
  "getnada.com",
  "mohmal.com",
  "tempinbox.com",
  "tmpmail.org",
  "tmpmail.net",
  "discard.email",
  "mailsac.com",
  "emailfake.com",
  "1secmail.com",
  "1secmail.org",
  "1secmail.net",
  "burnermail.io",
  "tempmail.dev",
  "mytemp.email",
  "mailtemp.net",
  "tempr.email",
  "inboxkitten.com",
  "getairmail.com",
  "moakt.com",
  "mintemail.com",
  "emailondeck.com",
]);

const EMAIL_RE =
  /^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+$/;

export function isDisposableEmail(email: string): boolean {
  const e = email.trim().toLowerCase();
  const at = e.lastIndexOf("@");
  if (at < 0) return true;
  const domain = e.slice(at + 1);
  if (DISPOSABLE.has(domain)) return true;
  const parts = domain.split(".");
  for (let i = 0; i < parts.length - 1; i++) {
    if (DISPOSABLE.has(parts.slice(i).join("."))) return true;
  }
  return false;
}

export function validateAccountEmail(email: string): string | null {
  const e = email.trim().toLowerCase();
  if (!e) return "Email address is required.";
  if (!EMAIL_RE.test(e)) return "Please enter a valid email address.";
  if (isDisposableEmail(e)) {
    return "Temporary or disposable email addresses are not allowed. Please use a permanent work or personal email.";
  }
  return null;
}
