"""
Evetech data-endpoint hunter — scans Next.js chunks for the XHR/API endpoint
that serves product listings. If found: fast JSON lane. If not: Playwright lane.
"""

import re
import json
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"}
BASE = "https://www.evetech.co.za"


def fetch(url, limit=2_000_000):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read(limit).decode("utf-8", "replace")
    except Exception:
        return ""


def main():
    body = fetch(BASE + "/best-gaming-laptop-deals/l/1468")
    chunks = re.findall(r'(https://asset\.evetech\.co\.za/_next/static/chunks/[^"]+\.js)', body)
    unique = sorted(set(chunks))
    print(f"chunks referenced: {len(unique)}")

    findings = []
    for chunk in unique[:14]:
        js = fetch(chunk)
        if not js:
            continue
        # endpoints: fetch("/api/...") or URLs with search/product/api
        hits = set()
        for m in re.finditer(r'["\'`](/api/[a-zA-Z0-9/\-]+)', js):
            hits.add(m.group(1))
        for m in re.finditer(r'https?://[a-z0-9\.\-]*(?:api|search|catalog|graphql|klevu|algolia|doofinder)[a-z0-9\.\-]*\.[a-z]+/[^"\'`]{0,80}', js):
            hits.add(m.group(0))
        for m in re.finditer(r'["\'`](/[a-zA-Z0-9\-]*(?:search|listing|product|catalog)[a-zA-Z0-9/\-]*)["\'`]', js):
            hits.add(m.group(1))
        if hits:
            findings.append({"chunk": chunk.rsplit('/', 1)[-1], "endpoints": sorted(hits)[:10]})

    # Focus: context around the real API references in the two key chunks
    contexts = {}
    for chunk in unique:
        if not any(k in chunk for k in ("02eefgznu1prp", "07yf9a--gesym")):
            continue
        js = fetch(chunk)
        if not js:
            continue
        name = chunk.rsplit('/', 1)[-1]
        ctxs = []
        for needle in ("api2.evetech", "/api/web/"):
            for m in list(re.finditer(re.escape(needle), js))[:4]:
                ctxs.append(js[max(0, m.start()-250):m.start()+250].replace("\n", " "))
        contexts[name] = ctxs
    print(json.dumps(contexts, indent=1)[:4000])

    # Direct API probes
    api_tries = []
    for url in ["https://api2.evetech.co.za/",
                "https://api2.evetech.co.za/api/web/products/prices",
                "https://api2.evetech.co.za/api/web/products/prices?limit=5",
                "https://api2.evetech.co.za/api/web/products",
                "https://www.evetech.co.za/api/web/products/prices?limit=5",
                "https://api2.evetech.co.za/api/web/products/search?q=ps5",
                "https://api2.evetech.co.za/api/web/search?q=ps5"]:
        body = fetch(url, 200_000)
        api_tries.append({"url": url, "bytes": len(body), "head": body[:200].replace(chr(10), " ")})
        print("TRY", url, len(body), body[:150].replace(chr(10), " "))

    # 0. Hunt for listing/search endpoint paths used with BASE_API_URL
    api_paths = {}
    for chunk in unique:
        js = fetch(chunk)
        if not js:
            continue
        for m in re.finditer(r'["\'\'`](/(?:api|v[12]|web|search|catalog|listing|products|product)[a-zA-Z0-9/\-]{2,70})["\'\'`]', js):
            api_paths.setdefault(m.group(1), []).append(chunk.rsplit('/',1)[-1])
        for m in list(re.finditer(r'BASE_API_URL', js))[:2]:
            frag = js[max(0,m.start()-100):m.start()+300]
            print("BASE_API_URL ctx:", frag.replace(chr(10)," ")[:350])
    print("API PATHS FOUND:", json.dumps(dict(sorted(api_paths.items())), indent=1)[:2500])

    # 0b. Constant -> path map (POST_WEB_* / GET_WEB_* definitions)
    const_map = {}
    for chunk in unique:
        js = fetch(chunk)
        if not js:
            continue
        for m in re.finditer(r'((?:POST|GET)_[A-Z0-9_]+)\s*:\s*"(/[^"]{2,90})"', js):
            const_map[m.group(1)] = m.group(2)
    print("ENDPOINT CONSTANTS:", json.dumps(const_map, indent=1))
    api_tries.append({"url": "const-map", "map": const_map})

    # 0c. try the search/listing constants live
    for name, path in const_map.items():
        if not any(k in name for k in ("SEARCH", "LISTING", "PRODUCT", "CATALOG", "FIND")):
            continue
        for base in ("https://www.evetech.co.za", "https://api2.evetech.co.za"):
            body = post_json(base + path, {"q": "ps5", "query": "ps5", "term": "ps5", "search": "ps5"})
            print("TRY", base + path, "->", body[:220])
    api_tries.append({"url": "path-enum", "paths": sorted(api_paths)})

    # 0d. Meilisearch multi-search confirmation (the listing lane)
    ms = post_json("https://srh.evetech.co.za/multi-search",
                   {"queries": [{"indexUid": "products", "q": "PlayStation 5", "limit": 6}]})
    print("MEILI SEARCH RESULT:", ms[:1500])
    api_tries.append({"url": "POST srh/multi-search", "result": ms[:1500]})

    # 1. LIVE test of the batch price endpoint with real object IDs
    import urllib.request as u
    def post_json(url, payload):
        try:
            req = u.Request(url, data=json.dumps(payload).encode(), method="POST",
                            headers={"Content-Type": "application/json", **UA})
            with u.urlopen(req, timeout=25) as r:
                return r.read(500_000).decode("utf-8", "replace")
        except u.HTTPError as e:
            body = e.read(2000).decode("utf-8", "replace")
            return f"HTTP {e.code} | body: {body[:500]}"
        except Exception as e:
            return f"ERROR {e}"

    price_test = post_json("https://www.evetech.co.za/api/web/products/prices",
                           {"objectIds": ["27118", "27394", "27470"]})
    print("PRICE POST RESULT:", price_test[:800])
    api_tries.append({"url": "POST /api/web/products/prices", "result": price_test[:800]})
    for alt in [
        {"objectIds": ["L38481", "L38567", "L38857"]},
        {"objectIds": ["L38481"]},
    ]:
        r = post_json("https://www.evetech.co.za/api/web/products/prices", alt)
        print("ALT PAYLOAD", json.dumps(alt)[:60], "->", r[:300])
        api_tries.append({"url": "POST alt", "payload": json.dumps(alt)[:60], "result": r[:300]})

    # 2. enumerate every /api/ route literal in the key chunks
    api_routes = set()
    for chunk in unique:
        js = fetch(chunk)
        for m in re.finditer(r'["\'`](/api/web/[a-zA-Z0-9/\-]+)["\'`]', js):
            api_routes.add(m.group(1))
    print("API ROUTES:", sorted(api_routes))
    api_tries.append({"url": "enum", "routes": sorted(api_routes)})

    # 3. try a search/listing call if a route exists
    for route in sorted(api_routes):
        if "search" in route or "listing" in route or "product" in route:
            body = post_json("https://www.evetech.co.za" + route, {"q": "ps5", "query": "ps5", "term": "ps5"})
            print("TRY POST", route, body[:300])

    with open("evetech-endpoints.json", "w", encoding="utf-8") as f:
        json.dump({"chunks": len(unique), "findings": findings, "contexts": contexts, "api_tries": api_tries}, f, indent=2)


if __name__ == "__main__":
    main()
