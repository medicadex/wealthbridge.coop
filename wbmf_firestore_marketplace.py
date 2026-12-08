"""
WEALTHBRIDGE — Firestore CO-CARE Marketplace Mixin
=================================================
Provides NoSQL Firestore implementations for all Marketplace routes:
  - Store & Product Categories
  - Seller Store Registration, Approval, Suspension & Closure
  - Seller Listing Lifecycle (Draft, Pending, Published, Unpublished, Archived)
  - Buyer/Seller Order Lifecycle, Delivery, Disputes & Settlements (GL 1050/4090)
  - External Voucher Market Requests & Admin Controls
  - Marketplace Settings & Admin Summary Reports
"""
import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


class FirestoreMarketplaceMixin:
    """Mixin providing full CO-CARE Marketplace Firestore operations."""

    # ── Categories ────────────────────────────────────────────────────────
    def mp_list_categories(self, kind: str = "product", active_only: bool = True) -> List[Dict[str, Any]]:
        col = "marketplace_store_categories" if kind == "store" else "marketplace_product_categories"
        rows = self.fs.list_collection(col, page_size=200)
        if active_only:
            rows = [r for r in rows if r.get("is_active", True)]
        rows.sort(key=lambda x: (int(x.get("sort_order", 0)), str(x.get("name", ""))))
        return rows

    def mp_save_category(self, kind: str, name: str, cat_id: Optional[int] = None, **kwargs) -> Dict[str, Any]:
        col = "marketplace_store_categories" if kind == "store" else "marketplace_product_categories"
        cid = int(cat_id) if cat_id is not None else self.fs.next_seq(col)
        existing = self.fs.get_doc(col, str(cid)) or {}
        doc = {
            **existing,
            "id": cid,
            "name": name.strip(),
            "slug": kwargs.get("slug") or name.strip().lower().replace(" ", "-"),
            "is_active": existing.get("is_active", True),
            "sort_order": int(kwargs.get("sort_order", existing.get("sort_order", 0))),
            "updated_at": self._now_iso(),
            **{k: v for k, v in kwargs.items() if v is not None},
        }
        self.fs.set_doc(col, str(cid), doc)
        return doc

    def mp_toggle_category(self, kind: str, cat_id: int) -> Dict[str, Any]:
        col = "marketplace_store_categories" if kind == "store" else "marketplace_product_categories"
        doc = self.fs.get_doc(col, str(cat_id))
        if not doc:
            raise ValueError("Category not found.")
        doc["is_active"] = not bool(doc.get("is_active", True))
        self.fs.set_doc(col, str(cat_id), doc)
        return doc

    # ── Stores ────────────────────────────────────────────────────────────
    def mp_list_stores(self, status_filter: Optional[str] = "APPROVED") -> List[Dict[str, Any]]:
        rows = self.fs.list_collection("marketplace_merchants", page_size=200)
        if status_filter:
            rows = [r for r in rows if str(r.get("status", "")).upper() == status_filter.upper()]
        return rows

    def mp_get_my_store(self, member_id: int) -> Optional[Dict[str, Any]]:
        rows = self.fs.query_eq("marketplace_merchants", "member_id", int(member_id), limit=1)
        return rows[0] if rows else None

    def mp_get_store(self, store_id: int) -> Optional[Dict[str, Any]]:
        return self.fs.get_doc("marketplace_merchants", str(store_id))

    def mp_create_store(self, member_id: int, business_trading_name: str, category: str, **kwargs) -> Dict[str, Any]:
        if self.mp_get_my_store(member_id):
            raise ValueError("You already have a registered store.")
        sid = self.fs.next_seq("marketplace_merchants")
        doc = {
            "id": sid,
            "member_id": int(member_id),
            "business_trading_name": business_trading_name.strip(),
            "category": category.strip(),
            "status": "PENDING_APPROVAL",
            "registered_at": self._now_iso(),
            **{k: v for k, v in kwargs.items() if v is not None},
        }
        self.fs.set_doc("marketplace_merchants", str(sid), doc)
        return doc

    def mp_update_store(self, member_id: int, **kwargs) -> Dict[str, Any]:
        store = self.mp_get_my_store(member_id)
        if not store:
            raise ValueError("Store not found.")
        store.update({k: v for k, v in kwargs.items() if v is not None})
        store["updated_at"] = self._now_iso()
        self.fs.set_doc("marketplace_merchants", str(store["id"]), store)
        return store

    def mp_set_store_status(self, store_id: int, status: str, reason: str = "") -> Dict[str, Any]:
        store = self.mp_get_store(store_id)
        if not store:
            raise ValueError("Store not found.")
        store["status"] = status
        if reason:
            store["status_reason"] = reason
        store["updated_at"] = self._now_iso()
        self.fs.set_doc("marketplace_merchants", str(store_id), store)
        return store

    # ── Listings / Products ───────────────────────────────────────────────
    def mp_get_product(self, product_id: int) -> Optional[Dict[str, Any]]:
        return self.fs.get_doc("marketplace_products", str(product_id))

    def mp_list_store_products(self, member_id: int) -> List[Dict[str, Any]]:
        store = self.mp_get_my_store(member_id)
        if not store:
            return []
        return self.fs.query_eq("marketplace_products", "merchant_id", int(store["id"]), limit=200)

    def mp_create_product(self, member_id: int, product_title: str, price: float, **kwargs) -> Dict[str, Any]:
        store = self.mp_get_my_store(member_id)
        if not store:
            raise ValueError("Create a store before adding listings.")
        pid = self.fs.next_seq("marketplace_products")
        now_iso = self._now_iso()
        price_kobo = self._naira_to_kobo(price)
        doc = {
            "id": pid,
            "merchant_id": int(store["id"]),
            "store_name": store.get("business_trading_name"),
            "product_title": product_title.strip(),
            "price": self._kobo_to_naira(price_kobo),
            "price_kobo": price_kobo,
            "stock_quantity": int(kwargs.get("stock_quantity", 0)),
            "listing_status": "DRAFT",
            "listing_type": kwargs.get("listing_type", "PRODUCT"),
            "condition": kwargs.get("condition", "NEW"),
            "is_financing_eligible": bool(kwargs.get("is_financing_eligible", True)),
            "is_active": True,
            "created_at": now_iso,
            "updated_at": now_iso,
            **{k: v for k, v in kwargs.items() if v is not None},
        }
        self.fs.set_doc("marketplace_products", str(pid), doc)
        return doc

    def mp_update_product(self, member_id: int, product_id: int, **kwargs) -> Dict[str, Any]:
        store = self.mp_get_my_store(member_id)
        prod = self.mp_get_product(product_id)
        if not prod or not store or int(prod.get("merchant_id", -1)) != int(store["id"]):
            raise ValueError("Listing not found for your store.")
        patch = {k: v for k, v in kwargs.items() if v is not None}
        if "price" in patch:
            patch["price_kobo"] = self._naira_to_kobo(patch["price"])
            patch["price"] = self._kobo_to_naira(patch["price_kobo"])
        patch["updated_at"] = self._now_iso()
        prod.update(patch)
        self.fs.set_doc("marketplace_products", str(product_id), prod)
        return prod

    def mp_set_listing_status(self, product_id: int, listing_status: str, **kwargs) -> Dict[str, Any]:
        prod = self.mp_get_product(product_id)
        if not prod:
            raise ValueError("Listing not found.")
        now_iso = self._now_iso()
        prod["listing_status"] = listing_status
        if listing_status == "PUBLISHED" and not prod.get("published_at"):
            prod["published_at"] = now_iso
        prod["updated_at"] = now_iso
        prod.update({k: v for k, v in kwargs.items() if v is not None})
        self.fs.set_doc("marketplace_products", str(product_id), prod)
        return prod

    # ── Orders, Delivery, Disputes & Settlements ──────────────────────────
    def mp_get_order(self, order_id: int) -> Optional[Dict[str, Any]]:
        return self.fs.get_doc("marketplace_orders", str(order_id))

    def mp_seller_orders(self, member_id: int) -> List[Dict[str, Any]]:
        store = self.mp_get_my_store(member_id)
        if not store:
            return []
        return self.fs.query_eq("marketplace_orders", "merchant_id", int(store["id"]), limit=200)

    def mp_update_order(self, order_id: int, **kwargs) -> Dict[str, Any]:
        order = self.mp_get_order(order_id)
        if not order:
            raise ValueError("Order not found.")
        order.update({k: v for k, v in kwargs.items() if v is not None})
        order["updated_at"] = self._now_iso()
        self.fs.set_doc("marketplace_orders", str(order_id), order)
        return order

    def mp_open_dispute(self, order_id: int, buyer_id: int, reason: str) -> Dict[str, Any]:
        did = self.fs.next_seq("marketplace_disputes")
        doc = {
            "id": did,
            "order_id": int(order_id),
            "buyer_member_id": int(buyer_id),
            "reason": reason,
            "status": "OPEN",
            "created_at": self._now_iso(),
        }
        self.fs.set_doc("marketplace_disputes", str(did), doc)
        self.mp_update_order(order_id, status="DISPUTED")
        return doc

    def mp_resolve_dispute(self, dispute_id: int, action: str, notes: str = "") -> Dict[str, Any]:
        d = self.fs.get_doc("marketplace_disputes", str(dispute_id))
        if not d:
            raise ValueError("Dispute not found.")
        d.update({"status": "RESOLVED", "resolution": action, "notes": notes, "resolved_at": self._now_iso()})
        self.fs.set_doc("marketplace_disputes", str(dispute_id), d)
        return d

    def mp_settle_action(self, settlement_id: int, status: str, notes: str = "") -> Dict[str, Any]:
        s = self.fs.get_doc("marketplace_settlements", str(settlement_id)) or {"id": int(settlement_id)}
        s.update({"status": status, "notes": notes, "updated_at": self._now_iso()})
        self.fs.set_doc("marketplace_settlements", str(settlement_id), s)
        return s

    # ── Settings & External Market ────────────────────────────────────────
    def mp_get_settings(self) -> Dict[str, Any]:
        return self.fs.get_doc("marketplace_settings", "default") or {
            "commission_percent": 5.0,
            "external_market_enabled": True,
            "financing_enabled": True,
        }

    def mp_update_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        cur = self.mp_get_settings()
        cur.update({k: v for k, v in (updates or {}).items() if v is not None})
        cur["updated_at"] = self._now_iso()
        self.fs.set_doc("marketplace_settings", "default", cur)
        return cur

    def mp_external_create(self, member_id: int, **kwargs) -> Dict[str, Any]:
        rid = self.fs.next_seq("marketplace_external_requests")
        doc = {
            "id": rid,
            "request_reference": f"EXT-{datetime.now(timezone.utc).year}-{rid:05d}",
            "member_id": int(member_id),
            "status": "SUBMITTED",
            "created_at": self._now_iso(),
            **{k: v for k, v in kwargs.items() if v is not None},
        }
        self.fs.set_doc("marketplace_external_requests", str(rid), doc)
        return doc

    def mp_external_list(self, member_id: Optional[int] = None) -> List[Dict[str, Any]]:
        if member_id is not None:
            return self.fs.query_eq("marketplace_external_requests", "member_id", int(member_id), limit=100)
        return self.fs.list_collection("marketplace_external_requests", page_size=200)

    def mp_external_update(self, request_id: int, **kwargs) -> Dict[str, Any]:
        doc = self.fs.get_doc("marketplace_external_requests", str(request_id))
        if not doc:
            raise ValueError("External request not found.")
        doc.update({k: v for k, v in kwargs.items() if v is not None})
        doc["updated_at"] = self._now_iso()
        self.fs.set_doc("marketplace_external_requests", str(request_id), doc)
        return doc

    def mp_reports_summary(self) -> Dict[str, Any]:
        orders = self.fs.list_collection("marketplace_orders", page_size=500)
        prods = self.fs.list_collection("marketplace_products", page_size=500)
        stores = self.fs.list_collection("marketplace_merchants", page_size=200)
        gmv_kobo = sum(int(o.get("total_amount_kobo", 0)) for o in orders)
        return {
            "total_stores": len(stores),
            "approved_stores": sum(1 for s in stores if s.get("status") == "APPROVED"),
            "total_products": len(prods),
            "published_products": sum(1 for p in prods if p.get("listing_status") == "PUBLISHED"),
            "total_orders": len(orders),
            "gross_merchandise_value": self._kobo_to_naira(gmv_kobo),
        }
