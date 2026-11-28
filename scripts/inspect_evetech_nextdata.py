"""
Evetech Next.js data probe — find the product JSON payload (Pages Router
__NEXT_DATA__, App Router flight chunks, or an API route).

Outputs evetech-nextdata.json: where the product data lives, its shape, samples.
"""

import json
import re
import urllib.request
import urllib.parse

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"}
BASE = "https://www.evetech.co.za"


def fetch(url):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.read(2_000_000).decode("utf-8", "replace")
    except Exception as e:
        return ""


def find_price_objects(obj, path="$", out=None, depth=0):
    """Walk any JSON; collect paths of objects that have name/title + price-ish fields."""
    if out is None:
        out = []
    if depth > 8 or len(out) > 40:
        return out
    if isinstance(obj, dict):
        keys = {k.lower(): k for k in obj.keys()}
        has_price = any(k in keys for k in ("price", "pricecents", "price_zar", "currentprice", "sellingprice", "fromprice", "amount"))
        has_name = any(k in keys for k in ("name", "title", "productname", "product"))
        if has_price and (has_name or len(obj) >= 4):
            out.append({"path": path, "keys": sorted(obj.keys())[:20]})
        for k, v in obj.items():
            find_price_objects(v, f"{path}.{k}", out, depth + 1)
    elif isinstance(obj, list) and obj:
        find_price_objects(obj[0], f"{path}[0]", out, depth + 1)
        if len(out) < 3 and isinstance(obj[-1], (dict, list)):
            pass
    return out


def main():
    report = {"pages": {}}
    pages = {
        "search_ps5": BASE + "/search?q=" + urllib.parse.quote("PlayStation 5"),
        "search_router": BASE + "/search?q=" + urllib.parse.quote("TP-Link Wi-Fi 6 router"),
        "category_laptops": BASE + "/best-gaming-laptop-deals/l/1468",
        "category_monitors": BASE + "/",
    }
    for label, url in pages.items():
        body = fetch(url)
        entry = {"url": url, "bytes": len(body)}
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', body, re.S)
        if m:
            try:
                data = json.loads(m.group(1))
                entry["next_data"] = "PAGES_ROUTER"
                found = find_price_objects(data)
                entry["price_paths"] = found[:8]
            except Exception as e:
                entry["next_data"] = f"PARSE_ERROR {e}"
        else:
            flight = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', body)
            entry["flight_chunks"] = len(flight)
            if flight:
                blob = "".join(flight)
                price_objects = re.findall(r'\\?"price\\?"\s*:\s*\\?"?[0-9]{2,7}', blob)
                entry["flight_price_hits"] = len(price_objects)
                # try to recover a product-ish fragment
                frag = re.search(r'\{[^{}]{200,900}?\\?"price[^{}]{0,400}?\}', blob)
                entry["flight_sample"] = frag.group(0)[:400] if frag else None
        report["pages"][label] = entry
        print(label, json.dumps(entry)[:300])

    # API route guesses
    report["api_tries"] = []
    for api in ["/api/search?q=ps5", "/api/products?q=ps5", "/api/catalog?q=ps5", "/api/listing?q=ps5"]:
        body = fetch(BASE + api)
        ok = bool(body) and body.lstrip()[:1] in "{["
        report["api_tries"].append({"url": api, "json": ok, "bytes": len(body), "head": body[:120]})
        print("API", api, ok, len(body))

    with open("evetech-nextdata.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
