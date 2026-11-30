"""
Full-catalog integrity sweep - the cure for fabricated/unverified offers.

For every catalog product, searches the FAST-LANE stores (Takealot API,
Klevu/Incredible, Klevu/HiFi Corp) for the product title. An offer that is
recorded in D1 but finds NO search match at that store is NOT-FOUND ->
quarantine candidate. Produces the honest blast-radius report.

Also emits sunset SQL: any offer not refreshed in 7 days goes stale/unavailable
(the platform then hides it automatically - no frontend deploy needed).

Playwright-lane stores (Amazon, Makro, Hirsch's, Game) join the sweep in
phase 2; their adapters' search logic is the same pattern.
"""

import json
import re
import time
import urllib.request
import urllib.parse

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
      "Accept-Language": "en-ZA,en;q=0.9"}
API = "https://pricepulse-backend.pricepulse-sa.workers.dev/api/products"

FAST_STORES = {
    "Takealot": {
        "kind": "takealot",
        "names": ["Takealot"],
    },
    "Incredible Connection": {
        "kind": "klevu", "names": ["Incredible Connection", "Incredible"],
        "api_key": "klevu-15362129168228501",  # verified working in fast_fetchers.py
        "endpoint": "https://eucs9v2.ksearchnet.com/cs/v2/search",
    },
    "HiFi Corp": {
        "kind": "klevu", "names": ["HiFi Corp", "HiFiCorp"],
        "api_key": "klevu-15362133231108501",  # verified working in fast_fetchers.py
        "endpoint": "https://eucs9v2.ksearchnet.com/cs/v2/search",
    },
}


def fetch_json(url, payload=None, timeout=25):
    try:
        if payload is not None:
            req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                          method="POST", headers={**UA, "Content-Type": "application/json"})
        else:
            req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


def catalog():
    d = fetch_json(API)
    return d["data"] if d else []


def simplify_query(title):
    """Klevu returns 0 results for long parenthesized titles. Reduce to
    brand + model tokens: drop spec parentheses and colour suffixes."""
    t = re.sub(r"\s*\([^)]*\)", " ", title)          # (256GB / 12GB RAM)
    t = re.sub(r"\s+-\s+[^-]+$", " ", t)               # " - Silver Shadow"
    t = re.sub(r"[^A-Za-z0-9+ ]", " ", t)               # punctuation
    tokens = [w for w in t.split() if w][:6]  # keep single chars too: "Z" Fold, PS "5"
    return " ".join(tokens)


def _tokens(text):
    return {w.lower() for w in re.sub(r"[^A-Za-z0-9+ ]", " ", text).split() if len(w) > 2}


# Accessory/compat listings mention the device name but are NOT the device
# ("Replacement Battery Compatible With Samsung Galaxy Z Fold 6").
ACCESSORY_MARKERS = {
    "compatible", "replacement", "battery", "case", "cover", "charger",
    "cable", "adapter", "protector", "screen", "frame", "glass", "lens",
    "bezel", "strap", "holder", "mount", "sticker", "skin", "sleeve",
    "pouch", "kit", "flex", "mainboard", "motherboard", "cartridge",
    "remote", "stand", "bracket", "film",
}


