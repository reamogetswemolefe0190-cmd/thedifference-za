"""
Independent verification sampler (design doc Phase 3, PR #28).

After each sync, samples a fraction of live offers and re-checks them through
a DIFFERENT path than the one that produced them (per provenance). Any price
outside tolerance becomes a mismatch report - the morning digest input.
Report-only first: no writes, no auto-corrections. Deterministic core,
unit-tested; network I/O isolated to fetch_latest_offers().
"""

import json
import random
import urllib.request
from typing import List, Dict, Optional

API_URL = "https://pricepulse-backend.pricepulse-sa.workers.dev/api/products"
DEFAULT_SAMPLE_FRACTION = 0.05
TOLERANCE_ZAR = 50          # absolute tolerance for fee/parsing drift
TOLERANCE_PCT = 0.01

# Cheap re-check paths per store (transport DIFFERENT from ingest where possible)
RECHECK_STORES = {"evetech": "api"}  # extensible: store -> recheck lane


def fetch_latest_offers() -> List[dict]:
    """Flatten the live catalog into (product_id, store, item_price, shipping)."""
    req = urllib.request.Request(API_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        products = json.loads(r.read().decode("utf-8", "replace"))["data"]
    offers = []
    for p in products:
        for s in p.get("stores", []):
            offers.append({"product_id": p["id"], "store": s["name"],
                           "item_price": s.get("itemPrice", 0),
                           "shipping_fee": s.get("shippingFee", 0) or 0,
                           "product_url": s.get("affiliateUrl", "")})
    return offers


def sample_offers(offers: List[dict], fraction: float = DEFAULT_SAMPLE_FRACTION,
                  seed: int = 42) -> List[dict]:
    if fraction >= 1.0:
        return offers
    rng = random.Random(seed)
    k = max(1, int(len(offers) * fraction))
    return rng.sample(offers, k)


def price_matches(recorded_price: int, rechecked_price: Optional[int],
                  tolerance_zar: int = TOLERANCE_ZAR,
                  tolerance_pct: float = TOLERANCE_PCT) -> bool:
    if rechecked_price is None:
        return False
    if abs(rechecked_price - recorded_price) <= tolerance_zar:
        return True
    base = max(recorded_price, 1)
    return abs(rechecked_price - recorded_price) / base <= tolerance_pct


def evaluate(sample: List[dict], recheck_results: Dict[tuple, Optional[int]]) -> Dict:
    """recheck_results: (product_id, store) -> rechecked landed price (or None)."""
    verified, mismatched, unavailable = [], [], []
    for offer in sample:
        key = (offer["product_id"], offer["store"])
        recorded = offer["item_price"] + offer["shipping_fee"]
        rechecked = recheck_results.get(key)
        if rechecked is None:
            unavailable.append(offer)
        elif price_matches(recorded, rechecked):
            verified.append(offer)
        else:
            mismatched.append({**offer, "recorded_landed": recorded,
                               "rechecked_landed": rechecked,
                               "delta": rechecked - recorded})
    total = len(sample) or 1
    return {"sample_size": len(sample), "verified": len(verified),
            "mismatched": len(mismatched), "unavailable": len(unavailable),
            "verification_rate": round(len(verified) / total, 4),
            "mismatch_details": mismatched[:20]}
