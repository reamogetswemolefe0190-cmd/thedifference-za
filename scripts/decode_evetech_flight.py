"""
Evetech flight-payload decoder — extracts product objects from Next.js App
Router RSC chunks on category pages, establishing the final harvest contract.
"""

import json
import re
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"}
BASE = "https://www.evetech.co.za"


def fetch(url):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.read(3_000_000).decode("utf-8", "replace")
    except Exception:
        return ""


def decode_flight(body):
    chunks = re.findall(r'self\.__next_f\.push\((\[.*?\])\)</script>', body, re.S)
    blob_parts = []
    for c in chunks:
        try:
            arr = json.loads(c)
            if len(arr) >= 2 and isinstance(arr[1], str):
                blob_parts.append(arr[1])
        except Exception:
            continue
    return "".join(blob_parts)


def main():
    out = {}
    for label, url in {
        "laptops": BASE + "/best-gaming-laptop-deals/l/1468",
        "monitors": BASE + "/",
    }.items():
        body = fetch(url)
        blob = decode_flight(body)
        print(f"{label}: blob {len(blob)} chars")
        if not blob:
            continue

        # Product objects in flight data appear as escaped JSON strings.
        # Unescape the blob, then scan for objects containing price + name.
        unesc = blob.encode().decode("unicode_escape", "replace").replace('\\"', '"')

        products = []
        for m in re.finditer(r'\{[^{}]{60,1200}?"price"\s*:\s*"?([0-9][0-9\.,]{1,10})"?[^{}]{0,600}?\}', unesc):
            frag = m.group(0)
            name_m = re.search(r'"(?:name|title|productName|label)"\s*:\s*"([^"]{4,140})"', frag)
            url_m = re.search(r'"(?:url|href|link|slug)"\s*:\s*"([^"]{4,180})"', frag)
            if name_m:
                price_digits = re.sub(r"[^0-9]", "", m.group(1))
                try:
                    price = int(price_digits)
                except ValueError:
                    continue
                products.append({
                    "name": name_m.group(1),
                    "price": price,
                    "url": (url_m.group(1) if url_m else "")[:180],
                })
            if len(products) >= 25:
                break
        out[label] = products
        print(f"  products extracted: {len(products)}")
        for p in products[:6]:
            print(f"   R{p['price']:,} | {p['name'][:60]} | {p['url'][:60]}")

    with open("evetech-flight-products.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)


if __name__ == "__main__":
    main()
