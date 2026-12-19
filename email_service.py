"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
TRANSACTIONAL EMAIL SERVICE (email_service.py)
-----------------------------------------------------------------------------
Dispatches branded cooperative email alerts for:
  - Payments & Squad settlements / manual receipt approvals
  - Member registrations, KYC & sensitive data change approvals
  - Loan stage approvals, disbursements & guarantor requests
  - Marketplace uploaded goods, listing approvals & orders

Supports:
  1. Gmail / Standard SMTP (SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD)
  2. Resend HTTP API (RESEND_API_KEY)

Official Contact: wealthbridge.coopsociety@gmail.com
=============================================================================
"""

import html
import logging
import os
import smtplib
import threading
from email.message import EmailMessage
from typing import Any, Dict, List, Optional, Sequence

import requests
from dotenv import load_dotenv

load_dotenv(override=False)

logger = logging.getLogger("wealthbridge_email")

OFFICIAL_EMAIL = os.getenv("OFFICIAL_EMAIL", "wealthbridge.coopsociety@gmail.com").strip() or "wealthbridge.coopsociety@gmail.com"
SOCIETY_NAME = os.getenv("SOCIETY_NAME", "Wealthbridge Multipurpose Cooperative Society Limited").strip()
PORTAL_URL = os.getenv("PORTAL_URL", "https://wealthbridge-coop.onrender.com").strip()


def _smtp_config() -> Dict[str, Any]:
    return {
        "host": os.getenv("SMTP_HOST", "smtp.gmail.com").strip(),
        "port": int(os.getenv("SMTP_PORT", "587") or 587),
        "user": (os.getenv("SMTP_USER") or OFFICIAL_EMAIL).strip(),
        "password": (os.getenv("SMTP_PASSWORD") or os.getenv("SMTP_APP_PASSWORD") or "").strip(),
        "from_email": (os.getenv("SMTP_FROM_EMAIL") or os.getenv("SMTP_USER") or OFFICIAL_EMAIL).strip(),
        "use_tls": str(os.getenv("SMTP_USE_TLS", "true")).strip().lower() not in ("0", "false", "no"),
        "resend_key": os.getenv("RESEND_API_KEY", "").strip(),
        "enabled": str(os.getenv("EMAIL_ALERTS_ENABLED", "true")).strip().lower() not in ("0", "false", "no"),
    }


def _build_html_body(title: str, message: str, category: str = "SYSTEM", severity: str = "INFO", action_route: Optional[str] = None) -> str:
    badge_bg = "#0B192C"
    if str(severity).upper() in ("CRITICAL", "DANGER", "ERROR"):
        badge_bg = "#991B1B"
    elif str(severity).upper() == "WARNING":
        badge_bg = "#B45309"
    elif str(severity).upper() == "SUCCESS":
        badge_bg = "#065F46"

    route_hash = f"#/{action_route.lstrip('#/')}" if action_route else "#/dashboard"
    cta_url = f"{PORTAL_URL.rstrip('/')}/{route_hash}"

    safe_title = html.escape(str(title or "Cooperative Notification"))
    safe_msg = html.escape(str(message or "")).replace("\n", "<br>")
    safe_cat = html.escape(str(category or "SYSTEM").replace("_", " ").upper())

    return f"""<!DOCTYPE html>
<html>
<body style="margin:0;padding:24px;background:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#0f172a;">
  <div style="max-width:580px;margin:0 auto;background:#ffffff;border-radius:16px;overflow:hidden;border:1px solid #e2e8f0;box-shadow:0 4px 16px rgba(15,23,42,0.06);">
    <div style="background:#0B192C;padding:20px 24px;color:#ffffff;">
      <div style="font-size:11px;letter-spacing:1.2px;text-transform:uppercase;color:#FBBF24;font-weight:700;">Wealthbridge Cooperative Portal</div>
      <div style="font-size:18px;font-weight:800;margin-top:4px;">{safe_title}</div>
    </div>
    <div style="padding:24px;">
      <span style="display:inline-block;padding:4px 10px;border-radius:999px;background:{badge_bg};color:#ffffff;font-size:10px;font-weight:700;letter-spacing:0.6px;margin-bottom:14px;">{safe_cat}</span>
      <p style="font-size:14px;line-height:1.6;color:#334155;margin:0 0 20px 0;">{safe_msg}</p>
      <a href="{html.escape(cta_url)}" style="display:inline-block;padding:11px 18px;border-radius:10px;background:#0B192C;color:#FBBF24;text-decoration:none;font-size:13px;font-weight:700;">Open Wealthbridge Portal &rarr;</a>
    </div>
    <div style="padding:14px 24px;background:#f8fafc;border-top:1px solid #e2e8f0;font-size:11px;color:#64748b;">
      {html.escape(SOCIETY_NAME)} &bull; Official Support: <a href="mailto:{html.escape(OFFICIAL_EMAIL)}" style="color:#0B192C;font-weight:600;">{html.escape(OFFICIAL_EMAIL)}</a>
    </div>
  </div>
