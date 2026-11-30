"""
Evetech registry harvester — builds the product_id -> L-objectID mapping.

Walks Evetech's sitemap to product page URLs, extracts each page's ProductId
(from the RSC flight payload) + title + price, and writes
evetech-registry-candidates.json for match building.

Contract source: docs/evetech-adapter-contract.md (PR #33).
Read-only GETs, rate-limited. Run in CI.
"""

import json
import re
import time
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
      "Accept-Language": "en-ZA,en;q=0.9"}
BASE = "https://www.evetech.co.za"
MAX_PAGES = 1200


def fetch(url, limit=1_200_000):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.read(limit).decode("utf-8", "replace")
    except Exception:
        return ""


def sitemap_product_urls():
    """Handle sitemap index -> child sitemaps -> product URLs."""
    urls = []
    seen_sitemaps = {BASE + "/sitemap.xml"}
    while seen_sitemaps and len(urls) < 4000:
        sm_url = sorted(seen_sitemaps).pop()
        seen_sitemaps.discard(sm_url)
        body = fetch(sm_url)
        if not body:
            continue
        children = re.findall(r"<loc>\s*([^<\s]+\.xml)\s*</loc>", body)
        if children:
            for c in children:
                if c not in seen_sitemaps and len(seen_sitemaps) < 30:
                    seen_sitemaps.add(c)
        else:
            for loc in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", body):
                # product pages only: /slug/best-deal/{id} or /slug/{digits}
                clean = loc.rstrip("/")
                if "/best-deal/" in clean or re.search(r"/[a-z0-9][a-z0-9\-]{2,}/\d{4,6}$", clean):
                    # exclude listing pages: /x/{id} and /l/{id} are category/list pages
                    if not re.search(r"/[xl]/\d+$", clean):
                        urls.append(loc)
    return sorted(set(urls))


def extract_product(body, url):
    """ProductId + title live in the flight payload; title also in <title>."""
    prod_ids = sorted(set(re.findall(r'"ProductId\\?"\s*:\s*"?(\d{4,6})"?', body)))
    if not prod_ids:
        prod_ids = sorted(set(re.findall(r'"objectID\\?"\s*:\s*\\?"L(\d{4,6})', body)))
    title_m = re.search(r"<title>([^<]+)</title>", body)
    title = (title_m.group(1).replace(" | Evetech", "").strip() if title_m else "")
    price_m = re.search(r"R\s?([0-9][0-9\s,]{2,9})", body)
    own_id = prod_ids[0] if prod_ids else None
    return {"url": url, "product_id": own_id, "product_ids": prod_ids[:3], "title": title[:140],
            "page_price_hint": price_m.group(1) if price_m else None}


def main():
    urls = sitemap_product_urls()
    print(f"product URLs from sitemaps: {len(urls)}")
    candidates = []
    for i, url in enumerate(urls[:MAX_PAGES]):
        body = fetch(url)
        if not body:
            continue
        rec = extract_product(body, url)
        if rec["product_ids"] or rec["title"]:
            candidates.append(rec)
        if i % 10 == 0:
            print(f"  {i}/{min(len(urls), MAX_PAGES)} processed")
        time.sleep(0.6)
    print(f"candidates with data: {len(candidates)}")
    with open("evetech-registry-candidates.json", "w", encoding="utf-8") as f:
        json.dump({"total_urls": len(urls), "candidates": candidates}, f, indent=2)
    for c in candidates[:10]:
        print("  ", c["product_ids"], "|", c["title"][:60])


if __name__ == "__main__":
    main()
