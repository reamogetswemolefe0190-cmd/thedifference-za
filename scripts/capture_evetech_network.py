"""
Evetech network capture — load pages in a real browser, record every XHR/fetch:
URL, method, POST body, and a sample of the JSON response. The ground truth
for adapter design. (Playwright + Chromium, same install as browser-smoke.)
"""

import json
import asyncio
from playwright.async_api import async_playwright

CAPTURE_URLS = [
    "https://www.evetech.co.za/best-gaming-laptop-deals/l/1468",
    "https://www.evetech.co.za/search?q=" + "TP-Link%20Wi-Fi%206%20router",
]

out = {"requests": []}


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36")

        def on_request(req):
            if req.resource_type in ("xhr", "fetch"):
                body = req.post_data
                out["requests"].append({"kind": "req", "method": req.method, "url": req.url,
                                         "post_body": (body or "")[:400]})

        async def on_response(resp):
            if resp.request.resource_type not in ("xhr", "fetch"):
                return
            try:
                body = await resp.text()
            except Exception:
                body = "<no body>"
            out["requests"].append({"kind": "res", "status": resp.status, "url": resp.url,
                                    "body_head": body[:400]})

        page.on("request", on_request)
        page.on("response", on_response)

        for url in CAPTURE_URLS:
            out["requests"].append({"kind": "page", "url": url})
            try:
                await page.goto(url, wait_until="networkidle", timeout=45000)
                await page.wait_for_timeout(2500)
            except Exception as e:
                out["requests"].append({"kind": "error", "url": url, "err": str(e)[:200]})

        # Also render prices off the page to sanity-check the visible state
        text = await page.inner_text("body")
        out["visible_text_head"] = text[:600]
        await browser.close()

    with open("evetech-network.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    for r in out["requests"]:
        if r.get("kind") in ("page", "error"):
            print("PAGE", r["url"], r.get("err", ""))
        elif r["kind"] == "req":
            print("REQ ", r["method"], r["url"], "| body:", r.get("post_body", "")[:150])
        else:
            print("RES ", r["status"], r["url"][:100], "|", (r.get("body_head") or "")[:150].replace("\n", " "))


asyncio.run(main())
