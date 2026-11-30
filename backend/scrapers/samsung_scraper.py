"""
Samsung.com/za adapter - Playwright lane (JS app; probe verdict: js, PR #33).
Same browser pattern as the existing Playwright scrapers; product URLs from
the registry render prices client-side. ingest_source="playwright".
"""
from typing import Dict, List, Optional

try:
    from backend.scrapers.base_scraper import StandardOffer, clean_price
except ImportError:  # running inside backend/ (sync CLI context)
    from .base_scraper import StandardOffer, clean_price


async def get_offer(product: dict, headless: bool = True) -> Optional[StandardOffer]:
    from playwright.async_api import async_playwright
    prod_id = product.get("id")
    target_url = (product.get("direct_urls") or {}).get("samsung")
    if not target_url:
        return None
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless)
        page = await browser.new_page(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36")
        try:
            await page.goto(target_url, wait_until="domcontentloaded", timeout=40000)
            await page.wait_for_timeout(3500)
            price_text = await page.evaluate("() => { const m = document.body.innerText.match(/R\\s?[0-9][0-9 ,.]{2,10}/); return m ? m[0] : ''; }")
            stock_text = await page.evaluate("() => document.body.innerText.slice(0, 4000)")
        except Exception:
            return None
        finally:
            await browser.close()
    price = clean_price(price_text)
    if not price or not (100 <= price <= 900000):
        return None
    out_of_stock = any(k in stock_text.lower() for k in ("out of stock", "sold out", "unavailable"))
    delivery_fee = 0 if price >= 500 else 60
    return StandardOffer(
        ingest_source="playwright",
        product_id=prod_id,
        store_id="samsung",
        item_price=price,
        stock_status="Out of Stock" if out_of_stock else "In Stock (Samsung.com/za)",
        delivery_fee=delivery_fee,
        delivery_note="FREE Delivery (Samsung online store)" if delivery_fee == 0 else "Standard Delivery R60",
        collection_note="Free In-Store Collection (Samsung Experience Stores)",
        product_url=target_url,
    )
