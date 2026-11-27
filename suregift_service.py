"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
CO-CARE MARKETPLACE — SUREGIFT EXTERNAL-VOUCHER ADAPTER (suregift_service.py)
-----------------------------------------------------------------------------
Stage 7 (External Market). This module is the SINGLE boundary between the
marketplace and the SureGift voucher service.

SPEC COMPLIANCE (spec §19, §30.7, §30.14)
-----------------------------------------
The specification forbids inventing API endpoints, credentials or request
parameters, and forbids fabricating a successful voucher response. This adapter
therefore NEVER manufactures a voucher:

  * Configuration is read entirely from the environment (never hard-coded, never
    exposed to the frontend).
  * ENDPOINT PATHS ARE NOT HARD-CODED. The operator must supply the real,
    official paths obtained from the SureGift documentation via environment
    variables (SUREGIFT_VOUCHER_PATH, SUREGIFT_STATUS_PATH). The adapter refuses
    to build a URL from an invented path.
  * `generate_voucher()` returns a NOT_CONFIGURED / NOT_ENABLED / NOT_IMPLEMENTED
    status until the integration is genuinely wired to the provider. It NEVER
    returns a "SUCCESS" voucher that the provider did not produce.

Until the official SureGift API documentation and (sandbox) credentials are
supplied, this adapter reports an unconfigured status and the marketplace keeps
external voucher requests safely pending — the full request → review → approval
→ payment flow still works, only the final provider step waits.

Official Secretariat Contact: wealthbridge.coopsociety@gmail.com
=============================================================================
"""

import hashlib
import hmac
import logging
import os
from typing import Any, Dict, List, Optional

logger = logging.getLogger("wealthbridge_marketplace.suregift")

PROVIDER_NAME = "SUREGIFT"

# --- Configuration (environment only; never hard-coded, never exposed) -------
SUREGIFT_BASE_URL = os.getenv("SUREGIFT_BASE_URL", "").strip()
SUREGIFT_API_KEY = os.getenv("SUREGIFT_API_KEY", "").strip()
SUREGIFT_API_SECRET = os.getenv("SUREGIFT_API_SECRET", "").strip()
SUREGIFT_ENV = (os.getenv("SUREGIFT_ENV", "sandbox").strip().lower() or "sandbox")
# Real endpoint paths MUST be provided from the official documentation.
SUREGIFT_VOUCHER_PATH = os.getenv("SUREGIFT_VOUCHER_PATH", "").strip()
SUREGIFT_STATUS_PATH = os.getenv("SUREGIFT_STATUS_PATH", "").strip()
# Auth scheme used to build the credential header (name + prefix), also from env.
SUREGIFT_AUTH_HEADER = os.getenv("SUREGIFT_AUTH_HEADER", "Authorization").strip() or "Authorization"
SUREGIFT_AUTH_SCHEME = os.getenv("SUREGIFT_AUTH_SCHEME", "Bearer").strip()
# Live transport is OFF unless explicitly enabled by the operator.
SUREGIFT_TRANSPORT_ENABLED = os.getenv("SUREGIFT_TRANSPORT_ENABLED", "").strip().lower() in (
    "1", "true", "yes", "on",
)
TIMEOUT = 25


class SureGiftService:
    """Configuration-gated SureGift voucher adapter (non-fabricating)."""

    # -- Configuration introspection ----------------------------------------
    @classmethod
    def get_configuration(cls) -> Dict[str, Any]:
        """
        Report the adapter's configuration status WITHOUT exposing any secret.

        Used by the API/UI to show an honest banner explaining why voucher
        generation is not yet available.
        """
        missing: List[str] = []
        if not SUREGIFT_BASE_URL:
            missing.append("SUREGIFT_BASE_URL")
        if not SUREGIFT_API_KEY:
            missing.append("SUREGIFT_API_KEY")
        if not SUREGIFT_VOUCHER_PATH:
            missing.append("SUREGIFT_VOUCHER_PATH")
        return {
            "provider": PROVIDER_NAME,
            "configured": not missing,
            "live_transport_enabled": bool(SUREGIFT_TRANSPORT_ENABLED),
            "environment": SUREGIFT_ENV,
            "missing_configuration": missing,
            "documentation_required": True,
            "message": (
                "SureGift is not yet configured. Provide the official API "
                "documentation and sandbox credentials (base URL, API key and the "
                "verified voucher/status endpoint paths) to enable live voucher "
                "generation."
                if missing
                else "SureGift endpoint configuration is present."
            ),
        }

    @classmethod
    def is_configured(cls) -> bool:
        return cls.get_configuration()["configured"]

    @classmethod
    def _blocked_status(cls) -> Optional[Dict[str, Any]]:
        """
        Return a blocking status when a live voucher call cannot proceed, or
        None when the adapter is fully configured AND transport is enabled.
        """
        if not cls.is_configured():
            return {
                "status": "NOT_CONFIGURED",
                "success": False,
                "voucher": None,
                "message": cls.get_configuration()["message"],
            }
        if not SUREGIFT_TRANSPORT_ENABLED:
            return {
                "status": "NOT_ENABLED",
                "success": False,
                "voucher": None,
                "message": (
                    "SureGift live transport is disabled. Set SUREGIFT_TRANSPORT_ENABLED=true "
                    "once the verified request/response mapping has been implemented against "
                    "the official documentation."
                ),
            }
        return None

    # -- Provider operations -------------------------------------------------
    @classmethod
    def generate_voucher(cls, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Request a voucher from SureGift for an APPROVED, paid external request.

        Returns a dict with `status` and, on genuine provider success only, a
        `voucher` block. This method NEVER fabricates a voucher.
        """
        blocked = cls._blocked_status()
        if blocked:
            return blocked

        # Even when configured, the provider-specific request/response mapping
        # must be implemented from the official documentation before live calls
        # are permitted. Until then no voucher is produced.
        return {
            "status": "NOT_IMPLEMENTED",
            "success": False,
            "voucher": None,
            "message": (
                "The SureGift request/response mapping has not been implemented from the "
                "official API documentation yet. No voucher was generated."
            ),
        }

    @classmethod
    def check_voucher_status(cls, provider_reference: str) -> Dict[str, Any]:
        """
        Query the provider for the status of a previously generated voucher
        (reconciliation). Never fabricates a status.
        """
        blocked = cls._blocked_status()
        if blocked:
            blocked = dict(blocked)
            blocked["provider_reference"] = provider_reference
            return blocked
        return {
            "status": "NOT_IMPLEMENTED",
            "success": False,
            "provider_reference": provider_reference,
            "message": (
                "The SureGift status-check mapping has not been implemented from the official "
                "API documentation yet. No provider status was retrieved."
            ),
        }

    # -- Webhook authenticity (used only when a secret is configured) --------
    @classmethod
    def verify_webhook_signature(cls, raw_body: bytes, signature: str) -> bool:
        """
        Verify an HMAC-SHA512 webhook signature when a secret is configured.

        Returns False when no secret is configured so an unverified webhook can
        never mutate voucher state.
        """
        if not SUREGIFT_API_SECRET or not signature:
            return False
        expected = hmac.new(
            SUREGIFT_API_SECRET.encode("utf-8"), raw_body or b"", hashlib.sha512
        ).hexdigest()
        return hmac.compare_digest(expected, signature)