def record_matches(title, record_name):
    """Existence is not 'any result' - a returned record must share at least
    half of the title's significant tokens (brand + model), and must not be
    an accessory/compat listing masquerading as the device."""
    low = record_name.lower()
    if any(m in low for m in ("compatible with", "replacement for")):
        return False
    want = _tokens(title)
    if not want:
        return False
    got = _tokens(record_name)
    if len(got & ACCESSORY_MARKERS) >= 2:
        return False  # two-plus accessory markers = almost certainly not the device
    return len(want & got) >= max(2, len(want) // 2)


def search_takealot(query, title):
    # Exact endpoint used by the production fetcher (fetch_takealot_json)
    url = ("https://api.takealot.com/rest/v-1-19-0/searches/products"
           "?qsearch=" + urllib.parse.quote_plus(query) + "&rows=10")
    try:
        req = urllib.request.Request(url, headers={**UA, "Accept": "application/json",
                                                    "Referer": "https://www.takealot.com/"})
        with urllib.request.urlopen(req, timeout=25) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        results = d.get("sections", {}).get("products", {}).get("results", [])
        for r_ in results:
            cand = r_.get("product_views", {}).get("core", {}).get("title", "")
            if record_matches(title, cand):
                return True
        return False
    except Exception:
        return None  # request failed: do not judge (could be bot-wall), re-check later


def search_klevu(store_cfg, query, title):
    # Exact payload shape used by fetch_jd_group_json (JD Group / Klevu v2)
    payload = {
        "context": {"apiKeys": [store_cfg["api_key"]]},
        "recordQueries": [
            {
                "id": "search_query",
                "typeOfRequest": "SEARCH",
                "settings": {
                    "query": {"term": query},
                    "typeOfRecords": ["KLEVU_PRODUCT"],
                    "limit": 10,
                },
            }
        ],
    }
    try:
        d = fetch_json(store_cfg["endpoint"], payload=payload)
        if not d:
            return None
        qr = d.get("queryResults", [])
        records = qr[0].get("records", []) if qr else []
        for rec in records:
            if record_matches(title, rec.get("name", "")):
                return True
        return False
    except Exception:
        return None  # request failed: do not judge


def store_has_product(store_cfg, title):
    q = simplify_query(title)
    if store_cfg["kind"] == "takealot":
        return search_takealot(q, title)
    if store_cfg["kind"] == "klevu":
        return search_klevu(store_cfg, q, title)
    return None  # unknown lane: skip, do not judge


def main():
    products = catalog()
    print(f"sweeping {len(products)} products against fast-lane stores")
    report = {"checked": 0, "not_found": [], "verified": 0, "skipped_lane": 0}
    for i, p in enumerate(products):
        stores = {s["name"]: s for s in p.get("stores", [])}
        for cfg in FAST_STORES.values():
            recorded = any(n in stores for n in cfg["names"])
            if not recorded:
                continue
            found = store_has_product(cfg, p["title"])
            if found is None:
                report["skipped_lane"] += 1
            elif found:
                report["verified"] += 1
            else:
                report["not_found"].append({"product_id": p["id"], "title": p["title"][:60],
                                             "store": cfg["names"][0],
                                             "recorded_landed": (stores[cfg["names"][0]].get("itemPrice", 0)
                                                                 + (stores[cfg["names"][0]].get("shippingFee", 0) or 0))})
        report["checked"] += 1
        if report["checked"] % 20 == 0:
            print(f"  {report['checked']}/{len(products)} | not-found so far: {len(report['not_found'])}")
        time.sleep(0.5)

    print(f"\nSWEEP COMPLETE: {report['checked']} products, "
          f"{len(report['not_found'])} NOT-FOUND offers, {report['verified']} verified, "
          f"{report['skipped_lane']} skipped (lane unavailable)")
    with open("integrity-sweep-report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    # Quarantine SQL for everything the sweep caught - PER (product, store) pair.
    # Never product-wide: a product NOT-FOUND at one store may have a verified
    # live offer at another store (e.g. Z Fold 6 not found at Takealot via search
    # but real at Loot). Product-wide quarantine would hide genuine offers.
    NAME2ID = {"Takealot": "takealot", "Incredible Connection": "incredible",
               "HiFi Corp": "hificorp", "Makro SA": "makro", "Makro": "makro",
               "Game": "game", "Amazon SA": "amazon", "Hirsch's": "hirschs",
               "Loot": "loot"}
    pairs = sorted({(r["product_id"], NAME2ID.get(r["store"], r["store"].lower().replace(" ", "-")))
                    for r in report["not_found"]})
    with open("sweep-quarantine.sql", "w", encoding="utf-8") as f:
        f.write("-- Auto-generated by integrity_sweep.py - quarantine NOT-FOUND offers\n")
        for pid, sid in pairs:
            f.write(f"UPDATE store_offers SET stock_state='unavailable', "
                    f"stock_status='Out of Stock (removed pending verification)', "
                    f"freshness_state='stale', last_updated=CURRENT_TIMESTAMP "
                    f"WHERE product_id='{pid}' AND store_id='{sid}';\n")
        # Sunset rule: anything not refreshed in 7 days degrades permanently
        f.write("\n-- Sunset rule: offers not refreshed within 7 days degrade + hide\n")
        f.write("UPDATE store_offers SET stock_state='unavailable', freshness_state='stale' "
                "WHERE last_updated < datetime('now', '-7 days');\n")
    print(f"quarantine SQL written for {len(pairs)} (product,store) pairs (sweep-quarantine.sql)")


if __name__ == "__main__":
    main()
