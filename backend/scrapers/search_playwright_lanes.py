"""
Playwright search-driven lanes for Loot, iStore and Samsung (js/403/401 walls).

Pattern (same as the existing browser scrapers): search the retailer in a
real Chromium, collect product links, match by title tokens, open the best
match, parse the price from the rendered page, emit StandardOffer.

Loot/iStore reuse the HTML-lane parsers from loot_scraper/istore_scraper;
Samsung reuses the innerText price pattern from samsung_scraper.
ingest_source="playwright" - admission-guarded, degrade/sunset rules apply.
"""

import re
from typing import Optional

try:
    from backend.scrapers.base_scraper import StandardOffer, clean_price
except ImportError:  # running inside backend/ (sync CLI context)
    from .base_scraper import StandardOffer, clean_price

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "Chrome/131.0 Safari/537.36")

LANE_CONFIG = {
    "loot": {
        "search_url": "https://www.loot.co.za/search?keyword={q}",
        "link_pattern": "/product/",
        "parse": "loot",
        "exclude": ("compatible", "replacement"),
        "wait_ms": 9000,
    },
    "istore": {
        "search_url": "https://istore.co.za/search?q={q}",
        "link_pattern": "/products/",
        "parse": "istore",
        "exclude": (),
        "wait_ms": 6000,
    },
    # samsung.com/za/search is a JS shell; the shop is Shopify at
    # shop.samsung.com/za (cart anchor in diagnostics gave it away)
    "samsung": {
        "search_url": "https://www.samsung.com/za/aisearch/?searchvalue={q}",
        "link_pattern": "/za/",
        "parse": "samsung",
        "exclude": ("/info/", "/support/", "/offer/", "/apps/", "/sg/"),
        "wait_ms": 8000,
    },
}


def _tokens(text):
    return {w.lower() for w in re.sub(r"[^A-Za-z0-9+ ]", " ", text).split() if len(w) > 2}


