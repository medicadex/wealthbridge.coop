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
import re
import smtplib
import socket
import threading
from email.message import EmailMessage
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Sequence

import requests
from dotenv import load_dotenv

load_dotenv(override=False)

logger = logging.getLogger("wealthbridge_email")

OFFICIAL_EMAIL = os.getenv("OFFICIAL_EMAIL", "wealthbridge.coopsociety@gmail.com").strip() or "wealthbridge.coopsociety@gmail.com"
SOCIETY_NAME = os.getenv("SOCIETY_NAME", "Wealthbridge Multipurpose Cooperative Society Limited").strip()
PORTAL_URL = os.getenv("PORTAL_URL", "https://wealthbridge-app.onrender.com").strip()

EMAIL_SETTINGS_KEY = "EMAIL_NOTIFICATION_SETTINGS"
DEFAULT_EMAIL_CATEGORIES: Dict[str, bool] = {
    "welcome": True,
    "dva": True,
    "login": True,
    "transactions": True,
    "kyc": True,
    "loans": True,
    "marketplace": True,
    "broadcast": True,
}
_EMAIL_SETTINGS_CACHE: Dict[str, Any] = {"data": None, "ts": 0.0}


def _smtp_config() -> Dict[str, Any]:
    host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    raw_pwd = (os.getenv("SMTP_PASSWORD") or os.getenv("SMTP_APP_PASSWORD") or "").strip()
    if "gmail" in host.lower():
        raw_pwd = raw_pwd.replace(" ", "")
    return {
        "host": host,
        "port": int(os.getenv("SMTP_PORT", "587") or 587),
        "user": (os.getenv("SMTP_USER") or OFFICIAL_EMAIL).strip(),
        "password": raw_pwd,
        "from_email": (os.getenv("SMTP_FROM_EMAIL") or os.getenv("SMTP_USER") or OFFICIAL_EMAIL).strip(),
        "use_tls": str(os.getenv("SMTP_USE_TLS", "true")).strip().lower() not in ("0", "false", "no"),
        "resend_key": os.getenv("RESEND_API_KEY", "").strip(),
        "brevo_key": os.getenv("BREVO_API_KEY", "").strip(),
        "enabled": str(os.getenv("EMAIL_ALERTS_ENABLED", "true")).strip().lower() not in ("0", "false", "no"),
    }


def _resolve_ipv4(host: str, port: int) -> str:
    """Resolves host to an IPv4 address so containers without IPv6 routing don't fail with Errno 101."""
    try:
        infos = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)
        if infos:
            return infos[0][4][0]
    except Exception:
        pass
    return host


_ALLOWED_EMAIL_TAGS = {
    "p", "br", "b", "strong", "i", "em", "u", "s", "strike", "del", "ins",
    "a", "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6",
    "blockquote", "hr", "div", "span", "img", "small", "sub", "sup",
    "table", "thead", "tbody", "tfoot", "tr", "td", "th", "pre", "code",
    "figure", "figcaption", "center",
}
_VOID_EMAIL_TAGS = {"br", "hr", "img"}
_DROP_EMAIL_TAGS = {"script", "style", "iframe", "object", "embed", "form", "input",
                    "button", "select", "textarea", "link", "meta", "svg", "math"}
_ALLOWED_EMAIL_ATTRS: Dict[str, set] = {
    "a": {"href", "title", "target", "rel", "style"},
    "img": {"src", "alt", "title", "width", "height", "style"},
    "table": {"style", "width", "cellpadding", "cellspacing", "border", "align"},
    "td": {"colspan", "rowspan", "style", "align", "width"},
    "th": {"colspan", "rowspan", "style", "align", "width"},
    "p": {"style", "align"},
    "span": {"style"},
    "div": {"style", "align"},
    "li": {"style"},
    "ul": {"style"},
    "ol": {"style"},
    "h1": {"style", "align"},
    "h2": {"style", "align"},
    "h3": {"style", "align"},
    "h4": {"style", "align"},
    "blockquote": {"style"},
}


