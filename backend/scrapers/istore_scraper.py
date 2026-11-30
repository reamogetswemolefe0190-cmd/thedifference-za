"""
iStore (istore.co.za) adapter - HTML lane (Shopify, prices server-rendered).
Parses Shopify's og:price meta + visible R-price fallback. Verified lane
verdict: probe pass 2 (PR #33). Apple RRP anchor. ingest_source="html".
"""
import re
import time
import urllib.request
from typing import Dict, List, Optional

try:
    from backend.scrapers.base_scraper import StandardOffer, clean_price
except ImportError:  # running inside backend/ (sync CLI context)
    from .base_scraper import StandardOffer, clean_price

OG_PRICE_RE = re.compile(r'property="og:price:amount"\s+content="([0-9\.]+)"')
PRICE_RE = re.compile(r'R\s?([0-9][0-9\s,\.]{2,10})')
STOCK_OUT_RE = re.compile(r'out of stock|sold out|unavailable', re.I)


def fetch_page(url: str, timeout: float = 20.0) -> str:
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
        "Accept-Language": "en-ZA,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(900_000).decode("utf-8", "replace")


def parse_price(html: str) -> Optional[int]:
    m = OG_PRICE_RE.search(html)
    if m:
        try:
            val = int(float(m.group(1)))
            if 100 <= val <= 900000:
                return val
        except ValueError:
            pass
    m = PRICE_RE.search(html)
    return clean_price(m.group(0)) if m else None


def to_standard_offer(product_id: str, html: str, url: str) -> Optional[StandardOffer]:
    price = parse_price(html)
    if not price:
        return None
    stock_status = "Out of Stock" if STOCK_OUT_RE.search(html) else "In Stock"
    delivery_fee = 0 if price >= 500 else 75
    return StandardOffer(
        ingest_source="html",
        product_id=product_id,
        store_id="istore",
        item_price=price,
        stock_status=stock_status,
        delivery_fee=delivery_fee,
        delivery_note="FREE Courier Delivery (orders over R500)" if delivery_fee == 0 else "Courier Delivery R75",
        collection_note="Free In-Store Collection (iStore branches nationwide)",
        product_url=url,
    )


def fetch_istore_offers(registry: Dict[str, dict]) -> List[StandardOffer]:
    offers = []
    for pid, entry in registry.items():
        url = entry.get("istore_url") or entry.get("url")
        if not url:
            continue
        try:
            offers.append(to_standard_offer(pid, fetch_page(url), url))
        except Exception:
            continue
        time.sleep(0.8)
    return [o for o in offers if o]
