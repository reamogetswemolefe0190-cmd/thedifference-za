# Evetech Adapter Contract — discovered 28 Nov 2026

Source of truth: endpoint hunter + real-browser network capture (this branch,
`.github/workflows/store-probes.yml`, artifacts `evetech-*.json`).

## Lane: fast JSON API (ingest_source="api")

Evetech runs a Next.js storefront backed by a public JSON API. No Playwright,
no HTML parsing, no auth needed for prices.

## 1. Price + stock endpoint (VERIFIED WORKING, unauthenticated)

```
POST https://www.evetech.co.za/api/web/products/prices
Content-Type: application/json

{"objectIds": ["L38481", "L38567"]}
```

Response (live, 28 Nov 2026):
```json
{"success":true,"data":[
  {"AppDeal":0,"ProductId":38481,"objectID":"L38481",
   "AppPrice":28999,"PriceIncVat":28999,"Price":0,"OldPrice":34999,
   "Stock":"In Stock With Evetech","IsSpecial":"Special",
   "IsAvailable":"Not Available","IsOnDeal":false,"IsOnClearance":false,
   "IsSoldOut":false,"EntityType":"3","IsFeatured":2623,...}
],"message":"Prices retrieved"}
```

Field mapping to StandardOffer:
- `PriceIncVat` (or `AppPrice` if 0) -> item_price
- `OldPrice` -> was-price context
- `Stock` / `IsSoldOut` / `IsAvailable` -> stock_status
- objectID format: `L{ProductId}` (single-letter EntityType prefix + numeric id;
  EntityType "3" appears in review-id lists as `3:{ProductId}`)

Batches: the frontend chunks requests into 100 objectIds per POST.

## 2. Search backend (auth-gated, NOT needed if registry has objectIDs)

```
POST https://srh.evetech.co.za/multi-search   (Meilisearch)
{"queries":[{"indexUid":"products","q":"...","limit":66,
             "attributesToRetrieve":["objectID","ProductId","Title",...]}]}
```

401 without bearer token (key lives in frontend env). Skipping: not required
once the registry maps products to objectIDs.

## 3. Match registry construction (remaining build step)

The prices endpoint needs L-ids; product URLs use a different numeric id
(`/slug/best-deal/{urlId}`), so the mapping must come from product pages:

1. `GET https://www.evetech.co.za/sitemap.xml` -> product URLs
2. Fetch each product page; extract `ProductId` + title from the RSC flight
   payload (`"ProductId":(\d+)` / title regex) — same fetch-and-regex the
   capture scripts already exercise.
3. Registry entry per matched product: product_id -> evetech objectID + URL.

## 4. Delivery model (policy, per existing store patterns)

Evetech: courier across SA, collection at JHB/CPT/DBN branches. Store policy
constants (same pattern as Makro/Hirsch's adapters): delivery_fee default
R100 under threshold / free over — confirm on a product page during seed QA
before go-live; collection_note "Free In-Store Collection (Evetech JHB/CPT/DBN)".

## 5. Other endpoints seen (context)

- `GET /api/menu`, `/api/dealTags`, `/api/site-flags` (nav/config)
- `GET /api/reviews/summary?ids=3:{ProductId},...` (reviews)
- `api2.evetech.co.za` — backend origin (root: "Welcome to the server.!"),
  proxied by the www Next.js route handlers

## Build checklist (next session)

- [ ] `scripts/harvest_evetech_registry.py` — sitemap -> product pages -> (title, ProductId, URL) JSON
- [ ] `backend/scrapers/evetech_scraper.py` — batch POST prices, stamp ingest_source="api"
- [ ] `schemas.py` STORE_PERMITTED_DOMAINS += evetech.co.za
- [ ] registry.json entries (products matched by title)
- [ ] store logo SVG (Suite 3 pattern)
- [ ] unit tests: adapter shape + provenance stamp
