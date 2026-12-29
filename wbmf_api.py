"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
RESTful API SERVICE & RBAC GATEWAY (wbmf_api.py)
-----------------------------------------------------------------------------
Built with FastAPI & MySQL Connector
Statutory Jurisdiction: Lagos State Cooperative Societies Law (Cap C15)
Official Secretariat Contact: wealthbridge.coopsociety@gmail.com
Interactive Swagger Docs: http://127.0.0.1:8088/docs
=============================================================================
"""

import os
import json
import secrets
import hashlib
import logging
import threading

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger('wealthbridge_api')
# Retained for legacy default-password detection only (see register_member). The
# member initial password is ALWAYS a strong random value minted by the DB layer.
DEFAULT_INITIAL_PASSWORD = os.getenv('SEED_INITIAL_PASSWORD')
import time
import shutil
import csv
import io
from threading import Lock
from typing import Optional, List, Dict, Any, Callable
from datetime import datetime, date, timezone
import requests
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Security, status, File, UploadFile, Body, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import FileResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from pydantic import BaseModel, Field
from wbmf_db import WealthbridgeDB
from advice_pdf_service import AdvicePdfService
from report_pdf_service import ReportPdfService
from report_portal_service import ReportPortalService
from id_card_pdf_service import IdCardPdfService
import gdrive_backup
import push_service

app = FastAPI(
    title="Wealthbridge Cooperative API & RBAC Gateway (WMC)",
    description="Official Backend API & Governance Portal for Wealthbridge Multipurpose Cooperative Society Limited",
    version="1.2.0",
    contact={
        "name": "Wealthbridge Secretariat",
        "email": "wealthbridge.coopsociety@gmail.com"
    }
)

# Robust CORS policy: strictly whitelist trusted production domains and localhost development ports
_configured_origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
_default_origins = [
    "http://localhost:8088",
    "http://127.0.0.1:8088",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "https://app.wealthbridge.ng",
    "https://wealthbridge.coop"
]
ALLOWED_ORIGINS = list(set(_default_origins + _configured_origins))

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if os.getenv("DB_ENGINE", "").strip().lower() == "firestore":
    from wbmf_firestore import WealthbridgeFirestoreDB
    db = WealthbridgeFirestoreDB()
else:
    db = WealthbridgeDB()


@app.exception_handler(StarletteHTTPException)
async def _sanitized_http_exception_handler(request: Request, exc: StarletteHTTPException):
    """Prevents 5xx responses from leaking internal exception details (stack traces,
    SQL, file paths) to clients. The full detail is logged server-side; 4xx details
    (user-facing validation messages) and 5xx exceptions explicitly marked as public
    (see `public_error`) are preserved unchanged."""
    detail = exc.detail
    if exc.status_code >= 500 and not getattr(exc, "_public_detail", False):
        logger.error("[API 5xx] %s %s -> %s", request.method, request.url.path, detail)
        detail = (
            f"An internal error occurred while processing your request (Error {exc.status_code}). "
            "Please try again or contact the Secretariat (wealthbridge.coopsociety@gmail.com)."
        )
    return JSONResponse(status_code=exc.status_code, content={"detail": detail}, headers=getattr(exc, "headers", None))


def public_error(status_code: int, detail: str) -> HTTPException:
    """Builds an HTTPException whose message is safe (and intended) to show the user.
    Unlike ordinary 5xx errors, it is NOT replaced by the generic sanitized message."""
    exc = HTTPException(status_code=status_code, detail=detail)
    exc._public_detail = True
    return exc


@app.on_event("startup")
def startup_event():
    try:
        db.ensure_super_admin_exists()
        logger.info("[STARTUP] Super admin verified OK.")
    except Exception as e:
        logger.warning(f"[STARTUP] Super admin verification notice: {e}")

    def _birthday_midnight_scheduler():
        import time as _time
        from datetime import datetime as _dt, timedelta as _td, timezone as _tz
        wat_tz = _tz(_td(hours=1))
        # Catch up on startup if today's midnight wishes haven't been sent yet
        try:
            if hasattr(db, "run_daily_birthday_wishes"):
                res = db.run_daily_birthday_wishes()
                if res.get("celebrants"):
                    logger.info(f"[BIRTHDAY SCHEDULER] Startup catch-up: {res}")
        except Exception as b_err:
            logger.warning(f"[BIRTHDAY SCHEDULER] Startup check skipped: {b_err}")
        while True:
            try:
                now_wat = _dt.now(wat_tz)
                next_midnight = (now_wat + _td(days=1)).replace(hour=0, minute=0, second=5, microsecond=0)
                sleep_secs = max(5.0, (next_midnight - now_wat).total_seconds())
                _time.sleep(sleep_secs)
                if hasattr(db, "run_daily_birthday_wishes"):
                    res = db.run_daily_birthday_wishes()
                    logger.info(f"[BIRTHDAY SCHEDULER] 12:00 AM WAT run: {res}")
            except Exception as b_err:
                logger.warning(f"[BIRTHDAY SCHEDULER] Loop error: {b_err}")
                _time.sleep(60.0)

    try:
        import threading as _threading
        _threading.Thread(target=_birthday_midnight_scheduler, daemon=True, name="birthday-midnight-scheduler").start()
    except Exception as e:
        logger.warning(f"[STARTUP] Birthday scheduler start skipped: {e}")

@app.get("/health")
def health_check(deep: bool = False):
    """
    Diagnostic endpoint — returns DB connectivity status.

    Safe to call without authentication. Used by the client connectivity
    heartbeat (every 30s per device) and by Render deployment health checks.

    By default this is a *liveness* probe that performs NO database read, so the
    frequent client polling cannot consume Firestore reads. Pass ?deep=true for a
    real read-readiness probe (ops / monitoring only).
    """
    import os
    db_engine = os.getenv("DB_ENGINE", "(not set)")
    if hasattr(db, "health_check"):
        try:
            probe = db.health_check(deep=deep)
        except TypeError:
            probe = db.health_check()
        return {**probe, "db_engine_env": "firestore", "is_postgres": False}
    db_url_set = bool(os.getenv("DATABASE_URL") or os.getenv("LOCAL_DB_URL"))
    try:
        conn = db.get_connection()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS cnt FROM admin_users")
        row = cur.fetchone()
        conn.close()
        admin_count = (row["cnt"] if isinstance(row, dict) else row[0]) if row else 0
        return {
            "status": "ok",
            "db_connected": True,
            "admin_users": admin_count,
            "db_url_env_set": db_url_set,
            "db_engine_env": db_engine,
            "is_postgres": db.is_postgres,
        }
    except Exception as e:
        logger.error(f"[HEALTH] DB check failed: {e}", exc_info=True)
        return {
            "status": "error",
            "db_connected": False,
            "error": str(e),
            "db_url_env_set": db_url_set,
            "db_engine_env": db_engine,
            "is_postgres": db.is_postgres,
        }

bearer_scheme = HTTPBearer(auto_error=False)
SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", "28800"))
MAX_LOGIN_ATTEMPTS = int(os.getenv("MAX_LOGIN_ATTEMPTS", "5"))
LOGIN_WINDOW_SECONDS = int(os.getenv("LOGIN_WINDOW_SECONDS", "900"))
_SESSIONS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wbmf_sessions.json")

def _load_sessions() -> Dict[str, Dict[str, Any]]:
    if os.path.exists(_SESSIONS_FILE):
        try:
            with open(_SESSIONS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                now = time.time()
                # Sessions are keyed by SHA-256 token hash (never the raw token).
                # Legacy entries keyed by raw tokens are dropped on load.
                return {
                    k: v for k, v in data.items()
                    if isinstance(k, str) and len(k) == 64 and v.get("expires_at", 0) > now
                }
        except Exception:
            return {}
    return {}

def _save_sessions() -> None:
    try:
        with open(_SESSIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(_sessions, f)
    except Exception:
        pass

_sessions: Dict[str, Dict[str, Any]] = _load_sessions()
_login_attempts: Dict[str, List[float]] = {}
_auth_lock = Lock()

# -----------------------------------------------------------------------------
# VERIFYME NG INTEGRATION (Bank List & NUBAN Account Name Resolution)
# -----------------------------------------------------------------------------
VERIFYME_API_KEY = os.getenv("VERIFYME_API_KEY", "")
VERIFYME_BASE_URL = os.getenv("VERIFYME_BASE_URL", "https://vapi.verifyme.ng/v1")
VERIFYME_TIMEOUT = 30


def _verifyme_headers() -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {VERIFYME_API_KEY}",
        "Accept": "application/json",
    }


def _fetch_verifyme_banks() -> List[Dict[str, Any]]:
    """
    Fetches the comprehensive list of Nigerian banks & microfinance banks
    from VerifyMe. Merges both the /banks and /bvn-nuban/banks endpoints
    to ensure commercial banks AND microfinance banks are included, then
    returns them sorted alphabetically by name.
    """
    if not VERIFYME_API_KEY or VERIFYME_API_KEY == "your_verifyme_api_key_here":
        try:
            return SquadService.get_banks()
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Payment gateway bank list is currently unavailable.",
            )

    merged: Dict[str, Dict[str, Any]] = {}

    # 1. Primary bank list (commercial banks & active institutions)
    try:
        resp = requests.get(
            f"{VERIFYME_BASE_URL}/banks",
            headers=_verifyme_headers(),
            timeout=VERIFYME_TIMEOUT,
        )
        if resp.status_code == 200:
            data = resp.json().get("data", [])
            for bank in data:
                code = str(bank.get("code", "")).strip()
                if not code:
                    continue
                merged[code] = {
                    "name": bank.get("name", ""),
                    "slug": bank.get("slug", ""),
                    "code": code,
                    "active": bank.get("active", True),
                    "type": "commercial",
                }
    except requests.RequestException as e:
        print(f"[VerifyMe] Warning: could not fetch /banks: {e}")

    # 2. NUBAN bank list (includes microfinance banks & other NUBAN-enabled institutions)
    try:
        resp = requests.get(
            f"{VERIFYME_BASE_URL}/bvn-nuban/banks",
            headers=_verifyme_headers(),
            timeout=VERIFYME_TIMEOUT,
        )
        if resp.status_code == 200:
            data = resp.json().get("data", [])
            for bank in data:
                code = str(bank.get("code", "")).strip()
                if not code:
                    continue
                name = bank.get("name", "")
                is_mfb = "microfinance" in name.lower() or "mfb" in name.lower()
                if code in merged:
                    # Keep existing but upgrade type detection
                    existing = merged[code]
                    if is_mfb:
                        existing["type"] = "microfinance"
                else:
                    merged[code] = {
                        "name": name,
                        "slug": "",
                        "code": code,
                        "active": True,
                        "type": "microfinance" if is_mfb else "other",
                    }
    except requests.RequestException as e:
        print(f"[VerifyMe] Warning: could not fetch /bvn-nuban/banks: {e}")

    banks_list = list(merged.values())
    banks_list.sort(key=lambda b: b["name"].lower())
    return banks_list


def _fetch_verifyme_account_name(bank_code: str, account_number: str) -> Dict[str, Any]:
    """
    Resolves the account holder name for a given NUBAN account number
    and bank code via VerifyMe's account details endpoint.
    """
    if not VERIFYME_API_KEY or VERIFYME_API_KEY == "your_verifyme_api_key_here":
        try:
            res = SquadService.resolve_account_number(account_number=account_number, bank_code=bank_code)
            return {
                "account_name": res.get("account_name", ""),
                "account_number": account_number,
                "firstname": "",
                "lastname": "",
                "middlename": "",
                "bank_code": bank_code,
            }
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    bank_code = str(bank_code).strip()
    account_number = str(account_number).strip()

    if not bank_code or not account_number:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Both bank_code and account_number are required.",
        )

    if len(account_number) != 10 or not account_number.isdigit():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account number must be exactly 10 digits.",
        )

    try:
        resp = requests.get(
            f"{VERIFYME_BASE_URL}/banks/{bank_code}/accounts/{account_number}",
            headers=_verifyme_headers(),
            timeout=VERIFYME_TIMEOUT,
        )
        if resp.status_code == 200:
            data = resp.json().get("data", {})
            return {
                "account_name": data.get("accountName", ""),
                "account_number": data.get("accountNumber", account_number),
                "firstname": data.get("firstname", ""),
                "lastname": data.get("lastname", ""),
                "middlename": data.get("middlename", ""),
                "bank_code": bank_code,
            }
        elif resp.status_code == 404:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Account not found for the provided bank and account number.",
            )
        elif resp.status_code == 401:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="VerifyMe API authentication failed. Check your API key.",
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"VerifyMe service error: {resp.status_code} - {resp.text[:200]}",
            )
    except HTTPException:
        raise
    except requests.RequestException as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Could not reach VerifyMe service: {str(e)[:200]}",
        )


def _client_key(request: Request, identifier: str = "") -> str:
    host = request.client.host if request.client else "unknown"
    return f"{host}:{identifier.strip().lower()}"


_RATE_LIMIT_COLLECTION = "login_attempts"


def _load_persisted_attempts(key: str, now: float) -> List[float]:
    """Loads recent failed-login timestamps for ``key`` from Firestore.

    Persisting attempts makes the throttle survive process restarts and applies
    across multiple instances. Failures degrade to in-memory-only throttling
    rather than locking every user out if the datastore is momentarily down.
    """
    fs = getattr(db, "fs", None)
    if not fs:
        return []
    try:
        doc = fs.get_doc(_RATE_LIMIT_COLLECTION, _token_hash(key)) or {}
        stamps = doc.get("attempts", []) or []
        return [float(s) for s in stamps if now - float(s) < LOGIN_WINDOW_SECONDS]
    except Exception:
        return []


def _persist_attempts(key: str, attempts: List[float]) -> None:
    fs = getattr(db, "fs", None)
    if not fs:
        return
    try:
        fs.set_doc(_RATE_LIMIT_COLLECTION, _token_hash(key), {
            "attempts": [float(s) for s in attempts],
            "updated_at": time.time(),
        })
    except Exception:
        pass


def _clear_login_attempts(request: Request, identifier: str) -> None:
    """Clears throttling state for a key after a successful sign-in."""
    key = _client_key(request, identifier)
    with _auth_lock:
        _login_attempts.pop(key, None)
    fs = getattr(db, "fs", None)
    if fs and hasattr(fs, "delete_doc"):
        try:
            fs.delete_doc(_RATE_LIMIT_COLLECTION, _token_hash(key))
        except Exception:
            pass


def _enforce_login_rate_limit(request: Request, identifier: str) -> None:
    key = _client_key(request, identifier)
    now = time.time()
    with _auth_lock:
        attempts = [stamp for stamp in _login_attempts.get(key, []) if now - stamp < LOGIN_WINDOW_SECONDS]
        _login_attempts[key] = attempts
    # Also honour attempts recorded by other instances / previous runs.
    persisted = _load_persisted_attempts(key, now)
    if max(len(attempts), len(persisted)) >= MAX_LOGIN_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many sign-in attempts. Please wait before trying again.",
        )


def _record_failed_login(request: Request, identifier: str) -> None:
    key = _client_key(request, identifier)
    now = time.time()
    with _auth_lock:
        attempts = [stamp for stamp in _login_attempts.get(key, []) if now - stamp < LOGIN_WINDOW_SECONDS]
        attempts.append(now)
        _login_attempts[key] = attempts
    _persist_attempts(key, attempts)


def _enforce_register_rate_limit(request: Request) -> None:
    """Sliding-window IP rate limit on public /api/register (max 5 per 15 min)."""
    ip = _extract_client_ip(request)
    key = f"reg|{ip}"
    now = time.time()
    with _auth_lock:
        attempts = [s for s in _login_attempts.get(key, []) if now - s < LOGIN_WINDOW_SECONDS]
        if len(attempts) >= MAX_LOGIN_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many registration attempts from this network. Please wait 15 minutes and try again.",
            )
        attempts.append(now)
        _login_attempts[key] = attempts


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


_EPHEMERAL_SESSION_SECRET = secrets.token_hex(32)


def _session_signing_key() -> bytes:
    """Returns the HMAC key used to sign session tokens.

    The key is derived ONLY from an explicit operator-provided secret
    (SESSION_SECRET or SECRET_KEY). If none is configured, a random per-process
    key is used so that tokens can never be forged from a known/default value.
    Sessions signed with the ephemeral key are invalidated on restart.
    """
    secret = os.getenv("SESSION_SECRET") or os.getenv("SECRET_KEY")
    if not secret:
        logger.warning(
            "[AUTH] SESSION_SECRET is not set. Using an ephemeral signing key; "
            "all sessions will be invalidated on restart. Set SESSION_SECRET in production."
        )
        secret = _EPHEMERAL_SESSION_SECRET
    return hashlib.sha256(str(secret).encode("utf-8")).digest()


def _sign_session_token(member_id: Any, expires_at: float, member_only: bool = False) -> str:
    import base64
    import hmac
    payload = {"m": member_id, "e": int(expires_at), "n": secrets.token_hex(8)}
    if member_only:
        # "mo" pins the session to the Member portal. Email sign-in always sets
        # this so a dual-role officer's email login opens the Member dashboard.
        payload["mo"] = 1
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(body).decode("ascii").rstrip("=")
    sig = hmac.new(_session_signing_key(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def _verify_signed_session_token(token: str, now: float) -> Optional[Dict[str, Any]]:
    import base64
    import hmac
    if "." not in token:
        return None
    try:
        b64, sig = token.split(".", 1)
        expected = hmac.new(_session_signing_key(), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        pad = "=" * (-len(b64) % 4)
        data = json.loads(base64.urlsafe_b64decode(b64 + pad).decode("utf-8"))
        exp = float(data.get("e", 0))
        if exp <= now:
            return None
        return {"member_id": data["m"], "expires_at": exp, "member_only": bool(data.get("mo"))}
    except Exception:
        return None


_DOWNLOAD_TOKEN_TTL_SECONDS = int(os.getenv("DOWNLOAD_TOKEN_TTL_SECONDS", "120"))


def _sign_download_token(member_id: Any) -> str:
    """Creates a short-lived, single-purpose token for URL-based file downloads.

    A distinct signing purpose (``dl.`` prefix + ``p:"dl"`` claim) guarantees a
    download token can never be replayed as a session token, and the short TTL
    limits exposure when the token appears in a URL (browser history, server
    logs, Referer headers).
    """
    import base64
    import hmac
    expires_at = time.time() + _DOWNLOAD_TOKEN_TTL_SECONDS
    payload = json.dumps({"m": member_id, "e": int(expires_at), "p": "dl"}, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    sig = hmac.new(_session_signing_key(), ("dl." + b64).encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def _verify_download_token(token: str, now: float) -> Optional[Dict[str, Any]]:
    import base64
    import hmac
    if not token or "." not in token:
        return None
    try:
        b64, sig = token.split(".", 1)
        expected = hmac.new(_session_signing_key(), ("dl." + b64).encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        pad = "=" * (-len(b64) % 4)
        data = json.loads(base64.urlsafe_b64decode(b64 + pad).decode("utf-8"))
        if data.get("p") != "dl":
            return None
        exp = float(data.get("e", 0))
        if exp <= now:
            return None
        return {"member_id": data["m"], "expires_at": exp}
    except Exception:
        return None


def _force_member_only(user: Dict[str, Any]) -> Dict[str, Any]:
    """Downgrades an authenticated context to the Member portal.

    Applied when a member signs in with their email address: email sign-in is
    always a member sign-in, so an officer whose *member record* also carries an
    executive role still lands on the Member dashboard. The Executive Console is
    reached only through a dedicated executive account (username sign-in) or the
    explicit "switch to member" portal toggle.
    """
    user = dict(user)
    user["is_executive"] = False
    user["is_admin_only"] = False
    user["primary_role"] = "MEMBER"
    user["roles"] = ["MEMBER"]
    user["authorized_desks"] = []
    user["executive_portfolio"] = None
    try:
        from wbmf_db import ROLE_PERMISSIONS
        user["permissions"] = sorted(ROLE_PERMISSIONS.get("MEMBER", []))
    except Exception:
        user["permissions"] = []
    return user


def _resolve_download_user(request: Request, token: Optional[str] = None) -> Dict[str, Any]:
    """Authenticates a download request.

    Accepts a session token ONLY via the ``Authorization: Bearer`` header. The
    ``?token=`` query parameter is reserved for a short-lived download token and
    will NEVER accept a long-lived session token, so session credentials can no
    longer leak through URLs.
    """
    auth_hdr = request.headers.get("authorization", "")
    if auth_hdr.lower().startswith("bearer "):
        with _auth_lock:
            session = _sessions.get(_token_hash(auth_hdr[7:].strip()))
            if not session or session["expires_at"] <= time.time():
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Your session has expired. Please sign in again.")
    elif token:
        session = _verify_download_token(token.strip(), time.time())
        if not session:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="This download link is invalid or has expired. Please retry the download.")
    else:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication is required.")

    user = db.get_member_authorization_context(session["member_id"])
    if not user or user["membership_status"] not in ("ACTIVE", "SYSTEM_ADMINISTRATOR", "PENDING_KYC"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is not active.")
    if session.get("member_only") and not user.get("is_admin_only"):
        user = _force_member_only(user)
    return user


def _create_session(member_id: Any, member_only: bool = False) -> str:
    expires_at = time.time() + SESSION_TTL_SECONDS
    token = _sign_session_token(member_id, expires_at, member_only=member_only)
    with _auth_lock:
        _sessions[_token_hash(token)] = {"member_id": member_id, "expires_at": expires_at, "member_only": bool(member_only)}
        _save_sessions()
    if hasattr(db, "fs"):
        try:
            db.fs.set_doc("auth_sessions", _token_hash(token), {
                "member_id": member_id,
                "expires_at": float(expires_at),
                "member_only": bool(member_only),
            })
        except Exception:
            pass
    return token


def _revoke_sessions_for(target_id: Any, keep_token: Optional[str] = None) -> int:
    """Revokes every active session belonging to a member/admin identity.

    Covers BOTH session stores:
      * the in-memory / ``wbmf_sessions.json`` cache (all DB engines), and
      * the Firestore ``auth_sessions`` collection.

    ``target_id`` may be an int member id or an admin string (e.g. ``admin-2``).
    ``keep_token`` optionally preserves a single session (e.g. the caller's own
    token when they are rotating their password and must stay signed in).
    Returns the number of in-memory sessions revoked.
    """
    revoked = 0
    keep_hash = _token_hash(keep_token) if keep_token else None
    with _auth_lock:
        tokens_to_remove = [
            k for k, v in _sessions.items()
            if str(v.get("member_id")) == str(target_id) and k != keep_hash
        ]
        for t in tokens_to_remove:
            _sessions.pop(t, None)
            revoked += 1
        if tokens_to_remove:
            _save_sessions()

    if hasattr(db, "fs"):
        try:
            for doc in db.fs.query_eq("auth_sessions", "member_id", target_id):
                doc_id = doc.get("_doc_id")
                if not doc_id or doc_id == keep_hash:
                    continue
                db.fs.set_doc("auth_sessions", doc_id, {"expires_at": 0.0})
        except Exception:
            pass
    return revoked


# -----------------------------------------------------------------------------
# DEVICE TOKENS (biometric "sign in without password" — server-side model)
# -----------------------------------------------------------------------------
# A device token is an opaque 256-bit random secret minted ONLY after a full
# password login. Like session tokens, only its SHA-256 hash is persisted
# server-side; the raw value is handed to the device exactly once and sealed in
# the Android Keystore. The biometric/PIN check happens on-device; the server
# independently enforces that the token is unexpired and still enabled.
_DEVICE_TOKENS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wbmf_device_tokens.json")
DEVICE_TOKEN_TTL_SECONDS = int(os.getenv("DEVICE_TOKEN_TTL_SECONDS", str(90 * 24 * 3600)))


def _load_device_tokens() -> Dict[str, Dict[str, Any]]:
    if os.path.exists(_DEVICE_TOKENS_FILE):
        try:
            with open(_DEVICE_TOKENS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            now = time.time()
            # Keyed by SHA-256 of the raw token; raw tokens are never stored.
            return {k: v for k, v in data.items() if isinstance(k, str) and v.get("expires_at", 0) > now}
        except Exception:
            return {}
    return {}


def _save_device_tokens() -> None:
    try:
        with open(_DEVICE_TOKENS_FILE, "w", encoding="utf-8") as f:
            json.dump(_device_tokens, f)
    except Exception:
        pass


_device_tokens: Dict[str, Dict[str, Any]] = _load_device_tokens()


# ── Device-token revocation tombstones ────────────────────────────────────────
# When a device token is revoked (password change / admin reset) the raw token
# still sits inside the member's phone. Recording *why* it was revoked lets the
# app show a precise message ("Password change detected…") instead of a generic
# session-expiry prompt, and forces a fresh password sign-in.
_DEVICE_REVOCATIONS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wbmf_device_revocations.json")
_DEVICE_REVOCATION_TTL_SECONDS = int(os.getenv("DEVICE_REVOCATION_TTL_SECONDS", str(30 * 24 * 3600)))


def _load_device_revocations() -> Dict[str, Dict[str, Any]]:
    if os.path.exists(_DEVICE_REVOCATIONS_FILE):
        try:
            with open(_DEVICE_REVOCATIONS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            now = time.time()
            return {k: v for k, v in data.items() if isinstance(k, str) and v.get("expires_at", 0) > now}
        except Exception:
            return {}
    return {}


def _save_device_revocations() -> None:
    try:
        with open(_DEVICE_REVOCATIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(_device_revocations, f)
    except Exception:
        pass


_device_revocations: Dict[str, Dict[str, Any]] = _load_device_revocations()


def _record_device_revocation(key: str, member_id: Any, reason: str) -> None:
    now = time.time()
    _device_revocations[key] = {
        "member_id": member_id,
        "reason": reason,
        "revoked_at": now,
        "expires_at": now + _DEVICE_REVOCATION_TTL_SECONDS,
    }


def _device_token_revocation_reason(token: str) -> Optional[str]:
    """Returns why a previously-known device token was revoked, or None."""
    if not token:
        return None
    key = _token_hash(token)
    with _auth_lock:
        rec = _device_revocations.get(key)
        if not rec:
            _device_revocations.update(_load_device_revocations())
            rec = _device_revocations.get(key)
    if rec and float(rec.get("expires_at") or 0) > time.time():
        return rec.get("reason")
    return None


def _issue_device_token(member_id: Any, device_name: str = "") -> str:
    """Mints a device token for an identity and returns the RAW value (once).

    Only the hash is stored, so a datastore leak cannot yield a usable token.
    """
    token = secrets.token_urlsafe(32)
    record = {
        "member_id": member_id,
        "device_name": (device_name or "Mobile device").strip()[:120],
        "created_at": time.time(),
        "last_used_at": None,
        "expires_at": time.time() + DEVICE_TOKEN_TTL_SECONDS,
    }
    key = _token_hash(token)
    with _auth_lock:
        _device_tokens[key] = record
        _save_device_tokens()
    if hasattr(db, "fs"):
        try:
            db.fs.set_doc("device_tokens", key, record)
        except Exception:
            pass
    return token


def _verify_device_token(token: str) -> Optional[Dict[str, Any]]:
    """Resolves a raw device token to its stored record, or None if invalid/expired."""
    if not token:
        return None
    key = _token_hash(token)
    now = time.time()
    with _auth_lock:
        record = _device_tokens.get(key)
        if not record:
            _device_tokens.update(_load_device_tokens())
            record = _device_tokens.get(key)
    if not record and hasattr(db, "fs"):
        try:
            fs_rec = db.fs.get_doc("device_tokens", key)
            if fs_rec:
                fs_rec.pop("_doc_id", None)
                record = fs_rec
        except Exception:
            pass
    if not record or float(record.get("expires_at") or 0) <= now:
        return None
    record = dict(record)
    record["last_used_at"] = now
    with _auth_lock:
        _device_tokens[key] = record
        _save_device_tokens()
    if hasattr(db, "fs"):
        try:
            db.fs.set_doc("device_tokens", key, {"last_used_at": now})
        except Exception:
            pass
    return record


def _revoke_device_tokens_for(target_id: Any, keep_token: Optional[str] = None, reason: str = "REVOKED") -> int:
    """Deletes every device token for an identity (in-memory + Firestore).

    Called whenever a password is rotated/reset so an old or stolen device can no
    longer mint sessions. ``keep_token`` may preserve the enrolling device. The
    ``reason`` (e.g. ``PASSWORD_CHANGED``) is recorded as a short-lived tombstone
    so the device can be told *why* its quick sign-in stopped working.
    """
    removed = 0
    keep_hash = _token_hash(keep_token) if keep_token else None
    revoked_keys = []
    with _auth_lock:
        keys = [
            k for k, v in _device_tokens.items()
            if str(v.get("member_id")) == str(target_id) and k != keep_hash
        ]
        for k in keys:
            _device_tokens.pop(k, None)
            removed += 1
            revoked_keys.append(k)
        if keys:
            _save_device_tokens()
        for k in revoked_keys:
            _record_device_revocation(k, target_id, reason)
        if revoked_keys:
            _save_device_revocations()
    if hasattr(db, "fs"):
        try:
            for doc in db.fs.query_eq("device_tokens", "member_id", target_id):
                doc_id = doc.get("_doc_id")
                if not doc_id or doc_id == keep_hash:
                    continue
                db.fs.delete_doc("device_tokens", doc_id)
                _record_device_revocation(doc_id, target_id, reason)
            _save_device_revocations()
        except Exception:
            pass
    return removed


def _user_is_member(user: Dict[str, Any], member_id: Any) -> bool:
    """Safely checks if the authenticated user IS the cooperator member.
    Handles string admin IDs like 'admin-2' — admins are never the cooperator themselves.
    """
    user_id = user.get("id", "")
    if isinstance(user_id, str) and user_id.startswith("admin-"):
        return False  # Admin/executive accounts are never the cooperator themselves
    try:
        return int(user_id) == int(member_id)
    except (ValueError, TypeError):
        return str(user_id) == str(member_id)


def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Security(bearer_scheme)) -> Dict[str, Any]:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication is required.")

    now = time.time()
    token_key = _token_hash(credentials.credentials)
    with _auth_lock:
        session = _sessions.get(token_key)
        if not session:
            _sessions.update(_load_sessions())
            session = _sessions.get(token_key)
    if not session:
        signed_sess = _verify_signed_session_token(credentials.credentials, now)
        if signed_sess:
            revoked = False
            if hasattr(db, "fs"):
                try:
                    fs_sess = db.fs.get_doc("auth_sessions", token_key)
                    if fs_sess is not None and float(fs_sess.get("expires_at") or 0) <= now:
                        revoked = True
                except Exception:
                    pass
            if not revoked:
                session = signed_sess
                with _auth_lock:
                    _sessions[token_key] = session
        elif hasattr(db, "fs"):
            try:
                fs_sess = db.fs.get_doc("auth_sessions", token_key)
                if fs_sess and float(fs_sess.get("expires_at") or 0) > now:
                    session = {
                        "member_id": fs_sess["member_id"],
                        "expires_at": float(fs_sess["expires_at"]),
                        "member_only": bool(fs_sess.get("member_only", False)),
                    }
                    with _auth_lock:
                        _sessions[token_key] = session
            except Exception:
                pass
    with _auth_lock:
        if not session or session["expires_at"] <= now:
            _sessions.pop(token_key, None)
            _save_sessions()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Your session has expired. Please sign in again.")

        # In-memory session user cache (60-second TTL) to eliminate redundant transatlantic database queries
        cached_user = session.get("cached_user")
        cached_at = session.get("user_cached_at", 0)
        if cached_user and (now - cached_at < 60):
            return cached_user

    user = db.get_member_authorization_context(session["member_id"])
    if not user or user["membership_status"] not in ("ACTIVE", "SYSTEM_ADMINISTRATOR", "PENDING_KYC"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is not active.")
    if session.get("member_only") and not user.get("is_admin_only"):
        user = _force_member_only(user)

    with _auth_lock:
        session["cached_user"] = user
        session["user_cached_at"] = time.time()

    return user


def require_permission(permission: str) -> Callable:
    def dependency(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        user_roles = set(user.get("roles", []))
        if user.get("primary_role"):
            user_roles.add(user["primary_role"])
        if "SUPER_ADMIN" in user_roles or "PRESIDENT" in user_roles or user.get("is_super_admin"):
            return user
        if permission not in user.get("permissions", []):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You are not authorized for this action.")
        return user
    return dependency

# -----------------------------------------------------------------------------
# PYDANTIC SCHEMAS
# -----------------------------------------------------------------------------
class LoginRequest(BaseModel):
    identifier: str = Field(..., description="Member Code (e.g. WMC-2026-001), Registered Email, or Phone")
    password: str = Field(..., description="Access Password")

class LogoutRequest(BaseModel):
    reason: Optional[str] = Field("MANUAL", description="Sign-out reason: 'MANUAL' or 'INACTIVITY'")

class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., description="Current Password")
    new_password: str = Field(..., min_length=8, description="New Secure Password (Min 8 chars)")

class DeviceTokenRequest(BaseModel):
    device_name: Optional[str] = Field(default="Mobile device", description="Human-readable device label (e.g. 'Tecno Spark 10')")

class DeviceLoginRequest(BaseModel):
    device_token: str = Field(..., description="Device token previously issued to this device")

class RegistrationRequest(BaseModel):
    first_name: str = Field(..., min_length=2, description="First Name")
    last_name: str = Field(..., min_length=2, description="Last Name")
    other_names: Optional[str] = Field(default=None, description="Other Names / Middle Name")
    email: str = Field(..., min_length=5, description="Official or Personal Email Address")
    password: Optional[str] = Field(default=None, description="Account Password (optional; a secure initial password is issued if omitted)")
    phone: str = Field(..., min_length=7, description="Active WhatsApp / Phone Number")
    gender: Optional[str] = Field(default="MALE", description="Gender (MALE or FEMALE)")
    residential_address: str = Field(..., min_length=2, description="Residential Address in Lagos State")
    employment_status: Optional[str] = Field(default="SALARY_EARNER", description="Employment Status")
    contribution_tier: Optional[str] = Field(default="STANDARD", description="Contribution Tier (STANDARD, PLUS, PREMIUM)")
    identification_type: Optional[str] = Field(default="NIN", description="Identification Document Type")
    identification_number: Optional[str] = Field(default=None, description="NIN or ID Number")
    preferred_monthly_savings: Optional[float] = Field(default=None, ge=0, description="Optional voluntary preferred monthly savings in NGN")
    sponsor_phone: Optional[str] = Field(default=None, description="Optional phone number of sponsoring/referring member")

class UpdatePreferredSavingsRequest(BaseModel):
    preferred_monthly_savings: Optional[float] = Field(default=None, ge=0, description="Voluntary preferred monthly savings in NGN (null or 0 resets to tier baseline)")

class ContributionRequest(BaseModel):
    total_amount: float = Field(..., ge=10000.0, description="Monthly remittance amount (Min NGN 10,000)")
    payment_method: str = Field(default="POLARIS_BANK_TRANSFER", description="Payment channel")
    channel_reference: str = Field(..., description="Bank transaction ref / teller number")
    payment_date: Optional[str] = Field(default=None, description="Date of payment / transfer (YYYY-MM-DD)")

class OnboardingRequest(BaseModel):
    member_id: int = Field(..., description="Target Member ID in PENDING_KYC")
    payment_method: str = Field(default="POLARIS_BANK_TRANSFER")
    channel_reference: str = Field(..., description="Bank payment reference")
    pay_shares_upfront: bool = Field(default=True, description="Pay N5,000 minimum shares upfront")
    first_month_contribution: float = Field(default=10000.0, description="Optional Month 1 contribution")

class ApproveMemberRequest(BaseModel):
    member_id: int = Field(..., description="Member ID to approve")
    chairman_override: Optional[bool] = Field(default=False, description="Emergency override for Gate 3 (Registration Fee)")

class RejectMemberRequest(BaseModel):
    member_id: int = Field(..., description="Member ID to reject/suspend")
    reason: str = Field(..., description="Statutory or documentation reason for rejection")

class IssueFineRequest(BaseModel):
    member_id: int = Field(..., description="Member ID being fined")
    infraction_type: str = Field(..., description="Infraction code (e.g. LATE_MONTHLY_REMITTANCE)")
    fine_amount: float = Field(..., gt=0, description="Fine amount in NGN")
    reason: str = Field(..., description="Factual explanation and bye-law reference")

class NextOfKinSchema(BaseModel):
    full_name: str = Field(..., description="Full Name of Beneficiary")
    relationship: str = Field(default="SPOUSE", description="Relationship (e.g. SPOUSE, CHILD, PARENT, SIBLING)")
    phone: str = Field(..., description="Contact phone number")
    email: Optional[str] = Field(default=None, description="Email address")
    residential_address: str = Field(..., description="Residential address")
    allocation_percentage: float = Field(default=100.0, description="Inheritance/Benefit allocation percentage")

class ProfileUpdateRequest(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    other_names: Optional[str] = None
    gender: Optional[str] = None
    marital_status: Optional[str] = None
    date_of_birth: Optional[str] = None
    employment_status: Optional[str] = None
    employer_or_business_name: Optional[str] = None
    occupation: Optional[str] = None
    monthly_income_verified: Optional[float] = None
    identification_type: Optional[str] = None
    identification_number: Optional[str] = None
    national_id_nin: Optional[str] = None
    passport_photo: Optional[str] = None
    bank_name: Optional[str] = None
    bank_account_number: Optional[str] = None
    bank_account_name: Optional[str] = None
    bvn: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    phone_number: Optional[str] = None
    residential_address: Optional[str] = None
    next_of_kin: Optional[NextOfKinSchema] = None
    next_of_kin_name: Optional[str] = None
    next_of_kin_relationship: Optional[str] = None
    next_of_kin_phone: Optional[str] = None
    next_of_kin_address: Optional[str] = None
    nominee_same_as_nok: Optional[bool] = None
    nominees: Optional[List[Dict[str, Any]]] = None
    sponsor_phone: Optional[str] = None

class ApproveContactChangeRequest(BaseModel):
    member_id: int = Field(..., description="Member ID")

class RejectContactChangeRequest(BaseModel):
    member_id: int = Field(..., description="Member ID")
    reason: str = Field(default="Failed verification", description="Rejection reason")

class AdminCreateMemberRequest(BaseModel):
    first_name: str = Field(..., min_length=2, description="First Name")
    last_name: str = Field(..., min_length=2, description="Last Name")
    other_names: Optional[str] = Field(default=None, description="Middle / Other Names")
    email: str = Field(..., min_length=5, description="Email Address")
    phone: str = Field(..., min_length=9, description="Phone Number")
    gender: Optional[str] = Field(default="MALE", description="Gender")
    marital_status: Optional[str] = Field(default="SINGLE", description="Marital Status")
    residential_address: Optional[str] = Field(default="Lagos State, Nigeria", description="Residential Address")
    employment_status: Optional[str] = Field(default="SALARY_EARNER", description="Employment Status")
    employer_or_business_name: Optional[str] = Field(default=None, description="Employer or Business Name")
    contribution_tier: Optional[str] = Field(default="STANDARD", description="Contribution Tier")
    status: Optional[str] = Field(default="ACTIVE", description="Membership Status")
    identification_type: Optional[str] = Field(default="NIN", description="Identification Type")
    identification_number: Optional[str] = Field(default=None, description="NIN Number")
    bank_name: Optional[str] = Field(default=None, description="Bank Name")
    bank_account_number: Optional[str] = Field(default=None, description="Bank Account Number")
    bank_account_name: Optional[str] = Field(default=None, description="Bank Account Name")
    bvn: Optional[str] = Field(default=None, description="Bank Verification Number")
    nok_name: Optional[str] = Field(default=None, description="Next of Kin Full Name")
    nok_relationship: Optional[str] = Field(default=None, description="Next of Kin Relationship")
    nok_phone: Optional[str] = Field(default=None, description="Next of Kin Phone")
    nok_address: Optional[str] = Field(default=None, description="Next of Kin Residential Address")

class AdminUpdateBiodataRequest(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    other_names: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    gender: Optional[str] = None
    marital_status: Optional[str] = None
    residential_address: Optional[str] = None
    employment_status: Optional[str] = None
    employer_or_business_name: Optional[str] = None
    contribution_tier: Optional[str] = None
    status: Optional[str] = None
    identification_type: Optional[str] = None
    identification_number: Optional[str] = None
    bank_name: Optional[str] = None
    bank_account_number: Optional[str] = None
    bank_account_name: Optional[str] = None
    bvn: Optional[str] = None
    nok_name: Optional[str] = None
    nok_relationship: Optional[str] = None
    nok_phone: Optional[str] = None
    nok_address: Optional[str] = None

class CreateTargetSavingsRequest(BaseModel):
    target_type: str = Field(..., description="Target category: BIRTHDAY, CHRISTMAS, ILEYA, BUILDING, PILGRIMAGE, EDUCATION, OTHERS")
    title: Optional[str] = Field(default="", description="Descriptive label for the target savings ledger")
    target_amount: float = Field(..., gt=0, description="Financial goal target amount in NGN")
    maturity_date: str = Field(..., description="Proposed maturity date (YYYY-MM-DD)")
    initial_deposit: Optional[float] = Field(default=0.0, ge=0, description="Initial deposit top-up amount")
    auto_save_amount: Optional[float] = Field(default=0.0, ge=0, description="Optional monthly recurring allocation")
    payment_method: Optional[str] = Field(default="POLARIS_BANK_TRANSFER", description="Payment channel")

class DepositTargetSavingsRequest(BaseModel):
    amount: float = Field(..., gt=0, description="Amount to deposit into target ledger")
    payment_method: Optional[str] = Field(default="POLARIS_BANK_TRANSFER", description="Payment method")
    channel_reference: Optional[str] = Field(default=None, description="Bank / gateway reference")
    narration: Optional[str] = Field(default=None, description="Custom deposit narration")

class BreakTargetSavingsRequest(BaseModel):
    destination: str = "SAVINGS"
    bank_name: Optional[str] = None
    account_number: Optional[str] = None
    account_name: Optional[str] = None


class WithdrawTargetSavingsRequest(BaseModel):
    amount: float = Field(..., gt=0, description="Amount to withdraw upon maturity")
    bank_name: Optional[str] = Field(default=None, description="Destination commercial bank name")
    account_number: Optional[str] = Field(default=None, description="Destination 10-digit account number")
    account_name: Optional[str] = Field(default=None, description="Destination account holder name")


class CreateGroupTargetSavingsRequest(BaseModel):
    title: str = Field(..., min_length=2, description="Group target savings title")
    target_type: str = Field(default="OTHERS", description="Goal category")
    target_amount: float = Field(..., gt=0, description="Total group target amount in NGN")
    maturity_date: str = Field(..., description="Maturity date YYYY-MM-DD")
    invitee_member_ids: List[int] = Field(default_factory=list, description="Co-members to invite")
    suggested_monthly_amount: Optional[float] = Field(default=0.0, ge=0)
    include_in_advice: bool = Field(default=False)
    payout_mode: str = Field(default="INDIVIDUAL_PRO_RATA", description="INDIVIDUAL_PRO_RATA or DESIGNATED_BENEFICIARY")
    beneficiary_details: Optional[Dict[str, Any]] = Field(default=None)
    is_open_to_coop: bool = Field(default=False)
    description: Optional[str] = Field(default="")


class GroupTargetInviteRequest(BaseModel):
    invitee_member_ids: List[int] = Field(..., min_items=1)


class GroupTargetRespondRequest(BaseModel):
    accept: bool = Field(...)


class GroupTargetJoinRequest(BaseModel):
    invite_code: Optional[str] = Field(default=None)


class GroupTargetAdminReviewRequest(BaseModel):
    approve: bool = Field(...)
    reason: Optional[str] = Field(default="")


class GroupTargetPayoutRequest(BaseModel):
    destination: str = Field(default="SAVINGS")

class InitializePaymentRequest(BaseModel):
    amount: float = Field(..., gt=0, description="Amount in Naira")
    purpose: str = Field(default="SAVINGS", description="Payment purpose: SAVINGS, TARGET_SAVINGS, SHARE_CAPITAL, LOAN_REPAYMENT")
    target_id: Optional[int] = Field(default=None, description="Target savings ID if purpose is TARGET_SAVINGS")
    callback_url: Optional[str] = Field(default=None, description="Redirect URL after payment")

class SquadDirectCardChargeRequest(BaseModel):
    amount: float = Field(..., gt=0, description="Amount in Naira")
    card: Dict[str, Any] = Field(..., description="Card details: number, cvv, expiry_month, expiry_year")
    customer: Dict[str, Any] = Field(..., description="Customer details: name, email")
    transaction_reference: Optional[str] = None
    pass_charge: bool = False
    webhook_url: Optional[str] = None
    redirect_url: Optional[str] = None

class SquadDirectAuthorizeRequest(BaseModel):
    transaction_reference: str = Field(..., description="Transaction reference from step 1")
    pin: Optional[str] = None
    otp: Optional[str] = None

class SquadDirectBankDebitRequest(BaseModel):
    amount: float = Field(..., gt=0, description="Amount in Naira")
    account_or_phoneno: str = Field(..., description="10-digit NUBAN or GTBank phone number")
    customer_name: str
    customer_email: str
    transaction_reference: Optional[str] = None
    pass_charge: bool = False
    webhook_url: Optional[str] = None

class SquadValidateBankPaymentRequest(BaseModel):
    transaction_reference: str
    otp_token: str

class SquadDirectUssdRequest(BaseModel):
    amount: float = Field(..., gt=0, description="Amount in Naira")
    bank_code: str = Field(..., description="Bank USSD shortcode, e.g. 058 for GTBank, 011 for FirstBank")
    customer_email: str
    transaction_reference: Optional[str] = None

# ── Bill Payments / Utilities vending ────────────────────────────────────────
class VendingLookupRequest(BaseModel):
    service: str = Field(..., description="AIRTIME | DATA | ELECTRICITY | CABLE")
    provider: Optional[str] = Field(default=None, description="Disco (electricity) or cable provider code")
    customer_identifier: str = Field(..., description="Meter / smartcard / phone number")
    meter_type: Optional[str] = Field(default=None, description="prepaid | postpaid (electricity only)")

class VendingPurchaseRequest(BaseModel):
    service: str = Field(..., description="AIRTIME | DATA | ELECTRICITY | CABLE")
    provider: Optional[str] = Field(default=None, description="Disco (electricity) or cable provider code")
    network: Optional[str] = Field(default=None, description="MTN | AIRTEL | GLO | 9MOBILE (airtime/data)")
    customer_identifier: str = Field(..., description="Recipient phone / meter / smartcard (may be a third party)")
    recipient_label: Optional[str] = Field(default=None, description="Optional friendly label, e.g. 'My MTN line'")
    bundle_code: Optional[str] = Field(default=None, description="Data bundle code (data only)")
    product_code: Optional[str] = Field(default=None, description="Bouquet/product code (cable only)")
    meter_type: Optional[str] = Field(default=None, description="prepaid | postpaid (electricity only)")
    amount: Optional[float] = Field(default=None, description="Amount in Naira (airtime/electricity; data/cable priced by code)")
    reference: Optional[str] = Field(default=None, description="Client idempotency reference")

class VendingBulkItem(BaseModel):
    customer_identifier: str = Field(..., description="Recipient phone / meter / smartcard")
    recipient_label: Optional[str] = Field(default=None, description="Optional friendly label")
    amount: Optional[float] = Field(default=None, description="Amount in Naira (airtime) — or derived from bundle_code")
    bundle_code: Optional[str] = Field(default=None, description="Data bundle code (data only)")

class VendingBulkRequest(BaseModel):
    service: str = Field(..., description="AIRTIME | DATA")
    network: Optional[str] = Field(default=None, description="MTN | AIRTEL | GLO | 9MOBILE")
    provider: Optional[str] = Field(default=None, description="Reserved for extension")
    items: List[VendingBulkItem] = Field(..., description="One entry per recipient")
    reference: Optional[str] = Field(default=None, description="Client idempotency reference for the batch")

class DistributePaymentRequest(BaseModel):
    amount: float = Field(..., gt=0, description="Amount in Naira to distribute")
    payment_method: Optional[str] = Field(default="POLARIS_BANK_TRANSFER", description="Payment channel")
    payment_reference: Optional[str] = Field(default=None, description="Bank / gateway payment reference")
    narration: Optional[str] = Field(default=None, description="Remittance narration")
    billing_period: Optional[str] = Field(default=None, description="Billing period format YYYY-MM")
    payment_date: Optional[str] = Field(default=None, description="Actual date payment was executed YYYY-MM-DD")

class RevisePaymentAdviceRequest(BaseModel):
    amount_fines: Optional[float] = None
    amount_registration_fee: Optional[float] = None
    amount_loan_repayment: Optional[float] = None
    amount_welfare: Optional[float] = None
    amount_share_capital: Optional[float] = None
    amount_regular_savings: Optional[float] = None
    amount_target_savings: Optional[float] = None
    amount_arrears: Optional[float] = None
    admin_notes: Optional[str] = None

class UpdateSystemConfigRequest(BaseModel):
    config_value: str = Field(..., min_length=1, description="New value for statutory parameter")
    effective_period: Optional[str] = Field(None, description="Optional billing period to recalculate, e.g. 2026-10")

class CreateRoleRequest(BaseModel):
    role_code: str = Field(..., min_length=2, description="Unique uppercase code for role (e.g. CREDIT_ANALYST)")
    role_name: str = Field(..., min_length=2, description="Human readable name")
    description: Optional[str] = Field(default=None, description="Role purpose and description")
    permission_keys: Optional[List[str]] = Field(default_factory=list, description="List of granular permission keys")
    permission_codes: Optional[List[str]] = Field(default=None, description="Alias for permission_keys")

class UpdateRolePermissionsRequest(BaseModel):
    permission_keys: List[str] = Field(..., description="List of granular permission keys to bind to this role")

class UpdateRoleRequest(BaseModel):
    role_name: Optional[str] = Field(default=None, description="Human readable name")
    description: Optional[str] = Field(default=None, description="Role purpose and description")
    permission_keys: Optional[List[str]] = Field(default=None, description="List of granular permission keys")
    permission_codes: Optional[List[str]] = Field(default=None, description="Alias for permission_keys")

class AssignRoleRequest(BaseModel):
    role_id: int = Field(..., description="Role ID to grant to member")
    appointment_notes: Optional[str] = Field(default=None, description="Appointment narration")
    assigned_by_id: Optional[Any] = Field(default=None, description="ID of appointing officer")

class GuarantorItem(BaseModel):
    guarantor_member_id: int = Field(..., description="Member ID of guarantor cooperator")
    guaranteed_amount: float = Field(..., gt=0, description="Amount guaranteed in NGN")

class ApplyLoanRequest(BaseModel):
    principal_amount: float = Field(..., gt=0, description="Principal loan amount in NGN")
    tenure_months: int = Field(..., ge=1, le=36, description="Tenure in months (1-36)")
    purpose_narration: Optional[str] = Field(default=None, description="Substantive business/welfare purpose")
    product_id: Optional[int] = Field(default=1, description="Loan product ID")
    guarantors: Optional[List[GuarantorItem]] = Field(default_factory=list, description="List of guarantor cooperators")
    idempotency_key: Optional[str] = Field(default=None, description="Client-generated idempotency key to prevent duplicate offline loan submissions")

class ReviewLoanRequest(BaseModel):
    action: str = Field(..., description="Review action: APPROVE or DECLINE")
    comments: Optional[str] = Field(default=None, description="Officer notes or mandatory decline reason")
    is_president_override: Optional[bool] = Field(default=False, description="Presidential supreme override flag")

class SubmitLoanAppealRequest(BaseModel):
    appeal_comments: str = Field(..., min_length=10, description="Comprehensive appeal statement")
    attached_document_path: Optional[str] = Field(default=None, description="Path to uploaded supporting evidence")
    document_name: Optional[str] = Field(default=None, description="Original filename")
    document_mime_type: Optional[str] = Field(default=None, description="MIME type")

class ResolveLoanAppealRequest(BaseModel):
    action: str = Field(..., description="REINSTATE or UPHOLD")
    review_response: str = Field(..., min_length=5, description="Executive justification and finding")

class ManualBankPaymentRequest(BaseModel):
    amount: float = Field(..., gt=0, description="Amount paid in NGN")
    payment_date: Optional[str] = Field(default=None, description="Date of payment (YYYY-MM-DD)")
    payment_reference: Optional[str] = Field(default=None, description="Bank reference or teller number")
    bank_reference: Optional[str] = Field(default=None, description="Alias for payment_reference")
    narration: Optional[str] = Field(default=None, description="Remittance narration")
    teller_narration: Optional[str] = Field(default=None, description="Alias for narration")
    receipt_file_path: Optional[str] = Field(default=None, description="Path or URL to uploaded payment receipt")
    receipt_document_url: Optional[str] = Field(default=None, description="Alias for receipt_file_path")
    receipt_mime_type: Optional[str] = Field(default=None, description="Receipt MIME type")
    bank_name: Optional[str] = Field(default=None, description="Cooperative bank transferred into")

class VerifyManualPaymentRequest(BaseModel):
    verification_notes: Optional[str] = Field(default=None, description="Reconciliation notes against bank statement")
    distribution_override: Optional[Dict[str, float]] = Field(default=None, description="Optional custom ledger allocation")

class RejectManualPaymentRequest(BaseModel):
    rejection_reason: str = Field(..., min_length=5, description="Factual reason for rejection")

class DirectMemberCreditRequest(BaseModel):
    member_id: int = Field(..., description="Member ID to credit")
    amount: float = Field(..., gt=0, description="Amount in NGN")
    credit_category: Optional[str] = Field(None, description="SAVINGS, SHARE_CAPITAL, WELFARE, or LOAN_REPAYMENT")
    destination_account: Optional[str] = Field(None, description="Fallback matching frontend field")
    bank_reference: Optional[str] = Field(None, description="Polaris Bank Reference / Teller")
    narration: str = Field(..., min_length=5, description="Mandatory statutory justification")

class DirectMemberDebitRequest(BaseModel):
    member_id: int = Field(..., description="Member ID to debit")
    amount: float = Field(..., gt=0, description="Gross amount in NGN")
    debit_category: Optional[str] = Field(None, description="SAVINGS, TARGET_SAVINGS, or WELFARE_GRANT")
    source_account: Optional[str] = Field(None, description="Fallback matching frontend field")
    narration: str = Field(..., min_length=5, description="Mandatory statutory justification")
    bank_name: Optional[str] = Field(None, description="Beneficiary Bank Name")
    account_number: Optional[str] = Field(None, description="Beneficiary Account Number")

class ReviewAdjustmentRequest(BaseModel):
    action: str = Field(..., description="'APPROVE' or 'REJECT'")
    rejection_reason: Optional[str] = Field(default=None, description="Mandatory if action is REJECT")

class LoanProductRequest(BaseModel):
    product_name: str = Field(..., min_length=2)
    product_code: str = Field(..., min_length=2)
    min_membership_months: int = Field(default=0, ge=0)
    max_multiplier_of_savings: float = Field(default=2.0, ge=0)
    max_principal_ceiling: float = Field(default=5000000.0, gt=0)
    admin_cost_fee_percent: float = Field(default=0.0, ge=0)
    form_fee: float = Field(default=1000.0, ge=0)
    min_tenure_months: int = Field(default=1, ge=1)
    max_tenure_months: int = Field(default=12, ge=1)
    is_active: bool = Field(default=True)
    description: Optional[str] = Field(default="")

class LedgerFeeRuleRequest(BaseModel):
    rule_name: str = Field(..., min_length=2)
    trigger_category: str = Field(..., min_length=2)
    fee_gl_code: str = Field(..., min_length=2)
    receivable_gl_code: str = Field(default="1030")
    calc_mode: str = Field(default="FIXED")
    fee_value: float = Field(..., gt=0)
    collection_mode: str = Field(default="ADD_TO_RECEIVABLE")

class ProcessSimplifiedRemittanceRequest(BaseModel):
    member_id: Optional[int] = Field(default=None, description="Cooperator member ID (optional for Administrative or GL-to-GL transfers)")
    source: str = Field(default="Polaris Bank Limited - 1140591312", description="Bank account or INTERNAL_TRANSFER")
    transaction_type: str = Field(default="CREDIT", description="CREDIT or DEBIT")
    payment_date: Optional[str] = Field(default=None, description="Transaction date (YYYY-MM-DD)")
    total_amount: float = Field(..., description="Total remittance amount")
    payment_reference: Optional[str] = Field(default=None, description="Teller number, transaction ref, or receipt code")
    narration: Optional[str] = Field(default=None, description="Audit narration")
    allocations: Optional[Dict[str, float]] = Field(default=None, description="Granular row allocation amounts")
    linked_payment_id: Optional[int] = Field(default=None, description="Optional manual_bank_payments row ID to reconcile")
    debit_category: Optional[str] = Field(default=None, description="Debit category: LOAN_DISBURSEMENT, SAVINGS_WITHDRAWAL, TARGET_SAVINGS_WITHDRAWAL, WELFARE_WITHDRAWAL, SHARE_CAPITAL_ADJUSTMENT, OTHER_DEBIT")
    is_administrative: bool = Field(default=False, description="True for non-member Administrative GL transactions")
    admin_gl_code: Optional[str] = Field(default=None, description="Target General Ledger account code for administrative transactions")
    transfer_source_account: Optional[str] = Field(default=None, description="Source ledger/GL code for Internal Transfer")
    transfer_dest_account: Optional[str] = Field(default=None, description="Destination ledger/GL code for Internal Transfer")
    idempotency_key: Optional[str] = Field(default=None, description="Client-generated idempotency key to prevent duplicate posting")
    apply_bank_charges: bool = Field(default=False, description="Bill statutory bank charges (CAMF, Stamp Duty, VAT, NIP) to member (GL 1035 / 4018)")
    loan_id: Optional[int] = Field(default=None, description="Specific APPROVED loan ID to disburse for LOAN_DISBURSEMENT")
    suspense_deposit_id: Optional[int] = Field(default=None, description="Optional floating_suspense_deposits ID when clearing GL 2040")

class ModifyRemittanceRequest(BaseModel):
    member_id: int = Field(..., description="Cooperator member ID")
    group_reference: str = Field(..., min_length=1, description="Original remittance reference to reverse and repost")
    source: str = Field(default="Polaris Bank Limited - 1140591312", description="Source bank or Internal Transfer")
    transaction_type: str = Field(default="CREDIT", description="CREDIT or DEBIT")
    payment_date: Optional[str] = Field(default=None, description="Corrected transaction date (YYYY-MM-DD)")
    total_amount: float = Field(..., description="Corrected total remittance amount")
    payment_reference: Optional[str] = Field(default=None, description="Corrected teller / transaction reference")
    narration: Optional[str] = Field(default=None, description="Corrected audit narration")
    allocations: Optional[Dict[str, float]] = Field(default=None, description="Corrected granular bucket allocations")
    reason: Optional[str] = Field(default=None, description="Mandatory Chairman audit reason for the modification")

class CooperativeBankAccountRequest(BaseModel):
    bank_name: str = Field(..., min_length=2, description="Bank Name")
    account_name: str = Field(..., min_length=2, description="Account Name")
    account_number: str = Field(..., min_length=8, max_length=20, description="Account Number")
    sort_code_or_branch: Optional[str] = Field(default=None, description="Optional branch or sort code")
    is_active: Optional[bool] = Field(default=True)
    is_primary: Optional[bool] = Field(default=False)

class CompulsoryDueRequest(BaseModel):
    due_code: str = Field(..., min_length=2, max_length=30, description="Unique code e.g. DEV_DUE, ICT_LEVY")
    title: str = Field(..., min_length=3, description="Due Title")
    description: Optional[str] = Field(default="", description="Description")
    billing_type: str = Field(default="RECURRING_MONTHLY", description="RECURRING_MONTHLY or ONE_OFF")
    billing_amount: float = Field(..., gt=0, description="Amount per member per billing period")
    target_amount: Optional[float] = Field(default=0.0, ge=0, description="Optional lifetime target cap")
    is_mandatory: Optional[bool] = Field(default=True)

class UpdateCompulsoryDueRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    billing_amount: Optional[float] = None
    target_amount: Optional[float] = None
    status: Optional[str] = None

class RedistributeRemittanceRequest(BaseModel):
    new_allocations: Dict[str, float] = Field(..., description="Map of bucket names to new amounts")
    reason: Optional[str] = Field(default="", description="Audit reason for redistribution")

class ModifyTransactionRequest(BaseModel):
    amount: Optional[float] = Field(default=None, description="Corrected transaction amount")
    narration: Optional[str] = Field(default=None, description="Updated narration note")
    payment_method: Optional[str] = Field(default=None, description="Updated payment channel / method")
    bank_name: Optional[str] = Field(default=None, description="Updated cooperative bank name")

class ReverseTransactionRequest(BaseModel):
    reason: str = Field(..., min_length=3, description="Mandatory audit reason for reversal/deletion")

class UploadRegistrationReceiptRequest(BaseModel):
    payment_reference: str = Field(..., min_length=3, description="Transaction reference / teller number")
    receipt_url: str = Field(..., description="Uploaded file URL")
    receipt_filename: Optional[str] = Field(default=None, description="Original filename")
    payment_method: Optional[str] = Field(default="BANK_TRANSFER", description="Payment method used")
    amount: Optional[float] = Field(default=None, description="Amount transferred")
    payment_date: Optional[str] = Field(default=None, description="Date of payment / transfer (YYYY-MM-DD)")

class SquadRegistrationSuccessRequest(BaseModel):
    transaction_ref: str = Field(..., min_length=3, description="Squad transaction reference")
    amount: Optional[float] = Field(default=None, description="Amount paid in NGN")

class VerifyRegistrationPaymentRequest(BaseModel):
    action: str = Field(default="APPROVE", description="APPROVE or REJECT")
    notes: Optional[str] = Field(default=None, description="Secretariat verification remarks")

class ModifyAdviceRequest(BaseModel):
    scope: str = Field(default="THIS_MONTH_ONLY", description="THIS_MONTH_ONLY or PERMANENT_COMMITMENT")
    statutory_justification: str = Field(..., min_length=10, description="Mandatory justification note")
    amount_fines: Optional[float] = None
    amount_registration_fee: Optional[float] = None
    amount_loan_repayment: Optional[float] = None
    amount_welfare: Optional[float] = None
    amount_share_capital: Optional[float] = None
    amount_regular_savings: Optional[float] = None
    amount_target_savings: Optional[float] = None
    amount_arrears: Optional[float] = None

class GuarantorConsentDecisionRequest(BaseModel):
    decision: str = Field(..., description="ACCEPT or DECLINE")
    comments: Optional[str] = Field(default=None, description="Cooperator consent comment or reason for decline")

class MemberExitRequestPayload(BaseModel):
    exit_type: str = Field(default="VOLUNTARY_WITHDRAWAL", description="VOLUNTARY_WITHDRAWAL, DEATH_ESTATE_SETTLEMENT, or EXPULSION")
    reason: Optional[str] = Field(default=None, description="Statutory reason for exit or notice details")
    supporting_doc_url: Optional[str] = Field(default=None, description="URL or path to uploaded notice letter or death certificate")
    nok_claimant: Optional[Dict[str, Any]] = Field(default=None, description="Next of kin claimant details for estate settlement")

class ApproveExitSettlementPayload(BaseModel):
    refund_payment_ref: Optional[str] = Field(default=None, description="Electronic payout reference or bank transfer ref")

class ForeclosureOffsetPayload(BaseModel):
    offset_borrower_amount: float = Field(default=0.0, ge=0, description="Amount to offset from borrower available regular savings")
    offset_guarantor_amount: float = Field(default=0.0, ge=0, description="Amount to offset from guarantor encumbered regular savings")
    officer_notes: Optional[str] = Field(default="", description="Executive justification and foreclosure authorization notes")

# Module 4 & 5 Accounting and Dividend Models
class JournalLinePayload(BaseModel):
    account_code: str = Field(..., description="Chart of Accounts code, e.g. 1010, 2010, 4020")
    line_type: str = Field(..., description="DEBIT or CREDIT")
    amount: float = Field(..., gt=0, description="Monetary line amount in NGN")
    memo: Optional[str] = Field(default=None, description="Optional line memorandum")

class CreateChartOfAccountRequest(BaseModel):
    account_code: str = Field(..., min_length=3, max_length=16, description="Chart of accounts code, e.g. 5060")
    account_name: str = Field(..., min_length=3, max_length=128, description="Official ledger account name")
    account_type: str = Field(..., description="ASSET, LIABILITY, EQUITY, INCOME, or EXPENSE")
    description: Optional[str] = Field(default="", description="Operational accounting memo")

class CreateAdministrativeLedgerRequest(BaseModel):
    ledger_code: str = Field(..., min_length=3, max_length=32, description="Unique code e.g. ADM-BLD-01")
    title: str = Field(..., min_length=3, max_length=128, description="Official title of the levy/fund")
    description: Optional[str] = Field(default="", description="Statutory mandate or purpose")
    levy_type: str = Field(default="RECURRING_MONTHLY", description="RECURRING_MONTHLY or ONE_OFF")
    billing_amount: float = Field(..., gt=0, description="Amount billed per period per member in NGN")
    target_amount: Optional[float] = Field(default=0.0, ge=0, description="Overall cap per member, 0 for ongoing")
    linked_account_code: Optional[str] = Field(default="4060", description="GL Account code for double-entry")
    is_mandatory: Optional[bool] = Field(default=True, description="Whether billed on monthly advice")

class UpdateAdministrativeLedgerStatusRequest(BaseModel):
    status: str = Field(..., description="ACTIVE, PAUSED, or CONCLUDED")

class SubmitJournalEntryPayload(BaseModel):
    entry_date: str = Field(..., description="Journal effective date (YYYY-MM-DD)")
    narration: str = Field(..., min_length=5, description="Full explanation and audit rationale")
    lines: List[JournalLinePayload] = Field(..., min_items=2, description="Balanced double-entry journal lines")
    supporting_doc_url: Optional[str] = Field(default=None, description="URL or path to uploaded voucher or statement")

class ApproveJournalEntryPayload(BaseModel):
    action: str = Field(default="APPROVE", description="APPROVE or REJECT")
    rejection_reason: Optional[str] = Field(default=None, description="Reason if rejected")

class SimulateDividendPayload(BaseModel):
    period_name: str = Field(..., min_length=3, description="Descriptive title of distribution period")
    financial_year_start: str = Field(..., description="Financial year start (YYYY-MM-DD)")
    financial_year_end: str = Field(..., description="Financial year end (YYYY-MM-DD)")
    net_surplus: Optional[float] = Field(default=None, description="Optional manual override of net surplus")
    statutory_reserve_pct: float = Field(default=50.00, ge=50.00, le=100.00, description="Mandatory min 50% statutory reserve deduction")
    weight_share_pct: float = Field(default=60.00, ge=0.00, le=100.00, description="Weighting allocated to Share Capital pool")
    weight_savings_pct: float = Field(default=40.00, ge=0.00, le=100.00, description="Weighting allocated to Regular Savings pool")
    weight_patronage_pct: float = Field(default=0.00, ge=0.00, le=100.00, description="Weighting allocated to Loan Patronage pool")
    min_shares: int = Field(default=5, ge=1, description="Minimum share units required to qualify (default 5)")
    min_months: int = Field(default=6, ge=0, description="Minimum months active membership tenure (default 6)")
    disqualify_arrears: bool = Field(default=True, description="Exclude members with overdue loans or unpaid fines from denominator")

class SaveDividendPayload(BaseModel):
    simulation_data: Dict[str, Any] = Field(..., description="Complete output from /api/dividends/simulate")

class UpdateDividendPreferencePayload(BaseModel):
    payout_preference: str = Field(..., description="SAVINGS_CREDIT or BANK_TRANSFER")



# -----------------------------------------------------------------------------
# 1. AUTHENTICATION & RBAC ENDPOINTS
# -----------------------------------------------------------------------------
_IP_GEO_CACHE: Dict[str, str] = {}


def _extract_client_ip(request: Request) -> str:
    for hdr in ("x-forwarded-for", "cf-connecting-ip", "x-real-ip"):
        raw = str(request.headers.get(hdr) or "").strip()
        if raw:
            return raw.split(",")[0].strip()
    return str(request.client.host if request.client else "").strip()


def _detect_client_channel(request: Request, user_agent: str = "") -> str:
    ch = str(request.headers.get("x-client-channel") or "").strip().upper()
    if ch in ("LITE", "APK", "MOBILE"):
        return "LITE"
    if ch == "WEB":
        return "WEB"
    ua = str(user_agent or "").lower()
    if "capacitor" in ua or "; wv)" in ua:
        return "LITE"
    return "WEB"


def _resolve_ip_location(ip_addr: str, headers: Any = None) -> str:
    ip = str(ip_addr or "").strip()
    if not ip or ip in ("127.0.0.1", "::1", "localhost") or ip.startswith(("10.", "192.168.", "172.16.")):
        return "Local / Private Network"
    if ip in _IP_GEO_CACHE:
        return _IP_GEO_CACHE[ip]
    # Check CDN/proxy geo headers first
    if headers is not None:
        city = str(headers.get("x-vercel-ip-city") or headers.get("cf-ipcity") or "").strip()
        country = str(headers.get("cf-ipcountry") or headers.get("x-country-code") or "").strip()
        if city or country:
            loc = ", ".join(p for p in (city, country) if p)
            _IP_GEO_CACHE[ip] = loc
            return loc
    try:
        import urllib.request as _ureq, json as _json
        with _ureq.urlopen(f"http://ip-api.com/json/{ip}?fields=status,country,regionName,city", timeout=2.5) as resp:
            data = _json.loads(resp.read().decode("utf-8"))
        if data.get("status") == "success":
            loc = ", ".join(p for p in (data.get("city"), data.get("regionName"), data.get("country")) if p)
            if loc:
                _IP_GEO_CACHE[ip] = loc
                return loc
    except Exception:
        pass
    return "Unknown"


def _record_member_last_seen_async(member_id: Any, channel: str, client_ip: str, user_agent: str, headers: Any = None) -> None:
    if not hasattr(db, "record_member_last_seen"):
        return
    try:
        mid = int(member_id)
    except Exception:
        return
    if mid <= 0:
        return
    hdr_snap = {
        "cf-ipcountry": headers.get("cf-ipcountry") if headers else None,
        "cf-ipcity": headers.get("cf-ipcity") if headers else None,
        "x-country-code": headers.get("x-country-code") if headers else None,
    }

    def _worker():
        try:
            loc = _resolve_ip_location(client_ip, hdr_snap)
            db.record_member_last_seen(mid, channel=channel, ip_address=client_ip, location=loc, device=user_agent)
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


@app.post("/api/auth/login")
def login(payload: LoginRequest, request: Request):
    """
    Authenticates a member or executive officer.
    Returns session token, full user profile, assigned RBAC roles, and granular permissions.
    """
    try:
        _enforce_login_rate_limit(request, payload.identifier)
        # Loan defaults are scheduled asynchronously, removed from critical login latency path
        auth_data = db.authenticate_user(payload.identifier, payload.password)
        # Email sign-in is always a MEMBER sign-in. A dual-role officer who shares
        # their membership email with an executive account lands on the Member
        # dashboard; the Executive Console is reached via the executive username.
        member_only = ("@" in (payload.identifier or "")) and not auth_data["user"].get("is_admin_only")
        if member_only:
            auth_data["user"] = _force_member_only(auth_data["user"])
        auth_data["token"] = _create_session(auth_data["user"]["id"], member_only=member_only)
        _clear_login_attempts(request, payload.identifier)
        auth_data["login_prompts"] = db.get_login_prompts_for_user(
            auth_data["user"]["id"],
            auth_data["user"]["member_code"],
            auth_data["user"].get("roles", [])
        )
        client_ip = _extract_client_ip(request)
        user_agent = request.headers.get("user-agent", "")
        _ch = _detect_client_channel(request, user_agent)
        _record_member_last_seen_async(auth_data["user"].get("id"), _ch, client_ip, user_agent, request.headers)
        dispatch_login_alert_email(auth_data["user"], ip_address=client_ip, user_agent=user_agent, db=db)
        return {
            "status": "SUCCESS",
            "message": f"Welcome back, {auth_data['user']['full_name']}!",
            **auth_data
        }
    except ValueError as ve:
        _record_failed_login(request, payload.identifier)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(ve))
    except Exception as e:
        logger.error(f"[AUTH ERROR] Failed login for '{payload.identifier}': {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cooperative servers are temporarily unreachable (Error 503). Please check your internet connection and try again in a few moments, or contact the Secretariat (wealthbridge.coopsociety@gmail.com)."
        )

@app.post("/api/auth/download-token")
def create_download_token(user: Dict[str, Any] = Depends(get_current_user)):
    """Issues a short-lived, single-purpose token for URL-based file downloads.

    The client fetches this via an authenticated call and appends it to a
    download URL that must be opened outside fetch (e.g. ``window.open``),
    keeping the long-lived session token out of URLs entirely.
    """
    return {"token": _sign_download_token(user["id"]), "expires_in": _DOWNLOAD_TOKEN_TTL_SECONDS}


@app.post("/api/auth/device-token")
def create_device_token(
    payload: Optional[DeviceTokenRequest] = Body(default=None),
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Issues a revocable device token so this device can sign in with biometrics.

    Requires an already-authenticated session (a full password login), so a device
    token can never be minted without first proving the account password.
    """
    if user.get("must_change_password"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please change your default password before enabling quick PIN/biometric sign-in.",
        )
    device_name = (payload.device_name if payload and payload.device_name else "Mobile device")
    raw = _issue_device_token(user["id"], device_name)
    return {
        "status": "SUCCESS",
        "device_token": raw,
        "device_name": device_name[:120],
        "expires_in": DEVICE_TOKEN_TTL_SECONDS,
    }


