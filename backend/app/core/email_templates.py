"""
HTML email templates for SansTrace (invite, welcome, billing).
Inline CSS for broad client support. No external assets required.
"""

from __future__ import annotations

from typing import Optional


BRAND = {
    "name": "SansTrace",
    "accent": "#c2410c",
    "accent_hover": "#9a3412",
    "bg": "#faf9f7",
    "card": "#ffffff",
    "ink": "#1a1a1a",
    "muted": "#6b7280",
    "border": "#e5e7eb",
}


def _shell(*, title: str, preheader: str, body_html: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{title}</title>
<!--[if mso]><style>body,table,td{{font-family:Arial,sans-serif!important}}</style><![endif]-->
</head>
<body style="margin:0;padding:0;background:{BRAND['bg']};color:{BRAND['ink']};">
<span style="display:none!important;visibility:hidden;opacity:0;height:0;width:0;overflow:hidden">{preheader}</span>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:{BRAND['bg']};padding:32px 16px;">
  <tr>
    <td align="center">
      <table role="presentation" width="100%" style="max-width:560px;background:{BRAND['card']};border-radius:16px;border:1px solid {BRAND['border']};overflow:hidden;">
        <tr>
          <td style="padding:20px 28px;border-bottom:1px solid {BRAND['border']};">
            <span style="font-size:18px;font-weight:700;letter-spacing:-0.02em;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;">
              Sans<span style="color:{BRAND['accent']};">Trace</span>
            </span>
          </td>
        </tr>
        <tr>
          <td style="padding:28px;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;font-size:15px;line-height:1.55;color:{BRAND['ink']};">
            {body_html}
          </td>
        </tr>
        <tr>
          <td style="padding:16px 28px 24px;border-top:1px solid {BRAND['border']};font-family:system-ui,sans-serif;font-size:12px;color:{BRAND['muted']};line-height:1.45;">
            You received this because of an action on SansTrace.
            We never ask for passwords by email.
            <br/>© SansTrace
          </td>
        </tr>
      </table>
    </td>
  </tr>
</table>
</body>
</html>"""


def _button(url: str, label: str) -> str:
    return f"""
    <table role="presentation" cellspacing="0" cellpadding="0" style="margin:28px 0 8px;">
      <tr>
        <td style="border-radius:10px;background:{BRAND['accent']};">
          <a href="{url}" target="_blank"
             style="display:inline-block;padding:12px 22px;font-size:14px;font-weight:600;color:#ffffff;text-decoration:none;font-family:system-ui,sans-serif;">
            {label}
          </a>
        </td>
      </tr>
    </table>"""


def org_invite_template(
    *,
    org_name: str,
    inviter: str,
    role: str,
    accept_url: str,
    expires_note: str = "This invite expires in 7 days.",
) -> tuple[str, str, str]:
    """Returns (subject, html, text)."""
    role_label = role.capitalize()
    subject = f"Join {org_name} on SansTrace"
    preheader = f"{inviter} invited you as {role_label}"
    body = f"""
    <h1 style="margin:0 0 12px;font-size:22px;font-weight:700;letter-spacing:-0.02em;">You're invited</h1>
    <p style="margin:0 0 12px;color:{BRAND['muted']};">{preheader}.</p>
    <table role="presentation" width="100%" style="background:{BRAND['bg']};border-radius:12px;border:1px solid {BRAND['border']};margin:16px 0;">
      <tr>
        <td style="padding:14px 16px;font-size:14px;">
          <div style="color:{BRAND['muted']};font-size:12px;text-transform:uppercase;letter-spacing:0.04em;">Organization</div>
          <div style="font-weight:600;margin-top:4px;">{org_name}</div>
          <div style="margin-top:10px;color:{BRAND['muted']};font-size:12px;text-transform:uppercase;letter-spacing:0.04em;">Role</div>
          <div style="font-weight:600;margin-top:4px;">{role_label}</div>
        </td>
      </tr>
    </table>
    {_button(accept_url, "Accept invite")}
    <p style="margin:16px 0 0;font-size:13px;color:{BRAND['muted']};">
      Or paste this link into your browser:<br/>
      <a href="{accept_url}" style="color:{BRAND['accent']};word-break:break-all;">{accept_url}</a>
    </p>
    <p style="margin:20px 0 0;font-size:12px;color:{BRAND['muted']};">{expires_note} If you weren't expecting this, you can ignore this email.</p>
    """
    html = _shell(title=subject, preheader=preheader, body_html=body)
    text = (
        f"{inviter} invited you to {org_name} on SansTrace as {role_label}.\n\n"
        f"Accept: {accept_url}\n\n{expires_note}\n"
    )
    return subject, html, text


def billing_receipt_template(
    *,
    org_name: str,
    plan: str,
    portal_url: Optional[str] = None,
) -> tuple[str, str, str]:
    subject = f"{org_name} is now on the {plan.capitalize()} plan"
    body = f"""
    <h1 style="margin:0 0 12px;font-size:22px;font-weight:700;">Plan updated</h1>
    <p style="margin:0;color:{BRAND['muted']};"><strong style="color:{BRAND['ink']};">{org_name}</strong> is on the <strong style="color:{BRAND['ink']};">{plan}</strong> plan.</p>
    {(_button(portal_url, "Manage billing") if portal_url else "")}
    """
    html = _shell(title=subject, preheader=subject, body_html=body)
    text = f"{org_name} is now on the {plan} plan." + (f"\nManage: {portal_url}" if portal_url else "")
    return subject, html, text
