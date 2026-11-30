"""
Evetech HTML lane - fetch a product page (prices are server-rendered) and
parse price + stock, with a fetch-time relevance guard.

Why not the price API: the batch prices endpoint needs per-product objectIds
that live only in client-side JS state; the harvested page IDs do not resolve
against it. The product page itself carries the price in static HTML, so this
lane is simpler and verifiable.

Registry: backend/scrapers/evetech_registry_matches.json maps catalog
product_id -> {"evetech_url": ...}. The registry is only a URL hint - an offer
is only accepted if the PAGE TITLE actually matches the catalog product
(relevance guard), so a bad registry match can never fabricate an offer.
ingest_source="html" - admission-guarded, degrade/sunset rules apply.
"""

import re
import time
import urllib.request
from typing import Optional

try:
    from backend.scrapers.base_scraper import StandardOffer, clean_price
except ImportError:  # running inside backend/ (sync CLI context)
    from .base_scraper import StandardOffer, clean_price

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
      "Accept-Language": "en-ZA,en;q=0.9"}

FREE_DELIVERY_THRESHOLD = 500
STANDARD_COURIER_FEE = 100
COLLECTION_NOTE = "Free In-Store Collection (Evetech branches - Centurion, Cape Town, Durban)"


def _tokens(text):
    return {w.lower() for w in re.sub(r"[^A-Za-z0-9+ ]", " ", text).split() if len(w) > 2}


def page_title_matches(catalog_title: str, page_title: str) -> bool:
    """Relevance guard: the fetched page must actually be the product."""
    want = _tokens(catalog_title)
    got = _tokens(page_title)
    if not want:
        return False
    return len(want & got) >= max(2, len(want) // 2)


def parse_evetech_page(html: str):
    """Returns (price, stock_status) from static product-page HTML."""
    price = None
    for m in re.finditer(r'R\s?([0-9][0-9 ,]{3,9})', html):
        cand = clean_price(m.group(0))
        if cand and 100 <= cand <= 900000:
            price = cand
            break
    low = html.lower()
    out_of_stock = ("out of stock" in low or "sold out" in low)
    stock = "Out of Stock" if out_of_stock else "In Stock With Evetech"
    return price, stock


def fetch_evetech_page_offer(product: dict, entry: dict,
                             timeout: float = 25.0) -> Optional[StandardOffer]:
    url = entry.get("evetech_url") or entry.get("url")
    if not url:
        return None
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read(1_500_000).decode("utf-8", "replace")

    title_m = re.search(r"<title>([^<]+)</title>", body)
    page_title = title_m.group(1).replace(" | Evetech", "").strip() if title_m else ""
    if not page_title_matches(product.get("title", ""), page_title):
        return None  # wrong product on the page - never record an offer

    price, stock = parse_evetech_page(body)
    if not price:
        return None
    fee = 0 if price >= FREE_DELIVERY_THRESHOLD else STANDARD_COURIER_FEE
    return StandardOffer(
        ingest_source="html",
        product_id=product.get("id"),
        store_id="evetech",
        item_price=price,
        stock_status=stock,
        delivery_fee=fee,
        delivery_note=("FREE Courier Delivery (orders over R%s)" % FREE_DELIVERY_THRESHOLD
                       if fee == 0 else "Standard Courier R%s" % STANDARD_COURIER_FEE),
        collection_note=COLLECTION_NOTE,
        product_url=url,
    )