@app.post("/api/auth/device-login")
def device_login(payload: DeviceLoginRequest, request: Request):
    """Exchanges a valid device token for a fresh session (biometric sign-in).

    The biometric/PIN check is enforced on-device by the Android Keystore; the
    server independently verifies that the device token is still enabled and
    unexpired before issuing a session.
    """
    try:
        _enforce_login_rate_limit(request, "biometric")
        record = _verify_device_token((payload.device_token or "").strip())
        if not record:
            rev = _device_token_revocation_reason((payload.device_token or "").strip())
            if rev in ("PASSWORD_CHANGED", "PASSWORD_RESET"):
                msg = (
                    "Password change detected. Please sign in with your new password."
                    if rev == "PASSWORD_CHANGED"
                    else "Your password was reset. Please sign in with your new password."
                )
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={"detail": msg, "code": rev},
                )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Biometric sign-in is no longer valid on this device. Please sign in with your password and re-enable it.",
            )
        member_id = record.get("member_id")
        user = db.get_member_authorization_context(member_id)
        if not user or user.get("membership_status") not in ("ACTIVE", "SYSTEM_ADMINISTRATOR", "PENDING_KYC"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is not active.")

        token = _create_session(member_id)
        _clear_login_attempts(request, "biometric")
        login_prompts = db.get_login_prompts_for_user(user["id"], user.get("member_code", ""), user.get("roles", []))
        try:
            client_ip = _extract_client_ip(request)
            user_agent = request.headers.get("user-agent", "")
            _record_member_last_seen_async(user.get("id"), "LITE", client_ip, user_agent, request.headers)
            dispatch_login_alert_email(user, ip_address=client_ip, user_agent=user_agent, db=db)
        except Exception:
            pass
        return {
            "status": "SUCCESS",
            "message": f"Welcome back, {user.get('full_name', '')}!",
            "token": token,
            "user": user,
            "login_prompts": login_prompts,
            "biometric": True,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[AUTH ERROR] Device (biometric) login failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cooperative servers are temporarily unreachable (Error 503). Please check your internet connection and try again in a few moments.",
        )


@app.post("/api/auth/device-token/revoke")
def revoke_device_token(payload: DeviceLoginRequest):
    """Disables biometric sign-in for the presented device token.

    Possession of the device token is itself the authorisation — a caller can only
    revoke the exact token they hold (its hash is looked up directly), so this is a
    safe self-service off-switch whether or not the member is currently signed in.
    """
    key = _token_hash((payload.device_token or "").strip())
    with _auth_lock:
        _device_tokens.pop(key, None)
        _save_device_tokens()
    if hasattr(db, "fs"):
        try:
            db.fs.delete_doc("device_tokens", key)
        except Exception:
            pass
    return {"status": "SUCCESS", "message": "Biometric sign-in has been disabled for this device."}


class FirebaseVerifyRequest(BaseModel):
    id_token: str = Field(..., description="Firebase ID Token from authenticated user")


_FIREBASE_PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "wealthbridge-coop")
_FIREBASE_CERTS_CACHE: Dict[str, Any] = {"certs": {}, "expires_at": 0.0}


