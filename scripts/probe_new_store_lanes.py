#!/usr/bin/env python3
"""
Live smoke of the new Playwright search lanes (Loot, iStore, Samsung) and the
Evetech API lane. Runs in CI (store-probes workflow) - the sandbox has no
Playwright browsers. Writes new-store-lanes.json artifact.
"""

import asyncio
import json
import sys

sys.path.insert(0, ".")

from backend.scrapers.search_playwright_lanes import (  # noqa: E402
    LootScraper, iStoreScraper, SamsungSearchScraper, title_matches, search_query, debug_search,
)

SAMPLES = [
    {"id": "probe-airpods", "title": "Apple AirPods 4 Wireless Earbuds with USB-C Charging Case"},
    {"id": "probe-iphone", "title": "Apple iPhone 16 128GB - Black (5G)"},
    {"id": "probe-galaxy", "title": "Samsung Galaxy S24 5G (256GB / 8GB RAM) - Onyx Black"},
    {"id": "probe-airfryer", "title": "Philips 7000 Series Connected Airfryer XXL (7.2L)"},
]


async def main():
    out = {"unit": {}, "lanes": {}, "debug": {}}

    # diagnostics first: do the search pages even load and list products?
    for store in ("istore", "samsung"):
        out["debug"][store] = await debug_search(store, "apple airpods 4")
        info = out["debug"][store]
        print(f"[debug:{store}] status={info.get('status')} anchors={len(info.get('anchors') or [])} err={info.get('error')}")

    # unit checks (no browser needed)
    out["unit"]["match_true"] = title_matches(
        "Samsung Galaxy S24 5G", "Samsung Galaxy S24 5G (256GB) Smartphone Onyx Black")
    out["unit"]["match_false"] = not title_matches(
        "Sony PlayStation 5", "Replacement Battery Compatible With Sony PlayStation 5")
    out["unit"]["query_strips_parens"] = search_query("Apple iPhone 16 128GB - Black (5G)")

    # Loot lane is static HTML (no browser needed) - always testable
    from backend.scrapers.loot_scraper import fetch_loot_search
    out["lanes"]["loot"] = []
    for sample in SAMPLES:
        try:
            offer = fetch_loot_search(sample)
        except Exception as e:
            offer = None
            out["lanes"]["loot"].append({"sample": sample["id"], "error": str(e)[:120]})
            continue
        out["lanes"]["loot"].append(
            {"sample": sample["id"], "price": offer.item_price, "stock": offer.stock_status,
             "url": offer.product_url} if offer else {"sample": sample["id"], "offer": None})
    hits = sum(1 for r in out["lanes"]["loot"] if r.get("price"))
    print(f"[loot/static] {hits}/{len(SAMPLES)} samples produced offers")

    scrapers = {
        "istore": iStoreScraper(headless=True),
        "samsung": SamsungSearchScraper(headless=True),
    }
    for name, scraper in scrapers.items():
        results = []
        for sample in SAMPLES:
            try:
                offer = await scraper.get_offer(sample)
            except Exception as e:
                offer = None
                results.append({"sample": sample["id"], "error": str(e)[:120]})
                continue
            if offer:
                results.append({"sample": sample["id"], "price": offer.item_price,
                                "stock": offer.stock_status, "url": offer.product_url})
            else:
                results.append({"sample": sample["id"], "offer": None})
        out["lanes"][name] = results
        hits = sum(1 for r in results if r.get("price"))
        print(f"[{name}] {hits}/{len(SAMPLES)} samples produced offers")

    with open("new-store-lanes.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print("written: new-store-lanes.json")


if __name__ == "__main__":
    asyncio.run(main())