</body>
</html>"""


class EmailService:
    @classmethod
    def is_configured(cls) -> bool:
        cfg = _smtp_config()
        return cfg["enabled"] and bool(cfg["resend_key"] or (cfg["host"] and cfg["user"] and cfg["password"]))

    @classmethod
    def send_email_sync(
        cls,
        to_emails: Sequence[str],
        subject: str,
        text_body: str,
        html_body: Optional[str] = None,
        bcc: bool = False,
    ) -> bool:
        cfg = _smtp_config()
        clean_recipients = []
        seen = set()
        for raw in to_emails:
            addr = str(raw or "").strip().lower()
            if addr and "@" in addr and "." in addr and addr not in seen:
                seen.add(addr)
                clean_recipients.append(addr)

        if not clean_recipients:
            return False

        if not cfg["enabled"] or not (cfg["resend_key"] or (cfg["host"] and cfg["user"] and cfg["password"])):
            logger.debug(f"[EMAIL SKIPPED - NOT CONFIGURED] Subject='{subject}' Recipients={len(clean_recipients)}")
            return False

        if cfg["resend_key"]:
            try:
                payload: Dict[str, Any] = {
                    "from": f"Wealthbridge Cooperative <{cfg['from_email']}>",
                    "to": [cfg["from_email"]] if bcc else clean_recipients[:50],
                    "subject": subject,
                    "text": text_body,
                    "reply_to": OFFICIAL_EMAIL,
                }
                if bcc:
                    payload["bcc"] = clean_recipients[:50]
                if html_body:
                    payload["html"] = html_body
                resp = requests.post(
                    "https://api.resend.com/emails",
                    headers={"Authorization": f"Bearer {cfg['resend_key']}", "Content-Type": "application/json"},
                    json=payload,
                    timeout=15,
                )
                if resp.ok:
                    return True
                logger.warning(f"[EMAIL RESEND ERROR] status={resp.status_code} body={resp.text[:200]}")
            except Exception as exc:
                logger.warning(f"[EMAIL RESEND EXCEPTION] {exc}")
            return False

        # Standard SMTP (Gmail App Password / Cloud SMTP)
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = f"Wealthbridge Cooperative <{cfg['from_email']}>"
            msg["Reply-To"] = OFFICIAL_EMAIL
            if bcc:
                msg["To"] = cfg["from_email"]
                msg["Bcc"] = ", ".join(clean_recipients)
            else:
                msg["To"] = ", ".join(clean_recipients)
            msg.set_content(text_body)
            if html_body:
                msg.add_alternative(html_body, subtype="html")

            if cfg["port"] == 465:
                with smtplib.SMTP_SSL(cfg["host"], cfg["port"], timeout=15) as server:
                    server.login(cfg["user"], cfg["password"])
                    server.send_message(msg)
            else:
                with smtplib.SMTP(cfg["host"], cfg["port"], timeout=15) as server:
                    if cfg["use_tls"]:
                        server.starttls()
                    server.login(cfg["user"], cfg["password"])
                    server.send_message(msg)
            return True
        except Exception as exc:
            logger.warning(f"[EMAIL SMTP ERROR] {exc}")
            return False

    @classmethod
    def send_async(
        cls,
        to_emails: Sequence[str],
        subject: str,
        text_body: str,
        html_body: Optional[str] = None,
        bcc: bool = False,
    ) -> None:
        if not cls.is_configured():
            return
        t = threading.Thread(
            target=cls.send_email_sync,
            args=(list(to_emails), subject, text_body, html_body, bcc),
            daemon=True,
        )
        t.start()


def _resolve_recipient_emails(
    db: Any,
    recipient_type: str,
    recipient_id: Any = None,
    target_roles: Optional[List[str]] = None,
    exclude_member_id: Any = None,
) -> tuple[List[str], bool]:
    """Resolves email addresses strictly scoped by recipient_type (never leaking personal alerts)."""
    rtype = str(recipient_type or "MEMBER").upper()
    roles_filter = {str(r).strip().upper() for r in (target_roles or []) if str(r).strip()}
    emails: List[str] = []

    is_fs = hasattr(db, "fs")
    if rtype == "MEMBER":
        if recipient_id is None:
            return [], False
        if is_fs:
            m = db.fs.get_doc("members", str(recipient_id)) or {}
            if m.get("email"):
                emails.append(str(m["email"]).strip())
        elif hasattr(db, "get_connection"):
            conn = db.get_connection()
            cur = conn.cursor(dictionary=True)
            try:
                cur.execute("SELECT email FROM members WHERE id = %s;", (int(recipient_id),))
                row = cur.fetchone()
                if row and row.get("email"):
                    emails.append(str(row["email"]).strip())
            finally:
                cur.close()
                conn.close()
        return emails, False

    if rtype in ("EXCO", "OFFICER", "ALL_ADMIN"):
        if is_fs:
            for a in db.fs.list_collection("admin_users", page_size=100):
                if a.get("is_active") is False:
                    continue
                aroles = {str(a.get("role") or "").upper(), *(str(r).upper() for r in (a.get("roles") or []))}
                if not roles_filter or roles_filter.intersection(aroles) or "SUPER_ADMIN" in aroles:
                    if a.get("email"):
                        emails.append(str(a["email"]).strip())
            for m in db.fs.list_collection("members", page_size=300):
                if str(m.get("status") or "").upper() != "ACTIVE":
                    continue
                mroles = {str(r).upper() for r in (m.get("roles") or []) if str(r).upper() != "MEMBER"}
                if mroles and (not roles_filter or roles_filter.intersection(mroles)):
                    if m.get("email"):
                        emails.append(str(m["email"]).strip())
        elif hasattr(db, "get_connection"):
            conn = db.get_connection()
            cur = conn.cursor(dictionary=True)
            try:
                cur.execute("SELECT email, role FROM admin_users WHERE is_active = TRUE;")
                for row in cur.fetchall():
                    if not roles_filter or str(row.get("role") or "").upper() in roles_filter or str(row.get("role") or "").upper() == "SUPER_ADMIN":
                        if row.get("email"):
                            emails.append(str(row["email"]).strip())
                cur.execute("""
                    SELECT m.email, r.role_name
                    FROM member_roles mr
                    JOIN members m ON m.id = mr.member_id
                    JOIN roles r ON r.id = mr.role_id
                    WHERE m.status = 'ACTIVE';
                """)
                for row in cur.fetchall():
                    rname = str(row.get("role_name") or "").strip().upper().replace(" ", "_")
                    if not roles_filter or rname in roles_filter:
                        if row.get("email"):
                            emails.append(str(row["email"]).strip())
            finally:
                cur.close()
                conn.close()
        if not emails:
            emails.append(OFFICIAL_EMAIL)
        return emails, len(emails) > 1

    if rtype == "ALL_MEMBERS":
        ex_id = str(exclude_member_id) if exclude_member_id is not None else None
        if is_fs:
            for m in db.fs.list_collection("members", page_size=500):
                if str(m.get("status") or "").upper() != "ACTIVE":
                    continue
                if ex_id and str(m.get("id", m.get("_doc_id"))) == ex_id:
                    continue
                if m.get("email"):
                    emails.append(str(m["email"]).strip())
        elif hasattr(db, "get_connection"):
            conn = db.get_connection()
            cur = conn.cursor(dictionary=True)
            try:
                cur.execute("SELECT id, email FROM members WHERE status = 'ACTIVE' AND email IS NOT NULL;")
                for row in cur.fetchall():
                    if ex_id and str(row["id"]) == ex_id:
                        continue
                    if row.get("email"):
                        emails.append(str(row["email"]).strip())
            finally:
                cur.close()
                conn.close()
        return emails, True

    return [], False


def dispatch_notification_email(
    db: Any,
    recipient_type: str,
    title: str,
    message: str,
    recipient_id: Any = None,
    category: str = "SYSTEM",
    severity: str = "INFO",
    target_roles: Optional[List[str]] = None,
    action_route: Optional[str] = None,
    exclude_member_id: Any = None,
) -> None:
    """Resolves recipients and dispatches a cooperative email alert in a background thread."""
    if not EmailService.is_configured():
        return

    def _worker() -> None:
        try:
            recipients, use_bcc = _resolve_recipient_emails(
                db=db,
                recipient_type=recipient_type,
                recipient_id=recipient_id,
                target_roles=target_roles,
                exclude_member_id=exclude_member_id,
            )
            if not recipients:
                return
            subject = f"[Wealthbridge] {title}"
            html_body = _build_html_body(
                title=title,
                message=message,
                category=category,
                severity=severity,
                action_route=action_route,
            )
            # Send in batches of 45 when broadcasting via BCC
            batch_size = 45 if use_bcc else 10
            for i in range(0, len(recipients), batch_size):
                EmailService.send_email_sync(
                    recipients[i:i + batch_size],
                    subject=subject,
                    text_body=f"{title}\n\n{message}\n\nPortal: {PORTAL_URL}\nSupport: {OFFICIAL_EMAIL}",
                    html_body=html_body,
                    bcc=use_bcc,
                )
        except Exception as exc:
            logger.warning(f"[EMAIL DISPATCH ERROR] {exc}")

    threading.Thread(target=_worker, daemon=True).start()
