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

try:
    from backend.scrapers.base_scraper import StandardOffer, clean_price
except ImportError:  # running inside backend/ (sync CLI context)
    from .base_scraper import StandardOffer, clean_price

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


# --- Search-driven lane (verified live 30 Nov 2026) -------------------------
# Loot's search works with ?terms= (NOT ?keyword=). Product pages embed the
# exact price + stock in __NEXT_DATA__.product.productInfo - never parse
# prices from page text (related-product noise causes false prices).

import json as _json
import urllib.parse as _uparse


def _fetch(url: str, timeout: float = 20.0) -> str:
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
        "Accept-Language": "en-ZA,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(1_200_000).decode("utf-8", "replace")


def extract_product_info(html: str) -> Optional[dict]:
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        return None
    try:
        d = _json.loads(m.group(1))
        return d["props"]["pageProps"]["initialProps"]["product"]["productInfo"]
    except Exception:
        return None


def to_standard_offer_from_info(product_id: str, info: dict, url: str) -> Optional[StandardOffer]:
    price = info.get("price")
    if not price or not (100 <= price <= 900000):
        return None
    available = info.get("available")
    stock_status = "In Stock" if available else "Out of Stock"
    free_ship = info.get("shipsForFree")
    delivery_fee = 0 if (free_ship or price >= 450) else 80
    return StandardOffer(
        ingest_source="html",
        product_id=product_id,
        store_id="loot",
        item_price=int(price),
        stock_status=stock_status,
        delivery_fee=delivery_fee,
        delivery_note="FREE Delivery (orders over R450)" if delivery_fee == 0 else "Standard Delivery R80",
        collection_note="Free In-Store Collection (Loot collection points)",
        product_url=url,
    )


def _tokens(text: str) -> set:
    return {w.lower() for w in re.sub(r"[^A-Za-z0-9+ ]", " ", text).split() if len(w) > 2}


def _model_phrase(title: str) -> str:
    """The digit-bearing token run with its lead word, e.g.
    'EcoFlow River 2 MAX ...' -> 'river 2 max'; 'Sony PlayStation 5 Slim' ->
    'playstation 5'. This is what separates sibling models (River 2 vs
    River 2 MAX) - token-overlap alone cannot."""
    base = re.sub(r"\s*\([^)]*\)", " ", title)  # spec parens are not model identity
    words = re.sub(r"[^A-Za-z0-9+ ]", " ", base).split()
    phrase = []
    for i, w in enumerate(words):
        if re.search(r"\d", w):
            j = i - 1 if (i > 0 and not phrase) else None
            phrase.append(w.lower())
        elif phrase and re.fullmatch(r"[A-Za-z]{2,5}", w):
            # short alphabetic suffix directly after digits (max, pro, ultra)
            if words[i - 1] and re.search(r"\d", words[i - 1]):
                phrase.append(w.lower())
        elif phrase:
            break
    # include lead word before the digit run
    first_digit = next((k for k, w in enumerate(words) if re.search(r"\d", w)), None)
    if first_digit and first_digit > 0:
        phrase = [words[first_digit - 1].lower()] + phrase
    return " ".join(phrase)


# words that make a DIFFERENT (usually pricier) model when appended to the
# model phrase - matching them as the base model would be a wrong price
VARIANT_WORDS = {"max", "pro", "plus", "ultra", "mini", "se", "edge", "fold", "flip"}


def _phrase_in(phrases, text: str) -> bool:
    """Word-boundary match AND the next word must not extend the model:
    'river 2' must not match 'river 2 max'; 'galaxy s24' must not match
    'galaxy s24 plus'. Variant descriptors after the phrase (disc, digital,
    edition) are allowed and disambiguated later by best-overlap scoring."""
    for ph in phrases:
        m = re.search(r"(?<![a-z0-9])" + re.escape(ph) + r"(?![a-z0-9])", text)
        if not m:
            continue
        nxt = text[m.end():].strip().split()
        if nxt and nxt[0].lower() in VARIANT_WORDS:
            continue  # this is a different, upgraded model - reject
        return True
    return False


def fetch_loot_search(product: dict) -> Optional[StandardOffer]:
    """Search-driven Loot lane: search -> best title match -> product page ->
    exact offer from embedded JSON. Returns None when Loot does not stock it."""
    title = product.get("title", "")
    pid = product.get("id")
    query = re.sub(r"\s*\([^)]*\)", " ", title).strip()
    want = _tokens(title)
    phrase = _model_phrase(title)
    if not want:
        return None
    if not phrase:
        return None
    # try full model phrase, then progressively drop trailing tokens (colour,
    # '5g') - 'galaxy s24 5g onyx' -> 'galaxy s24 5g' -> 'galaxy s24'
    phrases = [phrase]
    parts = phrase.split()
    while len(parts) > 2:
        parts = parts[:-1]
        phrases.append(" ".join(parts))
    best = None  # (overlap_score, offer)
    try:
        html = _fetch("https://www.loot.co.za/search?terms=" + _uparse.quote_plus(query))
        for link in dict.fromkeys(re.findall(r'href="(/product/[^"]+)"', html)):
            slug = _uparse.unquote(link.strip("/").split("/")[1]).replace("-", " ")
            if not _phrase_in(phrases, slug.lower()):
                continue
            if len(want & _tokens(slug)) < max(2, len(want) // 2):
                continue
            page = _fetch("https://www.loot.co.za" + link)
            info = extract_product_info(page)
            if not info:
                continue
            # relevance guard: the embedded product NAME must carry the model
            # phrase verbatim - wrong sibling can never be recorded
            name = str(info.get("name") or "")
            if not _phrase_in(phrases, name.lower()):
                continue
            # variant selection: best overall overlap wins (PS5 Slim Digital vs
            # Slim Disc Edition both contain 'playstation 5 slim')
            score = len(want & _tokens(name))
            offer = to_standard_offer_from_info(pid, info, "https://www.loot.co.za" + link)
            if offer and (best is None or score > best[0]):
                best = (score, offer)
    except Exception:
        return None
    return best[1] if best else None