def title_matches(title: str, candidate: str) -> bool:
    """Same rule as the integrity sweep: >= half of the title's significant
    tokens must appear in the candidate, and no accessory markers."""
    low = candidate.lower()
    if any(m in low for m in ("compatible with", "replacement for")):
        return False
    want = _tokens(title)
    if not want:
        return False
    return len(want & _tokens(candidate)) >= max(2, len(want) // 2)


def search_query(title: str) -> str:
    """Drop spec parentheses - they poison retailer search relevance."""
    return re.sub(r"\s*\([^)]*\)", " ", title).strip()


class SearchPlaywrightScraper:
    """Base: one product, one search, one offer. Subclasses set store_id."""

    store_id = None

    def __init__(self, headless: bool = True):
        self.headless = headless

    async def get_offer(self, product: dict) -> Optional[StandardOffer]:
        from playwright.async_api import async_playwright
        from backend.scrapers.loot_scraper import to_standard_offer as loot_offer
        from backend.scrapers.istore_scraper import to_standard_offer as istore_offer

        cfg = LANE_CONFIG[self.store_id]
        prod_id = product.get("id")
        title = product.get("title", "")
        q = search_query(title)

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=self.headless)
            page = await browser.new_page(user_agent=UA)
            try:
                await page.goto(cfg["search_url"].format(q=q),
                                wait_until="domcontentloaded", timeout=40000)
                await page.wait_for_timeout(cfg.get("wait_ms", 3500))
                # trigger lazy/XHR-loaded result grids
                await page.mouse.wheel(0, 1500)
                await page.wait_for_timeout(2500)

                anchors = await page.evaluate(
                    """(pattern) => {
                        const out = [];
                        for (const a of document.querySelectorAll('a[href]')) {
                            const href = a.getAttribute('href') || '';
                            if (href.includes(pattern) && !href.includes('#')) {
                                out.push({href, text: (a.innerText || '').slice(0, 160)});
                            }
                        }
                        return out.slice(0, 40);
                    }""", cfg["link_pattern"])

                # fallback: no results via the URL? type into the site's own
                # search box from the home page (works on any site)
                if not any(title_matches(title, a["text"] or a["href"]) for a in anchors):
                    try:
                        home = cfg["search_url"].split("/search")[0]
                        await page.goto(home, wait_until="domcontentloaded", timeout=40000)
                        await page.wait_for_timeout(2000)
                        # many sites open the search input via an icon/toggle first
                        try:
                            toggle = page.locator(
                                '[aria-label*="earch" i], button[class*="search" i], '
                                'a[class*="search" i], [data-test*="search" i]').first
                            await toggle.click(timeout=3000)
                            await page.wait_for_timeout(1000)
                        except Exception:
                            pass
                        box = page.locator(
                            'input[type="search"], input[name="q"], input[name="terms"], '
                            'input[placeholder*="earch" i]').first
                        await box.click(timeout=8000)
                        await box.fill(q)
                        await box.press("Enter")
                        await page.wait_for_timeout(cfg.get("wait_ms", 3500))
                        anchors = await page.evaluate(
                            """(pattern) => {
                                const out = [];
                                for (const a of document.querySelectorAll('a[href]')) {
                                    const href = a.getAttribute('href') || '';
                                    if (href.includes(pattern) && !href.includes('#')) {
                                        out.push({href, text: (a.innerText || '').slice(0, 160)});
                                    }
                                }
                                return out.slice(0, 40);
                            }""", cfg["link_pattern"])
                    except Exception:
                        pass

                target = None
                for a in anchors:
                    cand = a["text"] or a["href"]
                    if any(x in a["href"].lower() for x in cfg["exclude"]):
                        continue
                    if title_matches(title, cand):
                        href = a["href"]
                        if href.startswith("/"):
                            base = cfg["search_url"].split("/search")[0]
                            href = base + href
                        target = href
                        break
                if not target:
                    return None

                await page.goto(target, wait_until="domcontentloaded", timeout=40000)
                await page.wait_for_timeout(3500)

                if cfg["parse"] in ("loot", "istore"):
                    html = await page.content()
                    fn = loot_offer if cfg["parse"] == "loot" else istore_offer
                    offer = fn(prod_id, html, target)
                    return offer

                # samsung: price from rendered innerText (samsung_scraper pattern)
                price_text = await page.evaluate(
                    "() => { const m = document.body.innerText.match(/R\\s?[0-9][0-9 ,.]{2,10}/); return m ? m[0] : ''; }")
                stock_text = await page.evaluate("() => document.body.innerText.slice(0, 4000)")
                price = clean_price(price_text)
                if not price or not (100 <= price <= 900000):
                    return None
                out_of_stock = any(k in stock_text.lower()
                                   for k in ("out of stock", "sold out", "unavailable"))
                fee = 0 if price >= 500 else 60
                return StandardOffer(
                    ingest_source="playwright",
                    product_id=prod_id,
                    store_id="samsung",
                    item_price=price,
                    stock_status="Out of Stock" if out_of_stock else "In Stock (Samsung.com/za)",
                    delivery_fee=fee,
                    delivery_note="FREE Delivery (Samsung online store)" if fee == 0 else "Standard Delivery R60",
                    collection_note="Free In-Store Collection (Samsung Experience Stores)",
                    product_url=target,
                )
            except Exception:
                return None
            finally:
                await browser.close()


async def debug_search(store_id: str, query: str, headless: bool = True):
    """Diagnostics: load the search page and return anchor samples so CI
    tells us WHY a lane fails (selectors, waits, bot walls)."""
    from playwright.async_api import async_playwright
    cfg = LANE_CONFIG[store_id]
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless)
        page = await browser.new_page(user_agent=UA)
        try:
            resp = await page.goto(cfg["search_url"].format(q=query),
                                   wait_until="domcontentloaded", timeout=40000)
            await page.wait_for_timeout(cfg.get("wait_ms", 3500))
            await page.mouse.wheel(0, 1500)
            await page.wait_for_timeout(2500)
            anchors = await page.evaluate(
                """(pattern) => {
                    const out = [];
                    for (const a of document.querySelectorAll('a[href]')) {
                        const href = a.getAttribute('href') || '';
                        if (href.includes(pattern) && !href.includes('#')) {
                            out.push({href: href.slice(0, 160), text: (a.innerText || '').slice(0, 120)});
                        }
                    }
                    return out.slice(0, 12);
                }""", cfg["link_pattern"])
            screenshot = f"debug-{store_id}.png"
            await page.screenshot(path=screenshot, full_page=False)
            return {"status": resp.status if resp else None,
                    "final_url": page.url[:200],
                    "title": (await page.title())[:100],
                    "anchors": anchors,
                    "screenshot": screenshot,
                    "body_len": await page.evaluate("() => document.body.innerText.length")}
        except Exception as e:
            return {"error": str(e)[:200]}
        finally:
            await browser.close()


class LootScraper(SearchPlaywrightScraper):
    store_id = "loot"


class iStoreScraper(SearchPlaywrightScraper):
    store_id = "istore"


class SamsungSearchScraper(SearchPlaywrightScraper):
    store_id = "samsung"
