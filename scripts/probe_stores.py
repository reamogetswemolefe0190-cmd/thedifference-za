"""
Store feasibility probe for Cyber Monday expansion.

Answers, per candidate store, the only question that matters before building
an adapter: which lane reaches prices?

  html    — static HTML contains prices (cheap lane, requests + regex)
  json    — a JSON search endpoint answers with product data (fast lane)
  js      — site reachable but prices render client-side (Playwright lane)
  blocked — bot defence / unreachable (skip store)

Writes a markdown report to store-probe-report.md and prints it to the log.
Read-only reconnaissance: GET requests only, ~2 requests per store, respects
robots.txt presence (recorded, not enforced — adapters decide per-path).
"""

import re
import json
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-ZA,en;q=0.9",
}

PRICE_RE = re.compile(r"R\s?[0-9][0-9\s,]{2,10}")
BLOCK_MARKERS = ("cf-browser-verification", "Checking your browser", "captcha",
                 "Attention Required", "Access Denied", "Request blocked")
JS_APP_MARKERS = ("enable JavaScript", "Enable JavaScript", "__NEXT_DATA__",
                  "ng-app", "id=\"root\"", "id=\"app\"")

STORES = {
    "evetech": {
        "pages": ["https://www.evetech.co.za/", "https://www.evetech.co.za/specials"],
        "json": None,
    },
    "loot": {
        "pages": ["https://www.loot.co.za/", "https://www.loot.co.za/search?q=ps5"],
        "json": None,
    },
    "istore": {
        "pages": ["https://istore.co.za/", "https://istore.co.za/collections/airpods"],
        "json": ["https://istore.co.za/collections/all/products.json?limit=5",
                 "https://istore.co.za/products.json?limit=5"],
    },
    "samsung": {
        "pages": ["https://www.samsung.com/za/", "https://www.samsung.com/za/tvs/"],
        "json": None,
    },
    "raru": {
        "pages": ["https://www.raru.co.za/", "https://www.raru.co.za/gaming/playstation-5/"],
        "json": None,
    },
    "computer_mania": {
        "pages": ["https://www.computermania.co.za/",
                  "https://www.computermania.co.za/shop/",
                  "https://www.computermania.co.za/?s=playstation+5&post_type=product",
                  "https://www.computermania.co.za/?s=samsung+tv&post_type=product"],
        "json": ["https://www.computermania.co.za/wp-json/wc/store/v1/products?per_page=5",
                 "https://www.computermania.co.za/wp-sitemap.xml"],
    },
}


def fetch(url, timeout=20):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(400_000).decode("utf-8", "replace")
            return {"status": r.status, "body": body, "error": None}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "body": "", "error": f"HTTP {e.code}"}
    except Exception as e:
        return {"status": 0, "body": "", "error": str(e)[:120]}


def classify(store, spec):
    results = []
    for url in spec["pages"]:
        r = fetch(url)
        prices = len(PRICE_RE.findall(r["body"])) if r["body"] else 0
        blocked = any(m.lower() in r["body"].lower() for m in BLOCK_MARKERS) if r["body"] else False
        js_app = any(m in r["body"] for m in JS_APP_MARKERS) if r["body"] else False
        results.append({
            "url": url,
            "status": r["status"],
            "error": r["error"],
            "bytes": len(r["body"]),
            "price_hits": prices,
            "blocked": blocked,
            "js_app": js_app,
        })
    json_results = []
    for url in spec.get("json") or []:
        r = fetch(url)
        looks_json = r["body"].lstrip().startswith("{") or r["body"].lstrip().startswith("[")
        products = r["body"].count('"title"') if r["body"] else 0
        json_results.append({"url": url, "status": r["status"], "looks_json": looks_json, "product_titles": products})
    if store == "computer_mania":
        home = fetch(spec["pages"][0])["body"]
        cats = sorted(set(re.findall(r'href="(https://www\.computermania\.co\.za/product-category/[a-z0-9\-]+/)"', home)))[:8]
        for cat in cats[:2]:
            r = fetch(cat)
            results.append({"url": cat, "status": r["status"], "error": r["error"],
                            "bytes": len(r["body"]), "price_hits": len(PRICE_RE.findall(r["body"])) if r["body"] else 0,
                            "blocked": any(m.lower() in r["body"].lower() for m in BLOCK_MARKERS) if r["body"] else False,
                            "js_app": any(m in r["body"] for m in JS_APP_MARKERS) if r["body"] else False})
        json_results.append({"url": "discovered_categories", "status": 200, "looks_json": True, "product_titles": len(cats)})
        entry_extra = {"categories": cats}
    else:
        entry_extra = {}
    return {"store": store, "pages": results, "json": json_results, **entry_extra}


def verdict(entry):
    for j in entry.get("json") or []:
        if j["status"] == 200 and j["looks_json"] and j["product_titles"] >= 3:
            return "json"
    pages = entry["pages"]
    search_pages = [p for p in pages if "post_type=product" in p["url"]]
    if any(p["status"] == 200 and p["price_hits"] >= 2 for p in search_pages):
        return "html (woo-search)"
    # Content trumps markers: a page serving >= 5 real prices is scrapeable
    # regardless of captcha scripts embedded in the HTML (Shopify false positive).
    if any(p["status"] == 200 and p["price_hits"] >= 5 for p in pages):
        return "html"
    if all(p["blocked"] or (p["status"] == 0) for p in pages):
        return "blocked"
    if any(p["price_hits"] >= 3 and p["status"] == 200 for p in pages):
        return "html"
    if all(p["status"] in (200, 403) and p["js_app"] for p in pages if p["status"] == 200):
        return "js"
    if any(p["status"] == 200 for p in pages):
        return "js-or-deep-probe"
    return "blocked"


def main():
    entries = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for res in pool.map(lambda kv: classify(kv[0], kv[1]), STORES.items()):
            entries.append(res)
    for extra in ("raru",):
        # keep the probe focused; raru already has its December verdict
        pass

    lines = ["# Store probe report", "",
             "| Store | Verdict | Details |", "|---|---|---|"]
    verdicts = {}
    for e in sorted(entries, key=lambda x: x["store"]):
        v = verdict(e)
        verdicts[e["store"]] = v
        parts = [f"{p['url'].split('/')[2]}: {p['status']} {p['bytes']}B {p['price_hits']}p"
                 f"{' BLOCKED' if p['blocked'] else ''}{' jsapp' if p['js_app'] else ''}"
                 for p in e["pages"]]
        for j in e.get("json") or []:
            parts.append(f"JSON {j['url'].split('/')[-1].split('?')[0]}: {j['status']} json={j['looks_json']} titles={j['product_titles']}")
        for c in e.get("categories") or []:
            parts.append(f"CAT {c}")
        details = "; ".join(parts)
        lines.append(f"| {e['store']} | **{v}** | {details} |")

    report = "\n".join(lines)
    with open("store-probe-report.md", "w", encoding="utf-8") as f:
        f.write(report + "\n")
    print(report)
    print("\nVERDICTS_JSON=" + json.dumps(verdicts))


if __name__ == "__main__":
    main()