class _EmailHTMLSanitizer(HTMLParser):
    """Whitelist sanitizer for executive-authored broadcast bodies.

    Keeps ordinary rich text (bold/italic/lists/headings/tables/links/images)
    and drops anything executable or embeddable so a stray paste can never
    inject script, iframes or form controls into the delivered email."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: List[str] = []
        self._blocked_depth = 0

    def _is_drop(self, tag: str) -> bool:
        return tag in _DROP_EMAIL_TAGS

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if self._is_drop(tag):
            self._blocked_depth += 1
            return
        if self._blocked_depth or tag not in _ALLOWED_EMAIL_TAGS:
            return
        allowed = _ALLOWED_EMAIL_ATTRS.get(tag, set())
        clean = []
        for key, value in attrs:
            key = str(key).lower()
            if key not in allowed or value is None:
                continue
            val = str(value).strip()
            probe = val.lower().replace("\t", "").replace("\n", "").replace(" ", "")
            if probe.startswith(("javascript:", "vbscript:", "data:text/html")):
                continue
            clean.append(f'{key}="{html.escape(val, quote=True)}"')
        if tag == "img" and not any(c.startswith("style=") for c in clean):
            clean.append('style="max-width:100%;height:auto;"')
        suffix = (" " + " ".join(clean)) if clean else ""
        if tag in _VOID_EMAIL_TAGS:
            self.parts.append(f"<{tag}{suffix} />")
        else:
            self.parts.append(f"<{tag}{suffix}>")

    def handle_startendtag(self, tag: str, attrs) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self._is_drop(tag):
            if self._blocked_depth:
                self._blocked_depth -= 1
            return
        if self._blocked_depth or tag not in _ALLOWED_EMAIL_TAGS or tag in _VOID_EMAIL_TAGS:
            return
        self.parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if self._blocked_depth:
            return
        self.parts.append(html.escape(data))

    def result(self) -> str:
        return "".join(self.parts)


def sanitize_email_html(raw: str) -> str:
    """Sanitizes an executive-authored HTML body down to a safe rich-text subset."""
    if not raw or not str(raw).strip():
        return ""
    parser = _EmailHTMLSanitizer()
    try:
        parser.feed(str(raw))
        parser.close()
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning(f"[EMAIL] HTML sanitization failed, falling back to escaped text: {exc}")
        return html.escape(str(raw)).replace("\n", "<br>")
    return parser.result()


def _build_html_body(title: str, message: str, category: str = "SYSTEM", severity: str = "INFO", action_route: Optional[str] = None, body_html: Optional[str] = None) -> str:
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
    if body_html and str(body_html).strip():
        safe_msg = sanitize_email_html(body_html)
    else:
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
      <div style="font-size:14px;line-height:1.6;color:#334155;margin:0 0 20px 0;">{safe_msg}</div>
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
        return cfg["enabled"] and bool(cfg["resend_key"] or cfg["brevo_key"] or (cfg["host"] and cfg["user"] and cfg["password"]))

    @classmethod
    def send_email_sync(
        cls,
        to_emails: Sequence[str],
        subject: str,
        text_body: str,
        html_body: Optional[str] = None,
        bcc: bool = False,
        raise_on_error: bool = False,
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

        if not cfg["enabled"] or not (cfg["resend_key"] or cfg["brevo_key"] or (cfg["host"] and cfg["user"] and cfg["password"])):
            logger.debug(f"[EMAIL SKIPPED - NOT CONFIGURED] Subject='{subject}' Recipients={len(clean_recipients)}")
            return False

        if cfg["brevo_key"]:
            try:
                payload: Dict[str, Any] = {
                    "sender": {"name": "Wealthbridge Cooperative", "email": cfg["from_email"]},
                    "replyTo": {"email": OFFICIAL_EMAIL},
                    "to": [{"email": cfg["from_email"]}] if bcc else [{"email": e} for e in clean_recipients[:50]],
                    "subject": subject,
                    "textContent": text_body,
                }
                if bcc:
                    payload["bcc"] = [{"email": e} for e in clean_recipients[:50]]
                if html_body:
                    payload["htmlContent"] = html_body
                resp = requests.post(
                    "https://api.brevo.com/v3/smtp/email",
                    headers={"api-key": cfg["brevo_key"], "Content-Type": "application/json"},
                    json=payload,
                    timeout=15,
                )
                if resp.ok:
                    return True
                err_msg = f"Brevo API error {resp.status_code}: {resp.text[:200]}"
                logger.warning(f"[EMAIL BREVO ERROR] {err_msg}")
                if raise_on_error:
                    raise RuntimeError(err_msg)
            except Exception as exc:
                logger.warning(f"[EMAIL BREVO EXCEPTION] {exc}")
                if raise_on_error:
                    raise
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
                err_msg = f"Resend API error {resp.status_code}: {resp.text[:200]}"
                logger.warning(f"[EMAIL RESEND ERROR] {err_msg}")
                if raise_on_error:
                    raise RuntimeError(err_msg)
            except Exception as exc:
                logger.warning(f"[EMAIL RESEND EXCEPTION] {exc}")
                if raise_on_error:
                    raise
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

            smtp_ip = _resolve_ipv4(cfg["host"], cfg["port"])
            if cfg["port"] == 465:
                with smtplib.SMTP_SSL(host=None, port=cfg["port"], timeout=15) as server:
                    server._host = cfg["host"]
                    server.connect(smtp_ip, cfg["port"])
                    server.login(cfg["user"], cfg["password"])
                    server.send_message(msg)
            else:
                with smtplib.SMTP(timeout=15) as server:
                    server.connect(smtp_ip, cfg["port"])
                    server._host = cfg["host"]
                    if cfg["use_tls"]:
                        server.starttls()
                    server.login(cfg["user"], cfg["password"])
                    server.send_message(msg)
            return True
        except Exception as exc:
            logger.warning(f"[EMAIL SMTP ERROR] {exc}")
            if raise_on_error:
                raise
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
    member_statuses: Optional[Sequence[str]] = None,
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
        # member_statuses lets the executive pick the audience: ACTIVE (default),
        # INACTIVE (every non-active record), ALL, or an explicit status subset.
        status_filter = {str(s).strip().upper() for s in (member_statuses or []) if str(s).strip()}
        inactive_mode = "INACTIVE" in status_filter
        status_filter.discard("INACTIVE")
        want_all = "ALL" in status_filter
        exact = status_filter - {"ALL"}
        if not status_filter and not inactive_mode and not want_all:
            exact = {"ACTIVE"}  # no explicit audience -> default to active members only

        def _match_status(raw_status: Any) -> bool:
            s = str(raw_status or "").strip().upper() or "ACTIVE"
            if inactive_mode:
                if s == "ACTIVE":
                    return False
                return want_all or not exact or s in exact
            if want_all:
                return True
            return s in exact

        if is_fs:
            for m in db.fs.list_collection("members", page_size=500):
                if not _match_status(m.get("status")):
                    continue
                if ex_id and str(m.get("id", m.get("_doc_id"))) == ex_id:
                    continue
                if m.get("email"):
                    emails.append(str(m["email"]).strip())
        elif hasattr(db, "get_connection"):
            conn = db.get_connection()
            cur = conn.cursor(dictionary=True)
            try:
                cur.execute("SELECT id, email, status FROM members WHERE email IS NOT NULL;")
                for row in cur.fetchall():
                    if not _match_status(row.get("status")):
                        continue
                    if ex_id and str(row["id"]) == ex_id:
                        continue
                    if row.get("email"):
                        emails.append(str(row["email"]).strip())
            finally:
                cur.close()
                conn.close()
        return emails, True

    return [], False


def _map_category_to_toggle(category: str) -> str:
    c = str(category or "").strip().upper()
    if "MARKETPLACE" in c:
        return "marketplace"
    if "LOAN" in c or "GUARANTOR" in c:
        return "loans"
    if "KYC" in c or "CONTACT" in c:
        return "kyc"
    if "DVA" in c:
        return "dva"
    if "LOGIN" in c or "SECURITY" in c:
        return "login"
    if "WELCOME" in c:
        return "welcome"
    if "PAYMENT" in c or "CREDIT" in c or "DEBIT" in c or "SQUAD" in c or "REFUND" in c:
        return "transactions"
    return "broadcast"


def get_email_settings(db: Any = None, force_refresh: bool = False) -> Dict[str, Any]:
    """Reads EMAIL_NOTIFICATION_SETTINGS from system_config (Firestore or SQL) with short TTL cache."""
    import json
    import time as _t
    now = _t.time()
    if not force_refresh and _EMAIL_SETTINGS_CACHE["data"] is not None and (now - _EMAIL_SETTINGS_CACHE["ts"] < 15):
        return _EMAIL_SETTINGS_CACHE["data"]

    raw_val = None
    try:
        if db is not None and hasattr(db, "fs"):
            doc = db.fs.get_doc("system_config", EMAIL_SETTINGS_KEY)
            if doc:
                raw_val = doc.get("config_value") if "config_value" in doc else doc
        elif db is not None and hasattr(db, "get_connection"):
            conn = db.get_connection()
            cur = conn.cursor(dictionary=True)
            try:
                cur.execute("SELECT config_value FROM system_config WHERE config_key = %s;", (EMAIL_SETTINGS_KEY,))
                row = cur.fetchone()
                if row:
                    raw_val = row.get("config_value")
            finally:
                cur.close()
                conn.close()
    except Exception as exc:
        logger.warning(f"[EMAIL SETTINGS READ] {exc}")

    parsed: Dict[str, Any] = {}
    if isinstance(raw_val, dict):
        parsed = raw_val
    elif isinstance(raw_val, str) and raw_val.strip():
        try:
            parsed = json.loads(raw_val)
        except Exception:
            parsed = {}

    cats = dict(DEFAULT_EMAIL_CATEGORIES)
    if isinstance(parsed.get("categories"), dict):
        for k in cats:
            if k in parsed["categories"]:
                cats[k] = bool(parsed["categories"][k])

    result = {
        "paused": bool(parsed.get("paused", False)),
        "categories": cats,
    }
    _EMAIL_SETTINGS_CACHE["data"] = result
    _EMAIL_SETTINGS_CACHE["ts"] = now
    return result


def save_email_settings(db: Any, settings: Dict[str, Any], officer_id: Any = None) -> Dict[str, Any]:
    """Persists EMAIL_NOTIFICATION_SETTINGS into system_config and refreshes cache."""
    import json
    from datetime import datetime, timezone
    cats = dict(DEFAULT_EMAIL_CATEGORIES)
    in_cats = settings.get("categories") if isinstance(settings.get("categories"), dict) else {}
    for k in cats:
        if k in in_cats:
            cats[k] = bool(in_cats[k])

    payload = {
        "paused": bool(settings.get("paused", False)),
        "categories": cats,
    }
    val_json = json.dumps(payload)
    now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    if hasattr(db, "fs"):
        db.fs.set_doc("system_config", EMAIL_SETTINGS_KEY, {
            "config_key": EMAIL_SETTINGS_KEY,
            "config_value": val_json,
            "description": "Admin Email & Notification Pause/Category Settings",
            "updated_by": officer_id,
            "updated_at": now_iso,
        })
    elif hasattr(db, "get_connection"):
        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT config_key FROM system_config WHERE config_key = %s;", (EMAIL_SETTINGS_KEY,))
            if cur.fetchone():
                cur.execute(
                    "UPDATE system_config SET config_value = %s WHERE config_key = %s;",
                    (val_json, EMAIL_SETTINGS_KEY),
                )
            else:
                cur.execute(
                    "INSERT INTO system_config (config_key, config_value, description) VALUES (%s, %s, %s);",
                    (EMAIL_SETTINGS_KEY, val_json, "Admin Email & Notification Pause/Category Settings"),
                )
            conn.commit()
        finally:
            cur.close()
            conn.close()

    _EMAIL_SETTINGS_CACHE["data"] = payload
    import time as _t
    _EMAIL_SETTINGS_CACHE["ts"] = _t.time()
    return payload


def is_email_category_enabled(db: Any, category_key: str) -> bool:
    if not EmailService.is_configured():
        return False
    st = get_email_settings(db)
    if st.get("paused"):
        return False
    return bool((st.get("categories") or {}).get(category_key, True))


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
    toggle_key = _map_category_to_toggle(category)
    if not is_email_category_enabled(db, toggle_key):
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


def _fetch_member_balances_snapshot(db: Any, member_id: int) -> Dict[str, Any]:
    """Fetches a member's email, name, and Savings / Shares / Target Savings / Loans balances."""
    out: Dict[str, Any] = {
        "email": "",
        "full_name": "Valued Member",
        "savings": 0.0,
        "shares": 0.0,
        "share_units": 0,
        "target_savings": 0.0,
        "loans": 0.0,
    }
    is_fs = hasattr(db, "fs")
    if is_fs:
        m = db.fs.get_doc("members", str(member_id)) or {}
        out["email"] = str(m.get("email") or "").strip().lower()
        out["full_name"] = f"{m.get('first_name', '')} {m.get('last_name', '')}".strip() or "Valued Member"

        sav = db.fs.get_doc("savings_accounts", str(member_id)) or {}
        out["savings"] = (
            round(int(sav["total_balance_kobo"]) / 100.0, 2)
            if "total_balance_kobo" in sav
            else float(sav.get("total_balance") or 0.0)
        )

        shr = db.fs.get_doc("share_accounts", str(member_id)) or {}
        out["shares"] = (
            round(int(shr["paid_up_amount_kobo"]) / 100.0, 2)
            if "paid_up_amount_kobo" in shr
            else float(shr.get("paid_up_amount") or 0.0)
        )
        out["share_units"] = int(shr.get("units_held") or 0)

        tgts = db.fs.query_eq("target_savings_accounts", "member_id", int(member_id), limit=100)
        out["target_savings"] = round(
            sum(
                (int(t["current_balance_kobo"]) / 100.0 if "current_balance_kobo" in t else float(t.get("current_balance") or 0.0))
                for t in tgts
                if str(t.get("status") or "ACTIVE").upper() in ("ACTIVE", "MATURED")
            ),
            2,
        )

        loans = db.fs.query_eq("loans", "member_id", int(member_id), limit=100)
        out["loans"] = round(
            sum(
                float(l.get("outstanding_balance") or 0.0)
                for l in loans
                if str(l.get("status") or "").upper() in ("ACTIVE", "DISBURSED", "OVERDUE") and float(l.get("outstanding_balance") or 0.0) > 0
            ),
            2,
        )
    elif hasattr(db, "get_connection"):
        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT email, first_name, last_name FROM members WHERE id = %s;", (int(member_id),))
            m = cur.fetchone() or {}
            out["email"] = str(m.get("email") or "").strip().lower()
            out["full_name"] = f"{m.get('first_name', '')} {m.get('last_name', '')}".strip() or "Valued Member"

            cur.execute("SELECT COALESCE(total_balance, 0) AS bal FROM savings_accounts WHERE member_id = %s;", (int(member_id),))
            r = cur.fetchone()
            out["savings"] = float(r["bal"]) if r else 0.0

            cur.execute("SELECT COALESCE(paid_up_amount, 0) AS bal, COALESCE(units_held, 0) AS units FROM share_accounts WHERE member_id = %s;", (int(member_id),))
            r = cur.fetchone()
            out["shares"] = float(r["bal"]) if r else 0.0
            out["share_units"] = int(r["units"]) if r else 0

            cur.execute("SELECT COALESCE(SUM(current_balance), 0) AS bal FROM target_savings_accounts WHERE member_id = %s AND status IN ('ACTIVE', 'MATURED');", (int(member_id),))
            r = cur.fetchone()
            out["target_savings"] = float(r["bal"]) if r else 0.0

            cur.execute("SELECT COALESCE(SUM(outstanding_balance), 0) AS bal FROM loans WHERE member_id = %s AND status IN ('ACTIVE', 'DISBURSED', 'OVERDUE') AND outstanding_balance > 0;", (int(member_id),))
            r = cur.fetchone()
            out["loans"] = float(r["bal"]) if r else 0.0
        finally:
            cur.close()
            conn.close()
    return out


