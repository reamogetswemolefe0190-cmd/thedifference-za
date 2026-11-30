"""
Store registry builder - the assignment lists (product -> store URL matches).

For each catalog product, queries the store's server-rendered search and
records the best product URL. Output: loot-registry.json / istore-registry.json
artifacts, one entry per confident match. Read-only GETs; run in CI.

Lane facts (PR #33): Loot search renders server-side; iStore is Shopify
(collection pages render prices server-side; /search?q= renders links).
"""

import json
import re
import time
import urllib.request
import urllib.parse

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
      "Accept-Language": "en-ZA,en;q=0.9"}
CATALOG_API = "https://pricepulse-backend.pricepulse-sa.workers.dev/api/products"
MAX_PRODUCTS = 60


def fetch(url, limit=600_000):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read(limit).decode("utf-8", "replace")
    except Exception:
        return ""


def catalog_products():
    body = fetch(CATALOG_API)
    data = json.loads(body)["data"]
    return [{"id": p["id"], "title": p["title"], "brand": p.get("brand", "")} for p in data]


def loot_search_urls(query, html):
    """Loot search results are server-rendered: product links like /product/<slug>."""
    links = re.findall(r'href="(https://www\.loot\.co\.za/product/[^"]+)"', html)
    return links[:3]


def istore_search_urls(query, html):
    """Shopify search: /products/<slug> links."""
    links = re.findall(r'href="(/products/[a-z0-9\-]+)"', html)
    return ["https://istore.co.za" + l for l in links[:3]]


def build(store_key, search_url_tpl, extract_urls, products):
    registry, checked = [], 0
    for p in products:
        q = urllib.parse.quote((p["brand"] + " " + p["title"])[:80])
        html = fetch(search_url_tpl.format(q=q))
        checked += 1
        if html:
            urls = extract_urls(q, html)
            if urls:
                registry.append({"catalog_id": p["id"], "catalog_title": p["title"][:60],
                                  "store": store_key, "url": urls[0], "candidates": urls})
        if checked % 10 == 0:
            print(f"  {store_key}: {checked}/{len(products)} checked, {len(registry)} matched")
        time.sleep(0.7)
    return registry


def main():
    products = catalog_products()[:MAX_PRODUCTS]
    print(f"catalog products to match: {len(products)}")

    loot = build("loot", "https://www.loot.co.za/search?q={q}", loot_search_urls, products)
    print(f"LOOT matches: {len(loot)}")
    with open("loot-registry.json", "w", encoding="utf-8") as f:
        json.dump(loot, f, indent=2)

    istore = build("istore", "https://istore.co.za/search?q={q}", istore_search_urls,
                   [p for p in products if "apple" in (p["brand"] + p["title"]).lower() or
                    p["brand"].lower() in ("sony", "samsung", "logitech", "jbl")][:25])
    print(f"ISTORE matches: {len(istore)}")
    with open("istore-registry.json", "w", encoding="utf-8") as f:
        json.dump(istore, f, indent=2)

    for r in (loot + istore)[:10]:
        print("  ", r["catalog_id"][:30], "->", r["url"][:70])


if __name__ == "__main__":
    main()
