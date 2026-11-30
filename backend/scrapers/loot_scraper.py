"""
Loot.co.za adapter - HTML lane (prices server-rendered on product pages).
Registry maps catalog product_id -> loot product URL. Verified lane verdict:
probe pass 2 (PR #33). Contract: parse product-page price + stock text.
Emits StandardOffer with ingest_source="html".
"""
import re
import time
import urllib.request
from typing import Dict, List, Optional

from backend.scrapers.base_scraper import StandardOffer, clean_price

PRICE_RE = re.compile(r'R\s?([0-9][0-9\s,\.]{2,10})')
STOCK_OUT_RE = re.compile(r'out of stock|sold out|unavailable', re.I)


def fetch_page(url: str, timeout: float = 20.0) -> str:
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
        "Accept-Language": "en-ZA,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(900_000).decode("utf-8", "replace")


def to_standard_offer(product_id: str, html: str, url: str) -> Optional[StandardOffer]:
    m = PRICE_RE.search(html)
    price = clean_price(m.group(0)) if m else None
    if not price or not (100 <= price <= 900000):
        return None
    stock_status = "Out of Stock" if STOCK_OUT_RE.search(html) else "In Stock"
    delivery_fee = 0 if price >= 450 else 80
    return StandardOffer(
        ingest_source="html",
        product_id=product_id,
        store_id="loot",
        item_price=price,
        stock_status=stock_status,
        delivery_fee=delivery_fee,
        delivery_note="FREE Delivery (orders over R450)" if delivery_fee == 0 else "Standard Delivery R80",
        collection_note="Free In-Store Collection (Loot collection points)",
        product_url=url,
    )


def fetch_loot_offers(registry: Dict[str, dict]) -> List[StandardOffer]:
    offers = []
    for pid, entry in registry.items():
        url = entry.get("loot_url") or entry.get("url")
        if not url:
            continue
        try:
            offers.append(to_standard_offer(pid, fetch_page(url), url))
        except Exception:
            continue
        time.sleep(0.8)
    return [o for o in offers if o]