def _verify_firebase_id_token(id_token: str) -> Dict[str, Any]:
    """Verifies a Firebase RS256 ID token against Google's public x509 certificates."""
    import base64
    import json
    import time as _t
    import requests as _req
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    parts = str(id_token or "").split(".")
    if len(parts) != 3:
        raise ValueError("Invalid Firebase ID token format.")

    def _b64dec(s: str) -> bytes:
        s += "=" * (-len(s) % 4)
        return base64.urlsafe_b64decode(s.encode("ascii"))

    header = json.loads(_b64dec(parts[0]).decode("utf-8"))
    claims = json.loads(_b64dec(parts[1]).decode("utf-8"))
    signature = _b64dec(parts[2])
    kid = header.get("kid")
    if header.get("alg") != "RS256" or not kid:
        raise ValueError("Unsupported Firebase token algorithm or missing key ID.")

    now = _t.time()
    if not _FIREBASE_CERTS_CACHE["certs"] or now >= _FIREBASE_CERTS_CACHE["expires_at"]:
        resp = _req.get(
            "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com",
            timeout=10,
        )
        resp.raise_for_status()
        _FIREBASE_CERTS_CACHE["certs"] = resp.json()
        _FIREBASE_CERTS_CACHE["expires_at"] = now + 3600

    pem = _FIREBASE_CERTS_CACHE["certs"].get(kid)
    if not pem:
        raise ValueError("Firebase signing certificate not found.")

    cert = x509.load_pem_x509_certificate(pem.encode("utf-8"))
    cert.public_key().verify(
        signature,
        f"{parts[0]}.{parts[1]}".encode("ascii"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )

    if claims.get("aud") != _FIREBASE_PROJECT_ID:
        raise ValueError("Firebase token audience mismatch.")
    if claims.get("iss") != f"https://securetoken.google.com/{_FIREBASE_PROJECT_ID}":
        raise ValueError("Firebase token issuer mismatch.")
    if int(claims.get("exp") or 0) <= int(now):
        raise ValueError("Firebase token has expired.")
    if not claims.get("email_verified"):
        raise ValueError("Email address is not yet verified in Firebase.")
    return claims


@app.post("/api/auth/firebase-verify")
def verify_firebase_email(payload: FirebaseVerifyRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Verifies a Firebase ID token and records email_verified=True for the authenticated member."""
    try:
        claims = _verify_firebase_id_token(payload.id_token)
        token_email = str(claims.get("email") or "").strip().lower()
        user_email = str(user.get("email") or "").strip().lower()
        if user_email and token_email and token_email != user_email:
            raise HTTPException(status_code=403, detail="Verified Firebase email does not match this member account.")
        if hasattr(db, "mark_firebase_email_verified"):
            return db.mark_firebase_email_verified(user["id"], claims.get("sub", ""), token_email)
        return {"status": "success", "email_verified": True}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/auth/email-verification-status")
def email_verification_status(user: Dict[str, Any] = Depends(get_current_user)):
    """Reports the member's email-verification state and records it once verified.

    Email verification is an ONBOARDING step, never a login gate — the member can
    use the portal immediately. This endpoint lets the dashboard check (and clear)
    the nudge for BOTH new applicants and existing members whose email is still
    unconfirmed, without any password re-entry or browser Firebase dance.
    """
    already = bool(user.get("email_verified"))
    email = str(user.get("email") or "").strip()
    if already or not email:
        return {"status": "success", "email_verified": already}
    verified: Optional[bool] = None
    try:
        import push_service
        verified = push_service.is_email_verified(email)
    except Exception as exc:
        logger.warning(f"[EMAIL VERIFY STATUS] lookup skipped: {exc}")
    if verified is True:
        try:
            if hasattr(db, "mark_firebase_email_verified"):
                db.mark_firebase_email_verified(user["id"], "", email)
        except Exception as exc:
            logger.warning(f"[EMAIL VERIFY STATUS] persistence skipped: {exc}")
    return {"status": "success", "email_verified": bool(verified)}


@app.post("/api/auth/resend-email-verification")
def resend_email_verification(user: Dict[str, Any] = Depends(get_current_user)):
    """Regenerates and emails a fresh verification link (dashboard resend action)."""
    email = str(user.get("email") or "").strip()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="No email address is on file for this member.")
    if user.get("email_verified"):
        return {"status": "success", "email_verified": True, "message": "Your email address is already verified."}
    try:
        import push_service
        from email_service import dispatch_verification_email, PORTAL_URL
        link = push_service.ensure_user_and_generate_verification_link(email, continue_url=PORTAL_URL)
    except Exception as exc:
        logger.warning(f"[RESEND VERIFY] link generation failed: {exc}")
        link = None
    if not link:
        raise public_error(status_code=503, detail="We could not create a verification link right now (Error 503). Please try again in a few minutes, or contact the Secretariat.")
    try:
        dispatch_verification_email(db=db, email=email, full_name=user.get("full_name") or "", verify_link=link)
    except Exception as exc:
        logger.warning(f"[RESEND VERIFY EMAIL] skipped: {exc}")
    return {"status": "success", "email_verified": False, "message": f"A verification link has been sent to {email}."}


@app.post("/api/auth/logout")
def logout(
    payload: LogoutRequest = LogoutRequest(),
    credentials: Optional[HTTPAuthorizationCredentials] = Security(bearer_scheme),
    user: Dict[str, Any] = Depends(get_current_user),
    request: Request = None
):
    """
    Terminates an authenticated session and records forensic security audit trail.
    Accepts reasons such as 'MANUAL' or 'INACTIVITY'.
    """
    try:
        if credentials and credentials.credentials:
            with _auth_lock:
                _sessions.pop(_token_hash(credentials.credentials), None)
                _save_sessions()
            if hasattr(db, "fs"):
                try:
                    db.fs.set_doc("auth_sessions", _token_hash(credentials.credentials), {"expires_at": 0.0})
                except Exception:
                    pass
        user_id = user.get("id")
        actor_name = user.get("full_name") or user.get("member_code") or "User"
        actor_role = user.get("primary_role") or "MEMBER"
        reason = (payload.reason or "MANUAL").upper()
        summary = (
            f"Session automatically terminated due to inactivity timeout for {actor_name} [{user.get('member_code', 'N/A')}]."
            if reason == "INACTIVITY"
            else f"User signed out manually: {actor_name} [{user.get('member_code', 'N/A')}]."
        )

        try:
            ip = request.client.host if request and request.client else None
            ua = request.headers.get("user-agent") if request else None
            clean_uid = None
            if isinstance(user_id, int):
                clean_uid = user_id
            elif isinstance(user_id, str) and user_id.replace("admin-", "").isdigit():
                clean_uid = int(user_id.replace("admin-", ""))

            db.log_audit_event(
                user_id=clean_uid,
                actor_name=actor_name,
                actor_role=actor_role,
                action="SESSION_TIMEOUT_INACTIVITY" if reason == "INACTIVITY" else "SESSION_LOGOUT",
                resource_type="AUTH_SESSION",
                resource_id=str(user_id),
                details_before=None,
                details_after={"reason": reason, "timestamp": datetime.now().isoformat()},
                summary=summary,
                ip_address=ip,
                user_agent=ua
            )
        except Exception as audit_err:
            logger.warning(f"Failed to record logout audit event: {audit_err}")

        return {"status": "SUCCESS", "message": "Session terminated successfully.", "reason": reason}
    except Exception as e:
        return {"status": "SUCCESS", "message": "Session terminated."}


@app.post("/api/auth/change-password")
def change_password(
    payload: ChangePasswordRequest,
    credentials: Optional[HTTPAuthorizationCredentials] = Security(bearer_scheme),
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Updates password for an authenticated member and revokes all other sessions."""
    try:
        result = db.change_password(user["id"], payload.old_password, payload.new_password)
        # Drop this session's cached authorization context so the cleared
        # must_change_password flag takes effect immediately (e.g. the client can
        # mint a device token right after changing a default password).
        if credentials and credentials.credentials:
            with _auth_lock:
                _sess = _sessions.get(_token_hash(credentials.credentials))
                if _sess:
                    _sess.pop("cached_user", None)
                    _sess.pop("user_cached_at", None)
        # Invalidate every other active session for this identity; keep the caller signed in.
        _revoke_sessions_for(user["id"], keep_token=credentials.credentials if credentials else None)
        # A password rotation must also invalidate biometric device tokens, which
        # are effectively another credential for this account.
        _revoke_device_tokens_for(user["id"], reason="PASSWORD_CHANGED")
        return result
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

# -----------------------------------------------------------------------------
# 2. GENERAL SECRETARY & ADMISSIONS (RBAC)
# -----------------------------------------------------------------------------
@app.get("/api/admin/pending-members")
def get_pending_members(_: Dict[str, Any] = Depends(require_permission("manage_members"))):
    """GENERAL_SECRETARY: Lists all applicants awaiting KYC admission."""
    try:
        return db.get_pending_members()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/admin/member/{member_id}/admission-checklist")
def get_member_admission_checklist_endpoint(
    member_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves the 4-gate admission checklist for Secretary KYC vetting."""
    if not ({"approve_kyc", "manage_members"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Secretariat privileges required.")
    try:
        data = db.get_member_admission_checklist(member_id)
        return {"status": "success", "data": data}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[ADMISSION CHECKLIST] error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/admin/approve-member")
def approve_member(payload: ApproveMemberRequest, user: Dict[str, Any] = Depends(require_permission("approve_kyc"))):
    """GENERAL_SECRETARY: Approves and activates a member into full standing using 4-gate checklist."""
    try:
        is_chairman_or_super = bool(user.get("is_executive") or user.get("role") in ("PRESIDENT", "CHAIRMAN", "SUPER_ADMIN"))
        override = bool(payload.chairman_override and is_chairman_or_super)
        res = db.approve_member_kyc(payload.member_id, user["id"], chairman_override=override)
        _emit_notification(
            "MEMBER",
            "KYC & Membership Approved",
            "Congratulations! Your KYC verification and cooperative membership have been approved. Full portal access is now active.",
            recipient_id=payload.member_id,
            category="KYC",
            severity="SUCCESS",
            reference_type="MEMBER",
            reference_id=str(payload.member_id),
            action_route="dashboard",
        )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/reject-member")
def reject_member(payload: RejectMemberRequest, user: Dict[str, Any] = Depends(require_permission("reject_kyc"))):
    """GENERAL_SECRETARY: Suspends or rejects an invalid applicant."""
    try:
        res = db.reject_member_kyc(payload.member_id, user["id"], payload.reason)
        _emit_notification(
            "MEMBER",
            "KYC Verification Update",
            f"Your KYC submission requires attention: {payload.reason or 'Please review and update your profile details.'}",
            recipient_id=payload.member_id,
            category="KYC",
            severity="WARNING",
            reference_type="MEMBER",
            reference_id=str(payload.member_id),
            action_route="profile",
        )
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# -----------------------------------------------------------------------------
# 3. PRESIDENT & EXECUTIVE COMMITTEE DASHBOARD (RBAC)
# -----------------------------------------------------------------------------
@app.get("/api/admin/executive-metrics")
def get_executive_metrics(_: Dict[str, Any] = Depends(require_permission("view_executive_console"))):
    """PRESIDENT / TREASURER / EXECUTIVE: Macro financial & membership KPIs."""
    try:
        return db.get_executive_metrics()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/fines/issue")
def issue_fine(payload: IssueFineRequest, _: Dict[str, Any] = Depends(require_permission("issue_fines"))):
    """FINANCIAL_SECRETARY / LEGAL: Issues a statutory disciplinary fine."""
    try:
        return db.issue_disciplinary_fine(
            member_id=payload.member_id,
            infraction_type=payload.infraction_type,
            fine_amount=payload.fine_amount,
            reason=payload.reason
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# -----------------------------------------------------------------------------
# 4. REGISTRATION & PUBLIC SERVICES
# -----------------------------------------------------------------------------
@app.get("/api/members/verify-sponsor")
def verify_sponsor_phone_endpoint(phone: str = Query(..., min_length=7), exclude_member_id: Optional[int] = Query(None)):
    """Privacy-safe sponsor phone check: returns only {matched: true/false}, never revealing sponsor identity."""
    try:
        if hasattr(db, "verify_sponsor_phone"):
            return db.verify_sponsor_phone(phone, exclude_member_id=exclude_member_id)
        return {"matched": False}
    except Exception:
        return {"matched": False}


@app.post("/api/register")
def register_member(payload: RegistrationRequest, request: Request):
    """
    Registers a new member into PENDING_KYC status.
    Validates incomplete entries and checks for duplicate emails or phone numbers.
    """
    _enforce_register_rate_limit(request)
    try:
        data = payload.dict()
        result = db.register_new_member(data)

        # The member row is now committed. Everything below is best-effort
        # side-effects and MUST NOT run on the request's critical path: a slow
        # SMTP handshake or a throttled/quotas Firestore read previously pushed
        # the response past the client/proxy timeout, so the applicant saw an
        # error even though the account had already been created (and then got
        # "email already exists" when retrying).
        #
        # NOTE: the Firestore engine returns {status, member_id, member_code,
        # default_password, data} — there is NO top-level "full_name" — so derive
        # it defensively instead of indexing the key (a KeyError here after the
        # write is exactly what produced the phantom registration failure).
        full_name = (
            result.get("full_name")
            or f"{data.get('first_name', '')} {data.get('last_name', '')}".strip()
        )
        member_code = result.get("member_code") or ""
        email_addr = data.get("email") or ""
        bank_details = result.get("bank_details")
        pwd = result.get("default_password")
        is_custom_pw = bool(
            data.get("password")
            and str(data.get("password")).strip()
            and data["password"] not in ("Pass123*", DEFAULT_INITIAL_PASSWORD)
        )

        def _post_registration_side_effects() -> None:
            """Exco notification + single welcome email (carrying the temporary
            password). Runs off the request path so neither a slow email send nor
            a slow settings read can delay or fail the API response."""
            try:
                _emit_notification(
                    "EXCO",
                    "New Member Registration / Pending KYC",
                    f"{full_name or 'New applicant'} ({member_code}) registered and is awaiting KYC review.",
                    category="KYC",
                    severity="INFO",
                    target_roles=["GENERAL_SECRETARY", "PRESIDENT"],
                    reference_type="MEMBER",
                    reference_id=str(result.get("member_id") or ""),
                    action_route="executive",
                )
            except Exception as exc:
                logger.warning(f"[REGISTRATION NOTIFY] skipped: {exc}")
            try:
                from email_service import dispatch_welcome_email, PORTAL_URL
                try:
                    import push_service
                    verify_link = push_service.ensure_user_and_generate_verification_link(
                        email_addr,
                        password=pwd or None,
                        continue_url=PORTAL_URL,
                    )
                except Exception as exc:
                    logger.warning(f"[REGISTRATION VERIFY LINK] skipped: {exc}")
                    verify_link = None
                dispatch_welcome_email(
                    db=db,
                    email=email_addr,
                    full_name=full_name,
                    member_code=member_code,
                    bank_details=bank_details,
                    password=(None if is_custom_pw else pwd),
                    verify_link=verify_link,
                )
            except Exception as exc:
                logger.warning(f"[REGISTRATION WELCOME EMAIL] skipped: {exc}")
            sp_email = result.get("sponsor_email")
            if sp_email:
                try:
                    from email_service import EmailService
                    EmailService.send_email_sync(
                        [sp_email],
                        subject=f"[Wealthbridge] New Sponsored Applicant Registered ({member_code})",
                        text_body=(
                            f"Dear Cooperator,\n\n"
                            f"{full_name or 'A new applicant'} ({member_code}) has successfully registered on Wealthbridge "
                            f"using your phone number as their Sponsor.\n\n"
                            f"Once their onboarding and KYC approval are completed, your TOC referral points will be credited automatically.\n\n"
                            f"Best regards,\nWealthbridge Secretariat"
                        ),
                    )
                except Exception as exc:
                    logger.warning(f"[SPONSOR REGISTRATION EMAIL] skipped: {exc}")

        try:
            threading.Thread(target=_post_registration_side_effects, daemon=True).start()
        except Exception:
            _post_registration_side_effects()

        # Word the response using env-only email config (no DB read on the hot path).
        email_configured = False
        try:
            from email_service import EmailService
            email_configured = EmailService.is_configured()
        except Exception:
            email_configured = False

        if is_custom_pw:
            resp_msg = f"Registration successful! Member Code {member_code} assigned. You may now sign in with your chosen password."
        elif email_configured:
            resp_msg = f"Registration successful! Member Code {member_code} assigned. Your temporary password is shown below and has also been emailed to {email_addr}."
        else:
            resp_msg = f"Registration successful! Member Code {member_code} assigned. Temporary password: {pwd}. Please save it now (email delivery is not currently enabled)."
        return {
            "status": "SUCCESS",
            "member_id": result["member_id"],
            "member_code": member_code,
            "full_name": full_name,
            "default_password": pwd,
            "email_sent": bool(email_configured and not is_custom_pw and pwd),
            "is_custom_password": is_custom_pw,
            "bank_details": bank_details,
            "message": resp_msg
        }
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[REGISTRATION ERROR] Failed registration for {payload.email}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cooperative servers are temporarily unreachable (Error 503). Please check your internet connection and try again in a few moments, or contact the Secretariat (wealthbridge.coopsociety@gmail.com)."
        )

@app.get("/")
def root():
    return FileResponse(os.path.join(os.path.dirname(__file__), "index.html"))

@app.get("/lite")
def lite_root():
    """Serves the lightweight member app (v2.0) used by the mobile shell."""
    return FileResponse(
        os.path.join(os.path.dirname(__file__), "lite.html"),
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )

@app.get("/lite.js")
def lite_script():
    """Serves lite.js with no-cache headers so Android WebView picks up deploys immediately."""
    return FileResponse(
        os.path.join(os.path.dirname(__file__), "lite.js"),
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )

@app.get("/api/config")
def get_configuration(
    format: Optional[str] = Query(None, description="Set to 'full' for complete parameter objects")
):
    """Returns statutory system settings and regulatory constants."""
    try:
        if format == "full":
            return db.get_system_config_full()
        return db.get_system_config()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/admin/payment-advices/recalculate")
def recalculate_monthly_advices(
    payload: Dict[str, Any] = Body(...),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Manually recomputes monthly payment advices for a period based on statutory settings."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to recalculate advices.")
    period = payload.get("billing_period") or datetime.now().strftime("%Y-%m")
    try:
        res = db.recalculate_monthly_advices_for_period(period, officer_id=user.get("id") or 1)
        return {"status": "success", "message": f"Successfully recalculated {res.get('recalculated_count', 0)} payment advices for {period}.", "data": res}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/api/admin/config/{config_key}")
def admin_update_system_config(
    config_key: str,
    payload: UpdateSystemConfigRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Allows Administrator, Executive Officers, or Technology Systems Lead
    to update statutory parameters in the MySQL system_config table.
    """
    has_perm = (
        user.get("is_admin_only") or 
        user.get("is_executive") or 
        "configure_system" in user.get("permissions", []) or
        "manage_members" in user.get("permissions", [])
    )
    if not has_perm:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Administrative privileges required to modify statutory system parameters."
        )

    try:
        result = db.update_system_config_item(
            config_key=config_key,
            new_value=payload.config_value,
            updated_by_user_id=user["id"]
        )
        recalc_result = None
        if payload.effective_period and config_key.upper() in ("WELFARE_MONTHLY_LEVY", "SHARE_UNIT_PRICE", "REGISTRATION_FEE", "PASSBOOK_FEE"):
            try:
                recalc_result = db.recalculate_monthly_advices_for_period(payload.effective_period, officer_id=user["id"])
            except Exception as rx:
                logger.warning(f"Advice recalculation failed during config update: {rx}")
        return {"status": "success", "data": result, "recalculation": recalc_result}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/accounting/bank-debit-charges")
def estimate_bank_debit_charges(
    amount: float = Query(..., gt=0, description="Gross payout debit amount in NGN")
):
    """Calculates dynamic Polaris Bank debit charges (CAMF, Stamp Duty, VAT, Transfer Fee) based on active system_config."""
    try:
        return {"status": "success", "data": db.calculate_bank_debit_charges(amount)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/members")
def get_members(_: Dict[str, Any] = Depends(require_permission("view_all_members"))):
    """Lists all registered members with their portfolios and standing."""
    try:
        return db.list_members()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/members")
def admin_create_member(payload: AdminCreateMemberRequest, user: Dict[str, Any] = Depends(require_permission("manage_members"))):
    """Enrolls a new cooperator, assigns sequential member code, and provisions tripartite accounts."""
    try:
        return db.admin_add_member(payload.dict(), user["id"])
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# -----------------------------------------------------------------------------
# BULK COOPERATOR CSV IMPORT & DIRECTORY EXPORT (MODULE 1)
# -----------------------------------------------------------------------------
@app.post("/api/admin/members/bulk-import")
async def bulk_import_members_csv(
    file: UploadFile = File(...),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Bulk enrolls cooperators from verified CSV data:
    - Auto-generates sequential WMC-YYYY-XXX member codes.
    - Sets the configured/issued initial password (never a static default).
    - Provisions tripartite accounts (Savings, Shares, Welfare).
    - Allocates initial opening balances if provided.
    - Records forensic audit trail.
    """
    is_authorized = (
        "manage_members" in user.get("permissions", []) or
        "SUPER_ADMIN" in user.get("roles", []) or
        "GENERAL_SECRETARY" in user.get("roles", []) or
        user.get("is_executive")
    )
    if not is_authorized:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only General Secretary or Super Admin can bulk import cooperators.")

    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only standard CSV files (.csv) are supported.")

    try:
        contents = await file.read()
        text = contents.decode("utf-8-sig", errors="replace")
        csv_reader = csv.DictReader(io.StringIO(text))

        rows = []
        for r in csv_reader:
            clean_r = {k.strip(): v.strip() if isinstance(v, str) else v for k, v in r.items() if k}
            rows.append(clean_r)

        if not rows:
            raise HTTPException(status_code=400, detail="CSV file contains no data rows.")

        result = db.bulk_import_members(cooperator_rows=rows, admin_id=user["id"])
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process CSV import: {str(e)}")


def _require_secretarial_access(request: Request, token: Optional[str] = None) -> Dict[str, Any]:
    """Strictly validates that caller is General Secretary, President, or System Super Admin."""
    user = _resolve_report_user(request, token)
    roles = set(user.get("roles", []))
    if user.get("primary_role"):
        roles.add(user["primary_role"])
    if user.get("executive_portfolio"):
        roles.add(user["executive_portfolio"])
    
    is_sec_or_pres = bool(
        {"PRESIDENT", "GENERAL_SECRETARY", "SUPER_ADMIN"}.intersection(roles) or
        user.get("is_admin_only") or
        user.get("is_executive")
    )
    if not is_sec_or_pres:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access Denied: Only the General Secretary and President have authority to manage the cooperator registry and export member records."
        )
    return user


@app.get("/api/governance/signatories")
def get_active_signatories():
    """Returns dynamic authorized executive signatories (President and General Secretary) for credentials."""
    return {"status": "success", "data": db.get_active_signatories()}


@app.get("/api/admin/members/template-csv")
def download_member_import_template(
    request: Request,
    token: Optional[str] = Query(None)
):
    """Streams a standardized CSV template for bulk cooperator onboarding. Restricted to Secretariat & President."""
    _require_secretarial_access(request, token)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "first_name", "last_name", "email", "phone", "gender",
        "marital_status", "residential_address", "identification_number",
        "contribution_tier", "opening_savings", "opening_shares", "opening_welfare"
    ])
    writer.writerow([
        "Adebayo", "Ogunlesi", "adebayo.ogunlesi@example.com", "08012345678", "MALE",
        "MARRIED", "14 Victoria Island, Lagos", "12345678901",
        "STANDARD", "250000.00", "50000.00", "12000.00"
    ])
    writer.writerow([
        "Folake", "Solanke", "folake.solanke@example.com", "08098765432", "FEMALE",
        "SINGLE", "8 Ikeja GRA, Lagos", "98765432109",
        "PLUS", "500000.00", "100000.00", "12000.00"
    ])
    csv_text = output.getvalue()
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="Wealthbridge_Member_Import_Template.csv"'}
    )


@app.get("/api/admin/members/export-csv")
def export_members_directory(
    request: Request,
    token: Optional[str] = Query(None)
):
    """Streams the official RFC 4180 CSV cooperator directory. Restricted strictly to Secretariat & President."""
    _require_secretarial_access(request, token)
    try:
        csv_text = db.export_members_directory_csv()
        filename = f"Wealthbridge_Cooperators_Directory_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        return Response(
            content=csv_text,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/admin/members/{member_id}")
def admin_get_member(member_id: int, user: Dict[str, Any] = Depends(require_permission("manage_members"))):
    """Fetches complete profile record including next of kin and balances for administrative editing with NDPA 2023 masking."""
    try:
        return db.admin_get_member_full(member_id, viewer_roles=user.get("roles", []))
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/api/admin/members/{member_id}/biodata")
def admin_update_member_biodata(member_id: int, payload: AdminUpdateBiodataRequest, user: Dict[str, Any] = Depends(require_permission("manage_members"))):
    """Directly updates a member's biodata, contact details, status, or banking."""
    try:
        return db.admin_update_member_biodata(member_id, payload.dict(exclude_unset=True), user["id"])
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/members/{member_id}/reset-password")
def admin_reset_member_password(member_id: int, request: Request, user: Dict[str, Any] = Depends(require_permission("manage_members"))):
    """Resets a member's access password to a newly-issued temporary credential (emailed when configured) and revokes all active sessions."""
    try:
        result = db.admin_reset_member_password(member_id, reset_by=user["id"])
        # Revoke every active session for the member across both session stores (keep caller's current token if self-resetting).
        auth_hdr = request.headers.get("authorization", "")
        caller_token = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else None
        _revoke_sessions_for(member_id, keep_token=caller_token if str(user.get("id")) == str(member_id) else None)
        # An admin-forced password reset must also invalidate any biometric device
        # tokens the member had enrolled, forcing a fresh password re-enrolment.
        _revoke_device_tokens_for(member_id, reason="PASSWORD_RESET")
        return result
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/members/{member_id}/resend-credentials")
def admin_resend_member_credentials(member_id: int, user: Dict[str, Any] = Depends(require_permission("manage_members"))):
    """Re-issues a fresh temporary password for a member and emails it (admin convenience for delivery failures)."""
    try:
        result = db.admin_reset_member_password(member_id, reset_by=user["id"])
        _revoke_sessions_for(member_id)
        _revoke_device_tokens_for(member_id, reason="PASSWORD_RESET")
        return result
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/members/{member_id}/statement")
def get_member_statement(member_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves 360-degree consolidated financial statement for a member."""
    if member_id != user["id"] and "view_all_members" not in user["permissions"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You may only view your own statement.")
    stmt = db.get_member_statement(member_id)
    if not stmt:
        raise HTTPException(status_code=404, detail=f"Member ID {member_id} not found.")
    return stmt

@app.post("/api/contributions")
def record_contribution(payload: ContributionRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Submits a monthly remittance.
    Gated to PENDING_VERIFICATION: Logs the remittance to the Treasury reconciliation queue.
    Ledgers are credited only after bank-statement match, verified webhook, or Treasury checker approval.
    """
    try:
        res = db.log_pending_member_remittance(
            member_id=user["id"],
            total_amount=payload.total_amount,
            payment_method=payload.payment_method,
            channel_ref=payload.channel_reference,
            payment_date=payload.payment_date
        )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/onboarding", deprecated=True)
def process_onboarding(payload: OnboardingRequest, user: Dict[str, Any] = Depends(require_permission("manage_members"))):
    """Deprecated legacy MySQL stored-procedure route. Use /api/register + /api/members/{id}/upload-registration-receipt + /api/admin/approve-member."""
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail="Legacy /api/onboarding endpoint is deprecated. Use the 4-Gate Admission workflow (/api/admin/approve-member) and Remittance Console."
    )


def _consolidate_member_transactions(db, rows: List[Dict[str, Any]], member_id: int) -> List[Dict[str, Any]]:
    """Collapse a member's raw ledger lines so one actual payment renders as a
    single consolidated row. Multi-bucket splits of one remittance share a real
    ``channel_reference``; when that reference is blank the shared ``created_at``
    second is used as the batch key (see ``_consolidated_payment_key``)."""
    grouped: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for r in rows:
        try:
            gkey = db._consolidated_payment_key(r, member_id=member_id)
        except Exception:
            gkey = str(r.get("channel_reference") or r.get("transaction_ref") or r.get("id"))
        amt = round(float(r.get("amount") or 0.0), 2)
        if gkey not in grouped:
            cref = str(r.get("channel_reference") or "").strip()
            tref = str(r.get("transaction_ref") or "").strip()
            display_ref = cref if (cref and not cref.startswith("TXN-")) else (tref or gkey)
            grouped[gkey] = {
                **r,
                "transaction_ref": display_ref,
                "channel_reference": display_ref,
                "ledger_category": "CONSOLIDATED_REMITTANCE",
                "amount": 0.0,
                "breakdown_items": [],
                "distributions": [],
            }
            order.append(gkey)
        g = grouped[gkey]
        g["amount"] = round(g["amount"] + amt, 2)
        cat = str(r.get("ledger_category") or "OTHER")
        item = {"id": r.get("id"), "transaction_ref": r.get("transaction_ref"), "category": cat, "amount": amt}
        g["breakdown_items"].append(item)
        g["distributions"].append(item)
    return [grouped[k] for k in order]


@app.get("/api/transactions")
def get_transactions(
    limit: int = Query(default=50, ge=1, le=500),
    consolidated: bool = Query(default=False),
    search: Optional[str] = Query(default=None),
    since: Optional[str] = Query(default=None, description="ISO-8601; return only rows changed after this instant (offline delta sync)"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Retrieves double-entry ledger transactions.
    - Read-Only access for: Financial Secretary, Treasurer, General Secretary, Internal Auditor, President, Super Admin.
    - Consolidated=true: Groups multi-bucket lines from one remittance into a single row with itemized distribution.
    - since=ISO_TIMESTAMP: offline-first incremental delta sync (only rows created/updated after the given instant).
    """
    user_roles = set(user.get("roles", []))
    if user.get("primary_role"):
        user_roles.add(user["primary_role"])
    
    allowed_roles = {"PRESIDENT", "SUPER_ADMIN", "TREASURER", "FINANCIAL_SECRETARY", "GENERAL_SECRETARY", "INTERNAL_AUDITOR"}
    has_perm = "view_ledger_audit" in user.get("permissions", []) or bool(allowed_roles.intersection(user_roles)) or user.get("is_admin_only")

    def _apply_since(rows):
        if not (since and str(since).strip()):
            return rows
        s = str(since).strip()
        return [
            r for r in rows
            if str(r.get("updated_at") or "") > s or str(r.get("created_at") or "") > s
        ]

    try:
        if has_perm:
            return db.get_recent_transactions(limit=limit, consolidated=consolidated, search=search, since=since)
        # Standard member: return only their own recent transactions
        if hasattr(db, "fs"):
            rows = db.fs.query_eq("transactions", "member_id", int(user["id"]), limit=max(50, limit * 3))
            rows = [r for r in rows if r.get("status") != "REVERSED"]
            if search and search.strip():
                q = search.strip().lower()
                rows = [r for r in rows if q in str(r.get("transaction_ref", "")).lower() or q in str(r.get("narration", "")).lower()]
            rows = _apply_since(rows)
            rows.sort(key=lambda x: (str(x.get("created_at", "")), int(x.get("id") or 0)), reverse=True)
            if consolidated:
                rows = _consolidate_member_transactions(db, rows, int(user["id"]))
            return rows[:limit]
        pl = db.get_member_passbook_ledger(member_id=int(user["id"]))
        entries = list((pl or {}).get("entries") or [])
        entries.reverse()
        entries = _apply_since(entries)
        if consolidated:
            entries = _consolidate_member_transactions(db, entries, int(user["id"]))
        return entries[:limit]
    except Exception as e:
        logger.error(f"[GET TRANSACTIONS ERROR] {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


_MUTATION_SUCCESS_STATES = {"SUCCESS", "PROCESSED", "ALREADY_PROCESSED"}


def _assert_mutation_applied(result: Any, action: str) -> Dict[str, Any]:
    """Guard against a silent no-op masquerading as success.

    A treasury mutation must return an explicit success payload that reports at
    least one changed record. Without this check a method that writes nothing can
    still return HTTP 200 and the officer sees a green success toast while the
    member ledger is unchanged.
    """
    if not isinstance(result, dict):
        raise HTTPException(status_code=500, detail=f"{action} returned no result payload.")
    if str(result.get("status", "")).upper() not in _MUTATION_SUCCESS_STATES:
        raise HTTPException(
            status_code=500,
            detail=f"{action} did not complete: {result.get('message') or result.get('status') or 'unknown error'}.",
        )
    if int(result.get("mutated", 1)) <= 0:
        raise HTTPException(status_code=500, detail=f"{action} made no changes.")
    return result


@app.put("/api/transactions/{transaction_id}")
def modify_transaction(
    transaction_id: int,
    payload: ModifyTransactionRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    STRICTLY RESTRICTED TO CHAIRMAN (PRESIDENT) & SUPER ADMIN ONLY.
    Modifies amount or narration, recalculates ledger variance and adjusts cooperator balances.
    """
    user_roles = set(user.get("roles", []))
    if user.get("primary_role"):
        user_roles.add(user["primary_role"])

    is_chairman = "PRESIDENT" in user_roles or "SUPER_ADMIN" in user_roles or user.get("is_super_admin")
    if not is_chairman:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access Denied: Only the Chairman / President has authority to modify transactions."
        )

    try:
        officer_name = user.get("full_name") or user.get("first_name", "Chairman")
        return _assert_mutation_applied(db.update_transaction_details(
            transaction_id=transaction_id,
            officer_id=user["id"],
            officer_name=officer_name,
            new_amount=payload.amount,
            new_narration=payload.narration,
            new_payment_method=payload.payment_method,
            new_bank_name=payload.bank_name,
        ), "Transaction modification")
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[MODIFY TRANSACTION ERROR] {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/transactions/{transaction_id}")
def delete_or_reverse_transaction(
    transaction_id: int,
    payload: ReverseTransactionRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Reverses cooperator ledger balances, flags transaction as REVERSED, and writes to audit log.
    Authorized for users with 'delete_remittance' permission, President / Chairman, or Super Admin.
    """
    user_roles = set(user.get("roles", []))
    if user.get("primary_role"):
        user_roles.add(user["primary_role"])

    has_perm = (
        "delete_remittance" in user.get("permissions", [])
        or "PRESIDENT" in user_roles 
        or "SUPER_ADMIN" in user_roles 
        or user.get("is_super_admin")
    )
    if not has_perm:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access Denied: You do not have the 'delete_remittance' permission to reverse or delete transactions."
        )

    try:
        officer_name = user.get("full_name") or user.get("first_name", "Chairman")
        officer_id_clean = db._clean_officer_id(user.get("id"))
        return _assert_mutation_applied(db.reverse_or_delete_transaction(
            transaction_id=transaction_id,
            officer_id=officer_id_clean,
            officer_name=officer_name,
            reason=payload.reason
        ), "Transaction reversal")
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[REVERSE TRANSACTION ERROR] {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/members/{member_id}/profile")
def get_member_profile(member_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves full member profile, KYC progress breakdown, and next of kin with NDPA 2023 masking."""
    try:
        if member_id != user["id"] and "view_all_members" not in user["permissions"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You may only view your own profile.")
        return db.get_member_profile(member_id, viewer_roles=user.get("roles", []))
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/members/{member_id}/profile")
def update_member_profile(member_id: int, payload: ProfileUpdateRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Updates member profile, next of kin, banking, NIN, and passport photograph.
    STATUTORY GOVERNANCE: Address, phone number, and email are placed in PENDING_APPROVAL
    until signed off by the President and General Secretary.
    """
    try:
        if member_id != user["id"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You may only update your own profile.")
        data = payload.dict(exclude_unset=True)
        res = db.update_member_profile(member_id, data)
        if isinstance(res, dict) and res.get("contact_change_pending"):
            _emit_notification(
                "EXCO",
                "Pending Sensitive Data Change",
                f"{user.get('full_name') or 'A member'} ({user.get('member_code', '')}) submitted a contact/bank detail change awaiting President + General Secretary approval.",
                category="KYC_APPROVAL",
                severity="WARNING",
                target_roles=["PRESIDENT", "GENERAL_SECRETARY"],
                reference_type="MEMBER",
                reference_id=str(member_id),
                action_route="executive",
            )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/admin/pending-contact-changes")
def get_pending_contact_changes(user: Dict[str, Any] = Depends(get_current_user)):
    """PRESIDENT / GENERAL_SECRETARY / SUPER_ADMIN: Lists all contact detail modifications awaiting sign-off."""
    user_roles = set(user.get("roles", []))
    if user.get("primary_role"):
        user_roles.add(user["primary_role"])
    if not ({"PRESIDENT", "GENERAL_SECRETARY", "SUPER_ADMIN"}.intersection(user_roles) or user.get("is_admin_only")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the President, General Secretary, or Super Admin may review contact changes.")
    try:
        return db.get_pending_contact_changes()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/approve-contact-change")
def approve_contact_change(payload: ApproveContactChangeRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """PRESIDENT / GENERAL_SECRETARY: Approves queued contact modifications and promotes to live records."""
    try:
        res = db.approve_contact_change(payload.member_id, user["id"], user["roles"])
        st = str((res or {}).get("status") or "").upper()
        if st == "PENDING_SECOND_APPROVAL":
            _emit_notification(
                "MEMBER",
                "Contact / Bank Change Partially Approved",
                res.get("message") or "First executive sign-off recorded. Awaiting second approval.",
                recipient_id=payload.member_id,
                category="KYC",
                severity="INFO",
                reference_type="MEMBER",
                reference_id=str(payload.member_id),
                action_route="profile",
            )
        elif st == "SUCCESS":
            _emit_notification(
                "MEMBER",
                "Contact / Bank Change Approved",
                "Your requested contact / bank detail update has been approved by the President and General Secretary and is now live.",
                recipient_id=payload.member_id,
                category="KYC",
                severity="SUCCESS",
                reference_type="MEMBER",
                reference_id=str(payload.member_id),
                action_route="profile",
            )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/reject-contact-change")
def reject_contact_change(payload: RejectContactChangeRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """PRESIDENT / GENERAL_SECRETARY: Rejects queued contact modifications."""
    try:
        if not {"PRESIDENT", "GENERAL_SECRETARY"}.intersection(user["roles"]):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the President or General Secretary may reject contact changes.")
        res = db.reject_contact_change(payload.member_id, user["id"], payload.reason)
        _emit_notification(
            "MEMBER",
            "Contact / Bank Change Declined",
            f"Your sensitive detail update request was declined: {payload.reason or 'Please verify your details and resubmit.'}",
            recipient_id=payload.member_id,
            category="KYC",
            severity="WARNING",
            reference_type="MEMBER",
            reference_id=str(payload.member_id),
            action_route="profile",
        )
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# -----------------------------------------------------------------------------
# DYNAMIC TARGET SAVINGS LEDGERS (VOLUNTARY GOAL SAVINGS)
# -----------------------------------------------------------------------------
@app.get("/api/members/{member_id}/target-savings")
def get_member_target_savings(member_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves all voluntary target savings ledgers, progress, and transactions for a member."""
    try:
        if member_id != user["id"] and "view_all_members" not in user["permissions"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You may only view your own target savings.")
        return db.get_member_target_savings(member_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/members/{member_id}/target-savings")
def create_target_savings(member_id: int, payload: CreateTargetSavingsRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Creates a new voluntary target savings ledger chosen from standardized categories."""
    try:
        if member_id != user["id"] and "manage_members" not in user["permissions"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You may only create target savings for your own account.")
        return db.create_target_savings(member_id, payload.dict())
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/members/{member_id}/target-savings/{target_id}/deposit")
def deposit_target_savings(member_id: int, target_id: int, payload: DepositTargetSavingsRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Deposits / tops up funds into an active or matured Target Savings Ledger."""
    try:
        if member_id != user["id"] and "manage_finances" not in user["permissions"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You may only top up your own target savings.")
        return db.deposit_target_savings(
            member_id=member_id,
            target_id=target_id,
            amount=payload.amount,
            payment_method=payload.payment_method or "POLARIS_BANK_TRANSFER",
            channel_ref=payload.channel_reference,
            narration=payload.narration
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/members/{member_id}/target-savings/{target_id}/withdraw")
def withdraw_target_savings(member_id: int, target_id: int, payload: WithdrawTargetSavingsRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Processes payout of matured Target Savings to member's commercial bank.
    Enforces maturity lock: cannot withdraw before proposed maturity date.
    """
    try:
        if member_id != user["id"] and "manage_finances" not in user["permissions"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You may only withdraw from your own target savings.")
        bank_details = {
            "bank_name": payload.bank_name,
            "account_number": payload.account_number,
            "account_name": payload.account_name
        }
        return db.withdraw_target_savings(
            member_id=member_id,
            target_id=target_id,
            amount=payload.amount,
            bank_details=bank_details
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/members/{member_id}/target-savings/{target_id}/break")
def break_target_savings(
    member_id: int,
    target_id: int,
    payload: BreakTargetSavingsRequest = Body(...),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Liquidates/breaks a Target Savings vault before maturity, deducting a mandatory 10% statutory penalty.
    If matured, penalty is 0%. Net payout is credited to Regular Savings or bank account.
    """
    try:
        if member_id != user["id"] and "manage_finances" not in user.get("permissions", []) and not user.get("is_executive"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You may only liquidate your own target savings.")
        bank_details = None
        if payload.destination.upper() == "BANK":
            bank_details = {
                "bank_name": payload.bank_name,
                "account_number": payload.account_number,
                "account_name": payload.account_name
            }
        return db.break_target_savings(
            member_id=member_id,
            target_id=target_id,
            destination=payload.destination,
            bank_details=bank_details,
            officer_id=user["id"]
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/members/me/target-savings/{target_id}/break")
def break_my_target_savings(
    target_id: int,
    payload: BreakTargetSavingsRequest = Body(...),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Self-service target savings liquidation for authenticated cooperator."""
    return break_target_savings(member_id=user["id"], target_id=target_id, payload=payload, user=user)

@app.get("/api/admin/target-savings")
def get_all_target_savings(user: Dict[str, Any] = Depends(get_current_user)):
    """EXECUTIVE / AUDIT: Retrieves organization-wide target savings summary and all member ledgers."""
    try:
        if not ({"view_financial_reports", "view_ledger_audit", "manage_finances"}.intersection(user["permissions"]) or user.get("is_executive")):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied. Requires executive or financial oversight permissions.")
        return db.get_all_target_savings_summary()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# -----------------------------------------------------------------------------
# GROUP TARGET SAVINGS (COLLABORATIVE SAVINGS, 5+ MEMBERS, CHAIRMAN APPROVAL)
# -----------------------------------------------------------------------------
@app.get("/api/group-target-savings/member-candidates")
def get_group_target_member_candidates(user: Dict[str, Any] = Depends(get_current_user)):
    """Lists active cooperative members available to invite to a Group Target Savings."""
    try:
        all_members = db.get_all_members(limit=500) if hasattr(db, "get_all_members") else db.fs.list_collection("members", page_size=500)
        uid = int(user["id"])
        candidates = []
        for m in all_members:
            if int(m.get("id") or 0) == uid or str(m.get("status") or "ACTIVE").upper() in ("EXITED", "SUSPENDED", "REJECTED"):
                continue
            fname = str(m.get("full_name") or "").strip() or f"{m.get('first_name') or ''} {m.get('last_name') or ''}".strip()
            candidates.append({
                "id": int(m["id"]),
                "full_name": fname or str(m.get("member_code") or f"Member #{m.get('id')}"),
                "member_code": m.get("member_code") or "",
            })
        candidates.sort(key=lambda x: x["full_name"].lower())
        return {"status": "success", "data": candidates}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/group-target-savings/mine")
def get_my_group_targets(user: Dict[str, Any] = Depends(get_current_user)):
    try:
        return {"status": "success", "data": db.get_member_group_targets(int(user["id"]))}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/group-target-savings/open")
def get_open_group_targets(user: Dict[str, Any] = Depends(get_current_user)):
    try:
        return {"status": "success", "data": db.get_open_group_targets(int(user["id"]))}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/group-target-savings/by-code/{invite_code}")
def preview_group_target_by_code(invite_code: str, user: Dict[str, Any] = Depends(get_current_user)):
    try:
        return {"status": "success", "data": db.get_group_target_by_code(invite_code, viewer_member_id=int(user["id"]))}
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/group-target-savings")
def create_group_target(payload: CreateGroupTargetSavingsRequest, user: Dict[str, Any] = Depends(get_current_user)):
    try:
        return db.create_group_target(
            creator_member_id=int(user["id"]),
            title=payload.title,
            target_type=payload.target_type,
            target_amount=payload.target_amount,
            maturity_date=payload.maturity_date,
            invitee_member_ids=payload.invitee_member_ids,
            suggested_monthly_amount=payload.suggested_monthly_amount or 0.0,
            include_in_advice=payload.include_in_advice,
            payout_mode=payload.payout_mode,
            beneficiary_details=payload.beneficiary_details,
            is_open_to_coop=payload.is_open_to_coop,
            description=payload.description or "",
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/group-target-savings/{group_id}/invite")
def invite_to_group_target(group_id: int, payload: GroupTargetInviteRequest, user: Dict[str, Any] = Depends(get_current_user)):
    try:
        return db.invite_to_group_target(group_id, int(user["id"]), payload.invitee_member_ids)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/group-target-savings/{group_id}/respond")
def respond_group_target_invite(group_id: int, payload: GroupTargetRespondRequest, user: Dict[str, Any] = Depends(get_current_user)):
    try:
        return db.respond_group_target_invite(group_id, int(user["id"]), payload.accept)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/group-target-savings/join-by-code")
def join_group_target_by_code(payload: GroupTargetJoinRequest, user: Dict[str, Any] = Depends(get_current_user)):
    try:
        return db.join_group_target(member_id=int(user["id"]), invite_code=payload.invite_code)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/group-target-savings/{group_id}/join")
def join_or_request_group_target(group_id: int, payload: GroupTargetJoinRequest = Body(default=GroupTargetJoinRequest()), user: Dict[str, Any] = Depends(get_current_user)):
    try:
        return db.join_group_target(member_id=int(user["id"]), group_id=group_id, invite_code=payload.invite_code)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/group-target-savings/{group_id}/requests/{target_member_id}/review")
def review_group_join_request(group_id: int, target_member_id: int, payload: GroupTargetRespondRequest, user: Dict[str, Any] = Depends(get_current_user)):
    try:
        return db.review_group_join_request(group_id, target_member_id, int(user["id"]), payload.accept)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/group-target-savings/{group_id}/deposit")
def deposit_group_target(group_id: int, payload: DepositTargetSavingsRequest, user: Dict[str, Any] = Depends(get_current_user)):
    try:
        return db.deposit_group_target(
            group_id=group_id,
            member_id=int(user["id"]),
            amount=payload.amount,
            channel_reference=payload.channel_reference or "",
            payment_method=payload.payment_method or "POLARIS_BANK_TRANSFER",
            narration=payload.narration,
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/group-target-savings/{group_id}/break")
def break_group_target_member(group_id: int, payload: BreakTargetSavingsRequest = Body(...), user: Dict[str, Any] = Depends(get_current_user)):
    try:
        bank_details = None
        if payload.destination.upper() == "BANK":
            bank_details = {"bank_name": payload.bank_name, "account_number": payload.account_number, "account_name": payload.account_name}
        return db.break_group_target_member(
            group_id=group_id,
            member_id=int(user["id"]),
            destination=payload.destination,
            bank_details=bank_details,
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/admin/group-target-savings")
def get_all_group_targets_admin(user: Dict[str, Any] = Depends(get_current_user)):
    try:
        if not ({"view_financial_reports", "view_ledger_audit", "manage_finances"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied. Executive permissions required.")
        return {"status": "success", "data": db.get_all_group_targets_admin()}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/admin/group-target-savings/{group_id}/review")
def admin_review_group_target(group_id: int, payload: GroupTargetAdminReviewRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Strictly restricted to President (Chairman) & Super Admin."""
    user_roles = set(user.get("roles", []))
    if user.get("primary_role"):
        user_roles.add(user["primary_role"])
    if "PRESIDENT" not in user_roles and "SUPER_ADMIN" not in user_roles and not user.get("is_super_admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the President (Chairman) can approve or reject Group Target Savings.")
    try:
        return db.admin_review_group_target(group_id=group_id, officer_id=user["id"], approve=payload.approve, reason=payload.reason or "")
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/admin/group-target-savings/{group_id}/payout")
def payout_matured_group_target(group_id: int, payload: GroupTargetPayoutRequest = Body(default=GroupTargetPayoutRequest()), user: Dict[str, Any] = Depends(get_current_user)):
    user_roles = set(user.get("roles", []))
    if user.get("primary_role"):
        user_roles.add(user["primary_role"])
    if "PRESIDENT" not in user_roles and "SUPER_ADMIN" not in user_roles and "TREASURER" not in user_roles and not user.get("is_super_admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Chairman or Treasurer authorization required for group maturity payout.")
    try:
        return db.payout_matured_group_target(group_id=group_id, officer_id=user["id"], destination=payload.destination)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# -----------------------------------------------------------------------------
# VERIFYME NG PROXY ENDPOINTS (Bank List & NUBAN Account Name Resolution)
# -----------------------------------------------------------------------------
@app.get("/api/verifyme/banks")
def get_nigerian_banks(user: Dict[str, Any] = Depends(get_current_user)):
    """
    Returns the full list of Nigerian commercial banks and microfinance banks,
    merged from VerifyMe's /banks and /bvn-nuban/banks endpoints, sorted
    alphabetically by name. Used by the KYC bank selector.
    """
    try:
        banks = _fetch_verifyme_banks()
        return {"status": "success", "count": len(banks), "data": banks}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch bank list: {str(e)[:200]}")


@app.get("/api/verifyme/account")
def verify_account_name(
    bank_code: str = Query(..., description="Bank code from the banks list"),
    account_number: str = Query(..., description="10-digit NUBAN account number"),
    user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Resolves the account holder name for a given bank code and NUBAN account
    number via VerifyMe. Used in the KYC flow to auto-fill the correct account
    name and prevent payout errors.
    """
    try:
        result = _fetch_verifyme_account_name(bank_code, account_number)
        return {"status": "success", "data": result}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Account verification failed: {str(e)[:200]}")


# -----------------------------------------------------------------------------
# GTSQUAD PAYMENT GATEWAY (Squad by GTCO / HabariPay)
# -----------------------------------------------------------------------------
from squad_service import SquadService
from vtpass_service import VTpassService


def _vending_service():
    prov = os.getenv("VENDING_PROVIDER", "").strip().lower()
    if prov == "vtpass" or (prov != "squad" and VTpassService.is_configured()):
        return VTpassService
    return SquadService
from email_service import dispatch_notification_email, dispatch_login_alert_email

@app.get("/api/squad/public-key")
def get_squad_public_key():
    """Returns the active GTSquad Public Key for front-end widget checkout."""
    return {"status": "success", "public_key": SquadService.get_public_key()}


@app.get("/api/squad/banks")
def get_squad_banks(user: Dict[str, Any] = Depends(get_current_user)):
    """Returns list of Nigerian commercial & microfinance banks via GTSquad."""
    try:
        banks = SquadService.get_banks()
        return {"status": "success", "count": len(banks), "data": banks}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/squad/resolve-account")
def resolve_squad_account(
    bank_code: str = Query(..., description="Bank NIP code"),
    account_number: str = Query(..., description="10-digit NUBAN"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Resolves bank account holder name enquiry via GTSquad NIP."""
    try:
        result = SquadService.resolve_account_number(account_number=account_number, bank_code=bank_code)
        return {"status": "success", "data": result}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# -----------------------------------------------------------------------------
# BILL PAYMENTS (UTILITIES) — VENDING + PAY-LATER ("DATA_UTILITY_LOAN")
# -----------------------------------------------------------------------------
_VENDING_SERVICES = {"AIRTIME", "DATA", "ELECTRICITY", "CABLE"}
_VENDING_REF_PREFIX = {"AIRTIME": "WB-BP-AIR", "DATA": "WB-BP-DAT",
                       "ELECTRICITY": "WB-BP-ELE", "CABLE": "WB-BP-CAB"}


def _vending_reference(service: str) -> str:
    prefix = _VENDING_REF_PREFIX.get(str(service or "").upper(), "WB-BP")
    return f"{prefix}-{datetime.now().year}-{secrets.token_hex(4).upper()}"


def _vending_status(data: Any) -> str:
    """Normalises a Squad vending payload to SUCCESS | FAILED | PENDING."""
    if not isinstance(data, dict):
        return "PENDING"
    s = str(data.get("transaction_status") or data.get("status") or "").upper()
    if "SUCCESS" in s:
        return "SUCCESS"
    if "FAIL" in s or "REVERS" in s or "DECLIN" in s:
        return "FAILED"
    return "PENDING"


def _vending_poll_final(merchant_reference: str, attempts: int = 5, delay: float = 2.0) -> Dict[str, Any]:
    """Polls a PENDING/202 vend to finality. Never re-vends."""
    last: Dict[str, Any] = {}
    for _ in range(max(1, attempts)):
        res = _vending_service().get_vending_transaction(merchant_reference)
        if res.get("status") != "success":
            break
        last = res
        if _vending_status(res.get("data")) != "PENDING":
            return res
        time.sleep(delay)
    return last


def _resolve_data_bundle_amount(network: Optional[str], bundle_code: Optional[str]) -> float:
    """Looks up a data bundle's price from Squad's catalogue."""
    try:
        bundles = _vending_service().list_data_bundles(network or "").get("data") or []
        for b in bundles:
            code = str(b.get("bundle_code") or b.get("code") or b.get("id") or "")
            if code == str(bundle_code):
                return float(b.get("amount") or b.get("price") or 0)
    except Exception:
        pass
    return 0.0


def _vending_execute_line(service: str, line: Dict[str, Any]) -> Dict[str, Any]:
    """
    Executes Squad vending for ONE line. Returns
    {status: SUCCESS|PENDING|FAILED|ERROR, data, merchant_reference, customer_name}.
    Electricity/Cable perform a lookup first to obtain the single-use validation_token.
    """
    service = str(service or "").upper()
    ref = line.get("ref")
    cust = str(line.get("customer_identifier") or "").strip()
    customer_name = None
    try:
        if service == "AIRTIME":
            res = _vending_service().purchase_airtime(line.get("network"), cust, line.get("amount"), ref)
        elif service == "DATA":
            res = _vending_service().purchase_data(line.get("network"), cust, line.get("bundle_code"), ref, amount_naira=line.get("amount"))
        else:
            svc_path = "electricity" if service == "ELECTRICITY" else "cabletv"
            squad_svc = "ELECTRICITY" if service == "ELECTRICITY" else "CABLE"
            look_body = {
                "service": squad_svc,
                "provider": line.get("provider"),
                "customer_identifier": cust,
            }
            if service == "ELECTRICITY":
                look_body["context"] = {"meter_type": line.get("meter_type") or "prepaid"}
            look = _vending_service().lookup_bill_customer(svc_path, look_body)
            if look.get("status") != "success":
                return {"status": "ERROR", "message": look.get("message") or "Customer lookup failed.", "data": {}}
            ldata = look.get("data") or {}
            customer_name = ldata.get("customer_name")
            vend_body = {
                "validation_token": ldata.get("validation_token"),
                "service": squad_svc,
                "amount": int(round(float(line.get("amount") or 0) * 100)),
                "customer": {
                    "phone_number": str(line.get("customer_phone") or "08000000000").strip(),
                    "email": str(line.get("customer_email") or "wealthbridge.coopsociety@gmail.com").strip(),
                },
            }
            if line.get("product_code"):
                vend_body["products"] = [{"code": line.get("product_code")}]
            res = _vending_service().vend_bill(vend_body)

        if res.get("status") != "success":
            return {"status": "ERROR", "message": res.get("message") or "Vending failed.", "data": {}}
        data = res.get("data") or {}
        st = _vending_status(data)
        merchant_ref = str(data.get("merchant_reference") or ref)
        if st == "PENDING":
            polled = _vending_poll_final(merchant_ref)
            if polled.get("status") == "success":
                data = polled.get("data") or data
                st = _vending_status(data)
        if st == "SUCCESS":
            return {"status": "SUCCESS", "data": data, "merchant_reference": merchant_ref, "customer_name": customer_name}
        if st == "PENDING":
            return {"status": "PENDING", "data": data, "merchant_reference": merchant_ref, "customer_name": customer_name}
        return {"status": "FAILED", "message": data.get("message") or "Vending failed.", "data": data}
    except Exception as e:
        return {"status": "ERROR", "message": str(e)[:200], "data": {}}


@app.get("/api/vending/data-bundles")
def vending_data_bundles(network: str = Query(..., description="MTN | AIRTEL | GLO | 9MOBILE"),
                         user: Dict[str, Any] = Depends(get_current_user)):
    """Data bundle catalogue for a given network."""
    return _vending_service().list_data_bundles(network)


@app.get("/api/vending/electricity-providers")
def vending_electricity_providers(user: Dict[str, Any] = Depends(get_current_user)):
    """List of electricity distribution companies (discos)."""
    return _vending_service().list_electricity_providers()


@app.get("/api/vending/products")
def vending_products(service: str = Query(..., description="cabletv | electricity"),
                     provider: str = Query(..., description="DSTV | GOTV | STARTIMES | disco code"),
                     user: Dict[str, Any] = Depends(get_current_user)):
    """Cable bouquet / electricity product catalogue."""
    return _vending_service().list_bill_products(service, provider)


@app.post("/api/vending/lookup")
def vending_lookup(payload: VendingLookupRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Validates a meter/smartcard and returns the customer name + validation_token."""
    service = str(payload.service or "").upper()
    if service not in _VENDING_SERVICES:
        raise HTTPException(status_code=400, detail="Unsupported service.")
    if service in ("AIRTIME", "DATA"):
        return {"status": "success", "data": {"customer_identifier": payload.customer_identifier,
                                              "customer_name": None, "validation_token": None}}
    svc_path = "electricity" if service == "ELECTRICITY" else "cabletv"
    squad_svc = "ELECTRICITY" if service == "ELECTRICITY" else "CABLE"
    body = {
        "service": squad_svc,
        "provider": payload.provider,
        "customer_identifier": payload.customer_identifier,
    }
    if service == "ELECTRICITY":
        body["context"] = {"meter_type": payload.meter_type or "prepaid"}
    return _vending_service().lookup_bill_customer(svc_path, body)


@app.get("/api/vending/eligibility")
def vending_eligibility(user: Dict[str, Any] = Depends(get_current_user)):
    """The member's live Bill Payments envelope (limit = min(5% savings, ₦50,000))."""
    return {"status": "success", "data": db.get_member_utility_eligibility(user["id"])}


@app.get("/api/vending/history")
def vending_history(user: Dict[str, Any] = Depends(get_current_user)):
    """The member's own utility purchase history."""
    return {"status": "success", "data": db.list_member_bill_payments(user["id"])}


@app.post("/api/vending/purchase")
def vending_purchase(payload: VendingPurchaseRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Single utility purchase. Enforces the vending envelope BEFORE any Squad call,
    books the amount as an immediately-ACTIVE Data/Utility Loan on SUCCESS, and
    is idempotent on the client reference.
    """
    service = str(payload.service or "").upper()
    if service not in _VENDING_SERVICES:
        raise HTTPException(status_code=400, detail="Unsupported service.")
    if not str(payload.customer_identifier or "").strip():
        raise HTTPException(status_code=400, detail="A recipient phone / meter / smartcard number is required.")
    if service == "DATA" and not payload.bundle_code:
        raise HTTPException(status_code=400, detail="A data bundle must be selected.")

    amount = float(payload.amount or 0)
    if service == "DATA" and amount <= 0:
        amount = _resolve_data_bundle_amount(payload.network, payload.bundle_code)
    if amount <= 0:
        raise HTTPException(status_code=400, detail="A valid amount is required.")

    elig = db.get_member_utility_eligibility(user["id"])
    if not elig.get("enabled"):
        raise HTTPException(status_code=400, detail=elig.get("message") or "Bill Payments is unavailable.")
    if not elig.get("eligible"):
        raise HTTPException(status_code=400, detail=elig.get("message") or "You are not yet eligible for Bill Payments.")
    if amount > float(elig.get("remaining") or 0) + 0.001:
        raise HTTPException(
            status_code=400,
            detail=f"Amount (NGN {amount:,.2f}) exceeds your available Bill Payments headroom of "
                   f"NGN {float(elig.get('remaining') or 0):,.2f}. Repay your outstanding Data/Utility "
                   f"Loan to free up more.",
        )

    ref = (payload.reference or _vending_reference(service)).strip()
    created = db.create_bill_payment(
        reference=ref, member_id=user["id"], service=service, provider=payload.provider,
        customer_identifier=payload.customer_identifier, recipient_label=payload.recipient_label,
        amount=amount, status="PENDING", merchant_reference=ref, member_code=user.get("member_code"),
    )
    if created.get("status") == "EXISTS":
        return {"status": "success", "idempotent": True, "reference": ref,
                "message": "This purchase was already submitted."}

    exec_res = _vending_execute_line(service, {
        "ref": ref, "network": payload.network, "provider": payload.provider,
        "customer_identifier": payload.customer_identifier, "meter_type": payload.meter_type,
        "bundle_code": payload.bundle_code, "product_code": payload.product_code, "amount": amount,
        "customer_phone": user.get("phone") or "08000000000",
        "customer_email": user.get("email") or "wealthbridge.coopsociety@gmail.com",
    })
    vstatus = exec_res.get("status")
    data = exec_res.get("data") or {}
    meta_json = json.dumps(data, default=str)

    if vstatus == "SUCCESS":
        loan = db.create_active_utility_loan(
            user["id"], amount, ref, source_vending_ref=ref,
            narration=f"{service.title()} purchase — {payload.customer_identifier}",
        )
        db.finalize_bill_payment(ref, "SUCCESS",
                                 squad_reference=str(exec_res.get("merchant_reference") or ref),
                                 merchant_reference=ref, meta_json=meta_json, loan_id=loan.get("id"))
        return {"status": "success", "data": {**data, "reference": ref, "service": service,
                                              "recipient": payload.customer_identifier,
                                              "customer_name": exec_res.get("customer_name"),
                                              "amount": amount},
                "loan": loan, "eligibility": db.get_member_utility_eligibility(user["id"])}
    if vstatus == "PENDING":
        db.finalize_bill_payment(ref, "PENDING", meta_json=meta_json)
        return {"status": "pending", "reference": ref,
                "message": "Your purchase is being processed. It will complete shortly."}
    db.finalize_bill_payment(ref, "FAILED", meta_json=meta_json)
    raise HTTPException(status_code=400, detail=exec_res.get("message") or "Vending failed.")


@app.post("/api/vending/purchase-bulk")
def vending_purchase_bulk(payload: VendingBulkRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Bulk Airtime/Data purchase. Validates the batch TOTAL against the envelope,
    vends each line, groups them under one batch_reference and books ONE
    aggregated Data/Utility Loan for the batch.
    """
    service = str(payload.service or "").upper()
    if service not in ("AIRTIME", "DATA"):
        raise HTTPException(status_code=400, detail="Bulk purchase is available for Airtime and Data only.")
    items = payload.items or []
    if not items:
        raise HTTPException(status_code=400, detail="At least one recipient is required.")

    line_amounts: List[float] = []
    total = 0.0
    for it in items:
        if not str(it.customer_identifier or "").strip():
            raise HTTPException(status_code=400, detail="Every line requires a recipient number.")
        amt = float(it.amount or 0)
        if service == "DATA" and amt <= 0:
            amt = _resolve_data_bundle_amount(payload.network, it.bundle_code)
        if amt <= 0:
            raise HTTPException(status_code=400, detail="Every line requires a valid amount.")
        line_amounts.append(amt)
        total += amt

    elig = db.get_member_utility_eligibility(user["id"])
    if not elig.get("enabled") or not elig.get("eligible"):
        raise HTTPException(status_code=400, detail=elig.get("message") or "You are not eligible for Bill Payments.")
    if total > float(elig.get("remaining") or 0) + 0.001:
        raise HTTPException(
            status_code=400,
            detail=f"Batch total (NGN {total:,.2f}) exceeds your available Bill Payments headroom of "
                   f"NGN {float(elig.get('remaining') or 0):,.2f}. Repay your outstanding Data/Utility "
                   f"Loan to free up more.",
        )

    batch_ref = (payload.reference or f"WB-BPB-{datetime.now().year}-{secrets.token_hex(4).upper()}").strip()
    results: List[Dict[str, Any]] = []
    success_total = 0.0
    for idx, it in enumerate(items):
        line_ref = f"{batch_ref}-{idx + 1}"
        db.create_bill_payment(
            reference=line_ref, member_id=user["id"], service=service, provider=payload.provider,
            customer_identifier=it.customer_identifier, recipient_label=it.recipient_label,
            amount=line_amounts[idx], status="PENDING", batch_reference=batch_ref,
            merchant_reference=line_ref, member_code=user.get("member_code"),
        )
        exec_res = _vending_execute_line(service, {
            "ref": line_ref, "network": payload.network, "provider": payload.provider,
            "customer_identifier": it.customer_identifier, "bundle_code": it.bundle_code,
            "amount": line_amounts[idx],
        })
        vstatus = exec_res.get("status")
        meta_json = json.dumps(exec_res.get("data") or {}, default=str)
        if vstatus == "SUCCESS":
            success_total += line_amounts[idx]
            db.finalize_bill_payment(line_ref, "SUCCESS",
                                     squad_reference=str(exec_res.get("merchant_reference") or line_ref),
                                     merchant_reference=line_ref, meta_json=meta_json)
        elif vstatus == "PENDING":
            db.finalize_bill_payment(line_ref, "PENDING", meta_json=meta_json)
        else:
            db.finalize_bill_payment(line_ref, "FAILED", meta_json=meta_json)
        results.append({"reference": line_ref, "recipient": it.customer_identifier,
                        "amount": line_amounts[idx], "status": vstatus,
                        "message": exec_res.get("message")})

    loan = None
    if success_total > 0:
        loan = db.create_active_utility_loan(
            user["id"], round(success_total, 2), batch_ref, source_vending_ref=batch_ref,
            narration=f"Bulk {service.title()} purchase — {sum(1 for r in results if r['status'] == 'SUCCESS')} line(s)",
        )
        db.link_bill_payments_batch(batch_ref, loan.get("id"))
    return {"status": "success", "batch_reference": batch_ref, "results": results,
            "batch_total": round(success_total, 2), "loan": loan,
            "eligibility": db.get_member_utility_eligibility(user["id"])}


# ── Executive utility monitoring desk (exec-only) ────────────────────────────
@app.get("/api/admin/squad/balance")
def admin_squad_balance(user: Dict[str, Any] = Depends(require_permission("view_executive_console"))):
    """Cooperative Squad merchant wallet balance (amounts in KOBO + naira)."""
    res = _vending_service().get_merchant_balance()
    if res.get("status") != "success":
        raise HTTPException(status_code=400, detail=res.get("message") or "Could not reach vending provider.")
    return {"status": "success", "data": res}


@app.get("/api/admin/vending/transactions")
def admin_vending_transactions(
    service: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    member: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    page: int = 1,
    per_page: int = 50,
    user: Dict[str, Any] = Depends(require_permission("view_executive_console")),
):
    """Paginated, filterable list of every utility purchase for the monitoring desk."""
    return db.list_all_bill_payments(service=service, status=status_filter, member_query=member,
                                     date_from=date_from, date_to=date_to, page=page, per_page=per_page)


@app.get("/api/admin/vending/summary")
def admin_vending_summary(date_from: Optional[str] = None, date_to: Optional[str] = None,
                          user: Dict[str, Any] = Depends(require_permission("view_executive_console"))):
    """Period totals, spend by service, and outstanding utility-loan exposure."""
    return db.get_vending_summary(date_from=date_from, date_to=date_to)


@app.post("/api/squad/initialize")
def initialize_squad_payment(payload: InitializePaymentRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Initializes a GTSquad checkout session."""
    try:
        email = user.get("email") or "wealthbridge.coopsociety@gmail.com"
        meta = {
            "member_id": user["id"],
            "member_code": user.get("member_code"),
            "purpose": payload.purpose,
            "target_id": payload.target_id
        }
        res = SquadService.initialize_transaction(
            email=email,
            amount=payload.amount,
            callback_url=payload.callback_url,
            metadata=meta
        )
        # Register the reference in the reconciliation store so a missed or delayed
        # webhook can still be credited by the scheduled Squad reconciliation job.
        try:
            ref = res.get("transaction_ref") or res.get("reference")
            if ref:
                db.record_squad_pending_payment(
                    reference=ref,
                    member_id=user.get("id"),
                    member_code=user.get("member_code"),
                    amount_ngn=payload.amount,
                    purpose=payload.purpose,
                    source="INIT",
                )
        except Exception as _pending_err:
            logger.warning(f"[Squad Pending] initialize registration notice: {_pending_err}")
        return {"status": "success", "data": res}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/squad/verify/{reference}")
def verify_squad_payment(reference: str, member_id: Optional[str] = None, user: Dict[str, Any] = Depends(get_current_user)):
    """Verifies a GTSquad transaction and credits cooperator ledger idempotently with strict ownership validation.

    Executives / Treasury officers may pass `member_id` to reclaim a payment on behalf of a
    cooperator when the Squad reference carries no member metadata (the officer acts as the
    fallback target). Members cannot use this parameter: their own reference in Squad metadata
    always takes precedence for them.
    """
    try:
        res = SquadService.verify_transaction(reference)
        data = res.get("data") or {}
        trans_status = data.get("transaction_status") or res.get("transaction_status") or ""
        if str(trans_status).lower() == "success":
            gross_kobo = data.get("transaction_amount") or data.get("amount") or 0
            net_kobo = data.get("merchant_amount") or gross_kobo
            fee_kobo = max(0, int(float(gross_kobo)) - int(float(net_kobo)))
            raw_meta = data.get("meta") or {}
            target_member_id = None
            if isinstance(raw_meta, dict):
                target_member_id = raw_meta.get("member_id")

            is_finance_officer = bool(user.get("is_executive") or "manage_finances" in user.get("permissions", []))

            # Executive reclaim: when Squad carried no member on the reference, an authorized
            # officer may direct the credit to an explicitly selected cooperator.
            if target_member_id is None and is_finance_officer:
                requested = str(member_id).strip() if member_id not in (None, "") else ""
                if requested and requested.lower() not in ("undefined", "null"):
                    target_member_id = requested

            # Anti-IDOR: Prevent caller from stealing another member's transaction reference
            if target_member_id is not None and not _user_is_member(user, target_member_id):
                if not is_finance_officer:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Payment verification failed: transaction reference does not belong to your account."
                    )
            
            crediting_member_id = target_member_id if target_member_id is not None else user.get("id")
            meta_purpose = raw_meta.get("purpose", "SAVINGS") if isinstance(raw_meta, dict) else "SAVINGS"
            if str(meta_purpose or "").strip().upper() in ("REGISTRATION FEE", "REGISTRATION"):
                reg_res = db.confirm_squad_registration_payment(
                    member_id=int(crediting_member_id),
                    transaction_ref=reference,
                    amount_paid=round(float(net_kobo) / 100.0, 2),
                )
                return {
                    "status": "success",
                    "data": res,
                    "credit_result": {
                        "status": "SUCCESS",
                        "member_id": crediting_member_id,
                        "purpose": "REGISTRATION",
                        "registration": reg_res,
                    },
                }
            event_data = {
                "reference": reference,
                "amount": net_kobo,
                "merchant_amount": net_kobo,
                "transaction_amount": gross_kobo,
                "charge_amount": fee_kobo,
                "customer": {"email": user.get("email")},
                "metadata": {
                    "member_id": crediting_member_id,
                    "purpose": meta_purpose
                }
            }
            credit_res = db.record_squad_webhook_credit("charge.success", event_data)
            if isinstance(credit_res, dict) and credit_res.get("status") == "SUCCESS" and credit_res.get("member_id"):
                _emit_notification(
                    "MEMBER",
                    "Online Payment Credited",
                    f"Your Squad payment (Ref: {reference}, NGN {float(credit_res.get('amount_ngn') or 0):,.2f}) has been credited to your cooperative ledger.",
                    recipient_id=credit_res["member_id"],
                    category="PAYMENT",
                    severity="SUCCESS",
                    reference_type="SQUAD",
                    reference_id=reference,
                    action_route="dues",
                )
                try:
                    db.mark_squad_pending_payment(
                        reference, "CREDITED",
                        member_id=credit_res.get("member_id"),
                        amount_ngn=credit_res.get("amount_ngn"),
                    )
                except Exception:
                    pass
            return {"status": "success", "data": res, "credit_result": credit_res}
        return {"status": "success", "data": res}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/squad/webhook")
async def squad_webhook(request: Request):
    """Receives automated webhooks from GTSquad (HMAC-SHA512 verified)."""
    signature = request.headers.get("x-squad-encrypted-body", "") or request.headers.get("x-squad-signature", "")
    body_bytes = await request.body()
    if not signature or not SquadService.verify_webhook_signature(body_bytes, signature):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing GTSquad cryptographic webhook signature.")
    try:
        import json
        payload = json.loads(body_bytes.decode("utf-8"))
        event = payload.get("Event", "") or payload.get("event", "charge.success")
        data = payload.get("Body", {}) or payload.get("data", {})
        if "refund" in str(event).lower():
            result = db.record_squad_refund_debit(event, data)
            if isinstance(result, dict) and result.get("status") == "SUCCESS" and result.get("member_id"):
                _emit_notification(
                    "MEMBER",
                    "Squad Refund Processed",
                    f"Refund for Squad Ref {result.get('reference')} (NGN {float(result.get('refunded_ngn') or 0):,.2f}) has been posted to your cooperative ledger.",
                    recipient_id=result["member_id"],
                    category="PAYMENT",
                    severity="WARNING",
                    reference_type="SQUAD_REFUND",
                    reference_id=str(result.get("reference") or ""),
                    action_route="dues",
                )
        else:
            result = db.record_squad_webhook_credit(event, data)
            if isinstance(result, dict) and result.get("status") == "SUCCESS" and result.get("member_id"):
                _emit_notification(
                    "MEMBER",
                    "Online Payment Credited",
                    f"Your Squad payment (Ref: {result.get('reference')}, NGN {float(result.get('amount_ngn') or 0):,.2f}) has been credited to your cooperative ledger.",
                    recipient_id=result["member_id"],
                    category="PAYMENT",
                    severity="SUCCESS",
                    reference_type="SQUAD",
                    reference_id=str(result.get("reference") or ""),
                    action_route="dues",
                )
                try:
                    db.mark_squad_pending_payment(
                        result.get("reference"), "CREDITED",
                        member_id=result.get("member_id"),
                        amount_ngn=result.get("amount_ngn"),
                    )
                except Exception:
                    pass
        return {"status": "success", "result": result}
    except Exception as e:
        print(f"[Squad Webhook Notice] {e}")
        return {"status": "received"}


@app.post("/api/vtpass/webhook")
async def vtpass_webhook(request: Request):
    """Receives VTpass transaction/variation-update webhooks and returns VTpass's required ack."""
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    if isinstance(payload, dict):
        event_type = payload.get("type", "unknown")
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        req_id = data.get("requestId") or payload.get("requestId") or ""
        tx_status = (data.get("content") or {}).get("transactions", {}).get("status") or data.get("status") or ""
        code = data.get("code") or ""
        print(f"[VTpass Webhook] type={event_type} requestId={req_id} code={code} status={tx_status}")
    return {"response": "success"}


def _parse_pending_ts(value: Any) -> Optional[datetime]:
    """Parses a stored pending-payment timestamp into a naive UTC datetime."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


@app.post("/api/squad/reconcile")
async def reconcile_squad_payments(
    request: Request,
    max_age_hours: int = 72,
    min_age_minutes: int = 5,
    limit: int = 100,
):
    """Scheduled reconciliation for Squad online payments.

    Re-verifies every stale (still uncredited) Squad reference directly against the
    gateway and credits any that have since settled, so a missed or delayed webhook
    never leaves a cooperator uncredited. Idempotent: the credit path refuses to post
    the same reference twice.

    Guarded by the shared-secret header `x-reconcile-secret` (or `?secret=`), compared
    against the RECONCILE_SECRET environment variable (falls back to SESSION_SECRET).
    Intended to be invoked by a Render Cron Job, e.g.:
        curl -fsS -X POST "https://wealthbridge-app.onrender.com/api/squad/reconcile" \
             -H "x-reconcile-secret: $RECONCILE_SECRET"
    """
    expected = (os.getenv("RECONCILE_SECRET") or os.getenv("SESSION_SECRET") or "").strip()
    provided = (request.headers.get("x-reconcile-secret") or request.query_params.get("secret") or "").strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Reconciliation is disabled: set RECONCILE_SECRET (or SESSION_SECRET) on the server.",
        )
    if not provided or not secrets.compare_digest(provided, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing reconciliation secret.")

    try:
        pending = db.list_squad_pending_payments(statuses=("PENDING", "UNMATCHED"), limit=max(1, min(int(limit), 200)))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Could not read pending payments: {e}")

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    scanned = credited = still_pending = failed = errors = 0
    results: List[Dict[str, Any]] = []

    for p in pending:
        ref = str(p.get("reference") or "").strip()
        if not ref:
            continue
        created = _parse_pending_ts(p.get("created_at"))
        if created is not None:
            age_minutes = (now_utc - created).total_seconds() / 60.0
            # Skip references younger than the guard so an in-flight webhook/verify wins.
            if age_minutes < float(min_age_minutes):
                continue
            if max_age_hours and age_minutes > float(max_age_hours) * 60:
                db.mark_squad_pending_payment(ref, "ABANDONED", note=f"Exceeded {max_age_hours}h reconciliation window.")
                results.append({"reference": ref, "outcome": "ABANDONED"})
                continue
        scanned += 1
        try:
            res = SquadService.verify_transaction(ref)
            data = res.get("data") or {}
            tstat = str(data.get("transaction_status") or res.get("transaction_status") or "").lower()
            if tstat == "success":
                gross_kobo = data.get("transaction_amount") or data.get("amount") or 0
                net_kobo = data.get("merchant_amount") or gross_kobo
                fee_kobo = max(0, int(float(gross_kobo)) - int(float(net_kobo)))
                raw_meta = data.get("meta") or {}
                target_member_id = raw_meta.get("member_id") if isinstance(raw_meta, dict) else None
                if target_member_id is None:
                    target_member_id = p.get("member_id")
                event_data = {
                    "reference": ref,
                    "amount": net_kobo,
                    "merchant_amount": net_kobo,
                    "transaction_amount": gross_kobo,
                    "charge_amount": fee_kobo,
                    "metadata": {
                        "member_id": target_member_id,
                        "purpose": (raw_meta.get("purpose") if isinstance(raw_meta, dict) else None) or p.get("purpose") or "SAVINGS",
                    },
                }
                credit_res = db.record_squad_webhook_credit("charge.success", event_data)
                if isinstance(credit_res, dict) and credit_res.get("status") == "SUCCESS" and credit_res.get("member_id"):
                    credited += 1
                    db.mark_squad_pending_payment(
                        ref, "CREDITED",
                        member_id=credit_res.get("member_id"),
                        amount_ngn=credit_res.get("amount_ngn"),
                    )
                    _emit_notification(
                        "MEMBER",
                        "Online Payment Credited",
                        f"Your Squad payment (Ref: {ref}, NGN {float(credit_res.get('amount_ngn') or 0):,.2f}) has been credited to your cooperative ledger.",
                        recipient_id=credit_res["member_id"],
                        category="PAYMENT",
                        severity="SUCCESS",
                        reference_type="SQUAD",
                        reference_id=ref,
                        action_route="dues",
                    )
                    results.append({"reference": ref, "outcome": "CREDITED", "member_id": credit_res.get("member_id")})
                else:
                    still_pending += 1
                    db.mark_squad_pending_payment(
                        ref, p.get("status") or "PENDING",
                        note=(credit_res or {}).get("message"),
                        increment_attempts=True,
                    )
                    results.append({"reference": ref, "outcome": "STILL_UNMATCHED"})
            elif tstat in ("failed", "cancelled", "reversed"):
                failed += 1
                db.mark_squad_pending_payment(ref, "FAILED", note=f"Gateway status: {tstat}", increment_attempts=True)
                results.append({"reference": ref, "outcome": "FAILED", "detail": tstat})
            else:
                still_pending += 1
                db.mark_squad_pending_payment(ref, p.get("status") or "PENDING", increment_attempts=True)
                results.append({"reference": ref, "outcome": "PENDING", "detail": tstat or "awaiting gateway confirmation"})
        except Exception as e:
            errors += 1
            results.append({"reference": ref, "outcome": "ERROR", "detail": str(e)[:200]})

    logger.info(f"[Squad Reconcile] scanned={scanned} credited={credited} pending={still_pending} failed={failed} errors={errors}")
    return {
        "status": "success",
        "scanned": scanned,
        "credited": credited,
        "still_pending": still_pending,
        "failed": failed,
        "errors": errors,
        "results": results,
    }


class SquadRefundRequest(BaseModel):
    transaction_ref: str = Field(..., description="Original Squad transaction reference")
    gateway_transaction_ref: Optional[str] = Field(default=None, description="Squad gateway_transaction_ref (auto-fetched via refund-details if omitted)")
    refund_type: str = Field(default="Full", description="Full or Partial")
    reason_for_refund: str = Field(default="Customer requested refund", description="Reason for refund")
    refund_amount_ngn: Optional[float] = Field(default=None, description="Partial refund amount in Naira (required if refund_type=Partial)")


@app.get("/api/squad/refund-details/{reference}")
def get_squad_refund_details(reference: str, user: Dict[str, Any] = Depends(get_current_user)):
    """Executive/Treasury: retrieves Squad refund details for a transaction reference."""
    if not (user.get("is_executive") or "manage_finances" in user.get("permissions", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only authorized Treasury/Executive officers can inspect Squad refund details.")
    return SquadService.get_refund_details(reference)


@app.post("/api/squad/refund")
def initiate_squad_refund(payload: SquadRefundRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Executive/Treasury: initiates a full/partial refund on Squad and reverses member ledger/GL idempotently."""
    if not (user.get("is_executive") or "manage_finances" in user.get("permissions", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only authorized Treasury/Executive officers can initiate Squad refunds.")

    gway_ref = (payload.gateway_transaction_ref or "").strip()
    if not gway_ref:
        details = SquadService.get_refund_details(payload.transaction_ref)
        d = details.get("data") or {}
        if isinstance(d, list) and d:
            d = d[0]
        if isinstance(d, dict):
            gway_ref = str(d.get("gateway_transaction_ref") or d.get("transaction_id") or "").strip()
        if not gway_ref:
            v_res = SquadService.verify_transaction(payload.transaction_ref)
            vd = v_res.get("data") or {}
            if isinstance(vd, dict):
                gway_ref = str(vd.get("gateway_transaction_ref") or vd.get("transaction_id") or "").strip()
        if not gway_ref:
            raise HTTPException(status_code=400, detail="Could not resolve gateway_transaction_ref from Squad. Provide gateway_transaction_ref explicitly.")

    refund_kobo = int(round(float(payload.refund_amount_ngn) * 100)) if (payload.refund_amount_ngn is not None and str(payload.refund_type).lower() == "partial") else None
    sq_res = SquadService.initiate_refund(
        gateway_transaction_ref=gway_ref,
        transaction_ref=payload.transaction_ref,
        refund_type=payload.refund_type,
        reason_for_refund=payload.reason_for_refund,
        refund_amount_kobo=refund_kobo,
    )
    if not sq_res.get("success") and int(sq_res.get("status") or 0) not in (200, 201):
        raise HTTPException(status_code=400, detail=sq_res.get("message") or "Squad refund request failed.")

    reversal = db.record_squad_refund_debit("refund.successful", {
        "transaction_ref": payload.transaction_ref,
        "refund_amount": refund_kobo or 0,
        "reason_for_refund": payload.reason_for_refund,
    })
    return {"status": "success", "squad": sq_res, "ledger_reversal": reversal}


# =========================================================================
# GTSQUAD DIRECT API SUITE (Card Process & Authorize, Direct Debit, USSD)
# =========================================================================

@app.post("/api/squad/direct/charge-card")
def squad_direct_charge_card(payload: SquadDirectCardChargeRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Squad Direct API: Charge Card (Step 1)."""
    return SquadService.direct_charge_card(
        amount=payload.amount,
        card=payload.card,
        customer=payload.customer,
        transaction_reference=payload.transaction_reference,
        pass_charge=payload.pass_charge,
        webhook_url=payload.webhook_url,
        redirect_url=payload.redirect_url
    )

@app.post("/api/squad/direct/authorize")
def squad_direct_authorize(payload: SquadDirectAuthorizeRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Squad Direct API: Authorize Card Payment with PIN or OTP (Step 2)."""
    return SquadService.authorize_card_payment(
        transaction_reference=payload.transaction_reference,
        pin=payload.pin,
        otp=payload.otp
    )

@app.post("/api/squad/direct/gtbank-debit")
def squad_direct_gtbank_debit(payload: SquadDirectBankDebitRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Squad Direct API: Direct GTBank Account Debit."""
    return SquadService.direct_gtbank_debit(
        amount=payload.amount,
        account_or_phoneno=payload.account_or_phoneno,
        customer_name=payload.customer_name,
        customer_email=payload.customer_email,
        transaction_reference=payload.transaction_reference,
        pass_charge=payload.pass_charge,
        webhook_url=payload.webhook_url
    )

@app.post("/api/squad/direct/validate-bank")
def squad_direct_validate_bank(payload: SquadValidateBankPaymentRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Squad Direct API: Validate Direct Bank Payment with OTP/Token."""
    return SquadService.validate_direct_bank_payment(
        transaction_reference=payload.transaction_reference,
        otp_token=payload.otp_token
    )

@app.get("/api/squad/direct/ussd-banks")
def squad_direct_ussd_banks(user: Dict[str, Any] = Depends(get_current_user)):
    """Squad Direct API: Get list of USSD-supported banks."""
    return {"status": "success", "data": SquadService.get_ussd_banks()}

@app.post("/api/squad/direct/initiate-ussd")
def squad_direct_initiate_ussd(payload: SquadDirectUssdRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Squad Direct API: Initiate USSD Payment."""
    customer_name = f"{user.get('first_name', '')} {user.get('last_name', '')}".strip() or "Wealthbridge Cooperator"
    return SquadService.initiate_ussd_payment(
        amount=payload.amount,
        bank_code=payload.bank_code,
        customer_email=payload.customer_email,
        customer_name=customer_name,
        transaction_reference=payload.transaction_reference
    )

@app.get("/api/squad/direct/verify-ussd/{reference}")
def squad_direct_verify_ussd(reference: str, user: Dict[str, Any] = Depends(get_current_user)):
    """Squad Direct API: Verify USSD Payment."""
    return SquadService.verify_ussd_transaction(reference)


@app.get("/api/members/{member_id}/dedicated-account")
def get_member_dedicated_virtual_account(member_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Retrieves or generates a Dedicated Virtual Account (DVA) for a cooperator.
    Enables instant funding of member savings ledger via Nigerian bank transfer.
    GATED by 100% compulsory KYC completion.
    """
    try:
        if member_id != user["id"] and "manage_finances" not in user.get("permissions", []) and not user.get("is_executive"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied. You can only access your own dedicated virtual account.")
        dva = db.get_or_create_member_dva(member_id=member_id)
        if dva.get("is_locked"):
            return {
                "status": "locked",
                "is_locked": True,
                "message": dva.get("reason"),
                "compulsory_kyc": dva.get("compulsory_kyc"),
                "data": dva
            }
        return {"status": "success", "is_locked": False, "data": dva}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/members/{member_id}/kyc-compulsory-status")
def get_member_kyc_compulsory_status(member_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """Checks the 6 compulsory statutory KYC fields required to unlock DVA and full rights."""
    try:
        if member_id != user["id"] and "view_all_members" not in user.get("permissions", []) and not user.get("is_executive"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
        return db.evaluate_compulsory_kyc(member_id)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# -----------------------------------------------------------------------------
# STATUTORY ONBOARDING & REGISTRATION FEE ENDPOINTS
# -----------------------------------------------------------------------------
@app.get("/api/members/{member_id}/onboarding-status")
def get_member_onboarding_status_endpoint(member_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves dynamic statutory onboarding fee requirements, breakdown, bank details, and verification status."""
    if member_id != user["id"] and "view_all_members" not in user.get("permissions", []) and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        return db.get_registration_payment_status(member_id)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/members/{member_id}/upload-registration-receipt")
def upload_registration_receipt_endpoint(
    member_id: int,
    payload: UploadRegistrationReceiptRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Submits proof of payment / receipt for statutory entrance and passbook fee."""
    if member_id != user["id"] and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        return db.upload_registration_receipt(
            member_id=member_id,
            payment_reference=payload.payment_reference,
            receipt_url=payload.receipt_url,
            receipt_filename=payload.receipt_filename,
            payment_method=payload.payment_method or "BANK_TRANSFER",
            amount_paid=payload.amount,
            payment_date=payload.payment_date
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[REGISTRATION RECEIPT] error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/members/{member_id}/squad-registration-success")
def squad_registration_success_endpoint(
    member_id: int,
    payload: SquadRegistrationSuccessRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Instant automated activation when Squad online gateway transaction succeeds."""
    if member_id != user["id"] and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        return db.confirm_squad_registration_payment(
            member_id=member_id,
            transaction_ref=payload.transaction_ref,
            amount_paid=payload.amount
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[SQUAD REGISTRATION] error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/admin/pending-registration-payments")
def get_pending_registration_payments_endpoint(user: Dict[str, Any] = Depends(get_current_user)):
    """Secretariat desk: Lists all members with pending or unverified registration payments."""
    if not ({"manage_members", "approve_kyc", "manage_inward_remittances"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Secretariat executive privileges required.")
    try:
        return {"status": "success", "data": db.get_pending_registration_payments()}
    except Exception as e:
        logger.error(f"[PENDING REGISTRATIONS] error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/members/{member_id}/verify-registration-payment")
def verify_registration_payment_endpoint(
    member_id: int,
    payload: VerifyRegistrationPaymentRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Secretariat desk: Confirms or rejects a cooperator's registration payment."""
    if not ({"manage_members", "approve_kyc", "manage_inward_remittances"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Secretariat executive privileges required.")
    try:
        return db.verify_registration_payment(
            member_id=member_id,
            admin_id=user["id"],
            action=payload.action,
            notes=payload.notes
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[VERIFY REGISTRATION] error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# -----------------------------------------------------------------------------
# FINANCIAL HEALTH & NET WORTH SUITE ENDPOINTS
# -----------------------------------------------------------------------------
@app.get("/api/members/{member_id}/financial-health")
def get_member_financial_health_endpoint(
    member_id: int,
    fiscal_year: Optional[int] = Query(None, description="Fiscal year (Oct-Sep), e.g. 2027"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Calculates member Net Worth (exit takeaway valuation) and 12-Month Fiscal Consistency Matrix.
    Accessible by the member themselves or authorized executive officers.
    """
    try:
        is_self = _user_is_member(user, member_id)
        is_privileged = bool(
            user.get("is_executive") 
            or "view_all_members" in user.get("permissions", []) 
            or "manage_members" in user.get("permissions", [])
            or "manage_finances" in user.get("permissions", [])
            or "view_financial_reports" in user.get("permissions", [])
        )
        if not is_self and not is_privileged:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, 
                detail="Access denied. You may only view your own financial health standing."
            )
        data = db.get_member_financial_health(member_id=member_id, fiscal_year=fiscal_year)
        return {"status": "success", "data": data}
    except HTTPException:
        raise
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load financial health: {str(e)[:200]}")


# -----------------------------------------------------------------------------
# MONTHLY PAYMENT ADVICE & WATERFALL AUTO-DISTRIBUTION ENDPOINTS
# -----------------------------------------------------------------------------
@app.get("/api/members/{member_id}/payment-advice/current")
def get_current_payment_advice(
    member_id: int,
    period: Optional[str] = Query(None, description="Billing period format YYYY-MM, e.g. 2026-10"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Retrieves or compiles the active monthly Payment Advice for a cooperator,
    including the itemized breakdown, amounts paid, progress percentage, and outstanding balance.
    """
    try:
        if not _user_is_member(user, member_id) and "manage_finances" not in user.get("permissions", []) and not user.get("is_executive"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied. You may only view your own payment advice.")
        adv = db.generate_or_get_monthly_advice(member_id=member_id, billing_period=period)
        if hasattr(db, "_format_advice_doc") and isinstance(adv, dict) and "breakdown" not in adv:
            adv = db._format_advice_doc(adv)
        return {"status": "success", "data": adv}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.put("/api/members/{member_id}/preferred-savings", tags=["Membership"])
def update_member_preferred_savings(
    member_id: int,
    req: UpdatePreferredSavingsRequest,
    current_user: Dict = Depends(get_current_user)
):
    """
    Allows a member to set or adjust their voluntary preferred monthly savings,
    or an executive officer to adjust on their behalf.
    Statutory invariant dues (welfare levy, 10% compulsory shares, active loans, fines)
    remain strictly non-modifiable.
    """
    user_role = current_user.get("role", "MEMBER")
    is_self = _user_is_member(current_user, member_id)
    is_exec = user_role in ("PRESIDENT", "FINANCIAL_SECRETARY", "TREASURER", "SUPER_ADMIN")

    if not is_self and not is_exec:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: You can only adjust your own voluntary preferred savings."
        )

    try:
        actor_name = current_user.get("full_name") or current_user.get("username") or f"Member {member_id}"
        result = db.update_member_preferred_savings(
            member_id=member_id,
            preferred_amount=req.preferred_monthly_savings,
            updated_by=actor_name
        )
        return result
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except Exception as exc:
        logger.error(f"Error updating preferred savings for member {member_id}: {exc}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to update preferred monthly savings.")


@app.get("/api/members/{member_id}/payment-advice/current/pdf")
def get_current_payment_advice_pdf(
    member_id: int,
    request: Request,
    period: Optional[str] = Query(None, description="Billing period e.g. 2026-10"),
    token: Optional[str] = Query(None)
):
    """
    Generates and returns the official monthly payment advice as a high-resolution PDF attachment.
    Authenticates via the Authorization header (session) or a short-lived ?token= download token.
    """
    user = _resolve_download_user(request, token)

    if member_id != user["id"] and "manage_finances" not in user.get("permissions", []) and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied. You may only download your own payment advice PDF.")

    adv = db.generate_or_get_monthly_advice(member_id=member_id, billing_period=period)
    prof = None
    try:
        prof = db.get_member_profile(member_id)
    except Exception:
        pass
    member_rec = (prof.get("member") if isinstance(prof, dict) and "member" in prof else prof) or user
    dva_info = None
    try:
        dva_info = db.get_or_create_member_dva(member_id)
    except Exception:
        pass

    primary_bank = None
    try:
        primary_bank = db.get_primary_cooperative_bank_account()
    except Exception:
        pass

    pdf_bytes = AdvicePdfService.generate_pdf(adv, member_rec, dva_info, primary_bank=primary_bank)
    adv_ref = adv.get("advice_reference") or f"WMC-ADV-{member_id}"
    filename = f"Wealthbridge_Payment_Advice_{adv_ref}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )


@app.get("/api/members/{member_id}/payment-advices")
def get_member_payment_advices(
    member_id: int,
    since: Optional[str] = Query(default=None, description="ISO-8601; return only advices changed after this instant (offline delta sync)"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves billing statement history of all payment advices for a cooperator."""
    try:
        if member_id != user["id"] and "manage_finances" not in user.get("permissions", []) and not user.get("is_executive"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied. You may only view your own payment advice history.")
        advices = db.get_member_payment_advices(member_id=member_id, since=since)
        return {"status": "success", "count": len(advices), "data": advices}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/members/{member_id}/payment-advice/distribute")
def distribute_payment(member_id: int, payload: DistributePaymentRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Executes Priority Waterfall auto-distribution against the member's current Payment Advice:
    1) Fines -> 2) Active Loan -> 3) Welfare -> 4) Shares -> 5) Regular Savings -> 6) Target Savings -> 7) Surplus into Savings.
    """
    try:
        if member_id != user["id"] and "manage_finances" not in user.get("permissions", []):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
        result = db.distribute_payment_by_advice(
            member_id=member_id,
            amount_paid=payload.amount,
            payment_method=payload.payment_method or "POLARIS_BANK_TRANSFER",
            payment_ref=payload.payment_reference,
            narration=payload.narration,
            billing_period=payload.billing_period,
            payment_date=payload.payment_date
        )
        return {"status": "success", "data": result}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.put("/api/admin/payment-advice/{advice_id}")
def admin_revise_payment_advice(advice_id: int, payload: RevisePaymentAdviceRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Allows Financial Secretary / Administrator to adjust or revise an advice
    (e.g., adding an agreed levy, adjusting an obligation, or granting loan relief).
    """
    try:
        if not ({"manage_finances", "manage_members"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied. Requires Financial Secretary or Executive privileges.")
        updates = payload.dict(exclude_unset=True)
        result = db.admin_revise_payment_advice(advice_id=advice_id, updates=updates)
        return {"status": "success", "data": result}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/admin/payment-advices")
def get_all_payment_advices(
    period: Optional[str] = Query(None, description="Billing period format YYYY-MM, e.g. 2026-10"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """EXECUTIVE / AUDIT: Retrieves organization-wide payment advices summary, collection rates, and member breakdown."""
    try:
        if not ({"view_financial_reports", "manage_finances", "view_ledger_audit"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
        summary = db.get_all_payment_advices_summary(billing_period=period)
        return {"status": "success", "data": summary}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# -----------------------------------------------------------------------------
# COOPERATIVE MEMBER STATEMENTS & REPORTS API (CAP C15 COMPLIANT)
# -----------------------------------------------------------------------------

def _resolve_report_user(request: Request, token: Optional[str] = None) -> Dict[str, Any]:
    """Resolves an authenticated cooperator via the Authorization header (session)
    or a short-lived ?token= download token. Session tokens are never read from URLs."""
    return _resolve_download_user(request, token)


@app.get("/api/members/{member_id}/reports/years")
def get_member_report_years(member_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves available financial calendar years for a member."""
    if member_id != user["id"] and "view_financial_reports" not in user.get("permissions", []) and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    years = db.get_member_report_years(member_id=member_id)
    return {"status": "success", "data": years}


@app.get("/api/members/{member_id}/reports/ledger")
def get_member_passbook_ledger_json(
    member_id: int,
    year: Optional[int] = Query(None, description="Financial Year (e.g. 2026) or empty for all-time"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves the statutory annual passbook ledger statement with tripartite breakdown."""
    if member_id != user["id"] and "view_financial_reports" not in user.get("permissions", []) and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        ledger = db.get_member_passbook_ledger(member_id=member_id, year=year)
        return {"status": "success", "data": ledger}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/members/{member_id}/reports/ledger/pdf")
def get_member_passbook_ledger_pdf(
    member_id: int,
    request: Request,
    year: Optional[int] = Query(None, description="Financial Year (e.g. 2026)"),
    token: Optional[str] = Query(None)
):
    """Downloads official statutory Passbook Ledger statement as publication-grade PDF."""
    user = _resolve_report_user(request, token)
    if member_id != user["id"] and "view_financial_reports" not in user.get("permissions", []) and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    try:
        ledger = db.get_member_passbook_ledger(member_id=member_id, year=year)
        pdf_bytes = ReportPdfService.generate_passbook_ledger_pdf(ledger)
        m_code = ledger.get("member", {}).get("member_code", f"WMC-{member_id}")
        yr_label = year if year else "All_Time"
        filename = f"Wealthbridge_Passbook_Ledger_{m_code}_{yr_label}.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/members/{member_id}/reports/credits")
def get_member_credits_statement_json(
    member_id: int,
    year: Optional[int] = Query(None, description="Financial Year (e.g. 2026)"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves all inward remittances (credits) audit report for a member."""
    if member_id != user["id"] and "view_financial_reports" not in user.get("permissions", []) and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        credits = db.get_member_credits_statement(member_id=member_id, year=year)
        return {"status": "success", "data": credits}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/members/{member_id}/reports/credits/pdf")
def get_member_credits_statement_pdf(
    member_id: int,
    request: Request,
    year: Optional[int] = Query(None, description="Financial Year (e.g. 2026)"),
    token: Optional[str] = Query(None)
):
    """Downloads official Inward Remittances (Credits) audit statement as publication-grade PDF."""
    user = _resolve_report_user(request, token)
    if member_id != user["id"] and "view_financial_reports" not in user.get("permissions", []) and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    try:
        credits = db.get_member_credits_statement(member_id=member_id, year=year)
        pdf_bytes = ReportPdfService.generate_credits_statement_pdf(credits)
        m_code = credits.get("member", {}).get("member_code", f"WMC-{member_id}")
        yr_label = year if year else "All_Time"
        filename = f"Wealthbridge_Credits_Audit_{m_code}_{yr_label}.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/members/{member_id}/reports/debits")
def get_member_debits_statement_json(
    member_id: int,
    year: Optional[int] = Query(None, description="Financial Year (e.g. 2026)"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves all outward disbursements and claims (debits) audit report for a member."""
    if member_id != user["id"] and "view_financial_reports" not in user.get("permissions", []) and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        debits = db.get_member_debits_statement(member_id=member_id, year=year)
        return {"status": "success", "data": debits}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/members/{member_id}/reports/debits/pdf")
def get_member_debits_statement_pdf(
    member_id: int,
    request: Request,
    year: Optional[int] = Query(None, description="Financial Year (e.g. 2026)"),
    token: Optional[str] = Query(None)
):
    """Downloads official Disbursements and Claims (Debits) audit statement as publication-grade PDF."""
    user = _resolve_report_user(request, token)
    if member_id != user["id"] and "view_financial_reports" not in user.get("permissions", []) and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    try:
        debits = db.get_member_debits_statement(member_id=member_id, year=year)
        pdf_bytes = ReportPdfService.generate_debits_statement_pdf(debits)
        m_code = debits.get("member", {}).get("member_code", f"WMC-{member_id}")
        yr_label = year if year else "All_Time"
        filename = f"Wealthbridge_Debits_Audit_{m_code}_{yr_label}.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/members/{member_id}/reports/loans")
def get_member_loans_statement_json(member_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves loan facilities and amortization schedule statement for a member."""
    if member_id != user["id"] and "view_financial_reports" not in user.get("permissions", []) and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        loans = db.get_member_loans_statement(member_id=member_id)
        return {"status": "success", "data": loans}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/members/{member_id}/reports/loans/pdf")
def get_member_loans_statement_pdf(
    member_id: int,
    request: Request,
    token: Optional[str] = Query(None)
):
    """Downloads official Loan Facilities and Amortization statement as publication-grade PDF."""
    user = _resolve_report_user(request, token)
    if member_id != user["id"] and "view_financial_reports" not in user.get("permissions", []) and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    try:
        loans = db.get_member_loans_statement(member_id=member_id)
        pdf_bytes = ReportPdfService.generate_loans_statement_pdf(loans)
        m_code = loans.get("member", {}).get("member_code", f"WMC-{member_id}")
        filename = f"Wealthbridge_Loans_Statement_{m_code}.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# STATUTORY REPORTING & DATA BACKUP PORTAL ENDPOINTS (13 OFFICIAL REPORTS)
# =============================================================================

class ReportPreviewRequest(BaseModel):
    report_type: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    as_at_date: Optional[str] = None
    member_id: Optional[int] = None
    status: Optional[str] = None
    loan_product: Optional[str] = None
    include_zero_balances: Optional[bool] = False
    include_journal: Optional[bool] = False
    month: Optional[int] = None
    year: Optional[int] = None
    hide_zero_cols: Optional[bool] = False


def _check_report_permission(user: Dict[str, Any], report_type: str, member_id: Optional[int] = None):
    """Enforces statutory access boundaries across official cooperative reports."""
    is_exec = bool(
        user.get("is_executive") or 
        user.get("role") in ["SUPER_ADMIN", "ADMIN", "CHAIRMAN", "TREASURER", "SECRETARY", "AUDITOR"] or 
        "view_financial_reports" in user.get("permissions", []) or
        "view_all_reports" in user.get("permissions", [])
    )
    rtype = (report_type or "").strip().upper()
    if rtype in ["ACCOUNT_STATEMENT", "PAYMENT_ADVICE", "7", "5"]:
        if not is_exec:
            if not member_id or int(member_id) != int(user.get("id")):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied. You may only view your personal account statements.")
    else:
        if not is_exec:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied. Administrative or Financial Reporting privilege required.")


@app.get("/api/reports/catalog")
def get_report_catalog(user: Dict[str, Any] = Depends(get_current_user)):
    """Returns the list of 13 official cooperative reports with filter schemas and metadata."""
    is_exec = bool(
        user.get("is_executive") or 
        user.get("role") in ["SUPER_ADMIN", "ADMIN", "CHAIRMAN", "TREASURER", "SECRETARY", "AUDITOR"] or 
        "view_financial_reports" in user.get("permissions", []) or
        "view_all_reports" in user.get("permissions", [])
    )
    
    reports = [
        {
            "id": "MEMBER_REGISTER",
            "number": 1,
            "title": "Comprehensive Membership Register",
            "category": "Membership & Governance",
            "description": "Full cooperator roster with KYC, next of kin, employment, and status.",
            "requires_executive": True,
            "filters": ["status"]
        },
        {
            "id": "TRANSACTION_JOURNAL",
            "number": 2,
            "title": "Transaction Journal & Audit Trail",
            "category": "Audit & Compliance",
            "description": "Chronological audit trail of all transactions with bank references and verifier.",
            "requires_executive": True,
            "filters": ["date_range", "status"]
        },
        {
            "id": "REMITTANCE_RECORD",
            "number": 3,
            "title": "Consolidated Remittance Schedule",
            "category": "Treasury & Remittances",
            "description": "Multi-member remittance batch breakdown across monthly savings, share capital, and admin fees.",
            "requires_executive": True,
            "filters": ["date_range", "status"]
        },
        {
            "id": "DEDUCTION_SCHEDULE",
            "number": 4,
            "title": "Monthly Contribution & Deduction Schedule",
            "category": "Savings & Payroll",
            "description": "Cooperator periodic contribution target matrix for payroll reconciliation.",
            "requires_executive": True,
            "filters": ["status"]
        },
        {
            "id": "PAYMENT_ADVICE",
            "number": 5,
            "title": "Payment Advice Register",
            "category": "Treasury & Billing",
            "description": "Issued monthly payment notices with breakdown of savings, shares, dues, and loans.",
            "requires_executive": False,
            "filters": ["date_range", "member_id", "status"]
        },
        {
            "id": "DAILY_TRANSACTIONS",
            "number": 6,
            "title": "Daily Cash Book & Transaction Audit",
            "category": "Cash & Treasury",
            "description": "Granular day-to-day cash receipts and outflows with cashier and counterparty details.",
            "requires_executive": True,
            "filters": ["date_range", "status"]
        },
        {
            "id": "ACCOUNT_STATEMENT",
            "number": 7,
            "title": "Member Account Statement (Passbook)",
            "category": "Member Statements",
            "description": "Official financial statement showing savings, share capital, loan ledger, and running balances.",
            "requires_executive": False,
            "filters": ["date_range", "member_id"]
        },
        {
            "id": "LOAN_AGING",
            "number": 8,
            "title": "Loan Portfolio & Aging Analysis",
            "category": "Credit & Risk Management",
            "description": "Outstanding loan facilities, principal disbursed, repaid amounts, arrears, and aging buckets (0-30, 31-60, 61-90, 90+ days).",
            "requires_executive": True,
            "filters": ["as_at_date", "loan_product", "status"]
        },
        {
            "id": "MEMBER_BALANCES",
            "number": 9,
            "title": "Member Balances Summary Schedule",
            "category": "Member Balances",
            "description": "Cross-sectional snapshot of all members' total savings, shares, active loan liabilities, and net equity.",
            "requires_executive": True,
            "filters": ["as_at_date", "include_zero_balances"]
        },
        {
            "id": "MONTHLY_SUMMARY",
            "number": 10,
            "title": "Monthly Cash Inflow & Outflow Analysis",
            "category": "Financial Summaries",
            "description": "Month-by-month financial summary detailing total collections, loan disbursements, repayments, fees, and net cash flow.",
            "requires_executive": True,
            "filters": ["date_range"]
        },
        {
            "id": "TRIAL_BALANCE",
            "number": 11,
            "title": "Statutory General Ledger Trial Balance",
            "category": "Financial Accounting",
            "description": "Double-entry accounting trial balance verifying debit/credit equality across all Chart of Accounts categories.",
            "requires_executive": True,
            "filters": ["as_at_date"]
        },
        {
            "id": "BALANCE_SHEET",
            "number": 12,
            "title": "Statement of Financial Position (Balance Sheet)",
            "category": "Financial Accounting",
            "description": "Assets, Liabilities, and Members' Equity in full compliance with Lagos State Cooperative Societies Law.",
            "requires_executive": True,
            "filters": ["as_at_date"]
        },
        {
            "id": "ACCOUNTING_PACK",
            "number": 13,
            "title": "Master Accounting & Audit Pack (10-Tab Excel)",
            "category": "Master Audit Pack",
            "description": "Complete cooperative data backup and regulatory audit pack in an all-in-one 10-tab Excel workbook.",
            "requires_executive": True,
            "filters": ["as_at_date", "include_journal"]
        }
    ]
    
    if not is_exec:
        reports = [r for r in reports if not r["requires_executive"]]
        
    return {"status": "success", "reports": reports, "is_executive": is_exec}


@app.post("/api/reports/preview")
def generate_report_preview_post(
    req: ReportPreviewRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Generates an interactive on-screen JSON preview for any of the 13 statutory reports."""
    _check_report_permission(user, req.report_type, req.member_id)
    
    is_exec = bool(user.get("is_executive") or user.get("role") in ["SUPER_ADMIN", "ADMIN", "CHAIRMAN", "TREASURER", "SECRETARY", "AUDITOR"] or "view_financial_reports" in user.get("permissions", []) or "view_all_reports" in user.get("permissions", []))
    member_id = req.member_id
    if not is_exec:
        member_id = user["id"]

    params = {
        "start_date": req.start_date,
        "end_date": req.end_date,
        "as_at_date": req.as_at_date,
        "member_id": member_id,
        "status": req.status,
        "loan_product": req.loan_product,
        "include_zero_balances": req.include_zero_balances,
        "include_journal": req.include_journal,
        "month": req.month,
        "year": req.year,
        "hide_zero_cols": req.hide_zero_cols
    }
    
    try:
        report_data = ReportPortalService.get_report_data(db, req.report_type, params)
        return {"status": "success", "report": report_data}
    except Exception as e:
        logger.error(f"[REPORT PREVIEW ERROR] {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/reports/{report_type}/preview")
def generate_report_preview_get(
    report_type: str,
    request: Request,
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    as_at_date: Optional[str] = Query(None),
    member_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    loan_product: Optional[str] = Query(None),
    include_zero_balances: Optional[bool] = Query(False),
    include_journal: Optional[bool] = Query(False),
    month: Optional[int] = Query(None),
    year: Optional[int] = Query(None),
    hide_zero_cols: Optional[bool] = Query(False),
    token: Optional[str] = Query(None)
):
    """GET preview endpoint supporting both Bearer header and ?token= query parameter."""
    user = _resolve_report_user(request, token)
    _check_report_permission(user, report_type, member_id)
    
    is_exec = bool(user.get("is_executive") or user.get("role") in ["SUPER_ADMIN", "ADMIN", "CHAIRMAN", "TREASURER", "SECRETARY", "AUDITOR"] or "view_financial_reports" in user.get("permissions", []) or "view_all_reports" in user.get("permissions", []))
    if not is_exec:
        member_id = user["id"]

    params = {
        "start_date": start_date,
        "end_date": end_date,
        "as_at_date": as_at_date,
        "member_id": member_id,
        "status": status,
        "loan_product": loan_product,
        "include_zero_balances": include_zero_balances,
        "include_journal": include_journal,
        "month": month,
        "year": year,
        "hide_zero_cols": hide_zero_cols
    }
    
    try:
        report_data = ReportPortalService.get_report_data(db, report_type, params)
        return {"status": "success", "report": report_data}
    except Exception as e:
        logger.error(f"[REPORT PREVIEW ERROR] {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/reports/{report_type}/excel")
def download_report_excel(
    report_type: str,
    request: Request,
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    as_at_date: Optional[str] = Query(None),
    member_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    loan_product: Optional[str] = Query(None),
    include_zero_balances: Optional[bool] = Query(False),
    include_journal: Optional[bool] = Query(False),
    month: Optional[int] = Query(None),
    year: Optional[int] = Query(None),
    hide_zero_cols: Optional[bool] = Query(False),
    token: Optional[str] = Query(None)
):
    """Generates and downloads publication-grade Excel (.xlsx) spreadsheet for any statutory report."""
    user = _resolve_report_user(request, token)
    _check_report_permission(user, report_type, member_id)
    
    is_exec = bool(user.get("is_executive") or user.get("role") in ["SUPER_ADMIN", "ADMIN", "CHAIRMAN", "TREASURER", "SECRETARY", "AUDITOR"] or "view_financial_reports" in user.get("permissions", []) or "view_all_reports" in user.get("permissions", []))
    if not is_exec:
        member_id = user["id"]

    params = {
        "start_date": start_date,
        "end_date": end_date,
        "as_at_date": as_at_date,
        "member_id": member_id,
        "status": status,
        "loan_product": loan_product,
        "include_zero_balances": include_zero_balances,
        "include_journal": include_journal,
        "month": month,
        "year": year,
        "hide_zero_cols": hide_zero_cols
    }

    try:
        xlsx_bytes, filename = ReportPortalService.export_excel(db, report_type, params)
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        logger.error(f"[REPORT EXCEL EXPORT ERROR] {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/reports/{report_type}/pdf")
def download_report_pdf(
    report_type: str,
    request: Request,
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    as_at_date: Optional[str] = Query(None),
    member_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    loan_product: Optional[str] = Query(None),
    include_zero_balances: Optional[bool] = Query(False),
    include_journal: Optional[bool] = Query(False),
    month: Optional[int] = Query(None),
    year: Optional[int] = Query(None),
    hide_zero_cols: Optional[bool] = Query(False),
    token: Optional[str] = Query(None)
):
    """Generates and downloads official publication-grade PDF on letterhead for any statutory report."""
    user = _resolve_report_user(request, token)
    _check_report_permission(user, report_type, member_id)
    
    is_exec = bool(user.get("is_executive") or user.get("role") in ["SUPER_ADMIN", "ADMIN", "CHAIRMAN", "TREASURER", "SECRETARY", "AUDITOR"] or "view_financial_reports" in user.get("permissions", []) or "view_all_reports" in user.get("permissions", []))
    if not is_exec:
        member_id = user["id"]

    params = {
        "start_date": start_date,
        "end_date": end_date,
        "as_at_date": as_at_date,
        "member_id": member_id,
        "status": status,
        "loan_product": loan_product,
        "include_zero_balances": include_zero_balances,
        "include_journal": include_journal,
        "month": month,
        "year": year,
        "hide_zero_cols": hide_zero_cols
    }

    try:
        pdf_bytes, filename = ReportPortalService.export_pdf(db, report_type, params)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        logger.error(f"[REPORT PDF EXPORT ERROR] {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))



@app.get("/api/members/{member_id}/id-card")
def get_member_id_card_data(member_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Retrieves official Electronic Membership ID card dataset, including
    passport photo, verification status, masked NIN, and signatory credentials.
    STATUTORY RULE: Accessible only after formal Secretariat approval (ACTIVE standing).
    """
    is_exec = bool(user.get("is_executive") or {"view_all_members", "manage_members", "approve_kyc"}.intersection(user.get("permissions", [])))
    if member_id != user["id"] and not is_exec:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied. You may only view your own membership ID card.")

    prof = db.get_member_profile(member_id)
    if not prof:
        raise HTTPException(status_code=404, detail="Member record not found.")

    member = prof.get("member", {})
    kyc_pct = prof.get("kyc_completion_percent", member.get("kyc_completion_percent", 0))
    is_secretariat_approved = member.get("status") in ("ACTIVE", "SYSTEM_ADMINISTRATOR")

    # Invariant: ID card is visible only after secretariat approval
    if not is_secretariat_approved and not is_exec:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Official Electronic Membership ID Card is accessible only after formal Secretariat approval and admission into active Society standing."
        )

    m_id = member.get("id", member_id)
    m_code = member.get("member_code", f"WMC-{member_id}")
    full_name = member.get("full_name") or f"{member.get('first_name', '')} {member.get('last_name', '')}".strip() or "Cooperator"

    return {
        "status": "success",
        "eligible": is_secretariat_approved,
        "is_secretariat_approved": is_secretariat_approved,
        "data": {
            "member_id": m_id,
            "member_code": m_code,
            "full_name": full_name,
            "email": member.get("email"),
            "phone_number": member.get("phone") or member.get("phone_number"),
            "residential_address": member.get("residential_address"),
            "membership_status": member.get("status", "ACTIVE"),
            "contribution_tier": member.get("contribution_tier", "STANDARD"),
            "monthly_commitment": member.get("monthly_commitment", 10000.0),
            "date_of_admission": str(member.get("admission_date") or str(member.get("created_at") or "")[:10] or "—"),
            "masked_nin": f"******{str(member.get('identification_number', '0000'))[-4:]}" if member.get("identification_number") else "******0000",
            "passport_photo": member.get("passport_photo"),
            "kyc_completion_percent": kyc_pct,
            "secretariat_contact": "wealthbridge.coopsociety@gmail.com",
            "signatories": [
                {"role": "General Secretary", "title": "Signatory 1", "status": "AUTHORIZED"},
                {"role": "President & Chairman", "title": "Signatory 2", "status": "AUTHORIZED"}
            ],
            "charter_reference": "Lagos State Cooperative Societies Law (Cap C15)"
        }
    }


@app.get("/api/members/{member_id}/id-card/pdf")
def get_member_id_card_pdf(
    member_id: int,
    request: Request,
    token: Optional[str] = Query(None)
):
    """
    Generates and downloads the official print-and-cut Electronic Membership ID Card
    (Front and Back CR80 size) as a publication-grade vector PDF.
    STATUTORY RULE: Downloadable strictly only after formal Secretariat approval (ACTIVE standing).
    """
    user = _resolve_report_user(request, token)
    is_exec = bool(user.get("is_executive") or {"view_all_members", "manage_members", "approve_kyc"}.intersection(user.get("permissions", [])))
    if member_id != user["id"] and not is_exec:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied. You may only download your own ID card.")

    prof = db.get_member_profile(member_id)
    if not prof:
        raise HTTPException(status_code=404, detail="Member record not found.")

    member = prof.get("member", {})
    kyc_pct = prof.get("kyc_completion_percent", member.get("kyc_completion_percent", 0))
    is_secretariat_approved = member.get("status") in ("ACTIVE", "SYSTEM_ADMINISTRATOR")

    if not is_secretariat_approved and not is_exec:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Official Electronic Membership ID Card is downloadable only after formal Secretariat approval and admission into active Society standing."
        )

    try:
        config = db.get_system_config() if hasattr(db, "get_system_config") else None
        pdf_bytes = IdCardPdfService.generate_id_card_pdf(member, config)
        m_code = member.get("member_code", f"WMC-{member_id}")
        filename = f"Wealthbridge_ID_Card_{m_code}.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate ID card PDF: {str(e)}")


# =============================================================================
# 12. COMPREHENSIVE GOVERNANCE SUITE ENDPOINTS
# =============================================================================

# --- A. FILE UPLOAD HANDLER (Receipts & Evidence Documents) ---
MAX_UPLOAD_BYTES = 1_000_000  # 1 MB (aligns with Firestore 1 MiB document/image limit)


def _valid_upload_magic(ext: str, head: bytes) -> bool:
    if ext == ".pdf":
        return head.startswith(b"%PDF-")
    if ext in (".jpg", ".jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".webp":
        return len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if ext == ".docx":
        return head.startswith(b"PK\x03\x04")
    if ext == ".doc":
        return head.startswith(b"\xd0\xcf\x11\xe0")
    if ext == ".txt":
        try:
            head.decode("utf-8")
            return True
        except UnicodeDecodeError:
            return False
    return False


@app.post("/api/upload")
async def upload_file(
    file: UploadFile = File(...),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Uploads supporting documentation (PDF, JPG, PNG, WEBP, DOCX, DOC, TXT) for
    loan appeals, manual bank payment receipts, or KYC verification.
    Enforces a 1 MB size cap (Firestore limit) and magic-byte header validation.
    """
    allowed_extensions = {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".docx", ".doc", ".txt"}
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{ext}'. Allowed: {', '.join(sorted(allowed_extensions))}"
        )

    chunks: List[bytes] = []
    total = 0
    while True:
        chunk = await file.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail="File is too large. Maximum allowed upload size is 1 MB (Firestore limit)."
            )
        chunks.append(chunk)
    raw_bytes = b"".join(chunks)
    if not raw_bytes or not _valid_upload_magic(ext, raw_bytes[:32]):
        raise HTTPException(
            status_code=400,
            detail="Uploaded file contents do not match the declared file type."
        )

    upload_dir = os.path.join(os.path.dirname(__file__), "uploads")
    os.makedirs(upload_dir, exist_ok=True)

    safe_name = f"wmc_{user['id']}_{int(time.time())}_{secrets.token_hex(4)}{ext}"
    dest_path = os.path.join(upload_dir, safe_name)

    with open(dest_path, "wb") as f_out:
        f_out.write(raw_bytes)

    # Non-blocking automated backup to Google Drive (no-op if unconfigured)
    gdrive_backup.backup_file_async(dest_path, safe_name, file.content_type)

    rel_url = f"/uploads/{safe_name}"
    return {
        "status": "success",
        "file_url": rel_url,
        "filename": file.filename,
        "mime_type": file.content_type,
        "size": len(raw_bytes)
    }


@app.get("/api/admin/uploads/backup-status")
def get_uploads_backup_status(user: Dict[str, Any] = Depends(get_current_user)):
    """Reports local uploads/ storage count and Google Drive backup configuration status."""
    if not ({"executive_oversight", "manage_members", "verify_contributions"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    upload_dir = os.path.join(os.path.dirname(__file__), "uploads")
    files = [
        os.path.join(upload_dir, fn)
        for fn in os.listdir(upload_dir)
        if os.path.isfile(os.path.join(upload_dir, fn))
    ] if os.path.exists(upload_dir) else []
    total_bytes = sum(os.path.getsize(p) for p in files)
    return {
        "status": "success",
        "gdrive_configured": gdrive_backup.is_configured(),
        "folder_id_set": bool(gdrive_backup.get_folder_id()),
        "local_file_count": len(files),
        "total_bytes": total_bytes,
    }


@app.get("/api/admin/uploads/export.zip")
def export_all_uploads_zip(user: Dict[str, Any] = Depends(get_current_user)):
    """Downloads a ZIP archive containing all uploaded receipts and supporting documents."""
    if not ({"executive_oversight", "manage_members"}.intersection(user.get("permissions", [])) or "SUPER_ADMIN" in user.get("roles", []) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    import zipfile
    upload_dir = os.path.join(os.path.dirname(__file__), "uploads")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        if os.path.exists(upload_dir):
            for fn in sorted(os.listdir(upload_dir)):
                fp = os.path.join(upload_dir, fn)
                if os.path.isfile(fp):
                    zf.write(fp, arcname=fn)
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="wealthbridge_uploads_backup.zip"'},
    )


@app.post("/api/admin/uploads/backup-drive")
def trigger_gdrive_backup(user: Dict[str, Any] = Depends(get_current_user)):
    """Synchronizes all local uploads/ files to the configured Google Drive backup folder."""
    if not ({"executive_oversight"}.intersection(user.get("permissions", [])) or "SUPER_ADMIN" in user.get("roles", []) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    upload_dir = os.path.join(os.path.dirname(__file__), "uploads")
    result = gdrive_backup.sync_all_uploads(upload_dir)
    return {"status": "success", **result}


# --- B. APPLICANT DOSSIER DRAWER (Secretariat & Executive Inspection) ---
@app.get("/api/admin/pending-members/{member_id}/dossier")
def get_applicant_dossier(
    member_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Retrieves full registration dossier and uploaded documentation for executive inspection
    before approving membership or verifying KYC.
    """
    if not ({"view_all_members", "manage_members", "approve_kyc"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to inspect dossiers.")
    try:
        dossier = db.get_applicant_dossier(member_id)
        return {"status": "success", "data": dossier}
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- C. DYNAMIC RBAC & ROLE MANAGEMENT ---
@app.get("/api/admin/roles")
def get_roles(user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves all statutory core and custom operational roles with assigned permissions."""
    if not ({"manage_officers", "configure_system", "manage_members"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    try:
        roles = db.get_all_roles()
        return {"status": "success", "data": roles}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/roles")
def create_custom_role(
    payload: CreateRoleRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Creates a custom operational role and binds selected granular permissions."""
    user_roles = set(user.get("roles", []))
    if user.get("primary_role"):
        user_roles.add(user["primary_role"])
    has_perm = bool(
        {"create_roles", "manage_officers", "configure_system"}.intersection(user.get("permissions", []))
        or "SUPER_ADMIN" in user_roles
        or "PRESIDENT" in user_roles
        or user.get("is_super_admin")
    )
    if not has_perm:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access Denied: You do not have permission to create operational roles.")
    try:
        keys = payload.permission_keys or payload.permission_codes or []
        officer_id = db._clean_officer_id(user.get("id"))
        role = db.create_custom_role(
            role_code=payload.role_code,
            role_name=payload.role_name,
            description=payload.description or "",
            permission_keys=keys,
            created_by=officer_id
        )
        return {"status": "success", "data": role}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/api/admin/roles/{role_id}")
def update_custom_role(
    role_id: int,
    payload: UpdateRoleRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Modifies an operational role and updates its bound permissions."""
    user_roles = set(user.get("roles", []))
    if user.get("primary_role"):
        user_roles.add(user["primary_role"])
    has_perm = bool(
        {"modify_roles", "manage_officers", "configure_system"}.intersection(user.get("permissions", []))
        or "SUPER_ADMIN" in user_roles
        or "PRESIDENT" in user_roles
        or user.get("is_super_admin")
    )
    if not has_perm:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access Denied: You do not have permission to modify operational roles.")
    try:
        keys = payload.permission_keys if payload.permission_keys is not None else payload.permission_codes
        officer_id = db._clean_officer_id(user.get("id"))
        res = db.update_custom_role(
            role_id=role_id,
            role_name=payload.role_name,
            description=payload.description,
            permission_keys=keys,
            updated_by=officer_id
        )
        return {"status": "success", "data": res}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/admin/roles/{role_id}")
def delete_custom_role(
    role_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Permanently deletes a custom operational role (statutory roles protected)."""
    user_roles = set(user.get("roles", []))
    if user.get("primary_role"):
        user_roles.add(user["primary_role"])
    has_perm = bool(
        {"delete_roles", "manage_officers", "configure_system"}.intersection(user.get("permissions", []))
        or "SUPER_ADMIN" in user_roles
        or "PRESIDENT" in user_roles
        or user.get("is_super_admin")
    )
    if not has_perm:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access Denied: You do not have permission to delete operational roles.")
    try:
        officer_id = db._clean_officer_id(user.get("id"))
        res = db.delete_custom_role(role_id=role_id, deleted_by=officer_id)
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/api/admin/roles/{role_id}/permissions")
def update_role_permissions(
    role_id: int,
    payload: UpdateRolePermissionsRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Updates permissions assigned to a role."""
    user_roles = set(user.get("roles", []))
    if user.get("primary_role"):
        user_roles.add(user["primary_role"])
    has_perm = bool(
        {"modify_roles", "manage_officers", "configure_system"}.intersection(user.get("permissions", []))
        or "SUPER_ADMIN" in user_roles
        or "PRESIDENT" in user_roles
        or user.get("is_super_admin")
    )
    if not has_perm:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access Denied: You do not have permission to edit role permissions.")
    try:
        officer_id = db._clean_officer_id(user.get("id"))
        res = db.update_role_permissions(role_id=role_id, permission_keys=payload.permission_keys, updated_by=officer_id)
        return res
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/admin/permissions")
def get_permissions(user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves all 35 granular statutory permissions grouped by module."""
    if not ({"manage_officers", "configure_system", "view_executive_console"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        perms = db.get_all_permissions()
        return {"status": "success", "data": perms}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/members/{member_id}/roles")
def get_member_assigned_roles(
    member_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves all roles dynamically granted to a cooperator."""
    if not _user_is_member(user, member_id) and not ({"manage_officers", "manage_members", "modify_roles"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        roles = db.get_member_roles(member_id)
        return {"status": "success", "data": roles}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/members/{member_id}/roles")
def assign_role_to_member(
    member_id: int,
    payload: AssignRoleRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Allocates an operational role to an existing cooperator."""
    user_roles = set(user.get("roles", []))
    if user.get("primary_role"):
        user_roles.add(user["primary_role"])
    has_perm = bool(
        {"manage_officers", "manage_members", "modify_roles"}.intersection(user.get("permissions", []))
        or "SUPER_ADMIN" in user_roles
        or "PRESIDENT" in user_roles
        or user.get("is_super_admin")
    )
    if not has_perm:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Super Admin or Executive clearance required.")
    try:
        officer_id = db._clean_officer_id(user.get("id"))
        res = db.assign_role_to_member(member_id=member_id, role_id=payload.role_id, assigned_by=officer_id)
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/admin/members/{member_id}/roles/{role_id}")
def revoke_role_from_member(
    member_id: int,
    role_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Revokes a role assignment from a cooperator."""
    user_roles = set(user.get("roles", []))
    if user.get("primary_role"):
        user_roles.add(user["primary_role"])
    has_perm = bool(
        {"manage_officers", "manage_members", "modify_roles"}.intersection(user.get("permissions", []))
        or "SUPER_ADMIN" in user_roles
        or "PRESIDENT" in user_roles
        or user.get("is_super_admin")
    )
    if not has_perm:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Super Admin or Executive clearance required.")
    try:
        officer_id = db._clean_officer_id(user.get("id"))
        res = db.revoke_role_from_member(member_id=member_id, role_id=role_id, revoked_by=officer_id)
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- D. MULTI-TIER LOAN GOVERNANCE & APPEALS ---
@app.get("/api/loan-products")
def get_loan_products():
    """Retrieves all statutory loan products configured in the bye-laws."""
    try:
        products = db.get_active_loan_products()
        return {"status": "success", "data": products}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── Loan Products Admin CRUD ─────────────────────────────────────────────────

@app.get("/api/admin/loan-products")
def get_all_loan_products_admin(user: Dict[str, Any] = Depends(get_current_user)):
    """Return ALL loan products (active + inactive) for executive management."""
    allowed = {"manage_loans", "configure_system", "manage_accounting"}
    if not (user.get("is_executive") or allowed.intersection(user.get("permissions", []))):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    try:
        products = db.get_active_loan_products(include_inactive=True)
        return {"status": "success", "data": products}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/loan-products", status_code=201)
def create_loan_product_endpoint(payload: LoanProductRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Create a new loan product. Executive / manage_loans permission required."""
    allowed = {"manage_loans", "configure_system"}
    if not (user.get("is_executive") or allowed.intersection(user.get("permissions", []))):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    try:
        result = db.create_loan_product(**payload.model_dump())
        return result
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/api/admin/loan-products/{product_id}")
def update_loan_product_endpoint(product_id: int, payload: LoanProductRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Update an existing loan product. Executive / manage_loans permission required."""
    allowed = {"manage_loans", "configure_system"}
    if not (user.get("is_executive") or allowed.intersection(user.get("permissions", []))):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    try:
        result = db.update_loan_product(product_id=product_id, **payload.model_dump())
        return result
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/members/guarantor-candidates")
def get_guarantor_candidates(user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves active cooperators eligible to guarantee a loan."""
    try:
        candidates = db.get_active_guarantor_candidates(exclude_member_id=user["id"])
        return {"status": "success", "data": candidates}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/members/{member_id}/loans")
def apply_for_loan(
    member_id: int,
    payload: ApplyLoanRequest,
    request: Request,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Submits a loan application into the Multi-Tier Sequential Governance Pipeline (Starts at Stage 1 / 0%)."""
    if member_id != user["id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You may only apply for financing for your own account.")

    # Extract idempotency key: prefer payload body field, fall back to HTTP header
    idem_key = (payload.idempotency_key or request.headers.get("Idempotency-Key")) or None

    try:
        guarantors_data = [g.dict() if hasattr(g, 'dict') else g for g in (payload.guarantors or [])]
        loan = db.apply_for_loan(
            member_id=member_id,
            principal_amount=payload.principal_amount,
            tenure_months=payload.tenure_months,
            purpose_narration=payload.purpose_narration,
            product_id=payload.product_id or 1,
            guarantors=guarantors_data,
            idempotency_key=idem_key,
        )
        loan_ref = (loan or {}).get("loan_reference") or f"LOAN-{loan.get('id', '')}"
        _emit_notification(
            "EXCO",
            f"New Loan Application: {loan_ref}",
            f"{user.get('full_name') or 'A member'} ({user.get('member_code', '')}) applied for a NGN {float(payload.principal_amount):,.2f} loan ({payload.tenure_months} months).",
            category="LOAN",
            severity="INFO",
            target_roles=["CREDIT_COMMITTEE", "FINANCIAL_SECRETARY", "TREASURER", "PRESIDENT"],
            reference_type="LOAN",
            reference_id=str((loan or {}).get("id") or ""),
            action_route="executive",
        )
        for g in (guarantors_data or []):
            gid = g.get("guarantor_member_id") or g.get("member_id")
            if gid and int(gid) != int(member_id):
                g_amt = float(g.get("guaranteed_amount") or 0.0)
                _emit_notification(
                    "MEMBER",
                    "Guarantor Consent Requested",
                    f"{user.get('full_name') or 'A cooperator'} ({user.get('member_code', '')}) nominated you to guarantee NGN {g_amt:,.2f} on loan {loan_ref}. Please review and respond.",
                    recipient_id=int(gid),
                    category="GUARANTOR",
                    severity="WARNING",
                    reference_type="LOAN",
                    reference_id=str((loan or {}).get("id") or ""),
                    action_route="loans",
                )
        return {"status": "success", "data": loan}
    except ValueError as ve:
        detail_str = str(ve)
        if "Duplicate loan submission" in detail_str or "idempotency" in detail_str.lower():
            raise HTTPException(status_code=409, detail=detail_str)
        raise HTTPException(status_code=400, detail=detail_str)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/members/{member_id}/loans")
def get_member_loans(
    member_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Borrower view: Returns approval level in %, status, and decline reason if declined.
    Internal executive committee deliberations remain confidential.
    """
    if member_id != user["id"] and not ({"view_all_members", "credit_committee_approval"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        loans = db.get_member_loans(member_id)
        return {"status": "success", "data": loans}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/admin/loans/pending-review")
def get_loans_for_review(user: Dict[str, Any] = Depends(get_current_user)):
    """
    Retrieves loans pending review for the logged-in officer's stage:
    - President / Super Admin sees all stages with override capability.
    - Credit Committee sees Stage 1 (0% -> 33%).
    - Financial Secretary sees Stage 2 (33% -> 66%).
    - Treasurer sees Stage 3 (66% -> 100% and Disbursement).
    """
    is_pres = ("PRESIDENT" in user.get("roles", []) or "SUPER_ADMIN" in user.get("roles", []) or user.get("primary_role") == "PRESIDENT")
    primary_role = user.get("primary_role", "MEMBER")
    
    loan_perms = {"credit_committee_approval", "financial_sec_loan_approval", "treasurer_loan_disbursement", "presidential_loan_override", "executive_oversight"}
    if not (loan_perms.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to review loan applications.")

    try:
        loans = db.get_loans_for_review(
            officer_role=primary_role,
            officer_id=user["id"],
            is_president=is_pres
        )
        return {"status": "success", "data": loans, "officer_role": primary_role, "is_president": is_pres}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/loans/{loan_id}/review")
def review_loan_application(
    loan_id: int,
    payload: ReviewLoanRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Performs sequential loan review or presidential override.
    - If President approves: immediately sets 100% DISBURSED.
    - If Treasurer approves at Stage 3: sets 100% DISBURSED and generates repayment schedule.
    - If Declined: logs mandatory decline reason so borrower can appeal.
    """
    roles = user.get("roles", [])
    officer_role = user.get("primary_role") or ("PRESIDENT" if "PRESIDENT" in roles else ("SUPER_ADMIN" if "SUPER_ADMIN" in roles else "CREDIT_COMMITTEE"))

    try:
        res = db.review_loan_application(
            loan_id=loan_id,
            officer_id=user["id"],
            officer_role=officer_role,
            action=payload.action,
            comments=payload.comments,
            is_president_override=bool(payload.is_president_override)
        )
        # Marketplace purchase-financing sync (Stage 5, spec §11): when the
        # reviewed loan is a MARKETPLACE_PURCHASE, propagate the decision back
        # into the linked marketplace request and purchase. Best-effort and
        # fully isolated from the loan approval result.
        try:
            from marketplace_api import sync_marketplace_financing_for_loan
            sync_marketplace_financing_for_loan(db, loan_id)
        except Exception as sync_err:
            logger.warning(f"[MARKETPLACE] financing sync skipped for loan {loan_id}: {sync_err}")

        loan_doc = (res or {}).get("data") or res or {}
        b_id = loan_doc.get("member_id")
        loan_ref = loan_doc.get("loan_reference") or f"LOAN-{loan_id}"
        new_status = str(loan_doc.get("status") or "").upper()
        if b_id:
            if str(payload.action).upper() == "DECLINE":
                _emit_notification(
                    "MEMBER",
                    f"Loan Application Declined ({loan_ref})",
                    f"Your loan {loan_ref} was declined at {officer_role.replace('_', ' ').title()} stage: {payload.comments or 'See loan details.'}",
                    recipient_id=b_id,
                    category="LOAN",
                    severity="DANGER",
                    reference_type="LOAN",
                    reference_id=str(loan_id),
                    action_route="loans",
                )
            elif new_status in ("DISBURSED", "ACTIVE", "APPROVED"):
                _emit_notification(
                    "MEMBER",
                    f"Loan Approved & Active ({loan_ref})",
                    f"Congratulations! Your loan {loan_ref} has completed executive approval ({new_status}).",
                    recipient_id=b_id,
                    category="LOAN",
                    severity="SUCCESS",
                    reference_type="LOAN",
                    reference_id=str(loan_id),
                    action_route="loans",
                )
            else:
                _emit_notification(
                    "MEMBER",
                    f"Loan Stage Updated ({loan_ref})",
                    f"Your loan {loan_ref} passed {officer_role.replace('_', ' ').title()} review and moved to {new_status.replace('_', ' ').title()}.",
                    recipient_id=b_id,
                    category="LOAN",
                    severity="INFO",
                    reference_type="LOAN",
                    reference_id=str(loan_id),
                    action_route="loans",
                )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/loans/{loan_id}/foreclosure-offset")
def execute_loan_foreclosure_offset(
    loan_id: int,
    payload: ForeclosureOffsetPayload,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Statutory 90-Day Loan Default Foreclosure Offset:
    Authorized by Financial Secretary and President.
    Offsets severely defaulted loan balances against borrower savings and/or guarantor collateral savings.
    """
    if not ({"manage_loans", "approve_loans_executive"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive foreclosure clearance required.")
    try:
        res = db.execute_loan_foreclosure_offset(
            loan_id=loan_id,
            officer_id=user["id"],
            offset_borrower_amount=payload.offset_borrower_amount,
            offset_guarantor_amount=payload.offset_guarantor_amount,
            officer_notes=payload.officer_notes or ""
        )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def _emit_notification(
    recipient_type: str,
    title: str,
    message: str,
    recipient_id: Any = None,
    category: str = "SYSTEM",
    severity: str = "INFO",
    target_roles: Optional[List[str]] = None,
    reference_type: Optional[str] = None,
    reference_id: Optional[str] = None,
    action_route: Optional[str] = None,
) -> None:
    """Best-effort notification emitter; never blocks the primary transaction."""
    try:
        if hasattr(db, "create_notification"):
            db.create_notification(
                recipient_type=recipient_type,
                title=title,
                message=message,
                recipient_id=recipient_id,
                category=category,
                severity=severity,
                target_roles=target_roles,
                reference_type=reference_type,
                reference_id=reference_id,
                action_route=action_route,
            )
        dispatch_notification_email(
            db=db,
            recipient_type=recipient_type,
            title=title,
            message=message,
            recipient_id=recipient_id,
            category=category,
            severity=severity,
            target_roles=target_roles,
            action_route=action_route,
        )
        # Best-effort OS push to the recipients' registered mobile devices.
        push_service.dispatch_push_notification(
            db=db,
            recipient_type=recipient_type,
            title=title,
            message=message,
            recipient_id=recipient_id,
            category=category,
            severity=severity,
            target_roles=target_roles,
            action_route=action_route,
        )
    except Exception as e:
        logger.warning(f"[NOTIFICATION] skipped: {e}")


@app.get("/api/admin/email/status")
def get_email_service_status(user: Dict[str, Any] = Depends(get_current_user)):
    """Executive diagnostic: checks whether SMTP/Resend email alerts are configured."""
    if not (user.get("is_executive") or user.get("is_admin_only")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive access required.")
    from email_service import EmailService, _smtp_config
    cfg = _smtp_config()
    return {
        "configured": EmailService.is_configured(),
        "provider": "resend" if cfg["resend_key"] else "smtp",
        "host": cfg["host"],
        "port": cfg["port"],
        "user": cfg["user"],
        "has_password": bool(cfg["password"]),
        "password_length": len(cfg["password"]),
        "your_user_email": user.get("email"),
    }


@app.post("/api/admin/email/test")
def test_email_service(user: Dict[str, Any] = Depends(get_current_user)):
    """Executive diagnostic: sends a test email synchronously and returns exact SMTP/API outcome."""
    if not (user.get("is_executive") or user.get("is_admin_only")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive access required.")
    from email_service import EmailService, OFFICIAL_EMAIL
    to_addr = str(user.get("email") or OFFICIAL_EMAIL).strip()
    try:
        ok = EmailService.send_email_sync(
            [to_addr],
            subject="[Wealthbridge] Email Service Diagnostic Test",
            text_body=f"This is a live test email from Wealthbridge Portal to {to_addr}.",
            raise_on_error=True,
        )
        return {"status": "success" if ok else "skipped", "sent_to": to_addr, "configured": EmailService.is_configured()}
    except Exception as exc:
        return {"status": "error", "sent_to": to_addr, "error": str(exc)}


class EmailSettingsUpdateRequest(BaseModel):
    paused: bool = False
    categories: Dict[str, bool] = Field(default_factory=dict)


class EmailBroadcastRequest(BaseModel):
    audience: str = Field(default="ALL_MEMBERS", description="ALL_MEMBERS, EXCO, MEMBER, or CUSTOM_EMAILS")
    member_id: Optional[int] = Field(default=None, description="Target member ID when audience=MEMBER")
    custom_emails: Optional[List[str]] = Field(default=None, description="List of target email addresses when audience=CUSTOM_EMAILS")
    subject: str = Field(..., min_length=3, max_length=180)
    message: str = Field("", max_length=60000, description="Plain-text body (fallback / source for the rich-text composer)")
    html: Optional[str] = Field(default=None, max_length=200000, description="Rich-text HTML body from the composer; sanitized server-side")
    member_statuses: Optional[List[str]] = Field(default=None, description="Audience status filter for ALL_MEMBERS: ACTIVE, INACTIVE, or ALL")
    include_officer_signature: Optional[bool] = Field(default=False, description="Append signed-in officer's official signature block")
    include_chairman_signature: Optional[bool] = Field(default=False, description="Legacy alias for include_officer_signature")


_ROLE_TITLES = {
    "PRESIDENT": "President / Chairman",
    "GENERAL_SECRETARY": "General Secretary",
    "FINANCIAL_SECRETARY": "Financial Secretary",
    "TREASURER": "Treasurer",
    "CREDIT_OFFICER": "Credit Officer",
    "INTERNAL_AUDITOR": "Internal Auditor",
    "LEGAL_COMPLIANCE_LEAD": "Legal & Compliance Officer",
    "WELFARE_OFFICER": "Welfare Officer",
    "TECHNOLOGY_SYSTEMS_LEAD": "Technology & Systems Lead",
    "SUPER_ADMIN": "Super Administrator",
}


def _allowed_email_scopes(user: Dict[str, Any]) -> set:
    role = str(user.get("primary_role") or user.get("role") or "").upper()
    perms = set(user.get("permissions") or [])
    if role == "SUPER_ADMIN":
        return {"single", "active", "inactive", "all", "exco"}
    explicit = {p.split(":", 1)[1] for p in perms if isinstance(p, str) and p.startswith("email:")}
    if explicit:
        if "all" in explicit:
            explicit.update({"active", "inactive"})
        return explicit
    if role in ("PRESIDENT", "TECHNOLOGY_SYSTEMS_LEAD") or "manage_settings" in perms:
        return {"single", "active", "inactive", "all", "exco"}
    if "send_emails" in perms or "desk:email" in perms:
        return {"single"}
    return set()


def _has_email_broadcast_access(user: Dict[str, Any]) -> bool:
    return bool(_allowed_email_scopes(user))


@app.get("/api/admin/email/settings")
def get_admin_email_settings(user: Dict[str, Any] = Depends(get_current_user)):
    """Executive/Admin: retrieves runtime email notification pause/category settings and provider status."""
    if not (user.get("is_executive") or user.get("is_admin_only")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive access required.")
    from email_service import EmailService, _smtp_config, get_email_settings
    cfg = _smtp_config()
    provider = "brevo" if cfg["brevo_key"] else ("resend" if cfg["resend_key"] else "smtp")
    st = get_email_settings(db, force_refresh=True)
    return {
        "status": "success",
        "configured": EmailService.is_configured(),
        "provider": provider,
        "from_email": cfg["from_email"],
        "paused": st["paused"],
        "categories": st["categories"],
    }


@app.put("/api/admin/email/settings")
def update_admin_email_settings(payload: EmailSettingsUpdateRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Executive/Admin: pauses/resumes all outbound emails or toggles individual notification categories."""
    if not (user.get("is_executive") or user.get("is_admin_only")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive access required.")
    from email_service import save_email_settings
    updated = save_email_settings(db, payload.dict(), officer_id=user.get("id"))
    try:
        db.log_audit_event(
            user_id=user.get("id"),
            actor_name=user.get("full_name") or user.get("username") or "Executive",
            actor_role=user.get("primary_role") or "EXECUTIVE",
            action="EMAIL_SETTINGS_UPDATED",
            resource_type="SYSTEM_CONFIG",
            resource_id="EMAIL_NOTIFICATION_SETTINGS",
            details_after=updated,
        )
    except Exception:
        pass
    return {"status": "success", **updated}


@app.post("/api/admin/email/broadcast")
def send_admin_email_broadcast(payload: EmailBroadcastRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Executive/Admin: sends a custom announcement email to authorized audiences."""
    scopes = _allowed_email_scopes(user)
    if not ((user.get("is_executive") or user.get("is_admin_only")) and scopes):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Authorized Email & Broadcast clearance required.")

    aud = str(payload.audience or "ALL_MEMBERS").strip().upper()
    statuses = [str(s).strip().upper() for s in (payload.member_statuses or []) if str(s).strip()]
    if aud in ("MEMBER", "CUSTOM_EMAILS"):
        needed = "single"
    elif aud == "EXCO":
        needed = "exco"
    elif statuses == ["ACTIVE"]:
        needed = "active"
    elif statuses == ["INACTIVE"]:
        needed = "inactive"
    else:
        needed = "all"

    if needed not in scopes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"You do not have permission to send emails to this recipient scope ({needed})."
        )

    from email_service import dispatch_custom_broadcast_email
    import html as _html
    message_plain = (payload.message or "").strip()
    message_html = (payload.html or "").strip() or None
    if not message_plain and not message_html:
        raise HTTPException(status_code=400, detail="Please write a message before sending.")

    if payload.include_officer_signature or payload.include_chairman_signature:
        officer_name = str(user.get("full_name") or user.get("username") or "Executive Officer").strip()
        raw_role = str(user.get("primary_role") or user.get("role") or "EXECUTIVE").strip().upper()
        officer_title = _ROLE_TITLES.get(raw_role, raw_role.replace("_", " ").title())
        sig_plain = (
            "\n\n---\n"
            "Signed,\n"
            f"{officer_name}\n"
            f"{officer_title}\n"
            "Wealthbridge Multipurpose Cooperative Society Limited\n"
            "wealthbridge.coopsociety@gmail.com"
        )
        sig_html = (
            '<div style="margin-top:24px;padding-top:14px;border-top:1px solid #cbd5e1;'
            'font-size:13px;color:#334155;line-height:1.6;">'
            '<p style="margin:0 0 6px 0;font-style:italic;color:#64748b;">Signed,</p>'
            f'<p style="margin:0;font-weight:800;color:#0f172a;">{_html.escape(officer_name)}</p>'
            f'<p style="margin:2px 0 0 0;font-weight:700;color:#0f172a;">{_html.escape(officer_title)}</p>'
            '<p style="margin:2px 0 0 0;font-weight:600;color:#065f46;">Wealthbridge Multipurpose Cooperative Society Limited</p>'
            '<p style="margin:2px 0 0 0;font-size:12px;color:#64748b;">wealthbridge.coopsociety@gmail.com</p>'
            '</div>'
        )
        message_plain = (message_plain + sig_plain) if message_plain else sig_plain.strip()
        if message_html:
            message_html = message_html + sig_html
        else:
            message_html = f"<p>{_html.escape(message_plain)}</p>" + sig_html

    try:
        res = dispatch_custom_broadcast_email(
            db=db,
            audience=aud,
            subject=payload.subject.strip(),
            message=message_plain,
            member_id=payload.member_id,
            html=message_html,
            member_statuses=payload.member_statuses,
            custom_emails=payload.custom_emails,
        )
        # Mirror broadcast email to in-app notifications (Web + Lite) and FCM push (.apk)
        try:
            b_title = payload.subject.strip()
            b_msg = (message_plain or "")[:240]
            if aud == "MEMBER" and payload.member_id:
                _emit_notification(
                    "MEMBER", b_title, b_msg,
                    category="ANNOUNCEMENT", severity="INFO",
                    recipient_id=int(payload.member_id), action_route="notifications",
                )
            elif aud in ("EXCO", "ALL_ADMIN", "OFFICER"):
                _emit_notification(
                    "EXCO", b_title, b_msg,
                    category="ANNOUNCEMENT", severity="INFO", action_route="notifications",
                )
            elif aud != "CUSTOM_EMAILS":
                _emit_notification(
                    "ALL_MEMBERS", b_title, b_msg,
                    category="ANNOUNCEMENT", severity="INFO", action_route="notifications",
                )
        except Exception as push_err:
            logger.warning(f"[BROADCAST PUSH MIRROR] skipped: {push_err}")
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


class PaymentReminderSendRequest(BaseModel):
    billing_period: str = Field(..., min_length=7, max_length=7, description="Billing period YYYY-MM")
    subject: str = Field(..., min_length=3, max_length=180)
    template: str = Field(..., min_length=10, max_length=20000)
    only_outstanding: bool = Field(default=True, description="Only send to active members with remaining balance > 0")


def _format_month_label(ym: str) -> str:
    try:
        dt = datetime.strptime(ym[:7] + "-01", "%Y-%m-%d")
        return dt.strftime("%B %Y")
    except Exception:
        return ym


def _collect_active_member_reminders(billing_period: str, only_outstanding: bool = True) -> List[Dict[str, Any]]:
    """Fast batch lookup of active-member monthly advice figures (avoids N+1 Firestore queries)."""
    if hasattr(db, "fs"):
        members = db.fs.query_eq("members", "status", "ACTIVE", limit=500)
        adv_rows = db.fs.query_eq("payment_advices", "billing_period", billing_period, limit=500)
        adv_by_mid: Dict[int, Dict[str, Any]] = {}
        for a in adv_rows:
            try:
                amid = int(a.get("member_id") or 0)
            except Exception:
                continue
            if amid > 0 and (amid not in adv_by_mid or str(a.get("_doc_id") or "") == f"{amid}__{billing_period}"):
                adv_by_mid[amid] = a
        rates = db._monthly_compulsory_dues_rates() if hasattr(db, "_monthly_compulsory_dues_rates") else {"welfare": 1000.0, "admin_levy": 0.0}
        baseline_dues = float(rates.get("welfare") or 0.0) + float(rates.get("admin_levy") or 0.0)
    else:
        members = db.list_members(status_filter="ACTIVE") if hasattr(db, "list_members") else []
        adv_by_mid = {}
        baseline_dues = 1000.0

    out: List[Dict[str, Any]] = []
    for m in members:
        if str(m.get("membership_status") or m.get("status") or "").upper() != "ACTIVE":
            continue
        email = str(m.get("email") or "").strip().lower()
        if not email or "@" not in email:
            continue
        try:
            mid = int(m.get("id") or 0)
        except Exception:
            continue
        if mid <= 0:
            continue
        adv = adv_by_mid.get(mid)
        if adv is None and not hasattr(db, "fs") and hasattr(db, "generate_or_get_monthly_advice"):
            try:
                adv = db.generate_or_get_monthly_advice(mid, billing_period=billing_period) or {}
            except Exception:
                adv = {}
        if adv:
            tot_adv = round(float(adv.get("total_expected_amount") or adv.get("total_amount") or 0.0), 2)
            tot_paid = round(float(adv.get("total_amount_paid") or 0.0), 2)
            rem_bal = max(0.0, round(float(adv.get("outstanding_balance") if adv.get("outstanding_balance") is not None else (tot_adv - tot_paid)), 2))
        else:
            pref_sav = float(m.get("preferred_monthly_savings") or 10000.0)
            shares = round((pref_sav * 0.10 + 499) // 500 * 500, 2)
            tot_adv = round(pref_sav + shares + baseline_dues, 2)
            tot_paid = 0.0
            rem_bal = tot_adv
        if only_outstanding and rem_bal <= 0.0:
            continue
        full_name = str(m.get("full_name") or f"{m.get('first_name') or ''} {m.get('last_name') or ''}").strip() or "Valued Member"
        out.append({
            "member_id": mid,
            "member_code": m.get("member_code") or "",
            "member_name": full_name,
            "email": email,
            "total_advice": tot_adv,
            "total_paid": tot_paid,
            "remaining_balance": rem_bal,
        })
    return out


def _render_payment_reminder_text(text: str, rec: Dict[str, Any], month_label: str) -> str:
    return (
        str(text or "")
        .replace("{member_name}", rec["member_name"])
        .replace("{member_code}", rec.get("member_code") or "")
        .replace("{month_label}", month_label)
        .replace("{total_advice}", f"NGN {rec['total_advice']:,.2f}")
        .replace("{total_paid}", f"NGN {rec['total_paid']:,.2f}")
        .replace("{remaining_balance}", f"NGN {rec['remaining_balance']:,.2f}")
    )


@app.get("/api/admin/email/payment-reminders/preview")
def preview_payment_reminder_emails(
    billing_period: Optional[str] = Query(None, description="YYYY-MM"),
    only_outstanding: bool = Query(True),
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Returns active-member advice summary and editable default template for Payment Reminder emails."""
    scopes = _allowed_email_scopes(user)
    if not (user.get("is_executive") or user.get("is_admin_only")) or not {"active", "all"}.intersection(scopes):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to send payment reminders to active members.")
    ym = (billing_period or datetime.now(timezone.utc).strftime("%Y-%m"))[:7]
    month_label = _format_month_label(ym)
    items = _collect_active_member_reminders(ym, only_outstanding=only_outstanding)
    default_subject = f"Payment Reminder for {month_label} — Wealthbridge Cooperative"
    default_template = (
        "Dear {member_name},\n\n"
        "Season's greetings from **Wealthbridge Multipurpose Cooperative Society Limited**.\n\n"
        "This is a friendly reminder of your monthly cooperative contributions and obligations for **{month_label}**.\n\n"
        "**Your Payment Summary:**\n"
        "- **Total Payment Advice:** {total_advice}\n"
        "- **Total Amount Paid:** {total_paid}\n"
        "- **Outstanding Balance:** {remaining_balance}\n\n"
        "Kindly ensure your outstanding balance is settled on or before the last day of the month through any of our approved payment channels:\n\n"
        "- Wealthbridge Web Portal\n"
        "- Wealthbridge Mobile App\n"
        "- Cooperative Bank Transfer\n\n"
        "Thank you for your continued commitment and contribution to our collective growth.\n\n"
        "**Together, We Save, Grow and Build Financial Possibilities.**\n\n"
        "Warm regards,\n"
        "**Wealthbridge Secretariat**\n"
        "Wealthbridge Multipurpose Cooperative Society Limited"
    )
    sample = items[0] if items else {
        "member_name": "Valued Member",
        "member_code": "WMC-2026-001",
        "total_advice": 11500.0,
        "total_paid": 0.0,
        "remaining_balance": 11500.0,
    }
    return {
        "status": "success",
        "billing_period": ym,
        "month_label": month_label,
        "recipients_count": len(items),
        "default_subject": default_subject,
        "default_template": default_template,
        "sample": sample,
    }


@app.post("/api/admin/email/payment-reminders/send")
def send_payment_reminder_emails(
    payload: PaymentReminderSendRequest,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Sends individualized payment reminder emails (and mobile push alerts) to ACTIVE members."""
    scopes = _allowed_email_scopes(user)
    if not (user.get("is_executive") or user.get("is_admin_only")) or not {"active", "all"}.intersection(scopes):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to send payment reminders to active members.")
    from email_service import EmailService, _build_html_body
    ym = payload.billing_period[:7]
    month_label = _format_month_label(ym)
    items = _collect_active_member_reminders(ym, only_outstanding=payload.only_outstanding)
    if not items:
        raise HTTPException(status_code=400, detail="No active members match the selected payment reminder criteria.")

    import html as _html, re as _re
    from concurrent.futures import ThreadPoolExecutor

    def _send_one_reminder(rec: Dict[str, Any]) -> bool:
        subj = _render_payment_reminder_text(payload.subject.strip(), rec, month_label)
        raw_body = _render_payment_reminder_text(payload.template.strip(), rec, month_label)
        plain_body = _re.sub(r"\*\*(.+?)\*\*", r"\1", raw_body)
        esc_body = _html.escape(raw_body)
        esc_body = _re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc_body)
        rich_html = "<div style=\"font-size:14px;line-height:1.7;color:#1e293b;\">" + esc_body.replace("\n", "<br>") + "</div>"
        html_body = _build_html_body(
            title=subj,
            message=plain_body,
            category="PAYMENT_REMINDER",
            severity="INFO",
            action_route="dues",
            body_html=rich_html,
        )
        ok = False
        try:
            ok = bool(EmailService.send_email_sync([rec["email"]], subject=subj, text_body=plain_body, html_body=html_body, bcc=False))
        except Exception:
            ok = False
        try:
            _emit_notification(
                "MEMBER",
                subj,
                f"Advice: NGN {rec['total_advice']:,.2f} | Paid: NGN {rec['total_paid']:,.2f} | Remaining: NGN {rec['remaining_balance']:,.2f}",
                category="PAYMENT_REMINDER",
                severity="INFO",
                recipient_id=rec["member_id"],
                action_route="dues",
            )
        except Exception:
            pass
        return ok

    sent_count = 0
    failed_count = 0
    with ThreadPoolExecutor(max_workers=5) as pool:
        for ok in pool.map(_send_one_reminder, items):
            if ok:
                sent_count += 1
            else:
                failed_count += 1
    return {"status": "success", "billing_period": ym, "month_label": month_label, "targeted": len(items), "sent_count": sent_count, "failed_count": failed_count}


@app.get("/api/notifications")
def get_system_notifications(
    since: Optional[str] = Query(default=None, description="ISO-8601; return only notifications created after this instant (offline delta sync)"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves active system notifications strictly scoped to the authenticated user or their executive desk."""
    is_admin = bool(user.get("is_executive") or user.get("is_admin_only"))
    return db.get_notifications(
        user["id"],
        is_admin=is_admin,
        user_roles=user.get("roles", []),
        is_admin_only=bool(user.get("is_admin_only")),
        since=since,
    )

@app.post("/api/notifications/{notification_id}/read")
def mark_system_notification_read(notification_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """Marks a notification as read for the current user."""
    is_admin = bool(user.get("is_executive") or user.get("is_admin_only"))
    return {"success": db.mark_notification_as_read(notification_id, user["id"], is_admin=is_admin)}

@app.post("/api/notifications/{notification_id}/unread")
def mark_system_notification_unread(notification_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """Marks a notification as unread for the current user."""
    is_admin = bool(user.get("is_executive") or user.get("is_admin_only"))
    ok = db.mark_notification_as_unread(notification_id, user["id"], is_admin=is_admin) if hasattr(db, "mark_notification_as_unread") else False
    return {"success": ok}

@app.post("/api/notifications/read-all")
def mark_all_system_notifications_read(user: Dict[str, Any] = Depends(get_current_user)):
    """Marks all visible notifications as read for the current user."""
    is_admin = bool(user.get("is_executive") or user.get("is_admin_only"))
    cnt = db.mark_all_notifications_read(
        user["id"],
        is_admin=is_admin,
        user_roles=user.get("roles", []),
        is_admin_only=bool(user.get("is_admin_only")),
    ) if hasattr(db, "mark_all_notifications_read") else 0
    return {"success": True, "updated": cnt}

@app.delete("/api/notifications/{notification_id}")
def clear_system_notification(notification_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """Clears/hides a notification for the current user."""
    is_admin = bool(user.get("is_executive") or user.get("is_admin_only"))
    ok = db.clear_notification(notification_id, user["id"], is_admin=is_admin) if hasattr(db, "clear_notification") else False
    return {"success": ok}

@app.post("/api/notifications/clear-all")
def clear_all_system_notifications(user: Dict[str, Any] = Depends(get_current_user)):
    """Clears all visible notifications for the current user."""
    is_admin = bool(user.get("is_executive") or user.get("is_admin_only"))
    cnt = db.clear_all_notifications(
        user["id"],
        is_admin=is_admin,
        user_roles=user.get("roles", []),
        is_admin_only=bool(user.get("is_admin_only")),
    ) if hasattr(db, "clear_all_notifications") else 0
    return {"success": True, "cleared": cnt}


class PushTokenRequest(BaseModel):
    token: str = Field(..., min_length=8, max_length=4096)
    platform: Optional[str] = "android"


@app.post("/api/push/register")
def register_push_token(payload: PushTokenRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Registers (or refreshes) this device's FCM registration token so that
    server-side alerts can reach the authenticated member's phone."""
    ok = push_service.register_token(user["id"], payload.token, payload.platform, db=db)
    return {"status": "SUCCESS" if ok else "IGNORED"}


@app.post("/api/push/unregister")
def unregister_push_token(payload: PushTokenRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Drops this device's FCM registration token for the authenticated member."""
    push_service.unregister_token(payload.token, db=db)
    return {"status": "SUCCESS"}


@app.get("/api/members/{member_id}/login-prompts")
def get_member_login_prompts(member_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves active modal alerts/prompts for member."""
    if member_id != user["id"] and not (
        "view_all_members" in user.get("permissions", []) or user.get("is_executive")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You may only retrieve your own login prompts.")
    return db.get_login_prompts_for_user(member_id, user.get("member_code", ""), user.get("roles", []))

@app.post("/api/members/{member_id}/loans/{loan_id}/appeal")
def submit_loan_appeal(
    member_id: int,
    loan_id: int,
    payload: SubmitLoanAppealRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Allows a cooperator to contest a declined loan by providing detailed explanation
    and uploading supporting documentation (PDF, image, doc).
    """
    if member_id != user["id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You may only appeal your own loan applications.")
    try:
        res = db.submit_loan_appeal(
            loan_id=loan_id,
            member_id=member_id,
            appeal_comments=payload.appeal_comments,
            attached_document_path=payload.attached_document_path,
            document_name=payload.document_name,
            document_mime_type=payload.document_mime_type
        )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/admin/loan-appeals")
def get_loan_appeals(
    loan_id: Optional[int] = None,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Inspects pending or resolved loan appeals."""
    if not ({"credit_committee_approval", "executive_oversight"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    try:
        appeals = db.get_loan_appeals(loan_id=loan_id)
        return {"status": "success", "data": appeals}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/loan-appeals/{appeal_id}/resolve")
def resolve_loan_appeal(
    appeal_id: int,
    payload: ResolveLoanAppealRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Resolves a contested loan application:
    - REINSTATE: Re-enters loan into pipeline.
    - UPHOLD: Sustains decline.
    """
    if not ({"credit_committee_approval", "executive_oversight"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    try:
        res = db.resolve_loan_appeal(
            appeal_id=appeal_id,
            officer_id=user["id"],
            officer_role=user.get("primary_role", "EXECUTIVE"),
            action=payload.action,
            review_response=payload.review_response
        )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- E. POLARIS BANK MANUAL PAYMENT LOGGING & EXECUTIVE REMITTANCE DESK ---
@app.post("/api/members/{member_id}/manual-payments")
def log_manual_bank_payment(
    member_id: int,
    payload: ManualBankPaymentRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Allows a member to log a direct Polaris Bank transfer with uploaded proof of payment."""
    if member_id != user["id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You may only log payments for your own account.")
    try:
        ref = (payload.payment_reference or payload.bank_reference or "").strip()
        if not ref or len(ref) < 3:
            raise HTTPException(status_code=400, detail="A valid bank reference or teller number is required.")

        res = db.log_manual_bank_payment(
            member_id=member_id,
            amount=payload.amount,
            payment_date=payload.payment_date or date.today().strftime("%Y-%m-%d"),
            payment_reference=ref,
            narration=payload.narration or payload.teller_narration or "",
            receipt_file_path=payload.receipt_file_path or payload.receipt_document_url,
            receipt_mime_type=payload.receipt_mime_type,
            bank_name=payload.bank_name,
        )
        _emit_notification(
            "EXCO",
            f"Payment Proof Uploaded (NGN {float(payload.amount):,.2f})",
            f"{user.get('full_name') or 'A member'} ({user.get('member_code', '')}) uploaded payment proof Ref: {ref} for Treasury verification.",
            category="PAYMENT",
            severity="INFO",
            target_roles=["TREASURER", "FINANCIAL_SECRETARY", "PRESIDENT"],
            reference_type="MANUAL_PAYMENT",
            reference_id=str((res or {}).get("payment_id") or ref),
            action_route="executive",
        )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/admin/manual-payments/pending")
def get_pending_manual_payments(user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves Polaris Bank remittances pending reconciliation by Treasury."""
    if not ({"verify_contributions", "manage_inward_remittances", "authorize_disbursements"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Treasury clearance required.")
    try:
        payments = db.get_pending_manual_payments()
        return {"status": "success", "data": payments}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/treasury/inward-uploads")
def get_treasury_inward_uploads_queue(user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves all pending inward member uploads and manual payments for the Simplified Remittance Desk."""
    if not ({"verify_contributions", "manage_inward_remittances", "authorize_disbursements"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Treasury clearance required.")
    try:
        queue = db.get_inward_upload_queue()
        return {"status": "success", "data": queue}
    except Exception as e:
        logger.error(f"[TREASURY INWARD UPLOADS] error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/members/{member_id}/remittance-advice")
def get_member_remittance_advice_endpoint(
    member_id: int,
    exclude_reference: Optional[str] = Query(default=None),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Fetches real-time remittance advice line items for dynamic allocation."""
    if member_id != user["id"] and not ({"verify_contributions", "manage_inward_remittances", "manage_finances"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        data = db.get_member_remittance_advice(member_id, exclude_reference=exclude_reference)
        return {"status": "success", "data": data}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[REMITTANCE ADVICE] error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/treasury/process-remittance")
def process_simplified_remittance_endpoint(payload: ProcessSimplifiedRemittanceRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Processes credit or debit remittance with granular advice allocation and real-time balance check."""
    if not ({"verify_contributions", "manage_inward_remittances"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Treasury executive privileges required.")
    try:
        officer_id_clean = db._clean_officer_id(user.get("id"))
        res = db.process_simplified_remittance(
            member_id=payload.member_id,
            source=payload.source,
            transaction_type=payload.transaction_type,
            payment_date=payload.payment_date,
            total_amount=payload.total_amount,
            payment_ref=payload.payment_reference,
            narration=payload.narration,
            allocations=payload.allocations or {},
            linked_payment_id=payload.linked_payment_id,
            officer_id=officer_id_clean,
            debit_category=payload.debit_category,
            is_administrative=payload.is_administrative,
            admin_gl_code=payload.admin_gl_code,
            transfer_source_account=payload.transfer_source_account,
            transfer_dest_account=payload.transfer_dest_account,
            idempotency_key=payload.idempotency_key,
            apply_bank_charges=payload.apply_bank_charges,
            loan_id=payload.loan_id,
            suspense_deposit_id=payload.suspense_deposit_id
        )
        if not payload.is_administrative and payload.member_id and hasattr(db, "create_notification"):
            try:
                _dir_u = str(payload.transaction_type or "CREDIT").upper()
                db.create_notification(
                    recipient_type="MEMBER",
                    title=f"{'Credit' if _dir_u == 'CREDIT' else 'Debit'} Alert: NGN {float(payload.total_amount or 0):,.2f}",
                    message=f"{payload.narration or 'Cooperative remittance posted'} (Ref: {payload.payment_reference or res.get('journal_entry', '')}).",
                    category="TRANSACTION",
                    severity="SUCCESS" if _dir_u == "CREDIT" else "INFO",
                    recipient_id=int(payload.member_id),
                    reference_type="TRANSACTION",
                    reference_id=str(payload.payment_reference or res.get("journal_entry") or ""),
                    action_route="transactions",
                )
            except Exception:
                pass
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[SIMPLIFIED REMITTANCE] error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/treasury/modify-remittance")
def modify_simplified_remittance_endpoint(payload: ModifyRemittanceRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Full remittance modification via reverse & repost: reverses the original ledger lines and
    re-posts the corrected remittance (date, amount, allocations) under the same reference.
    Authorized for users with 'modify_remittance' permission, President / Chairman, or Super Admin.
    """
    user_roles = set(user.get("roles", []))
    if user.get("primary_role"):
        user_roles.add(user["primary_role"])

    has_perm = (
        "modify_remittance" in user.get("permissions", [])
        or "PRESIDENT" in user_roles 
        or "SUPER_ADMIN" in user_roles 
        or user.get("is_super_admin")
    )
    if not has_perm:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access Denied: You do not have the 'modify_remittance' permission to modify remittances."
        )

    try:
        officer_name = user.get("full_name") or user.get("first_name", "Chairman")
        officer_id_clean = db._clean_officer_id(user.get("id"))
        res = db.modify_grouped_remittance(
            group_reference=payload.group_reference,
            member_id=payload.member_id,
            source=payload.source,
            transaction_type=payload.transaction_type,
            payment_date=payload.payment_date,
            total_amount=payload.total_amount,
            payment_ref=payload.payment_reference,
            narration=payload.narration,
            allocations=payload.allocations or {},
            officer_id=officer_id_clean,
            officer_name=officer_name,
            reason=(payload.reason or "Chairman modification (reverse & repost)")
        )
        return _assert_mutation_applied(res, "Remittance modification")
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[MODIFY REMITTANCE] error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/manual-payments/{payment_id}/verify")
def verify_manual_bank_payment(
    payment_id: int,
    payload: VerifyManualPaymentRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Verifies a Polaris Bank remittance and credits member ledgers via payment advice waterfall.
    Accessible to Financial Secretary, Treasurer, and President.
    """
    if not ({"verify_contributions", "manage_inward_remittances"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Treasury verification privilege required.")
    try:
        res = db.verify_manual_bank_payment(
            payment_id=payment_id,
            officer_id=user["id"],
            officer_role=user.get("primary_role", "TREASURY_OFFICER"),
            distribution_override=payload.distribution_override,
            verification_notes=payload.verification_notes
        )
        m_id = (res or {}).get("member_id")
        amt = float((res or {}).get("total_amount") or (res or {}).get("amount") or 0.0)
        if m_id:
            _emit_notification(
                "MEMBER",
                "Uploaded Payment Approved & Credited",
                f"Your uploaded payment (#{payment_id}{f' — NGN {amt:,.2f}' if amt > 0 else ''}) has been verified by Treasury and credited to your cooperative ledger.",
                recipient_id=m_id,
                category="PAYMENT",
                severity="SUCCESS",
                reference_type="MANUAL_PAYMENT",
                reference_id=str(payment_id),
                action_route="dues",
            )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/manual-payments/{payment_id}/reject")
def reject_manual_bank_payment(
    payment_id: int,
    payload: RejectManualPaymentRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Rejects an unverified or fraudulent manual bank payment."""
    if not ({"verify_contributions", "manage_inward_remittances"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Treasury verification privilege required.")
    try:
        res = db.reject_manual_bank_payment(
            payment_id=payment_id,
            officer_id=user["id"],
            officer_role=user.get("primary_role", "TREASURY_OFFICER"),
            rejection_reason=payload.rejection_reason
        )
        m_id = (res or {}).get("member_id")
        if m_id:
            _emit_notification(
                "MEMBER",
                "Uploaded Payment Rejected",
                f"Your uploaded payment (#{payment_id}) was declined by Treasury: {payload.rejection_reason or 'Please verify your receipt and re-upload.'}",
                recipient_id=m_id,
                category="PAYMENT",
                severity="DANGER",
                reference_type="MANUAL_PAYMENT",
                reference_id=str(payment_id),
                action_route="dues",
            )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/manual-payments/direct-credit")
def record_direct_member_credit(
    payload: DirectMemberCreditRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Direct executive credit desk for Financial Secretary, Treasurer, and President.
    Allows direct crediting of member savings, shares, or loan repayments with mandatory audit narration.
    """
    if not ({"verify_contributions", "manage_inward_remittances", "authorize_disbursements"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Treasury executive privileges required.")
    try:
        cat = payload.credit_category or payload.destination_account or "SAVINGS"
        res = db.record_direct_member_credit(
            member_id=payload.member_id,
            officer_id=user["id"],
            officer_role=user.get("primary_role", "EXECUTIVE_OFFICER"),
            amount=payload.amount,
            credit_category=cat,
            narration=payload.narration
        )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/manual-payments/direct-debit")
def record_direct_member_debit(
    payload: DirectMemberDebitRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Direct executive debit & outward disbursement desk for Financial Secretary, Treasurer, and President.
    Allows direct debiting of member ordinary savings, target savings, or welfare grant payouts
    with dynamic Polaris Bank charges (CAMF 0.1%, Stamp Duty NGN 50, VAT 7.5%, NIP fee) automatically calculated and posted to GL.
    """
    if not ({"authorize_disbursements", "treasurer_loan_disbursement", "manage_inward_remittances"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Treasury executive privileges required.")
    try:
        cat = payload.debit_category or payload.source_account or "SAVINGS"
        bank_details = None
        if payload.bank_name or payload.account_number:
            bank_details = {
                "bank_name": payload.bank_name,
                "account_number": payload.account_number
            }
        res = db.record_direct_member_debit(
            member_id=payload.member_id,
            officer_id=user["id"],
            officer_role=user.get("primary_role", "EXECUTIVE_OFFICER"),
            amount=payload.amount,
            debit_category=cat,
            narration=payload.narration,
            bank_details=bank_details
        )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/admin/manual-payments/adjustments/pending")
def get_pending_executive_adjustments(user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves all executive adjustment requests awaiting secondary executive review (Maker-Checker)."""
    if not ({"verify_contributions", "manage_inward_remittances", "authorize_disbursements"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    try:
        data = db.get_pending_executive_adjustments()
        return {"status": "success", "data": data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/manual-payments/adjustments/{request_id}/review")
def review_executive_adjustment(
    request_id: int,
    payload: ReviewAdjustmentRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Dual-control Checker step: approves or rejects an executive adjustment drafted by another officer.
    Strictly forbids self-approval (Checker cannot be Maker).
    """
    if not ({"verify_contributions", "manage_inward_remittances", "authorize_disbursements"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    try:
        res = db.review_executive_adjustment(
            request_id=request_id,
            reviewer_id=user["id"],
            reviewer_role=user.get("primary_role", "EXECUTIVE_CHECKER"),
            action=payload.action,
            rejection_reason=payload.rejection_reason
        )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- F. PAYMENT ADVICE REVISION ---
@app.post("/api/admin/payment-advices/{advice_id}/modify")
def modify_payment_advice(
    advice_id: str,
    payload: ModifyAdviceRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Modifies monthly payment advice line items:
    - Scope: THIS_MONTH_ONLY or PERMANENT_COMMITMENT
    - Mandatory statutory justification recorded in immutable audit log.
    Accessible to Financial Secretary, Treasurer, and President.
    """
    if not ({"modify_payment_advice", "manage_finances"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Advice modification privilege required.")
    try:
        modified_items = payload.dict(exclude={"scope", "statutory_justification"}, exclude_unset=True)
        res = db.modify_payment_advice(
            advice_id=advice_id,
            officer_id=user["id"],
            officer_role=user.get("primary_role", "FINANCIAL_SECRETARY"),
            scope=payload.scope,
            modified_items=modified_items,
            statutory_justification=payload.statutory_justification
        )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- F2. COOPERATIVE CORPORATE BANK ACCOUNTS MANAGEMENT ---
@app.get("/api/cooperative-bank-accounts")
def get_public_cooperative_bank_accounts():
    """Returns active cooperative bank accounts for member remittances & payment advice."""
    try:
        return {"status": "success", "data": db.get_cooperative_bank_accounts(is_active_only=True)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/admin/cooperative-bank-accounts")
def get_admin_cooperative_bank_accounts(user: Dict[str, Any] = Depends(get_current_user)):
    """Returns all cooperative bank accounts (active and inactive) for admin desk."""
    try:
        return {"status": "success", "data": db.get_cooperative_bank_accounts(is_active_only=False)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/cooperative-bank-accounts")
def add_cooperative_bank_account(payload: CooperativeBankAccountRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Adds a new cooperative bank account."""
    if not ({"manage_finances", "authorize_disbursements"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Treasury executive privileges required.")
    try:
        return db.add_cooperative_bank_account(
            bank_name=payload.bank_name,
            account_name=payload.account_name,
            account_number=payload.account_number,
            sort_code_or_branch=payload.sort_code_or_branch,
            is_primary=payload.is_primary or False,
            is_active=payload.is_active if payload.is_active is not None else True
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/api/admin/cooperative-bank-accounts/{account_id}")
def update_cooperative_bank_account(account_id: int, payload: Dict[str, Any], user: Dict[str, Any] = Depends(get_current_user)):
    """Updates a cooperative bank account (details, status, primary toggle)."""
    if not ({"manage_finances", "authorize_disbursements"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Treasury executive privileges required.")
    try:
        return db.update_cooperative_bank_account(
            account_id=account_id,
            bank_name=payload.get("bank_name"),
            account_name=payload.get("account_name"),
            account_number=payload.get("account_number"),
            sort_code_or_branch=payload.get("sort_code_or_branch"),
            is_active=payload.get("is_active"),
            is_primary=payload.get("is_primary")
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/admin/cooperative-bank-accounts/{account_id}")
def delete_cooperative_bank_account(account_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """Deletes a cooperative bank account."""
    if not ({"manage_finances", "authorize_disbursements"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Treasury executive privileges required.")
    try:
        return db.delete_cooperative_bank_account(account_id)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- F3. COMPULSORY DUES & LEVIES MANAGEMENT DESK ---
@app.get("/api/admin/compulsory-dues")
def get_compulsory_dues(user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves all compulsory dues with live member contribution tallies."""
    try:
        return {"status": "success", "data": db.get_compulsory_dues(active_only=False)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/compulsory-dues")
def create_compulsory_due(payload: CompulsoryDueRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Creates a new compulsory cooperator due and auto-enrolls all active members without code modification."""
    if not ({"manage_finances", "verify_contributions"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive committee authorization required.")
    try:
        res = db.create_administrative_ledger(
            ledger_code=payload.due_code,
            title=payload.title,
            description=payload.description or "",
            levy_type=payload.billing_type,
            billing_amount=payload.billing_amount,
            target_amount=payload.target_amount or 0.0,
            linked_account_code="4060",
            is_mandatory=payload.is_mandatory if payload.is_mandatory is not None else True,
            created_by=user["id"]
        )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/api/admin/compulsory-dues/{due_id}")
def update_compulsory_due(due_id: int, payload: UpdateCompulsoryDueRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Updates a compulsory due (title, amount, target cap, or pause/active status)."""
    if not ({"manage_finances", "verify_contributions"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive committee authorization required.")
    try:
        return db.update_compulsory_due(
            due_id=due_id,
            title=payload.title,
            description=payload.description,
            billing_amount=payload.billing_amount,
            target_amount=payload.target_amount,
            status=payload.status
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/admin/dues-audit")
def run_dues_audit(
    period: Optional[str] = Query(None, description="As-of billing period YYYY-MM (defaults to current month)"),
    member_id: Optional[int] = Query(None, description="Limit the audit to a single member"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """EXECUTIVE / AUDIT: Reconciles every member's compulsory dues (Welfare Fund and
    Development/Administrative Levies) against the bylaw rule that dues accrue monthly
    from the member's admission (join) month. Reports registration/dues-start month,
    arrears (missing dues), overpayments, and any pre-join billing/payment anomalies."""
    if not ({"view_financial_reports", "manage_finances", "view_ledger_audit", "verify_contributions"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        if not hasattr(db, "run_member_dues_audit"):
            raise HTTPException(status_code=501, detail="The dues audit runs on the Firestore production engine only.")
        return db.run_member_dues_audit(as_of_period=period, member_id=member_id)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class FixAdmissionDateRequest(BaseModel):
    member_id: int = Field(..., description="Member whose admission (join) date is being corrected")
    admission_date: str = Field(..., description="Corrected join date (YYYY-MM-DD); compulsory dues accrue from this month")
    reason: Optional[str] = Field(None, description="Justification for the correction (recorded in the audit trail)")


@app.post("/api/admin/dues-audit/fix-admission-date")
def fix_member_admission_date(payload: FixAdmissionDateRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """SECRETARIAT / EXECUTIVE: Corrects a member's admission (join) date so that compulsory
    dues accrue from the correct month. The before/after values are recorded in the audit trail."""
    if not ({"manage_members", "manage_finances", "view_ledger_audit"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        if not hasattr(db, "correct_member_admission_date"):
            raise HTTPException(status_code=501, detail="Admission-date correction runs on the Firestore production engine only.")
        return db.correct_member_admission_date(
            member_id=payload.member_id,
            new_admission_date=payload.admission_date,
            officer_id=user.get("id"),
            officer_name=user.get("full_name") or user.get("name") or "",
            officer_role=user.get("primary_role") or "",
            reason=payload.reason or "",
        )
    except HTTPException:
        raise
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- F4. REMITTANCE REDISTRIBUTION / RESHARING DESK ---
@app.post("/api/admin/remittances/{distribution_id}/redistribute")
def redistribute_remittance(
    distribution_id: int,
    payload: RedistributeRemittanceRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Treasury Executive Desk: Reallocates or reshares an inward remittance breakdown
    across member ledgers (savings, shares, welfare, loan, dev due) with automatic GL balance check.
    """
    if not ({"verify_contributions", "manage_inward_remittances", "manage_finances"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Treasury executive clearance required.")
    try:
        return _assert_mutation_applied(db.redistribute_remittance(
            distribution_id=distribution_id,
            new_allocations=payload.new_allocations,
            officer_id=user["id"],
            officer_role=user.get("primary_role", "FINANCIAL_SECRETARY"),
            reason=payload.reason or ""
        ), "Remittance redistribution")
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- F5. SINGLE UNIFIED MEMBER LEDGER ---
@app.get("/api/members/{member_id}/unified-ledger")
def get_member_unified_ledger(
    member_id: int,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Returns single consolidated member ledger with tripartite breakdowns,
    running balances, verified inflows, and pending uploads.
    """
    if member_id != user["id"] and not ({"view_all_members", "view_ledger_audit"}.intersection(user.get("permissions", [])) or user.get("is_executive")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        return {"status": "success", "data": db.get_member_unified_ledger(member_id=member_id, limit=limit, offset=offset)}
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- G. TAMPER-EVIDENT FORENSIC AUDIT TRAIL ---
@app.get("/api/admin/audit-logs")
def get_audit_logs(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    actor_id: Optional[int] = None,
    action: Optional[str] = None,
    resource_type: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Forensic inspection of immutable audit trail with deep before/after diffs.
    Strictly restricted to President, Super Admin, and Internal Auditor.
    """
    user_roles = set(user.get("roles", []))
    if user.get("primary_role"):
        user_roles.add(user["primary_role"])
    is_authorized = (
        "system_audit" in user.get("permissions", []) or
        "view_ledger_audit" in user.get("permissions", []) or
        bool({"PRESIDENT", "SUPER_ADMIN", "INTERNAL_AUDITOR", "TREASURER", "FINANCIAL_SECRETARY", "GENERAL_SECRETARY"}.intersection(user_roles)) or
        user.get("is_admin_only", False)
    )
    if not is_authorized:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access strictly restricted to Executive Officers and Auditors.")

    try:
        logs = db.get_audit_logs(
            limit=limit,
            offset=offset,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            date_from=date_from,
            date_to=date_to
        )
        return {"status": "success", "data": logs}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/admin/audit-logs/export")
def export_audit_logs_csv(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Exports forensic audit trail as CSV for legal compliance and external statutory audit."""
    user_roles = set(user.get("roles", []))
    if user.get("primary_role"):
        user_roles.add(user["primary_role"])
    is_authorized = (
        "system_audit" in user.get("permissions", []) or
        "view_ledger_audit" in user.get("permissions", []) or
        bool({"PRESIDENT", "SUPER_ADMIN", "INTERNAL_AUDITOR", "TREASURER", "FINANCIAL_SECRETARY", "GENERAL_SECRETARY"}.intersection(user_roles)) or
        user.get("is_admin_only", False)
    )
    if not is_authorized:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    try:
        logs_data = db.get_audit_logs(limit=2000, offset=0, date_from=date_from, date_to=date_to)
        logs_rows = logs_data.get("logs", []) if isinstance(logs_data, dict) else (logs_data or [])
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["ID", "Timestamp", "Actor ID", "Actor Name", "Actor Role", "Action", "Resource Type", "Resource ID", "IP Address", "Summary"])
        for row in logs_rows:
            writer.writerow([
                row.get("id", ""), row.get("created_at", ""), row.get("user_id", ""),
                row.get("actor_name", ""), row.get("actor_role", ""), row.get("action", ""),
                row.get("resource_type", ""), row.get("resource_id", ""),
                row.get("ip_address", ""), row.get("summary", "")
            ])

        csv_content = output.getvalue()
        filename = f"WMC_Forensic_Audit_Trail_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        return Response(
            content=csv_content,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# -----------------------------------------------------------------------------
# 16. GUARANTOR DIGITAL CONSENT WORKFLOW (MODULE 3 & 6)
# -----------------------------------------------------------------------------
@app.get("/api/members/{member_id}/guarantor-requests")
def get_member_guarantor_requests(
    member_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves all incoming and historical peer loan guarantee requests for a cooperator."""
    if member_id != user["id"] and not (user.get("is_executive") or "credit_committee_approval" in user.get("permissions", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        requests_list = db.get_member_guarantor_requests(member_id)
        return {"status": "success", "data": requests_list}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/members/{member_id}/guarantor-requests/{request_id}/respond")
def respond_to_guarantor_request(
    member_id: int,
    request_id: int,
    payload: GuarantorConsentDecisionRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Executes in-portal digital signature consent:
    - ACCEPT: Validates available unencumbered savings, places administrative collateral lien,
      and if all peer guarantors have signed, advances loan to Stage 1 Credit Committee.
    - DECLINE: Marks guarantee declined and notifies loan applicant.
    """
    if member_id != user["id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the designated guarantor may sign this consent.")
    try:
        result = db.respond_to_guarantor_request(
            guarantor_member_id=member_id,
            guarantor_request_id=request_id,
            decision=payload.decision,
            comments=payload.comments
        )
        b_id = (result or {}).get("borrower_id") or (result or {}).get("member_id")
        if b_id and int(b_id) != int(member_id):
            dec = str(payload.decision or "").upper()
            _emit_notification(
                "MEMBER",
                f"Guarantor {dec.title()}",
                f"{user.get('full_name') or 'Your nominated guarantor'} has {dec.lower()} your loan guarantor request.",
                recipient_id=int(b_id),
                category="GUARANTOR",
                severity="SUCCESS" if dec == "ACCEPT" else "WARNING",
                reference_type="LOAN",
                reference_id=str((result or {}).get("loan_id") or request_id),
                action_route="loans",
            )
        return result
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# -----------------------------------------------------------------------------
# 17. COOPERATOR EXIT, WITHDRAWAL & SETTLEMENT DESK (ARTICLES 9 & 11)
# -----------------------------------------------------------------------------
@app.post("/api/members/{member_id}/exit-request")
def submit_member_exit_request(
    member_id: int,
    payload: MemberExitRequestPayload,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Lodges a statutory cooperator membership withdrawal or deceased estate settlement:
    - Calculates real-time financial obligations and liquidation refund breakdown.
    - Enforces statutory notice period: 60 days for voluntary withdrawal, 0 days for death/estate.
    - Calculates net refund = (Savings + Target Savings + Shares + Bereavement Grant) - (Loans + Fines + Exit Fee).
    - Status set to PENDING_CLEARANCE for General Secretary & President dual sign-off.
    """
    if member_id != user["id"] and not (user.get("is_executive") or "manage_members" in user.get("permissions", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        result = db.submit_member_exit_request(
            member_id=member_id,
            exit_type=payload.exit_type,
            reason=payload.reason,
            supporting_doc_url=payload.supporting_doc_url,
            nok_claimant=payload.nok_claimant
        )
        return result
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/members/{member_id}/exit-request")
def get_member_exit_record(
    member_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves current or historical exit/settlement records for a member."""
    if member_id != user["id"] and not (user.get("is_executive") or "manage_members" in user.get("permissions", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    if hasattr(db, "fs"):
        rows = db.fs.query_eq("member_exits", "member_id", int(member_id), limit=20)
        rows.sort(key=lambda x: int(x.get("id", 0)), reverse=True)
        return {"status": "success" if rows else "none", "data": rows[0] if rows else None}
    try:
        conn = db.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT * FROM member_exits
                WHERE member_id = %s
                ORDER BY id DESC LIMIT 1;
            """, (member_id,))
            exit_rec = cursor.fetchone()
            if not exit_rec:
                return {"status": "none", "data": None}
            for col in ["total_savings_at_exit", "total_target_savings_at_exit", "total_shares_at_exit",
                        "outstanding_loans_at_exit", "outstanding_fines_at_exit", "exit_processing_fee",
                        "bereavement_welfare_grant", "net_refund_amount"]:
                if col in exit_rec:
                    exit_rec[col] = float(exit_rec[col])
            for dt_col in ["notice_date", "statutory_notice_expiry_date", "created_at", "updated_at", "refund_disbursed_at"]:
                if exit_rec.get(dt_col):
                    exit_rec[dt_col] = str(exit_rec[dt_col])
            return {"status": "success", "data": exit_rec}
        finally:
            cursor.close()
            conn.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class MemberDisputeRequest(BaseModel):
    category: str = Field(default="OTHER", description="Dispute/complaint category")
    subject: str = Field(..., min_length=3, max_length=160, description="Complaint subject")
    description: str = Field(..., min_length=10, max_length=4000, description="Detailed complaint or dispute")
    reference_code: Optional[str] = Field(default=None, description="Optional transaction or loan reference")


@app.post("/api/members/{member_id}/disputes")
def submit_member_dispute_endpoint(
    member_id: int,
    payload: MemberDisputeRequest,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Logs a member dispute/complaint (Article 26) and notifies the Secretariat via official email."""
    if member_id != user["id"] and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        rec = db.submit_member_dispute(
            member_id=member_id,
            category=payload.category,
            subject=payload.subject,
            description=payload.description,
            reference_code=payload.reference_code,
        )
        email_sent = False
        try:
            from email_service import EmailService, OFFICIAL_EMAIL
            subj = f"[Member Dispute {rec['dispute_ref']}] {rec['category']} - {rec['subject']}"
            body = (
                f"Wealthbridge Secretariat,\n\n"
                f"A member has submitted a formal dispute/complaint under Article 26:\n\n"
                f"Tracking Ref: {rec['dispute_ref']}\n"
                f"Member: {rec['member_name']} ({rec['member_code']})\n"
                f"Email: {rec['member_email'] or 'N/A'}\n"
                f"Phone: {rec['member_phone'] or 'N/A'}\n"
                f"Category: {rec['category']}\n"
                f"Related Ref: {rec['reference_code'] or 'N/A'}\n"
                f"Subject: {rec['subject']}\n\n"
                f"Details:\n{rec['description']}\n\n"
                f"Submitted At: {rec['created_at']}\n"
            )
            email_sent = bool(EmailService.send_email_sync([OFFICIAL_EMAIL], subject=subj, text_body=body))
        except Exception as mail_err:
            logger.warning(f"[MEMBER DISPUTE EMAIL] Failed to notify Secretariat: {mail_err}")
        try:
            _emit_notification(
                "EXCO",
                f"New Member Dispute: {rec['dispute_ref']}",
                f"{rec['member_name']} ({rec['member_code']}) lodged a {rec['category']} complaint: {rec['subject']}",
                category="GOVERNANCE",
                severity="WARNING",
                target_roles=["GENERAL_SECRETARY", "PRESIDENT", "LEGAL_COMPLIANCE_LEAD"],
                reference_type="DISPUTE",
                reference_id=str(rec["id"]),
                action_route="executive",
            )
        except Exception:
            pass
        return {"status": "success", "data": rec, "secretariat_emailed": email_sent}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[MEMBER DISPUTE] submit error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/members/{member_id}/disputes")
def list_member_disputes_endpoint(
    member_id: int,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Returns disputes/complaints submitted by a member."""
    if member_id != user["id"] and not (user.get("is_executive") or "manage_members" in user.get("permissions", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        return {"status": "success", "data": db.get_member_disputes(member_id)}
    except Exception as e:
        logger.error(f"[MEMBER DISPUTE] list error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class TocPointsSettingsRequest(BaseModel):
    enabled: bool = True
    floor_at_zero: bool = True
    due_day_mode: str = "last_day"
    due_day: int = 28
    points: Dict[str, int] = Field(default_factory=dict)
    tiers: Dict[str, int] = Field(default_factory=dict)


@app.get("/api/toc-points-settings")
@app.get("/api/admin/toc-points-settings")
def get_toc_points_settings_endpoint(user: Dict[str, Any] = Depends(get_current_user)):
    """Returns configurable TOC Credit Scoring Points Matrix settings (SOP Sec. 5)."""
    try:
        return {"status": "success", "data": db.get_toc_points_settings()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.put("/api/admin/toc-points-settings")
def update_toc_points_settings_endpoint(
    payload: TocPointsSettingsRequest,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Updates TOC Credit Scoring Points Matrix settings (Executive / System Config)."""
    perms = set(user.get("permissions", []))
    if not ({"manage_system_config", "manage_admin_users"}.intersection(perms) or user.get("is_super_admin") or user.get("primary_role") in ("PRESIDENT", "SUPER_ADMIN", "FINANCIAL_SECRETARY")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="System Config privileges required.")
    try:
        updated = db.update_toc_points_settings(payload.dict(), officer_id=user.get("id"))
        return {"status": "success", "data": updated}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/admin/toc-points/recalculate")
def recalculate_all_toc_points_endpoint(user: Dict[str, Any] = Depends(get_current_user)):
    """Recalculates TOC Points for all members from their registration/admission date."""
    perms = set(user.get("permissions", []))
    if not ({"manage_system_config", "manage_admin_users"}.intersection(perms) or user.get("is_super_admin") or user.get("primary_role") in ("PRESIDENT", "SUPER_ADMIN", "FINANCIAL_SECRETARY")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="System Config privileges required.")
    try:
        return db.recalculate_all_toc_points(officer_id=user.get("id"))
    except Exception as e:
        logger.error(f"[TOC RECALCULATE] error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/admin/birthdays/send-today")
def trigger_daily_birthday_wishes_endpoint(user: Dict[str, Any] = Depends(get_current_user)):
    """Executive/Admin trigger for today's automated birthday emails & app notifications."""
    if not (user.get("is_executive") or user.get("is_admin_only") or user.get("is_super_admin")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive privileges required.")
    try:
        if hasattr(db, "run_daily_birthday_wishes"):
            return db.run_daily_birthday_wishes()
        return {"status": "skipped", "reason": "Firestore engine required"}
    except Exception as e:
        logger.error(f"[BIRTHDAY SEND] error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/members/{member_id}/toc-points")
def get_member_toc_points_endpoint(member_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """Returns a member's advisory TOC credit score, tier, and recent point events."""
    if member_id != user["id"] and not (user.get("is_executive") or "view_all_members" in user.get("permissions", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        return {"status": "success", "data": db.get_member_toc_points(member_id)}
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/admin/exits/pending")
def get_pending_exits(
    user: Dict[str, Any] = Depends(get_current_user)
):
    """PRESIDENT & GENERAL_SECRETARY: Lists all pending exit/withdrawal files awaiting review."""
    is_authorized = (
        "manage_members" in user.get("permissions", []) or
        "PRESIDENT" in user.get("roles", []) or
        "GENERAL_SECRETARY" in user.get("roles", []) or
        "SUPER_ADMIN" in user.get("roles", []) or
        user.get("is_executive")
    )
    if not is_authorized:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to review exit settlements.")
    try:
        exits = db.get_pending_exits_for_review()
        return {"status": "success", "data": exits}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/admin/exits/{exit_id}/approve")
def approve_exit_settlement(
    exit_id: int,
    payload: ApproveExitSettlementPayload,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """
    GENERAL_SECRETARY & PRESIDENT sign-off: Finalizes cooperator exit, settles accounts,
    disburses net liquidation refund, and transitions member status to EXITED (or DECEASED).
    """
    is_authorized = (
        "manage_members" in user.get("permissions", []) or
        "PRESIDENT" in user.get("roles", []) or
        "GENERAL_SECRETARY" in user.get("roles", []) or
        "SUPER_ADMIN" in user.get("roles", []) or
        user.get("is_executive")
    )
    if not is_authorized:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to finalize exit settlements.")
    try:
        role = user.get("primary_role") or ("PRESIDENT" if "PRESIDENT" in user.get("roles", []) else "GENERAL_SECRETARY")
        result = db.approve_member_exit_settlement(
            exit_id=exit_id,
            officer_id=user["id"],
            officer_role=role,
            refund_payment_ref=payload.refund_payment_ref
        )
        return result
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# MODULE 4: ACCOUNTING & FINANCIAL CONTROL ENDPOINTS
# =============================================================================

@app.get("/api/accounting/chart-of-accounts")
def get_chart_of_accounts(
    account_type: Optional[str] = Query(None, description="ASSET, LIABILITY, EQUITY, INCOME, or EXPENSE"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves standard Chart of Accounts with live posted debit/credit/net balances."""
    if not (
        user.get("is_executive")
        or {"manage_accounting", "view_financial_statements", "verify_contributions", "manage_inward_remittances"}.intersection(user.get("permissions", []))
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to view general ledger accounts.")
    try:
        return {"status": "success", "data": db.get_chart_of_accounts(account_type=account_type)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/accounting/ledger-fee-rules")
def list_ledger_fee_rules(
    trigger_category: Optional[str] = Query(None),
    user: Dict[str, Any] = Depends(get_current_user)
):
    if not (user.get("is_executive") or {"manage_accounting", "manage_inward_remittances", "verify_contributions"}.intersection(user.get("permissions", []))):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    return {"status": "success", "data": db.get_ledger_fee_rules(trigger_category=trigger_category)}

@app.post("/api/accounting/ledger-fee-rules")
def create_ledger_fee_rule_endpoint(
    payload: LedgerFeeRuleRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accounting executive clearance required.")
    try:
        return db.create_ledger_fee_rule(
            rule_name=payload.rule_name,
            trigger_category=payload.trigger_category,
            fee_gl_code=payload.fee_gl_code,
            receivable_gl_code=payload.receivable_gl_code,
            calc_mode=payload.calc_mode,
            fee_value=payload.fee_value,
            collection_mode=payload.collection_mode,
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))

@app.delete("/api/accounting/ledger-fee-rules/{rule_id}")
def delete_ledger_fee_rule_endpoint(rule_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accounting executive clearance required.")
    return db.delete_ledger_fee_rule(rule_id)

@app.get("/api/loans/{loan_id}/offer-schedule/pdf")
def get_loan_offer_schedule_pdf(
    loan_id: int,
    request: Request,
    token: Optional[str] = Query(None)
):
    """Generates official Loan Offer & Repayment Schedule PDF after approval."""
    user = _resolve_download_user(request, token)
    loan_data = db.get_loan_offer_schedule_data(loan_id)
    if loan_data["member_id"] != user["id"] and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    pdf_bytes = AdvicePdfService.generate_loan_offer_schedule_pdf(loan_data)
    filename = f"Wealthbridge_Loan_Offer_{loan_data['loan_reference']}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )

@app.post("/api/accounting/chart-of-accounts")
def create_chart_of_accounts_account(
    payload: CreateChartOfAccountRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Creates a custom General Ledger account in the Chart of Accounts."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to create Chart of Accounts ledgers.")
    try:
        officer_id = user.get("id") or 1
        if isinstance(officer_id, str) and officer_id.startswith("admin-"):
            officer_id = int(officer_id.split("-")[1])
        res = db.create_chart_of_accounts_account(
            account_code=payload.account_code,
            account_name=payload.account_name,
            account_type=payload.account_type,
            description=payload.description or "",
            created_by_officer_id=int(officer_id)
        )
        return {"status": "success", "data": res}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/admin/administrative-ledgers")
def list_administrative_ledgers(
    status: Optional[str] = Query(None, description="ACTIVE, PAUSED, or CONCLUDED"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Lists all collective administrative ledgers and special purpose funds."""
    if not (
        user.get("is_executive")
        or {"manage_accounting", "view_financial_statements", "verify_contributions", "manage_inward_remittances"}.intersection(user.get("permissions", []))
    ):
        raise HTTPException(status_code=403, detail="Executive clearance required to view administrative ledgers.")
    try:
        ledgers = db.get_administrative_ledgers(status=status)
        total_billed = sum(float(l.get("total_billed") or 0.0) for l in ledgers)
        total_collected = sum(float(l.get("total_collected") or 0.0) for l in ledgers)
        total_outstanding = sum(float(l.get("total_outstanding") or 0.0) for l in ledgers)
        active_count = sum(1 for l in ledgers if l.get("status") == "ACTIVE")
        summary = {
            "total_ledgers": len(ledgers),
            "active_ledgers": active_count,
            "total_billed": total_billed,
            "total_collected": total_collected,
            "total_outstanding": total_outstanding
        }
        return {"status": "success", "data": ledgers, "summary": summary}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/admin/administrative-ledgers")
def create_administrative_ledger(
    payload: CreateAdministrativeLedgerRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Creates a new administrative levy / special purpose ledger and enrolls active members."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to create administrative ledgers.")
    try:
        officer_id = user.get("id") or 1
        if isinstance(officer_id, str) and officer_id.startswith("admin-"):
            officer_id = int(officer_id.split("-")[1])
        res = db.create_administrative_ledger(
            ledger_code=payload.ledger_code,
            title=payload.title,
            description=payload.description or "",
            levy_type=payload.levy_type,
            billing_amount=payload.billing_amount,
            target_amount=payload.target_amount or 0.0,
            linked_account_code=payload.linked_account_code or "4060",
            is_mandatory=bool(payload.is_mandatory),
            created_by=int(officer_id)
        )
        return {"status": "success", "data": res, "enrolled_count": res.get("enrolled_count", 0)}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/api/admin/administrative-ledgers/{ledger_id}/status")
def update_administrative_ledger_status(
    ledger_id: int,
    payload: UpdateAdministrativeLedgerStatusRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Updates administrative ledger lifecycle status: ACTIVE, PAUSED, or CONCLUDED."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to alter administrative ledgers.")
    try:
        officer_id = user.get("id") or 1
        if isinstance(officer_id, str) and officer_id.startswith("admin-"):
            officer_id = int(officer_id.split("-")[1])
        res = db.update_administrative_ledger_status(
            ledger_id=ledger_id,
            status=payload.status,
            officer_id=int(officer_id)
        )
        return {"status": "success", "data": res}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/admin/administrative-ledgers/{ledger_id}/members")
def get_administrative_ledger_members(
    ledger_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves detailed member billing & payment progress for an administrative ledger."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to view member ledger participation.")
    try:
        return {"status": "success", "data": db.get_administrative_ledger_members(ledger_id=ledger_id)}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/members/{member_id}/administrative-ledgers")
def get_member_administrative_ledgers(
    member_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves personal administrative ledger obligations and contributions for a member."""
    if member_id != user["id"] and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to member administrative portfolio.")
    try:
        return {"status": "success", "data": db.get_member_administrative_ledgers(member_id=member_id)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/accounting/trial-balance")
def get_trial_balance(
    as_of_date: Optional[str] = Query(None, description="Cut-off date (YYYY-MM-DD)"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Generates standard Trial Balance verifying double-entry Debits == Credits."""
    if not (
        user.get("is_executive")
        or {"manage_accounting", "view_financial_statements", "verify_contributions", "manage_inward_remittances"}.intersection(user.get("permissions", []))
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to view trial balance.")
    try:
        return {"status": "success", "data": db.get_trial_balance(as_of_date=as_of_date)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/accounting/income-expenditure")
def get_income_expenditure_statement(
    date_from: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    date_to: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Generates Statement of Comprehensive Income (Operational Surplus and 50% statutory reserve)."""
    if not (
        user.get("is_executive")
        or {"manage_accounting", "view_financial_statements", "verify_contributions", "manage_inward_remittances"}.intersection(user.get("permissions", []))
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to view income statements.")
    try:
        return {"status": "success", "data": db.get_income_and_expenditure(date_from=date_from, date_to=date_to)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/accounting/balance-sheet")
def get_balance_sheet(
    as_of_date: Optional[str] = Query(None, description="As of date (YYYY-MM-DD)"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Generates Statement of Financial Position (Balance Sheet: Assets == Liabilities + Equity)."""
    if not (
        user.get("is_executive")
        or {"manage_accounting", "view_financial_statements", "verify_contributions", "manage_inward_remittances"}.intersection(user.get("permissions", []))
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to view balance sheet.")
    try:
        return {"status": "success", "data": db.get_balance_sheet(as_of_date=as_of_date)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/accounting/cash-flow")
def get_cash_flow_statement(
    date_from: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    date_to: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Generates Cash Flow Statement (Operating, Investing, Financing activities)."""
    if not (
        user.get("is_executive")
        or {"manage_accounting", "view_financial_statements", "verify_contributions", "manage_inward_remittances"}.intersection(user.get("permissions", []))
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to view cash flows.")
    try:
        return {"status": "success", "data": db.get_cash_flow_statement(date_from=date_from, date_to=date_to)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/accounting/journal-entries")
def get_journal_entries(
    status_filter: Optional[str] = Query(None, alias="status", description="DRAFT, POSTED, or REJECTED"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Lists General Ledger journal entries with full line items."""
    if not (
        user.get("is_executive")
        or {"manage_accounting", "view_financial_statements", "verify_contributions", "manage_inward_remittances"}.intersection(user.get("permissions", []))
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to view journal entries.")
    try:
        return {"status": "success", "data": db.get_journal_entries(status=status_filter, limit=limit, offset=offset)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/accounting/journal-entries")
def create_manual_journal_entry(
    payload: SubmitJournalEntryPayload,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Maker step: Drafts a balanced manual journal entry awaiting Checker approval."""
    if not (user.get("is_executive") or "post_manual_journal" in user.get("permissions", []) or "manage_accounting" in user.get("permissions", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission required to draft manual journal entries.")
    try:
        res = db.submit_manual_journal_entry(
            entry_date=payload.entry_date,
            narration=payload.narration,
            lines=[l.dict() for l in payload.lines],
            created_by=user["id"],
            supporting_doc_url=payload.supporting_doc_url
        )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/accounting/journal-entries/{entry_id}/approve")
def approve_manual_journal_entry(
    entry_id: int,
    payload: ApproveJournalEntryPayload,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Checker step: President / Auditor reviews and posts (or rejects) draft manual journal."""
    can_approve = (
        "approve_manual_journal" in user.get("permissions", []) or
        "PRESIDENT" in user.get("roles", []) or
        "SUPER_ADMIN" in user.get("roles", [])
    )
    if not can_approve:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Checker clearance (President / Auditor / Super Admin) required to review journals.")
    try:
        role = user.get("primary_role") or ("PRESIDENT" if "PRESIDENT" in user.get("roles", []) else "AUDITOR")
        res = db.approve_manual_journal_entry(
            entry_id=entry_id,
            officer_id=user["id"],
            officer_role=role,
            action=payload.action,
            rejection_reason=payload.rejection_reason
        )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/accounting/sync-transactions")
def sync_transactions_to_general_ledger(
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Reconciles and syncs historical transactions into double-entry General Ledger."""
    if not (user.get("is_executive") or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required for GL reconciliation.")
    try:
        return db.sync_transactions_to_general_ledger()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# MODULE 5: DIVIDEND & ANNUAL SURPLUS DISTRIBUTION ENDPOINTS
# =============================================================================

@app.post("/api/dividends/simulate")
def simulate_dividend_distribution(
    payload: SimulateDividendPayload,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Executes dynamic annual dividend distribution simulation with custom weighting and qualification rules."""
    if not (user.get("is_executive") or "simulate_dividends" in user.get("permissions", []) or "manage_accounting" in user.get("permissions", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to simulate dividends.")
    try:
        sim = db.simulate_dividend_distribution(
            period_name=payload.period_name,
            financial_year_start=payload.financial_year_start,
            financial_year_end=payload.financial_year_end,
            net_surplus=payload.net_surplus,
            statutory_reserve_pct=payload.statutory_reserve_pct,
            weight_share_pct=payload.weight_share_pct,
            weight_savings_pct=payload.weight_savings_pct,
            weight_patronage_pct=payload.weight_patronage_pct,
            min_shares=payload.min_shares,
            min_months=payload.min_months,
            disqualify_arrears=payload.disqualify_arrears,
            simulated_by=user["id"]
        )
        return {"status": "success", "data": sim}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/dividends/save-simulation")
def save_dividend_simulation(
    payload: SaveDividendPayload,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Persists a simulated dividend run as a period in AUDIT_REVIEW status."""
    if not (user.get("is_executive") or "simulate_dividends" in user.get("permissions", []) or "manage_accounting" in user.get("permissions", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to save dividend period.")
    try:
        return db.save_dividend_period(payload.simulation_data, officer_id=user["id"])
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/dividends/periods")
def get_dividend_periods(
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Lists all dividend distribution periods."""
    if not (user.get("is_executive") or "view_financial_statements" in user.get("permissions", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to view dividend periods.")
    try:
        return {"status": "success", "data": db.get_dividend_periods()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/dividends/periods/{period_id}")
def get_dividend_period_details(
    period_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves full member-level allocation audit table for a dividend distribution period."""
    if not (user.get("is_executive") or "view_financial_statements" in user.get("permissions", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required to view dividend details.")
    try:
        return {"status": "success", "data": db.get_dividend_period_details(period_id=period_id)}
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/dividends/periods/{period_id}/approve")
def approve_and_post_dividend(
    period_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Presidential sign-off: Disburses dividends, credits member savings, and posts double-entry GL."""
    can_approve = (
        "approve_dividends" in user.get("permissions", []) or
        "PRESIDENT" in user.get("roles", []) or
        "SUPER_ADMIN" in user.get("roles", [])
    )
    if not can_approve:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Presidential sign-off clearance required to post dividend distribution.")
    try:
        role = user.get("primary_role") or ("PRESIDENT" if "PRESIDENT" in user.get("roles", []) else "SUPER_ADMIN")
        return db.approve_and_post_dividend(period_id=period_id, officer_id=user["id"], officer_role=role)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/members/{member_id}/dividend-preference")
def get_member_dividend_preference(
    member_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves member's surplus distribution payout choice (SAVINGS_CREDIT vs BANK_TRANSFER)."""
    if member_id != user["id"] and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    if hasattr(db, "fs"):
        m = db.fs.get_doc("members", str(member_id))
        if not m:
            raise HTTPException(status_code=404, detail="Member not found.")
        return {"status": "success", "data": {
            "id": m.get("id"),
            "member_code": m.get("member_code"),
            "dividend_payout_preference": m.get("dividend_payout_preference"),
            "bank_name": m.get("bank_name"),
            "bank_account_number": m.get("bank_account_number"),
            "bank_account_name": m.get("bank_account_name"),
        }}
    try:
        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT id, member_code, dividend_payout_preference, bank_name, bank_account_number, bank_account_name FROM members WHERE id = %s;", (member_id,))
            m = cur.fetchone()
            if not m:
                raise HTTPException(status_code=404, detail="Member not found.")
            return {"status": "success", "data": m}
        finally:
            cur.close()
            conn.close()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.put("/api/members/{member_id}/dividend-preference")
def update_member_dividend_preference(
    member_id: int,
    payload: UpdateDividendPreferencePayload,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Allows member to set their dividend payout choice."""
    if member_id != user["id"] and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        return db.update_member_dividend_payout_preference(member_id=member_id, payout_preference=payload.payout_preference)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/members/{member_id}/dividend-history")
def get_member_dividend_history(
    member_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Returns member's dividend distribution history."""
    if member_id != user["id"] and not user.get("is_executive"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        return {"status": "success", "data": db.get_member_dividend_history(member_id=member_id)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# 21. BANK STATEMENT RECONCILIATION & SUSPENSE API
# =============================================================================
from statement_parser import UniversalStatementParser

class ApproveStatementLineMatchRequest(BaseModel):
    member_id: Optional[int] = Field(None, description="Cooperator to credit this deposit to")
    is_administrative: bool = Field(False, description="True if matching directly to an Administrative / GL account")
    admin_gl_code: Optional[str] = Field(None, description="Chart of Accounts GL code when is_administrative is True")
    is_already_recorded: bool = Field(False, description="True if linking to an already-recorded ledger entry without re-posting")
    linked_journal_entry_id: Optional[int] = Field(None, description="Existing journal_entries.id when is_already_recorded is True")
    linked_reference: Optional[str] = Field(None, description="Existing entry_number/source_reference when is_already_recorded is True")
    notes: Optional[str] = Field(None, description="Reconciliation notes")

class PurgeStatementLineRequest(BaseModel):
    comment: str = Field(..., min_length=3, description="Mandatory audit comment explaining why this statement line is being purged")

class BookToSuspenseRequest(BaseModel):
    notes: Optional[str] = Field(None, description="Notes on why deposit is unallocated")

class AllocateSuspenseDepositRequest(BaseModel):
    member_id: int = Field(..., description="Cooperator claiming this suspense deposit")
    notes: Optional[str] = Field(None, description="Allocation notes")

@app.post("/api/treasury/bank-statements/preview")
async def preview_bank_statement(
    file: UploadFile = File(...),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Parses statement file headers and first 5 rows for column mapping confirmation."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required for bank reconciliation.")
    try:
        content = await file.read()
        records, detected_mapping, headers = UniversalStatementParser.parse(file.filename, content)
        preview_rows = []
        for rec in records[:5]:
            row_dict = {}
            if detected_mapping.get("date"):
                row_dict[detected_mapping["date"]] = rec.get("transaction_date", "")
            if detected_mapping.get("reference"):
                row_dict[detected_mapping["reference"]] = rec.get("reference", "")
            if detected_mapping.get("narration"):
                row_dict[detected_mapping["narration"]] = rec.get("narration", "")
            if detected_mapping.get("credit"):
                row_dict[detected_mapping["credit"]] = f"{rec.get('deposit_amount', 0):,.2f}"
            if detected_mapping.get("debit"):
                row_dict[detected_mapping["debit"]] = f"{rec.get('withdrawal_amount', 0):,.2f}"
            if detected_mapping.get("balance") and rec.get("balance") is not None:
                row_dict[detected_mapping["balance"]] = f"{rec.get('balance', 0):,.2f}"
            preview_rows.append(row_dict)
        return {
            "status": "success",
            "filename": file.filename,
            "headers": headers,
            "detected_mapping": detected_mapping,
            "suggested_mapping": detected_mapping,
            "sample_records": records[:5],
            "preview_rows": preview_rows,
            "total_extracted": len(records),
            "total_raw_rows": len(records)
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse statement: {str(e)}")

@app.post("/api/treasury/bank-statements/upload")
async def upload_bank_statement(
    file: UploadFile = File(...),
    bank_name: str = Form("Polaris Bank Limited"),
    col_date: Optional[str] = Form(None),
    col_reference: Optional[str] = Form(None),
    col_narration: Optional[str] = Form(None),
    col_credit: Optional[str] = Form(None),
    col_debit: Optional[str] = Form(None),
    col_balance: Optional[str] = Form(None),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Uploads bank statement, auto-maps columns, and executes multi-tier anti-duplication reconciliation."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required for bank reconciliation.")
    try:
        content = await file.read()
        mapping = None
        if any([col_date, col_reference, col_narration, col_credit]):
            mapping = {
                "date": col_date,
                "reference": col_reference,
                "narration": col_narration,
                "credit": col_credit,
                "debit": col_debit,
                "balance": col_balance
            }

        records, active_mapping, headers = UniversalStatementParser.parse(file.filename, content, mapping)
        if not records:
            raise ValueError("No transaction records could be parsed from the provided file.")

        result = db.process_and_reconcile_statement(
            filename=file.filename,
            parsed_rows=records,
            bank_name=bank_name,
            uploaded_by=user.get("id") or 1
        )
        return {"status": "success", "message": f"Successfully processed {len(records)} transactions.", "data": result}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/treasury/bank-statements")
def list_bank_statements(user: Dict[str, Any] = Depends(get_current_user)):
    """Lists all uploaded bank statements with reconciliation statistics."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    return {"status": "success", "data": db.get_bank_statements()}

@app.get("/api/treasury/bank-statements/{statement_id}")
def get_bank_statement_details(
    statement_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves full statement lines grouped by reconciliation match tier."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    try:
        return {"status": "success", "data": db.get_bank_statement_details(statement_id)}
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/treasury/bank-statements/{statement_id}")
def purge_bank_statement(
    statement_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Purges/deletes an uploaded bank statement and its non-locked lines from archive."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    try:
        res = db.delete_bank_statement(statement_id=statement_id, officer_id=user.get("id") or 1)
        return {"status": "success", "message": res["message"], "data": res}
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/treasury/bank-statements/lines/{line_id}/candidate-ledger-entries")
def get_statement_line_candidate_entries(
    line_id: int,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Returns posted/confirmed journal entries around the statement line date for manual duplicate linking."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    try:
        return {"status": "success", "data": db.get_candidate_ledger_entries_for_line(line_id)}
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/treasury/bank-statements/lines/{line_id}/approve")
def approve_statement_match(
    line_id: int,
    payload: ApproveStatementLineMatchRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Approves a confirmed/suggested match, posts to GL, or links to an already-recorded ledger entry."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    try:
        res = db.approve_statement_match(
            line_id=line_id,
            member_id=payload.member_id,
            officer_id=user.get("id") or 1,
            notes=payload.notes,
            is_administrative=payload.is_administrative,
            admin_gl_code=payload.admin_gl_code,
            is_already_recorded=payload.is_already_recorded,
            linked_journal_entry_id=payload.linked_journal_entry_id,
            linked_reference=payload.linked_reference
        )
        if payload.is_already_recorded:
            msg = "Statement line linked to existing ledger entry and tagged CONFIRMED (no duplicate posted)."
        elif payload.is_administrative:
            msg = "Statement line posted to Administrative GL and tagged CONFIRMED."
        else:
            msg = "Statement line reconciled, credited to member, and tagged CONFIRMED."
        return {"status": "success", "message": msg, "data": res}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/treasury/bank-statements/lines/{line_id}/purge")
def purge_statement_line_endpoint(
    line_id: int,
    payload: PurgeStatementLineRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Purges a single unreconciled/duplicate statement line with a mandatory audit comment."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    try:
        res = db.purge_statement_line(
            line_id=line_id,
            officer_id=user.get("id") or 1,
            comment=payload.comment
        )
        return {"status": "success", "message": "Statement line purged with audit comment.", "data": res}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/treasury/bank-statements/lines/{line_id}/suspense")
def book_to_suspense(
    line_id: int,
    payload: BookToSuspenseRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Books an unknown bank deposit to the Floating Suspense Ledger (GL 2040)."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    try:
        res = db.book_statement_line_to_suspense(
            line_id=line_id,
            officer_id=user.get("id") or 1,
            notes=payload.notes
        )
        return {"status": "success", "message": "Deposit booked to Floating Suspense Ledger.", "data": res}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/treasury/floating-suspense")
def get_floating_suspense(
    status: Optional[str] = Query(None, description="FLOATING, CLAIMED, or REFUNDED"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Lists unallocated floating deposits in Suspense."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    return {"status": "success", "data": db.get_floating_suspense_deposits(status)}

@app.post("/api/treasury/floating-suspense/{deposit_id}/allocate")
def allocate_floating_suspense(
    deposit_id: int,
    payload: AllocateSuspenseDepositRequest,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Allocates a floating suspense deposit to a claiming member and clears suspense liability."""
    if not (user.get("is_executive") or "manage_accounting" in user.get("permissions", []) or "SUPER_ADMIN" in user.get("roles", [])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Executive clearance required.")
    try:
        res = db.allocate_floating_suspense_deposit(
            deposit_id=deposit_id,
            member_id=payload.member_id,
            officer_id=user.get("id") or 1,
            notes=payload.notes
        )
        return {"status": "success", "message": f"Successfully allocated NGN {res['amount']:,.2f} from Suspense to Member #{payload.member_id}.", "data": res}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


os.makedirs(os.path.join(os.path.dirname(__file__), "uploads"), exist_ok=True)


def _serve_authenticated_upload(filename: str, user: Dict[str, Any]) -> FileResponse:
    safe = os.path.basename(filename or "")
    if not safe or safe != filename or ".." in safe:
        raise HTTPException(status_code=400, detail="Invalid filename.")
    parts = safe.split("_")
    owner_id = parts[1] if len(parts) >= 3 and parts[0] == "wmc" else None
    is_exec = bool(
        user.get("is_executive")
        or user.get("is_admin_only")
        or {"manage_members", "verify_contributions", "view_all_members", "executive_oversight"}.intersection(user.get("permissions", []))
    )
    if not is_exec and (not owner_id or str(user.get("id")) != str(owner_id)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to view this file.")
    path = os.path.join(os.path.dirname(__file__), "uploads", safe)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Uploaded file not found.")
    return FileResponse(path)


@app.get("/uploads/{filename}")
def get_uploaded_file(filename: str, user: Dict[str, Any] = Depends(get_current_user)):
    """Authenticated access to uploaded receipts and KYC documents."""
    return _serve_authenticated_upload(filename, user)


@app.get("/api/uploads/{filename}")
def get_uploaded_file_api(filename: str, user: Dict[str, Any] = Depends(get_current_user)):
    """Authenticated /api alias for uploaded receipts and KYC documents."""
    return _serve_authenticated_upload(filename, user)


# =============================================================================
# TIER AUTO-EVALUATION ENDPOINT
# =============================================================================

@app.post("/api/members/{member_id}/evaluate-tier")
def evaluate_member_tier(member_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Manually triggers the backend 4-month average remittance tier evaluation
    for a specific member. The tier is also auto-triggered after every payment
    posting and at the start of every monthly advice generation.
    Returns the old tier, new tier, average monthly figure, and whether the tier changed.
    """
    allowed_roles = {"SUPER_ADMIN", "ADMIN", "FINANCIAL_SECRETARY", "PRESIDENT"}
    user_role = user.get("primary_role") or user.get("role")
    if user_role not in allowed_roles and not user.get("is_executive") and not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Insufficient privileges to trigger tier evaluation.")
    try:
        result = db.auto_evaluate_tier(member_id)
        return {"status": "success", "data": result}
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/members/evaluate-all-tiers")
def evaluate_all_member_tiers(user: Dict[str, Any] = Depends(get_current_user)):
    """
    Bulk re-evaluates contribution tiers for all ACTIVE members based on
    their 4-month average remittance. Returns a summary of how many tiers changed.
    """
    allowed_roles = {"SUPER_ADMIN", "ADMIN", "PRESIDENT"}
    user_role = user.get("primary_role") or user.get("role")
    if user_role not in allowed_roles and not user.get("is_executive") and not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Insufficient privileges.")
    try:
        if hasattr(db, "fs"):
            members = [m for m in db.list_members() if m.get("status") in ("ACTIVE", "PENDING_KYC")]
        else:
            conn = db.get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT id FROM members WHERE status IN ('ACTIVE', 'PENDING_KYC');")
            members = cursor.fetchall()
            cursor.close()
            conn.close()

        results = {"evaluated": 0, "changed": 0, "errors": 0, "changes": []}
        for m in members:
            try:
                res = db.auto_evaluate_tier(m["id"])
                results["evaluated"] += 1
                if res.get("changed"):
                    results["changed"] += 1
                    results["changes"].append({
                        "member_id": m["id"],
                        "member_code": res.get("member_code"),
                        "old_tier": res["old_tier"],
                        "new_tier": res["new_tier"],
                        "avg_monthly": res["avg_monthly"]
                    })
            except Exception:
                results["errors"] += 1

        return {"status": "success", "data": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# ADMIN USER MANAGEMENT (RBAC) ENDPOINTS
# =============================================================================

class CreateAdminUserRequest(BaseModel):
    username: str
    email: str
    full_name: str
    role: str
    password: str
    linked_member_id: Optional[int] = None
    extra_permissions: Optional[list] = []

class UpdateAdminUserRequest(BaseModel):
    full_name: Optional[str] = None
    role: Optional[str] = None
    extra_permissions: Optional[list] = None
    is_active: Optional[bool] = None

class ResetAdminPasswordRequest(BaseModel):
    new_password: str

class LinkMemberRequest(BaseModel):
    member_code_or_id: Optional[str] = None
    member_code: Optional[str] = None
    member_password: Optional[str] = None

class SwitchToMemberRequest(BaseModel):
    pass


def is_admin_management_authorized(user: Dict[str, Any]) -> bool:
    """Checks whether the calling user has clearance to manage executive user accounts."""
    perms = user.get("permissions", [])
    roles = user.get("roles", [])
    return bool(
        "manage_admin_users" in perms or
        "SUPER_ADMIN" in roles or
        "PRESIDENT" in roles or
        "TECHNOLOGY_SYSTEMS_LEAD" in roles or
        user.get("is_admin_only")
    )

@app.get("/api/admin/roles-metadata")
def get_roles_metadata(user: Dict[str, Any] = Depends(get_current_user)):
    """Returns statutory executive roles, their readable titles, and default desk entitlements."""
    if not is_admin_management_authorized(user):
        raise HTTPException(status_code=403, detail="Permission denied.")
    
    from wbmf_db import ROLE_DESK_MAP
    roles_info = [
        {"role": "SUPER_ADMIN", "label": "Super Administrator (Universal Clearance Across All Desks)", "desks": ROLE_DESK_MAP.get("SUPER_ADMIN", [])},
        {"role": "PRESIDENT", "label": "President & Board Lead (Governance, Approvals & Oversight)", "desks": ROLE_DESK_MAP.get("PRESIDENT", [])},
        {"role": "GENERAL_SECRETARY", "label": "General Secretary (Admissions, KYC & Secretariat)", "desks": ROLE_DESK_MAP.get("GENERAL_SECRETARY", [])},
        {"role": "FINANCIAL_SECRETARY", "label": "Financial Secretary (Treasury, Ledger & Billing)", "desks": ROLE_DESK_MAP.get("FINANCIAL_SECRETARY", [])},
        {"role": "TREASURER", "label": "Treasurer (Disbursements, Banking & Remittances)", "desks": ROLE_DESK_MAP.get("TREASURER", [])},
        {"role": "LEGAL_COMPLIANCE_LEAD", "label": "Legal & Compliance Lead (Guarantors & Compliance)", "desks": ROLE_DESK_MAP.get("LEGAL_COMPLIANCE_LEAD", [])},
        {"role": "INTERNAL_AUDITOR", "label": "Internal Auditor (Forensic Audit & Inspection)", "desks": ROLE_DESK_MAP.get("INTERNAL_AUDITOR", [])},
        {"role": "CREDIT_OFFICER", "label": "Credit Officer (Credit Committee & Facilities)", "desks": ROLE_DESK_MAP.get("CREDIT_OFFICER", [])},
        {"role": "TECHNOLOGY_SYSTEMS_LEAD", "label": "Technology & Systems Lead", "desks": ROLE_DESK_MAP.get("TECHNOLOGY_SYSTEMS_LEAD", [])},
    ]
    return {
        "status": "success",
        "roles": roles_info,
        "available_desks": [
            {"key": "members", "label": "👥 Membership & Admissions"},
            {"key": "treasury", "label": "🏛️ Treasury & Banking"},
            {"key": "credit", "label": "💳 Credit & Facilities"},
            {"key": "accounting", "label": "📊 Accounting & Audit"},
            {"key": "governance", "label": "⚙️ Governance & Systems"}
        ]
    }

@app.get("/api/admin/users")
def list_admin_users(user: Dict[str, Any] = Depends(get_current_user)):
    """Lists all administrative users. Requires manage_admin_users permission."""
    if not is_admin_management_authorized(user):
        raise HTTPException(status_code=403, detail="You do not have permission to manage executive users.")
    try:
        admin_list = db.list_admin_users()
        return {"status": "success", "data": admin_list, "users": admin_list}
    except Exception as e:
        logger.error(f"[ADMIN USERS] list error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to retrieve executive user list.")


@app.post("/api/admin/users")
def create_admin_user(payload: CreateAdminUserRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Creates a new executive/administrative user. Requires manage_admin_users permission."""
    if not is_admin_management_authorized(user):
        raise HTTPException(status_code=403, detail="Only the President or Super Admin can create executive accounts.")
    if not payload.username or not payload.email or not payload.password or not payload.role:
        raise HTTPException(status_code=400, detail="Username, email, password, and role are required.")

    # Validate role
    valid_roles = [
        "SUPER_ADMIN", "PRESIDENT", "GENERAL_SECRETARY", "FINANCIAL_SECRETARY",
        "TREASURER", "CREDIT_OFFICER", "INTERNAL_AUDITOR", "LEGAL_COMPLIANCE_LEAD",
        "TECHNOLOGY_SYSTEMS_LEAD", "WELFARE_OFFICER"
    ]
    if payload.role.upper() not in valid_roles:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of: {', '.join(valid_roles)}")

    admin_id = user.get("admin_id") or (user.get("id") if isinstance(user.get("id"), int) else 1)
    try:
        result = db.create_admin_user(
            creator_admin_id=admin_id,
            username=payload.username,
            email=payload.email,
            full_name=payload.full_name,
            role=payload.role,
            password=payload.password,
            linked_member_id=payload.linked_member_id,
            extra_permissions=payload.extra_permissions or []
        )
        return result
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[ADMIN USERS] create error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create executive user.")


@app.put("/api/admin/users/{target_id}")
def update_admin_user(target_id: int, payload: UpdateAdminUserRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Updates an executive user's profile, role, or status."""
    if not is_admin_management_authorized(user):
        raise HTTPException(status_code=403, detail="Permission denied.")
    admin_id = user.get("admin_id") or (user.get("id") if isinstance(user.get("id"), int) else 1)
    try:
        return db.update_admin_user(
            actor_admin_id=admin_id,
            target_admin_id=target_id,
            full_name=payload.full_name,
            role=payload.role,
            extra_permissions=payload.extra_permissions,
            is_active=payload.is_active
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[ADMIN USERS] update error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update executive user.")


@app.post("/api/admin/users/{target_id}/reset-password")
def reset_admin_user_password(target_id: int, payload: ResetAdminPasswordRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Resets an executive user's password. Forces change on next login."""
    if not is_admin_management_authorized(user):
        raise HTTPException(status_code=403, detail="Permission denied.")
    if not payload.new_password or len(payload.new_password) < 8:
        raise HTTPException(status_code=400, detail="New password must be at least 8 characters.")
    admin_id = user.get("admin_id") or (user.get("id") if isinstance(user.get("id"), int) else 1)
    try:
        result = db.reset_admin_password(admin_id, target_id, payload.new_password)
        # Revoke every active session for the target executive account.
        _revoke_sessions_for(f"admin-{target_id}")
        return result
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[ADMIN USERS] reset password error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to reset password.")


@app.delete("/api/admin/users/{target_id}")
def delete_admin_user_endpoint(target_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Permanently deletes an executive user account.
    Requires same access as create executive user: is_admin_management_authorized.
    """
    if not is_admin_management_authorized(user):
        raise HTTPException(status_code=403, detail="Permission denied. Only authorized administrators can delete executive accounts.")
    
    actor_id = user.get("admin_id") or (user.get("id") if isinstance(user.get("id"), int) else 1)
    try:
        return db.delete_admin_user(actor_admin_id=actor_id, target_admin_id=target_id)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[ADMIN USERS] delete error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to delete executive account.")


@app.post("/api/admin/me/link-member")
def link_member_to_admin_account(payload: LinkMemberRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Self-service: Allows the authenticated admin to link their cooperator profile
    by verifying their member credentials.
    """
    if not user.get("is_admin_only"):
        raise HTTPException(status_code=403, detail="Only executive accounts can use this endpoint.")
    admin_id = user.get("admin_id")
    if not admin_id:
        raise HTTPException(status_code=403, detail="Admin account ID not found in session.")
    try:
        return db.link_member_to_admin(admin_id, payload.member_code_or_id, payload.member_password)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[ADMIN LINK MEMBER] error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to link cooperator profile.")


@app.delete("/api/admin/me/link-member")
def unlink_member_from_admin_account(user: Dict[str, Any] = Depends(get_current_user)):
    """Removes the cooperator profile link from the admin's executive account."""
    if not user.get("is_admin_only"):
        raise HTTPException(status_code=403, detail="Only executive accounts can use this endpoint.")
    admin_id = user.get("admin_id")
    if not admin_id:
        raise HTTPException(status_code=403, detail="Admin account ID not found in session.")
    try:
        return db.unlink_member_from_admin(admin_id)
    except Exception as e:
        logger.error(f"[ADMIN UNLINK MEMBER] error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to unlink cooperator profile.")


@app.post("/api/admin/me/switch-to-member")
def switch_admin_to_member(user: Dict[str, Any] = Depends(get_current_user)):
    """
    Returns a session token for the admin's linked cooperator account.
    Frontend uses this to switch portal context without full re-login.
    """
    if not user.get("is_admin_only"):
        raise HTTPException(status_code=403, detail="Only executive accounts can use this endpoint.")
    admin_id = user.get("admin_id")
    if not admin_id:
        raise HTTPException(status_code=403, detail="Admin account ID not found in session.")
    try:
        result = db.switch_admin_to_member_session(admin_id)
        # Register the new member session, pinned to the Member portal.
        member_token = _create_session(result["member_id"], member_only=True)
        user_ctx = _force_member_only(result)
        return {**user_ctx, "token": member_token}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[ADMIN SWITCH TO MEMBER] error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to switch to cooperator portal.")


@app.post("/api/admin/users/{target_id}/link-member")
def admin_link_member_on_behalf(target_id: int, payload: LinkMemberRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Super Admin: Link a cooperator member to any executive account on their behalf.
    Does NOT verify member password since Super Admin is authorizing.
    """
    if not is_admin_management_authorized(user):
        raise HTTPException(status_code=403, detail="Permission denied.")
    ident = payload.member_code_or_id or payload.member_code
    if not ident:
        raise HTTPException(status_code=400, detail="Member code or ID is required.")
    if hasattr(db, "fs"):
        matches = db.list_members(search=str(ident))
        target_m = next((m for m in matches if str(m.get("member_code", "")).lower() == str(ident).lower() or str(m.get("email", "")).lower() == str(ident).lower() or str(m.get("id")) == str(ident)), None)
        if not target_m:
            raise HTTPException(status_code=404, detail="Member not found.")
        db.link_member_to_admin(target_id, int(target_m["id"]))
        return {"status": "success", "message": "Member profile linked to executive account by administrator."}
    conn = db.get_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            UPDATE admin_users SET linked_member_id = (
                SELECT id FROM members
                WHERE LOWER(member_code) = LOWER(%s) OR LOWER(email) = LOWER(%s)
                LIMIT 1
            ) WHERE id = %s;
        """, (ident, ident, target_id))
        conn.commit()
        return {"status": "success", "message": "Member profile linked to executive account by administrator."}
    except Exception as e:
        conn.rollback()
        logger.error(f"[ADMIN LINK MEMBER ON BEHALF] error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to link member to executive account.")
    finally:
        cur.close()
        conn.close()


# --- CO-CARE Marketplace (Stage 1 Foundation) ---
# Mounted before the catch-all static mount so /api/marketplace/* routes resolve.
# Reuses the shared DB engine and the existing bearer-token auth dependency.
from marketplace_api import build_marketplace_router

app.include_router(build_marketplace_router(db, get_current_user))

app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static")), name="static")
app.mount("/", StaticFiles(directory=os.path.dirname(__file__), html=True), name="web")



if __name__ == "__main__":
    import uvicorn
    uvicorn.run("wbmf_api:app", host="127.0.0.1", port=8088, reload=True)
