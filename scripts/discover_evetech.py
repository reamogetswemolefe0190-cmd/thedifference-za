"""
Evetech discovery probe — finds the adapter contract before we build it.

Answers:
1. Which search URL pattern works (try the common formats, count price hits
   and product links per result).
2. Do product pages carry schema.org JSON-LD Product markup (clean parse) or
   just visible-price HTML?
3. A sample of real product entries (title, price, URL) for match building.

Read-only GETs. Writes evetech-discovery.json as artifact.
"""

import json
import re
import urllib.request
import urllib.parse

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "en-ZA,en;q=0.9",
}
PRICE_RE = re.compile(r"R\s?([0-9][0-9\s,]{2,10})")


def fetch(url, limit=600_000):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=25) as r:
            return {"status": r.status, "body": r.read(limit).decode("utf-8", "replace"), "final": r.url}
    except Exception as e:
        return {"status": 0, "body": "", "error": str(e)[:140]}


def count_prices(body):
    return len(PRICE_RE.findall(body))


def product_links(body):
    raw = re.findall(r'href="((?:https://www\.evetech\.co\.za)?/[^"]+)"', body)
    links = []
    for l in raw:
        if not l.startswith("http"):
            l = "https://www.evetech.co.za" + l
        links.append(l)
    seen, out = set(), []
    for l in links:
        if l in seen or any(x in l for x in ("facebook", "twitter", "instagram", "whatsapp", "javascript",
                                            ".css", ".js", ".png", ".jpg", ".ico", "#", "mailto")):
            continue
        seen.add(l)
        out.append(l)
    return out


def jsonld_product(body):
    blocks = re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', body, re.S)
    for b in blocks:
        try:
            data = json.loads(b.strip())
        except Exception:
            continue
        candidates = data if isinstance(data, list) else [data]
        for c in candidates:
            if isinstance(c, dict) and c.get("@type") in ("Product", ["Product"]):
                offers = c.get("offers") or {}
                price = offers.get("price") or (offers.get("priceSpecification") or {}).get("price") if isinstance(offers, dict) else None
                return {"name": c.get("name", "")[:120],
                        "price": price,
                        "currency": offers.get("priceCurrency") if isinstance(offers, dict) else None}
    return None


def main():
    report = {"search_patterns": [], "pages": {}, "samples": []}

    queries = ["Logitech G502 HERO", "PlayStation 5", "TP-Link Wi-Fi 6 router"]
    patterns = [
        "https://www.evetech.co.za/search?q={q}",
        "https://www.evetech.co.za/search.aspx?q={q}",
        "https://www.evetech.co.za/catalogsearch/result/?q={q}",
        "https://www.evetech.co.za/?s={q}&post_type=product",
    ]
    for pat in patterns:
        url = pat.format(q=urllib.parse.quote(queries[0]))
        r = fetch(url)
        report["search_patterns"].append({
            "pattern": pat,
            "status": r["status"],
            "prices": count_prices(r["body"]),
            "links": len(product_links(r["body"])),
            "final": r.get("final", url),
        })

    for path in ["https://www.evetech.co.za/", "https://www.evetech.co.za/specials"]:
        r = fetch(path)
        links = product_links(r["body"])
        report["pages"][path] = {"status": r["status"],
                                "prices": count_prices(r["body"]),
                                "links": len(links),
                                "sample_links": links[:40]}

    # Search-result page analysis (the match lane the adapter will use)
    report["search_results"] = {}
    for q in ["Logitech G502 HERO", "PlayStation 5", "Samsung Odyssey monitor"]:
        url = "https://www.evetech.co.za/search?q=" + urllib.parse.quote(q)
        r = fetch(url)
        links = [l for l in product_links(r["body"]) if "search" not in l]
        report["search_results"][q] = {
            "status": r["status"], "prices": count_prices(r["body"]),
            "links": links[:15],
        }

    # Deep-probe up to 8 product-ish links for JSON-LD and parseable prices
    candidates = []
    for q, info in report["search_results"].items():
        candidates.extend(info["links"])
    for path, info in report["pages"].items():
        candidates.extend(info["sample_links"])
    deep = []
    for link in candidates[:8]:
        if re.search(r'(search|specials|\.css|\.js)', link):
            continue
        r = fetch(link)
        if not r["body"]:
            continue
        ld = jsonld_product(r["body"])
        prices = PRICE_RE.findall(r["body"])
        deep.append({"url": link, "status": r["status"],
                     "jsonld": ld,
                     "first_prices": prices[:3],
                     "title_tag": (re.search(r"<title>(.*?)</title>", r["body"], re.S) or [None, ""])[1][:100]})
    report["samples"] = deep

    with open("evetech-discovery.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2)[:6000])


if __name__ == "__main__":
    main()