def _build_transaction_html(
    full_name: str,
    direction: str,
    total_amount: float,
    reference: str,
    narration: str,
    breakdown: Dict[str, float],
    balances: Dict[str, Any],
    transaction_date: Optional[str] = None,
) -> str:
    is_credit = str(direction).upper() == "CREDIT"
    accent = "#065F46" if is_credit else "#991B1B"
    badge_label = "CREDIT ALERT (INFLOW)" if is_credit else "DEBIT ALERT (OUTFLOW)"
    txn_date = str(transaction_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"))[:10]

    breakdown_rows = ""
    for k, v in (breakdown or {}).items():
        amt = float(v or 0.0)
        if amt <= 0:
            continue
        label = html.escape(str(k).replace("_", " ").title())
        breakdown_rows += (
            f'<tr><td style="padding:7px 10px;border-bottom:1px solid #e2e8f0;color:#334155;">{label}</td>'
            f'<td style="padding:7px 10px;border-bottom:1px solid #e2e8f0;text-align:right;font-weight:700;color:#0f172a;">&#8358;{amt:,.2f}</td></tr>'
        )

    breakdown_section = ""
    if breakdown_rows:
        breakdown_section = f"""
      <div style="margin:18px 0;">
        <div style="font-size:11px;font-weight:800;text-transform:uppercase;letter-spacing:0.6px;color:#475569;margin-bottom:6px;">Payment Breakdown</div>
        <table style="width:100%;border-collapse:collapse;font-size:13px;border:1px solid #e2e8f0;border-radius:8px;">
          {breakdown_rows}
        </table>
      </div>"""

    return f"""<!DOCTYPE html>
<html>
<body style="margin:0;padding:24px;background:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#0f172a;">
  <div style="max-width:600px;margin:0 auto;background:#ffffff;border-radius:16px;overflow:hidden;border:1px solid #e2e8f0;box-shadow:0 4px 16px rgba(15,23,42,0.06);">
    <div style="background:#0B192C;padding:20px 24px;color:#ffffff;">
      <div style="font-size:11px;letter-spacing:1.2px;text-transform:uppercase;color:#FBBF24;font-weight:700;">Wealthbridge Cooperative Portal</div>
      <div style="font-size:19px;font-weight:800;margin-top:4px;">{badge_label}: &#8358;{float(total_amount):,.2f}</div>
    </div>
    <div style="padding:24px;">
      <p style="font-size:14px;color:#334155;margin:0 0 14px 0;">Dear <strong>{html.escape(full_name)}</strong>,</p>
      <div style="padding:14px 16px;border-radius:12px;background:#f8fafc;border-left:4px solid {accent};font-size:13px;color:#334155;line-height:1.5;">
        <div><strong>Amount:</strong> <span style="color:{accent};font-weight:800;">&#8358;{float(total_amount):,.2f}</span></div>
        <div><strong>Transaction Date:</strong> {html.escape(txn_date)}</div>
        <div><strong>Reference:</strong> <span style="font-family:monospace;">{html.escape(reference or 'N/A')}</span></div>
        <div><strong>Narration:</strong> {html.escape(narration or 'Cooperative ledger entry')}</div>
      </div>
      {breakdown_section}
      <div style="margin:18px 0;">
        <div style="font-size:11px;font-weight:800;text-transform:uppercase;letter-spacing:0.6px;color:#475569;margin-bottom:6px;">Updated Account Balances</div>
        <table style="width:100%;border-collapse:collapse;font-size:13px;background:#f8fafc;border:1px solid #e2e8f0;">
          <tr><td style="padding:8px 10px;border-bottom:1px solid #e2e8f0;">Regular Savings</td><td style="padding:8px 10px;border-bottom:1px solid #e2e8f0;text-align:right;font-weight:800;color:#065F46;">&#8358;{float(balances['savings']):,.2f}</td></tr>
          <tr><td style="padding:8px 10px;border-bottom:1px solid #e2e8f0;">Share Capital ({int(balances['share_units'])} units)</td><td style="padding:8px 10px;border-bottom:1px solid #e2e8f0;text-align:right;font-weight:800;color:#0f172a;">&#8358;{float(balances['shares']):,.2f}</td></tr>
          <tr><td style="padding:8px 10px;border-bottom:1px solid #e2e8f0;">Target Savings</td><td style="padding:8px 10px;border-bottom:1px solid #e2e8f0;text-align:right;font-weight:800;color:#0f172a;">&#8358;{float(balances['target_savings']):,.2f}</td></tr>
          <tr><td style="padding:8px 10px;">Active Loan Balance</td><td style="padding:8px 10px;text-align:right;font-weight:800;color:#991B1B;">&#8358;{float(balances['loans']):,.2f}</td></tr>
        </table>
      </div>
      <a href="{html.escape(PORTAL_URL.rstrip('/'))}/#/ledger" style="display:inline-block;padding:11px 18px;border-radius:10px;background:#0B192C;color:#FBBF24;text-decoration:none;font-size:13px;font-weight:700;">View Passbook Ledger &rarr;</a>
    </div>
    <div style="padding:14px 24px;background:#f8fafc;border-top:1px solid #e2e8f0;font-size:11px;color:#64748b;">
      {html.escape(SOCIETY_NAME)} &bull; Support: <a href="mailto:{html.escape(OFFICIAL_EMAIL)}" style="color:#0B192C;font-weight:600;">{html.escape(OFFICIAL_EMAIL)}</a>
    </div>
  </div>
</body>
</html>"""


def dispatch_transaction_alert_email(
    db: Any,
    member_id: int,
    direction: str,
    total_amount: float,
    reference: str = "",
    narration: str = "",
    breakdown: Optional[Dict[str, float]] = None,
    transaction_date: Optional[str] = None,
) -> None:
    """Sends a Credit or Debit email alert with transaction date, payment breakdown, and updated balances."""
    if not is_email_category_enabled(db, "transactions"):
        return
    txn_date = str(transaction_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"))[:10]

    def _worker() -> None:
        try:
            bal = _fetch_member_balances_snapshot(db, int(member_id))
            email_addr = bal.get("email")
            if not email_addr:
                return
            dir_u = str(direction or "CREDIT").upper()
            amt_f = float(total_amount or 0.0)
            clean_bd = {str(k): float(v) for k, v in (breakdown or {}).items() if float(v or 0) > 0}
            subject = f"[Wealthbridge] {'Credit' if dir_u == 'CREDIT' else 'Debit'} Alert: NGN {amt_f:,.2f} ({reference or dir_u})"
            html_body = _build_transaction_html(
                full_name=bal["full_name"],
                direction=dir_u,
                total_amount=amt_f,
                reference=reference,
                narration=narration,
                breakdown=clean_bd,
                balances=bal,
                transaction_date=txn_date,
            )
            bd_lines = "\n".join(f"  - {k.replace('_', ' ').title()}: NGN {v:,.2f}" for k, v in clean_bd.items())
            text_body = (
                f"Dear {bal['full_name']},\n\n"
                f"{'Credit' if dir_u == 'CREDIT' else 'Debit'} Alert: NGN {amt_f:,.2f}\n"
                f"Transaction Date: {txn_date}\n"
                f"Reference: {reference or 'N/A'}\n"
                f"Narration: {narration or 'Cooperative ledger entry'}\n"
                + (f"\nPayment Breakdown:\n{bd_lines}\n" if bd_lines else "")
                + f"\nUpdated Balances:\n"
                f"  - Regular Savings: NGN {bal['savings']:,.2f}\n"
                f"  - Share Capital ({bal['share_units']} units): NGN {bal['shares']:,.2f}\n"
                f"  - Target Savings: NGN {bal['target_savings']:,.2f}\n"
                f"  - Active Loan Balance: NGN {bal['loans']:,.2f}\n\n"
                f"Support: {OFFICIAL_EMAIL}"
            )
            EmailService.send_email_sync([email_addr], subject=subject, text_body=text_body, html_body=html_body, bcc=False)
            try:
                import push_service
                push_title = f"{'Credit' if dir_u == 'CREDIT' else 'Debit'} Alert: NGN {amt_f:,.2f}"
                push_msg = f"{narration or 'Cooperative ledger entry'} (Ref: {reference or dir_u}). Savings: NGN {bal['savings']:,.2f}"
                push_service.dispatch_push_notification(
                    db=db,
                    recipient_type="MEMBER",
                    title=push_title,
                    message=push_msg,
                    recipient_id=int(member_id),
                    category="TRANSACTION",
                    severity="SUCCESS" if dir_u == "CREDIT" else "INFO",
                    action_route="transactions",
                )
            except Exception:
                pass
        except Exception as exc:
            logger.warning(f"[TXN EMAIL ALERT ERROR] {exc}")

    threading.Thread(target=_worker, daemon=True).start()


def dispatch_login_alert_email(user: Dict[str, Any], ip_address: str = "", user_agent: str = "", db: Any = None) -> None:
    """Sends a security sign-in notification email to the authenticated user."""
    if not is_email_category_enabled(db, "login") or not isinstance(user, dict):
        return
    email_addr = str(user.get("email") or "").strip().lower()
    if not email_addr or "@" not in email_addr:
        return
    from datetime import datetime, timezone
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    name = str(user.get("full_name") or user.get("username") or "Member").strip()
    role = str(user.get("primary_role") or "MEMBER").strip()
    title = "Portal Sign-In Alert"
    msg = (
        f"Hello {name},\n\n"
        f"Your Wealthbridge account ({role}) just signed in.\n"
        f"Time: {now_str}\n"
        f"IP Address: {ip_address or 'Unknown'}\n"
        f"Device: {(user_agent or 'Web Browser')[:120]}\n\n"
        f"If this was not you, please change your password immediately or contact {OFFICIAL_EMAIL}."
    )
    html_body = _build_html_body(title=title, message=msg, category="SECURITY", severity="INFO", action_route="dashboard")
    EmailService.send_async([email_addr], subject=f"[Wealthbridge] {title}", text_body=msg, html_body=html_body, bcc=False)
    uid = user.get("id")
    if uid is not None and db is not None:
        try:
            import push_service
            push_service.dispatch_push_notification(
                db=db,
                recipient_type="MEMBER",
                title=title,
                message=f"Sign-in detected on your Wealthbridge account at {now_str}.",
                recipient_id=uid,
                category="SECURITY",
                severity="INFO",
                action_route="dashboard",
            )
        except Exception:
            pass


def dispatch_welcome_email(
    db: Any,
    email: str,
    full_name: str,
    member_code: str,
    bank_details: Optional[Dict[str, Any]] = None,
    password: Optional[str] = None,
    verify_link: Optional[str] = None,
) -> None:
    """Sends a Welcome / Onboarding email to a newly registered member with Member Code, fee instructions & KYC checklist.

    When a temporary `password` is supplied it is embedded in this SINGLE welcome
    email (there is no separate credentials mail on registration) together with a
    prompt to change it on first sign-in. When `verify_link` is supplied the email
    verification link is embedded here too — again a single email, no separate mail.
    """
    if not is_email_category_enabled(db, "welcome"):
        return
    addr = str(email or "").strip().lower()
    if not addr or "@" not in addr:
        return
    bd = bank_details if isinstance(bank_details, dict) else {}
    bank_name = bd.get("bank_name") or "Polaris Bank Limited"
    acct_num = bd.get("account_number") or "1140591312"
    acct_name = bd.get("account_name") or SOCIETY_NAME
    total_fee = float(bd.get("total_amount") or 3000.0)
    pwd = str(password or "").strip()
    link = str(verify_link or "").strip()
    title = f"Welcome to Wealthbridge Cooperative ({member_code})"
    creds_block = ""
    if pwd:
        creds_block = (
            f"Your Portal Sign-In Credentials:\n"
            f"   Member Code: {member_code}\n"
            f"   Temporary Password: {pwd}\n"
            f"   For your security, please change this password immediately after your first sign-in.\n\n"
        )
    verify_step = (
        f"2. Verify your email address — open this link:\n   {link}\n"
        if link
        else "2. Verify your email address (a verification link will be sent to your inbox).\n"
    )
    msg = (
        f"Dear {full_name},\n\n"
        f"Welcome to {SOCIETY_NAME}! Your membership application has been registered.\n\n"
        f"Assigned Member Code: {member_code}\n\n"
        f"{creds_block}"
        f"Next Steps to Activate Full Membership:\n"
        f"1. Sign in at {PORTAL_URL} with the credentials above and change your password.\n"
        f"{verify_step}"
        f"3. Remit your Statutory Entrance & Passbook Onboarding Fee (NGN {total_fee:,.2f}) via Pay Online (Squad) inside the portal or transfer to:\n"
        f"   Bank: {bank_name}\n"
        f"   Account Number: {acct_num}\n"
        f"   Account Name: {acct_name}\n"
        f"   Narration: {member_code} Registration\n"
        f"4. Complete your 6 compulsory KYC fields (Legal Name, Verified Phone, Email, Residential Address, NIN, Passport Photo) on your Profile page.\n\n"
        f"Once confirmed by the Secretariat, full cooperative savings, loans, and marketplace access will be unlocked."
    )
    html_body = _build_html_body(title=title, message=msg, category="WELCOME", severity="SUCCESS", action_route="login")
    EmailService.send_async([addr], subject=f"[Wealthbridge] {title}", text_body=msg, html_body=html_body, bcc=False)


def dispatch_verification_email(db: Any, email: str, full_name: str, verify_link: str) -> None:
    """Sends a standalone 'verify your email' reminder carrying the link.

    Used only by the dashboard "Resend link" action (a user-initiated reminder),
    never by registration — registration embeds the link in the single welcome email.
    """
    if not is_email_category_enabled(db, "welcome"):
        return
    addr = str(email or "").strip().lower()
    link = str(verify_link or "").strip()
    if not addr or "@" not in addr or not link:
        return
    title = "Verify your Wealthbridge email address"
    msg = (
        f"Dear {full_name or 'Cooperator'},\n\n"
        f"Please confirm your email address to complete your Wealthbridge Cooperative "
        f"account assurance. Open the link below in your browser:\n\n"
        f"   {link}\n\n"
        f"Once verified, return to the portal and click \"I've Verified — Refresh\" "
        f"to clear the notice. If you did not request this, you can ignore this email.\n\n"
        f"Portal: {PORTAL_URL}\nSupport: {OFFICIAL_EMAIL}"
    )
    html_body = _build_html_body(title=title, message=msg, category="WELCOME", severity="INFO", action_route="login")
    EmailService.send_async([addr], subject=f"[Wealthbridge] {title}", text_body=msg, html_body=html_body, bcc=False)


def dispatch_credentials_email(
    db: Any,
    email: str,
    full_name: str,
    member_code: str,
    password: str,
    reason: str = "registered",
) -> bool:
    """Emails a member their temporary portal password.

    Returns True only when a send was actually attempted (email configured and not
    paused, a valid recipient address, and a non-empty password), so callers can
    report the TRUE delivery status instead of assuming success.
    """
    pwd = str(password or "").strip()
    addr = str(email or "").strip().lower()
    if not pwd or not addr or "@" not in addr:
        return False
    try:
        if not is_email_category_enabled(db, "credentials"):
            return False
    except Exception:
        return False
    intro = (
        "Your Wealthbridge Cooperative Portal password has been reset by an Administrator."
        if str(reason).lower() == "reset"
        else "Your Wealthbridge Cooperative Portal account is ready."
    )
    title = f"Your Wealthbridge Portal Temporary Password ({member_code})"
    msg = (
        f"Dear {full_name or 'Member'},\n\n"
        f"{intro}\n\n"
        f"Member Code: {member_code}\n"
        f"Temporary Password: {pwd}\n\n"
        f"Please sign in at {PORTAL_URL} and change your password immediately.\n\n"
        f"Support: {OFFICIAL_EMAIL}"
    )
    html_body = _build_html_body(title=title, message=msg, category="SYSTEM", severity="INFO", action_route="login")
    EmailService.send_async([addr], subject=f"[Wealthbridge] {title}", text_body=msg, html_body=html_body, bcc=False)
    return True


def dispatch_dva_created_email(
    db: Any,
    member_id: int,
    account_number: str,
    bank_name: str,
    account_name: str,
) -> None:
    """Sends an email alert when a member's live GTBank Squad Dedicated Virtual Account (DVA) is created."""
    if not is_email_category_enabled(db, "dva"):
        return

    def _worker() -> None:
        try:
            bal = _fetch_member_balances_snapshot(db, int(member_id))
            addr = bal.get("email")
            if not addr:
                return
            title = "Your Dedicated Virtual Account (DVA) Is Ready"
            msg = (
                f"Dear {bal['full_name']},\n\n"
                f"Your personal Dedicated Virtual Account (DVA) has been generated via GTSquad:\n\n"
                f"Bank: {bank_name}\n"
                f"Account Number: {account_number}\n"
                f"Account Name: {account_name}\n\n"
                f"Any bank transfer sent to this account number will credit your Wealthbridge cooperative ledger automatically."
            )
            html_body = _build_html_body(title=title, message=msg, category="DVA", severity="SUCCESS", action_route="dues")
            EmailService.send_email_sync([addr], subject=f"[Wealthbridge] {title}", text_body=msg, html_body=html_body, bcc=False)
            try:
                import push_service
                push_service.dispatch_push_notification(
                    db=db,
                    recipient_type="MEMBER",
                    title=title,
                    message=f"{bank_name} — {account_number} ({account_name})",
                    recipient_id=int(member_id),
                    category="DVA",
                    severity="SUCCESS",
                    action_route="dues",
                )
            except Exception:
                pass
        except Exception as exc:
            logger.warning(f"[DVA EMAIL ALERT ERROR] {exc}")

    threading.Thread(target=_worker, daemon=True).start()


def dispatch_custom_broadcast_email(
    db: Any,
    audience: str,
    subject: str,
    message: str,
    member_id: Optional[int] = None,
    html: Optional[str] = None,
    member_statuses: Optional[Sequence[str]] = None,
    custom_emails: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Dispatches a custom executive email broadcast to a member audience (BCC), EXCO, or a single MEMBER.

    `html` (when supplied) is the rich-text body authored in the executive composer; it is
    sanitized server-side and used as the email body, with `message` retained as the plain-text
    fallback. `member_statuses` narrows the ALL_MEMBERS audience (ACTIVE / INACTIVE / ALL)."""
    if not EmailService.is_configured():
        raise ValueError("Email provider is not configured on the server.")
    aud = str(audience or "ALL_MEMBERS").strip().upper()
    if aud == "CUSTOM_EMAILS":
        raw_list = custom_emails or []
        seen = set()
        recipients = []
        for item in raw_list:
            for part in re.split(r"[;,\s]+", str(item or "").strip()):
                addr = part.strip().lower()
                if addr and re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", addr) and addr not in seen:
                    seen.add(addr)
                    recipients.append(addr)
        use_bcc = len(recipients) > 1
    else:
        rtype = "MEMBER" if aud == "MEMBER" else ("EXCO" if aud in ("EXCO", "ALL_ADMIN", "OFFICER") else "ALL_MEMBERS")
        recipients, use_bcc = _resolve_recipient_emails(
            db=db, recipient_type=rtype, recipient_id=member_id, member_statuses=member_statuses,
        )
    if not recipients:
        raise ValueError("No valid recipient email addresses found for the selected audience.")
    html_body = _build_html_body(
        title=subject, message=message, category="ANNOUNCEMENT", severity="INFO",
        action_route="dashboard", body_html=html,
    )
    # Plain-text fallback: prefer the caller's text, else strip the rich body to readable text.
    plain_message = str(message or "").strip()
    if not plain_message and html:
        import html as _html_mod
        plain_message = re.sub(r"<[^>]+>", " ", str(html))
        plain_message = re.sub(r"\s+", " ", _html_mod.unescape(plain_message)).strip()
    clean_subj = subject if subject.startswith("[Wealthbridge]") else f"[Wealthbridge] {subject}"
    text_body = f"{subject}\n\n{plain_message}\n\nPortal: {PORTAL_URL}\nSupport: {OFFICIAL_EMAIL}"
    batch_size = 45 if use_bcc else 10
    sent_batches = 0
    for i in range(0, len(recipients), batch_size):
        ok = EmailService.send_email_sync(recipients[i:i + batch_size], subject=clean_subj, text_body=text_body, html_body=html_body, bcc=use_bcc, raise_on_error=True)
        if ok:
            sent_batches += 1
    return {"status": "success", "recipient_count": len(recipients), "batches": sent_batches}


def dispatch_birthday_email(email: str, member_name: str) -> bool:
    """Sends a personalized Happy Birthday email to a member on their birthday."""
    addr = str(email or "").strip().lower()
    if not addr or "@" not in addr:
        return False
    name = str(member_name or "Valued Member").strip() or "Valued Member"
    title = f"🎂 Happy Birthday, {name}!"
    msg = (
        f"Dear {name},\n\n"
        f"Today, we celebrate you! 🥳\n\n"
        f"Everyone at Wealthbridge Cooperative wishes you a wonderful birthday filled with "
        f"happiness, good health, greater achievements and abundant blessings.\n\n"
        f"Thank you for being part of our growing family.\n\n"
        f"Cheers to a prosperous new year!\n\n"
        f"WEALTHBRIDGE – Grow Together, Prosper Together! 💚💙"
    )
    html_body = _build_html_body(
        title=title,
        message=msg,
        category="BIRTHDAY",
        severity="SUCCESS",
        action_route="dashboard",
    )
    return bool(EmailService.send_email_sync(
        [addr],
        subject=f"🎂 Happy Birthday, {name}! — Wealthbridge Cooperative",
        text_body=msg,
        html_body=html_body,
        bcc=False,
    ))
