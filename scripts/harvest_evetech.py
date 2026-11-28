"""
Evetech category harvester — builds the product match registry source.

Discovers category pages (/x/{id}) from the homepage nav, fetches each,
extracts product entries (/slug/best-deal/{id} | title | price), and writes
evetech-harvest.json for adapter/registry construction.

Read-only GETs. Rate-limited to be polite. Run in CI.
"""

import json
import re
import time
import urllib.request
import urllib.parse

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "en-ZA,en;q=0.9",
}
BASE = "https://www.evetech.co.za"
PRICE_RE = re.compile(r"R\s?([0-9][0-9\s,\.]{2,10})")
PRODUCT_PATTERNS = [
    re.compile(r'href="(/[^"]+/best-deal/\d+)"', re.I),
    re.compile(r'href="(/[^"]+/\d{4,6})"', re.I),
    re.compile(r'href="(/[^"]+_[ivx]+/\d+)"', re.I),
]
TITLE_RE = re.compile(r'(?:title="([^"]+)"|alt="([^"]+)")')
MAX_CATEGORIES = 18
MAX_PRODUCTS_PER_CAT = 40


def fetch(url, limit=900_000):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.read(limit).decode("utf-8", "replace")
    except Exception:
        return ""


def parse_price(raw):
    digits = re.sub(r"[^0-9]", "", raw)
    return int(digits) if digits and 100 <= int(digits) <= 900_000 else None


def extract_products(body):
    """Pull product blocks: link, nearby title, nearby price."""
    out = []
    # Product cards typically repeat link + title + price within a bounded window
    for m in re.finditer(r'href="(/[^"]+/best-deal/\d+)"(.{0,1200})', body, re.S | re.I):
        url_part, window = m.group(1), m.group(2)
        title_m = TITLE_RE.search(window)
        title = ""
        if title_m:
            for g in (title_m.group(1), title_m.group(2)):
                if g:
                    title = g.strip()
                    break
        price_m = PRICE_RE.search(window)
        price = parse_price(price_m.group(1)) if price_m else None
        # Prefer the title element nearest the link
        if not title:
            continue
        out.append({"url": BASE + url_part.split("?")[0],
                    "title": title[:140],
                    "price": price})
    return out


def main():
    home = fetch(BASE + "/")
    cat_links = sorted(set(re.findall(r'href="(/[^"]+/x/\d+)"', home)))
    print(f"Discovered {len(cat_links)} category pages")

    all_products = {}
    diagnostics = {}
    for i, cat in enumerate(cat_links[:MAX_CATEGORIES]):
        body = fetch(BASE + cat)
        if not body:
            continue
        if i < 2:
            hrefs = re.findall(r'href="([^"]{5,140})"', body)
            diagnostics[cat] = hrefs[:60]
        products = extract_products(body)[:MAX_PRODUCTS_PER_CAT]
        cat_name = cat.strip("/").split("/")[0]
        for p in products:
            key = p["url"]
            if key not in all_products:
                p["category_hint"] = cat_name
                all_products[key] = p
        print(f"  {cat}: {len(products)} products")
        time.sleep(1.0)  # be polite

    products = list(all_products.values())
    with open("evetech-harvest.json", "w", encoding="utf-8") as f:
        json.dump({"categories": cat_links, "products": products, "diagnostics": diagnostics}, f, indent=2)
    print(f"TOTAL unique products: {len(products)}")


if __name__ == "__main__":
    main()
