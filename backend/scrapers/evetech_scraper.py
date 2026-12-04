"""
Evetech adapter - fast JSON API lane.

Contract (docs/evetech-adapter-contract.md, verified live 29 Nov 2026):
  POST https://www.evetech.co.za/api/web/products/prices
  {"objectIds": ["L38481", ...]}   -> {success, data: [{ProductId, objectID,
  AppPrice, PriceIncVat, OldPrice, Stock, IsSoldOut, ...}]}

Registry: backend/scrapers/evetech_registry_matches.json maps catalog
product_id -> {"objectID": "L{ProductId}", "url": ...}.

Emits StandardOffer with ingest_source="api" (reconciler stays source-blind).
"""

import json
import re
import time
import urllib.request
from typing import Optional, Dict, List

try:
    from backend.scrapers.base_scraper import StandardOffer
except ImportError:  # running inside backend/ (sync CLI context)
    from .base_scraper import StandardOffer

PRICES_URL = "https://www.evetech.co.za/api/web/products/prices"
BATCH_SIZE = 100
TIMEOUT = 25.0
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
      "Content-Type": "application/json"}

# Delivery policy constants (same pattern as other store adapters)
FREE_DELIVERY_THRESHOLD = 500
STANDARD_COURIER_FEE = 100
COLLECTION_NOTE = "Free In-Store Collection (Evetech JHB / CPT / DBN)"


def load_registry(path: str) -> Dict[str, dict]:
    with open(path, "r", encoding="utf-8") as f:
        rows = json.load(f)
    return {r["catalog_id"]: r for r in rows}


def post_prices(object_ids: List[str]) -> List[dict]:
    """Batched POST to the verified price endpoint. Returns raw offer dicts."""
    out = []
    for i in range(0, len(object_ids), BATCH_SIZE):
        batch = object_ids[i:i + BATCH_SIZE]
        req = urllib.request.Request(
            PRICES_URL,
            data=json.dumps({"objectIds": batch}).encode(),
            method="POST",
            headers=UA,
        )
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            payload = json.loads(r.read().decode("utf-8", "replace"))
        if not payload.get("success"):
            continue
        out.extend(payload.get("data") or [])
        if i + BATCH_SIZE < len(object_ids):
            time.sleep(0.4)  # be polite between batches
    return out


def to_standard_offer(product_id: str, row: dict, url: str) -> Optional[StandardOffer]:
    price = row.get("PriceIncVat") or row.get("AppPrice")
    if not price or not isinstance(price, (int, float)):
        return None
    price = int(price)
    if not (100 <= price <= 900000):
        return None

    sold_out = bool(row.get("IsSoldOut"))
    stock_raw = row.get("Stock") or ""
    stock_status = "Out of Stock" if sold_out or "out of stock" in stock_raw.lower() else (
        stock_raw or "In Stock With Evetech")

    delivery_fee = 0 if price >= FREE_DELIVERY_THRESHOLD else STANDARD_COURIER_FEE
    delivery_note = ("FREE Courier Delivery (orders over R%s)" % FREE_DELIVERY_THRESHOLD
                     if delivery_fee == 0 else "Standard Courier R%s" % STANDARD_COURIER_FEE)

    return StandardOffer(
        ingest_source="api",
        product_id=product_id,
        store_id="evetech",
        item_price=price,
        stock_status=stock_status,
        delivery_fee=delivery_fee,
        delivery_note=delivery_note,
        collection_note=COLLECTION_NOTE,
        product_url=url,
        stock_raw=stock_raw or None,
    )


def fetch_evetech_offers(registry: Dict[str, dict]) -> List[StandardOffer]:
    """Sync entry point: registry -> batched prices -> StandardOffer list."""
    ids = list(registry.keys())
    rows = post_prices([registry[pid]["evetech_objectid"] for pid in ids])
    by_oid = {("L%s" % r.get("ProductId")): r for r in rows if r.get("ProductId")}
    offers = []
    for pid in ids:
        row = by_oid.get(registry[pid]["evetech_objectid"])
        if row:
            offer = to_standard_offer(pid, row, registry[pid].get("evetech_url", "https://www.evetech.co.za/"))
            if offer:
                offers.append(offer)
    return offers
