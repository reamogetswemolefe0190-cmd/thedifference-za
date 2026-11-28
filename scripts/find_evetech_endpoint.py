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

    print(json.dumps(findings, indent=1))
    with open("evetech-endpoints.json", "w", encoding="utf-8") as f:
        json.dump({"chunks": len(unique), "findings": findings}, f, indent=2)


if __name__ == "__main__":
    main()
