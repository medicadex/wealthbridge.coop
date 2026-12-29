"""
WEALTHBRIDGE — VTpass VAS (Airtime, Data, Electricity, Cable TV) Service
======================================================================
Drop-in vending adapter matching SquadService's vending method signatures so
wbmf_api.py can switch cleanly via VENDING_PROVIDER=vtpass|squad.

Environment variables (never commit live keys):
  - VENDING_PROVIDER=vtpass
  - VTPASS_API_KEY
  - VTPASS_PUBLIC_KEY   (used for GET endpoints: /service-variations, /balance)
  - VTPASS_SECRET_KEY   (used for POST endpoints: /pay, /merchant-verify, /requery)
  - VTPASS_BASE_URL     (default: https://sandbox.vtpass.com/api when VTPASS_SANDBOX=true, else https://vtpass.com/api)
  - VTPASS_SANDBOX      (true/false)
"""

import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import requests
from dotenv import load_dotenv

load_dotenv(override=True)

VTPASS_API_KEY = os.getenv("VTPASS_API_KEY", "").strip()
VTPASS_PUBLIC_KEY = os.getenv("VTPASS_PUBLIC_KEY", "").strip()
VTPASS_SECRET_KEY = os.getenv("VTPASS_SECRET_KEY", "").strip()
_IS_SANDBOX = str(os.getenv("VTPASS_SANDBOX", "true")).strip().lower() in ("1", "true", "yes")
_DEFAULT_BASE = "https://sandbox.vtpass.com/api" if _IS_SANDBOX else "https://vtpass.com/api"
VTPASS_BASE_URL = (os.getenv("VTPASS_BASE_URL") or "").strip().rstrip("/") or _DEFAULT_BASE
TIMEOUT = 25


class VTpassService:
    """VTpass REST API v1 adapter for Airtime, Data, Electricity, and Cable TV."""

    _AIRTIME_SERVICE_MAP = {
        "MTN": "mtn",
        "GLO": "glo",
        "AIRTEL": "airtel",
        "9MOBILE": "etisalat",
        "ETISALAT": "etisalat",
    }

    _DATA_SERVICE_MAP = {
        "MTN": "mtn-data",
        "GLO": "glo-data",
        "AIRTEL": "airtel-data",
        "9MOBILE": "etisalat-data",
        "ETISALAT": "etisalat-data",
    }

    _ELECTRICITY_SERVICE_MAP = {
        "IE": "ikeja-electric",
        "IKEJA": "ikeja-electric",
        "IKEJA-ELECTRIC": "ikeja-electric",
        "EKEDC": "eko-electric",
        "EKO": "eko-electric",
        "EKO-ELECTRIC": "eko-electric",
        "AEDC": "abuja-electric",
        "ABUJA-ELECTRIC": "abuja-electric",
        "PHED": "portharcourt-electric",
        "PORTHARCOURT-ELECTRIC": "portharcourt-electric",
        "KEDCO": "kano-electric",
        "KANO-ELECTRIC": "kano-electric",
        "KAEDCO": "kaduna-electric",
        "KAEDC": "kaduna-electric",
        "KADUNA-ELECTRIC": "kaduna-electric",
        "EEDC": "enugu-electric",
        "ENUGU-ELECTRIC": "enugu-electric",
        "JED": "jos-electric",
        "JOS-ELECTRIC": "jos-electric",
        "BEDC": "benin-electric",
        "BENIN-ELECTRIC": "benin-electric",
        "IBEDC": "ibadan-electric",
        "IBADAN-ELECTRIC": "ibadan-electric",
        "YEDC": "yola-electric",
        "YOLA-ELECTRIC": "yola-electric",
        "ABA": "aba-electric",
        "APLE": "aba-electric",
        "ABA-ELECTRIC": "aba-electric",
    }

    _CABLE_SERVICE_MAP = {
        "DSTV": "dstv",
        "GOTV": "gotv",
        "STARTIMES": "startimes",
        "SHOWMAX": "showmax",
    }

    @classmethod
    def is_configured(cls) -> bool:
        return bool(VTPASS_API_KEY and VTPASS_SECRET_KEY)

    @classmethod
    def is_live_mode(cls) -> bool:
        return cls.is_configured() and "sandbox" not in VTPASS_BASE_URL.lower()

    @staticmethod
    def _wat_request_id(ref: Optional[str] = None) -> str:
        """VTpass requires request_id starting with YYYYMMDDHHII in Africa/Lagos (WAT)."""
        wat = timezone(timedelta(hours=1))
        prefix = datetime.now(wat).strftime("%Y%m%d%H%M")
        suffix = "".join(ch for ch in str(ref or "") if ch.isalnum())[:16] or secrets.token_hex(4)
        return f"{prefix}{suffix}"

    @classmethod
    def _http(
        cls,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        body: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        url = f"{VTPASS_BASE_URL}{path}"
        m = method.upper()
        headers = {"Content-Type": "application/json", "api-key": VTPASS_API_KEY}
        if m == "GET":
            headers["public-key"] = VTPASS_PUBLIC_KEY
        else:
            headers["secret-key"] = VTPASS_SECRET_KEY
        try:
            resp = requests.request(m, url, headers=headers, params=params, json=body, timeout=TIMEOUT)
            try:
                parsed = resp.json()
                if not isinstance(parsed, dict):
                    parsed = {"message": str(parsed)[:300]}
            except Exception:
                parsed = {"message": resp.text[:300]}
            return {"ok": resp.ok, "http_status": resp.status_code, "body": parsed}
        except Exception as exc:
            return {"ok": False, "http_status": 502, "error": str(exc), "body": {}}

    @classmethod
    def _normalise_network(cls, network: str) -> str:
        n = str(network or "").strip().upper().replace(" ", "")
        return {"ETISALAT": "9MOBILE", "9MOBILE": "9MOBILE", "AIRTEL": "AIRTEL", "GLO": "GLO"}.get(n, "MTN")

    @classmethod
    def _resolve_service_id(cls, service: str, provider: str) -> str:
        svc = str(service or "").strip().upper()
        prov = str(provider or "").strip().upper()
        if svc in ("ELECTRICITY", "POWER"):
            return cls._ELECTRICITY_SERVICE_MAP.get(prov, prov.lower())
        if svc in ("CABLE", "CABLETV", "TV"):
            return cls._CABLE_SERVICE_MAP.get(prov, prov.lower())
        if svc == "DATA":
            return cls._DATA_SERVICE_MAP.get(cls._normalise_network(prov), "mtn-data")
        return cls._AIRTIME_SERVICE_MAP.get(cls._normalise_network(prov), "mtn")

    @classmethod
    def list_data_bundles(cls, network: str) -> Dict[str, Any]:
        net = cls._normalise_network(network)
        sid = cls._DATA_SERVICE_MAP.get(net, "mtn-data")
        res = cls._http("GET", "/service-variations", params={"serviceID": sid})
        body = res.get("body") or {}
        content = body.get("content") or {}
        raw_vars = content.get("varations") or content.get("variations") or []
        if res.get("ok") and raw_vars:
            bundles = [
                {
                    "bundle_code": v.get("variation_code"),
                    "code": v.get("variation_code"),
                    "name": v.get("name"),
                    "amount": float(v.get("variation_amount") or 0.0),
                    "fixedPrice": v.get("fixedPrice"),
                }
                for v in raw_vars
            ]
            return {"status": "success", "network": net, "data": bundles, "source": "VTPASS"}
        return {"status": "error", "network": net, "data": [], "message": body.get("response_description") or "Could not fetch VTpass data bundles."}

    @classmethod
    def list_electricity_providers(cls) -> Dict[str, Any]:
        providers = [
            {"name": "Ikeja Electric", "provider": "IE", "code": "ikeja-electric"},
            {"name": "Eko Electricity", "provider": "EKEDC", "code": "eko-electric"},
            {"name": "Abuja Electricity (AEDC)", "provider": "AEDC", "code": "abuja-electric"},
            {"name": "Port Harcourt Electric", "provider": "PHED", "code": "portharcourt-electric"},
            {"name": "Kano Electricity (KEDCO)", "provider": "KEDCO", "code": "kano-electric"},
            {"name": "Kaduna Electricity (KAEDCO)", "provider": "KAEDCO", "code": "kaduna-electric"},
            {"name": "Enugu Electricity (EEDC)", "provider": "EEDC", "code": "enugu-electric"},
            {"name": "Jos Electricity (JED)", "provider": "JED", "code": "jos-electric"},
            {"name": "Benin Electricity (BEDC)", "provider": "BEDC", "code": "benin-electric"},
            {"name": "Ibadan Electricity (IBEDC)", "provider": "IBEDC", "code": "ibadan-electric"},
            {"name": "Yola Electricity (YEDC)", "provider": "YEDC", "code": "yola-electric"},
            {"name": "Aba Power", "provider": "ABA", "code": "aba-electric"},
        ]
        return {"status": "success", "data": providers, "source": "VTPASS"}

    @classmethod
    def list_bill_products(cls, service: str, provider: str) -> Dict[str, Any]:
        sid = cls._resolve_service_id(service, provider)
        res = cls._http("GET", "/service-variations", params={"serviceID": sid})
        body = res.get("body") or {}
        content = body.get("content") or {}
        raw_vars = content.get("varations") or content.get("variations") or []
        if res.get("ok") and raw_vars:
            prods = [
                {
                    "product_code": v.get("variation_code"),
                    "code": v.get("variation_code"),
                    "name": v.get("name"),
                    "amount": float(v.get("variation_amount") or 0.0),
                    "kobo_amount": int(round(float(v.get("variation_amount") or 0.0) * 100)),
                }
                for v in raw_vars
            ]
            return {"status": "success", "data": prods, "source": "VTPASS"}
        return {"status": "error", "data": [], "message": body.get("response_description") or "Could not fetch VTpass products."}

    @classmethod
    def lookup_bill_customer(cls, service_path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        svc_u = str(service_path or "").strip().upper()
        prov = str(payload.get("provider") or "").strip()
        ident = str(payload.get("customer_identifier") or "").strip()
        ctx = payload.get("context") or {}
        mtype = str(ctx.get("meter_type") or payload.get("meter_type") or "prepaid").strip().lower()
        sid = cls._resolve_service_id(svc_u, prov)
        req_body: Dict[str, Any] = {"billersCode": ident, "serviceID": sid}
        if "ELECTRIC" in svc_u:
            req_body["type"] = mtype
        res = cls._http("POST", "/merchant-verify", body=req_body)
        body = res.get("body") or {}
        content = body.get("content") or {}
        if res.get("ok") and str(body.get("code") or "") == "000" and not content.get("error"):
            tok_payload = json.dumps({"sid": sid, "ident": ident, "type": mtype, "svc": svc_u})
            return {
                "status": "success",
                "source": "VTPASS",
                "data": {
                    "customer_name": content.get("Customer_Name") or content.get("customerName") or "Verified Customer",
                    "customer_identifier": ident,
                    "address": content.get("Address") or "",
                    "minimum_vend": float(content.get("Minimum_Amount") or 500.0) if "ELECTRIC" in svc_u else None,
                    "current_product": {"name": content.get("Current_Bouquet") or ""} if content.get("Current_Bouquet") else None,
                    "validation_token": f"VTP|{tok_payload}",
                },
            }
        msg = content.get("error") or body.get("response_description") or res.get("error") or "VTpass customer verification failed."
        return {"status": "error", "message": msg, "http_status": res.get("http_status")}

    @classmethod
    def _parse_vend_result(cls, res: Dict[str, Any], req_id: str) -> Dict[str, Any]:
        body = res.get("body") or {}
        code = str(body.get("code") or "")
        tx = (body.get("content") or {}).get("transactions") or {}
        if res.get("ok") and code in ("000", "099"):
            st = "PENDING" if code == "099" or str(tx.get("status") or "").lower() == "pending" else "SUCCESS"
            token_val = body.get("purchased_code") or body.get("mainToken") or tx.get("token") or ""
            units_val = body.get("units") or body.get("mainTokenUnits") or ""
            return {
                "status": "success",
                "source": "VTPASS",
                "data": {
                    "merchant_reference": req_id,
                    "transaction_status": st,
                    "receipt_number": tx.get("transactionId") or req_id,
                    "token": token_val,
                    "units": str(units_val),
                    "amount": tx.get("amount"),
                },
            }
        msg = body.get("response_description") or res.get("error") or "VTpass vending failed."
        return {"status": "error", "message": msg, "http_status": res.get("http_status")}

    @classmethod
    def purchase_airtime(cls, network: str, phone: str, amount_naira: Any, ref: str) -> Dict[str, Any]:
        sid = cls._resolve_service_id("AIRTIME", network)
        req_id = cls._wat_request_id(ref)
        amt = int(round(float(amount_naira or 0)))
        res = cls._http("POST", "/pay", body={"request_id": req_id, "serviceID": sid, "amount": amt, "phone": str(phone).strip()})
        return cls._parse_vend_result(res, req_id)

    @classmethod
    def purchase_data(cls, network: str, phone: str, bundle_code: str, ref: str, amount_naira: Any = None) -> Dict[str, Any]:
        sid = cls._resolve_service_id("DATA", network)
        req_id = cls._wat_request_id(ref)
        body: Dict[str, Any] = {
            "request_id": req_id,
            "serviceID": sid,
            "billersCode": str(phone).strip(),
            "variation_code": str(bundle_code).strip(),
            "phone": str(phone).strip(),
        }
        if amount_naira is not None and float(amount_naira or 0) > 0:
            body["amount"] = int(round(float(amount_naira)))
        res = cls._http("POST", "/pay", body=body)
        return cls._parse_vend_result(res, req_id)

    @classmethod
    def vend_bill(cls, payload: Dict[str, Any]) -> Dict[str, Any]:
        vtok = str(payload.get("validation_token") or "")
        meta: Dict[str, Any] = {}
        if vtok.startswith("VTP|"):
            try:
                meta = json.loads(vtok[4:])
            except Exception:
                meta = {}
        sid = meta.get("sid") or cls._resolve_service_id(payload.get("service") or "", payload.get("provider") or "")
        ident = meta.get("ident") or str(payload.get("customer_identifier") or "").strip()
        mtype = meta.get("type") or "prepaid"
        prods = payload.get("products") or []
        var_code = (prods[0].get("code") if prods and isinstance(prods[0], dict) else None) or mtype
        cust = payload.get("customer") or {}
        phone = str(cust.get("phone_number") or "").strip()
        amt_naira = round(float(payload.get("amount") or 0) / 100.0, 2)
        req_id = cls._wat_request_id(payload.get("merchant_reference"))
        body: Dict[str, Any] = {
            "request_id": req_id,
            "serviceID": sid,
            "billersCode": ident,
            "variation_code": var_code,
            "amount": amt_naira,
            "phone": phone,
        }
        if sid in ("dstv", "gotv"):
            body["subscription_type"] = "change"
            body["quantity"] = 1
        res = cls._http("POST", "/pay", body=body)
        return cls._parse_vend_result(res, req_id)

    @classmethod
    def get_vending_transaction(cls, merchant_reference: str) -> Dict[str, Any]:
        req_id = str(merchant_reference or "").strip()
        res = cls._http("POST", "/requery", body={"request_id": req_id})
        return cls._parse_vend_result(res, req_id)

    @classmethod
    def get_vending_history(cls, page: int = 1, per_page: int = 20, action: str = "debit") -> Dict[str, Any]:
        return {"status": "success", "data": [], "source": "VTPASS"}

    @classmethod
    def get_merchant_balance(cls) -> Dict[str, Any]:
        res = cls._http("GET", "/balance")
        body = res.get("body") if isinstance(res.get("body"), dict) else {}
        contents = body.get("contents") or body.get("content") or {}
        if not isinstance(contents, dict):
            contents = {}
        if res.get("ok") and "balance" in contents:
            bal_naira = round(float(contents.get("balance") or 0.0), 2)
            return {
                "status": "success",
                "balance_naira": bal_naira,
                "balance_kobo": int(round(bal_naira * 100)),
                "currency": "NGN",
                "environment": "live" if cls.is_live_mode() else "sandbox",
                "base_url": VTPASS_BASE_URL,
                "source": "VTPASS",
            }
        return {
            "status": "error",
            "message": f"{body.get('response_description') or res.get('error') or 'VTpass balance unavailable'} (HTTP {res.get('http_status')})",
            "http_status": res.get("http_status"),
            "environment": "live" if cls.is_live_mode() else "sandbox",
            "base_url": VTPASS_BASE_URL,
        }
