# Cyber Monday Engineering Plan — go-live Sunday night

Status: active plan. **Go-live: Sunday 29 November, 21:00 SAST.** Cyber Monday
(30 November) opens on an already-live, already-verified site.

Black Friday shipped the site live: Search Console verified, sitemap pipeline
fixed and flowing, poster pack v2 deployed. This plan compresses the remaining
runway into Saturday (build) + Sunday (verify) + Sunday night (launch).

## Goals

1. Bigger, demand-matched catalog live Sunday night (stores + products).
2. Site re-themed to Cyber Monday before Monday morning.
3. All marketing assets ready before Sunday night.
4. Foundations merged without destabilising a live, selling site.

## Non-goals (deferred to December)

Samsung.com/za adapter (needs price-render probe), price-history Phase 1 build
(design in PR #28), AI match verifier, affiliate/click-tracking restructure.

## Ground rules

- No catalog/store change goes live without a green price-sync pass.
- New stores launch with high-confidence match subsets.
- After Sunday 15:00: merge freeze — hotfixes only.
- Every PR passes CI (frontend integrity, backend units, browser smoke,
  provenance tests from PR #27).

---

# Timeline

## Day 1 — Saturday 28: BUILD

| Time | Work |
|---|---|
| Morning | Merge PRs #27, #28, #29, #19. Probes: Evetech, Loot, iStore (5 known products each). |
| Afternoon | Evetech adapter (probe lane first, Playwright fallback). Registry + schema + logo. Seed networking + gaming accessories. |
| Evening | Cyber Monday re-theme (banner + modal). Deploy. Verify prod. |

## Day 2 — Sunday 29: VERIFY + FREEZE + LAUNCH

| Time | Work |
|---|---|
| 09:00-13:00 | Loot + iStore adapters. Budget-tier seed. Category chips for new categories. |
| 13:00-15:00 | Full price-sync pass, all stores. Quarantine review. Sitemap regen + deploy. Poster pack v3 from live API. |
| 15:00 | **Freeze.** Content pack + WhatsApp assets finalised. |
| 17:00 | Manual `workflow_dispatch` sync run; verify freshness < 2h on top 20 deals. |
| 19:00 | Launch rehearsal: runbook dry-run (health checks, rollback commands). |
| 21:00 | **GO-LIVE.** Final sync + spot-check, Version One v0.3, first push. |
| 21:30-23:00 | Monitoring window (see runbook). |

## Day 3 — Monday 30: SELL

07:00-09:00 main push (fresh numbers, biggest gaps). Evening budget-tier push.
Monitor sync digest; hotfix only if broken.

---

# Technical implementation annex

## A. New store adapters (order: Evetech → Loot → iStore)

Per store, all changes additive:

1. **Adapter**: `backend/scrapers/<store>_scraper.py`. Emits `StandardOffer`
   with `ingest_source` stamped ("api" for JSON lanes, "playwright" for
   browser lanes). Probe first — if the site exposes a JSON search endpoint
   (most do), use the `fast_fetchers.py` pattern; Playwright only as fallback.
2. **Schema**: add domain to `STORE_PERMITTED_DOMAINS` in
   `backend/scrapers/schemas.py`:
   - `evetech`: `evetech.co.za`
   - `loot`: `loot.co.za`
   - `istore`: `istore.co.za`
3. **Registry**: `backend/scrapers/registry.json` entry with match strategy
   (direct URL list / search terms) per product.
4. **Logo**: offline SVG data-URI, same pattern as the 6 existing stores
   (Suite 3 tests enforce retailer brand preservation).
5. **Delivery model**: per-store `delivery_fee`/`collection_note` logic inside
   the adapter only (offers carry the data; reconciler stays source-blind).
6. **D1**: no schema change — offers upsert on existing `(product_id,
   store_id)` key. New `store_id` values only.

**Gates per store:** probe pass (5 products render price) → adapter unit
tests → one full sync green → frontend exposure.

**SKU budget:** Evetech ≤ 60 SKUs, Loot ≤ 80, iStore ≤ 25 (Apple only).
Protects Playwright CI minutes; repo-public check first (unlimited Actions
minutes on public repos).

## B. Product expansion (~100, both tiers)

Categories seeded (D1 + embedded fallback): Networking (8-10), Gaming
Accessories (10-12), Creator Gear (6-8), Budget Accessories (30-40), Audio
fill-out. Seeding pipeline (existing, reuse don't rebuild):

1. Draft seed SQL via `backend/generate_*` scripts → `wrangler d1 execute
   pricepulse-db --remote --file` (seed-production-d1 workflow pattern,
   `workflow_dispatch`).
2. Images: existing `fetch_all_actual_images.py` pipeline; hero-image fix SQL
   if mismatches.
3. Frontend fallback catalog: `shared/catalog.js` regeneration so the site
   renders pre-API (LCP-safe), matching current pattern.
4. Offers only go public if the 17:00 sync produced verified offers; products
   with zero offers stay unlisted (existing behaviour).

## C. Site re-theme (Saturday evening deploy)

- `index.html`: promo burner band + modal copy: "Black Friday · 28 Nov" →
  "Cyber Monday · 30 November". Countdown target updates. "Black November"
  ticker stays (true all month).
- Category chips: add new categories only if products exist with verified
  offers; chips already render from catalog data.
- No changes to pricing math, detail view, sorting, or checkout links.

## D. SEO + deploy

- Sitemap: regenerate from live API after seed (`sitemap-za.xml`), ship via
  the fixed deploy bundle (workflow includes `sitemap*.xml` + `robots.txt`).
- Deploy: existing `deploy-frontend.yml` (index.html / images / shared /
  sitemaps / robots / google*.html). No workflow changes expected.
- Backend: `deploy-backend.yml` only if scrapers touch `backend/src/**` —
  adapters live in `backend/scrapers/`, which the price-sync workflow
  executes; the Worker itself should not need a deploy.

## E. Sync operations

- Lanes: fast-lane (API) every 6h as now; slow-lane (Playwright) limited to
  the SKU budgets above; same run, same `sync_runs` bookkeeping.
- Sunday 17:00 and 21:00: manual `workflow_dispatch` runs of `price-sync.yml`
  (`target_env=remote`).
- Quarantine review after each run: any quarantined offer from a new store →
  unlist that (product, store) match before go-live rather than argue with it.

## F. Launch runbook — Sunday 21:00

Pre-flight (20:30):
```
1. gh run watch — price-sync green, freshness badge < 2h
2. curl -s https://thedifference-za.pages.dev/ | grep "CYBER MONDAY"
3. curl -s https://thedifference-za.pages.dev/sitemap-za.xml | head -3
4. API check: /api/products count ≥ 400, no empty stores
5. Browser smoke: node scripts/browser-smoke.mjs
6. Version One v0.3 drafted, ready to ship
```

Go-live (21:00): ship v0.3 on Version One; WhatsApp push #1 (hero poster,
live numbers); poster links pinned.

Monitoring (21:30-23:00, then Monday morning):
- Every 30 min: homepage load, top-3 deal prices vs 21:00 sync, API health.
- Monday 07:00: fresh sync check before the main push.

**Rollback ladder** (use at any sign of trouble):
1. Wrong price/offer visible → unlist that (product, store) via D1 + cache
   invalidate (`/api/cache/invalidate`) — minutes, no deploy.
2. Bad catalog seed → revert seed commit, rerun seed SQL for affected ids,
   rerun sync.
3. Bad frontend deploy → revert merge commit; Cloudflare Pages auto-deploys
   previous bundle; `?deploycheck=` marker verifies prod within ~2 min.
4. New store misbehaving → remove its registry entry / set SKU budget 0;
   site runs on the other stores.

## G. Risks

| Risk | Mitigation |
|---|---|
| Store blocked / JS-walled at probe | Skip store; go live with 7-8. Launch never waits on a store. |
| CI minutes exhausted | Public repo check first; SKU budgets; Playwright fallback-only. |
| Bad new-store matches | High-confidence subsets; quarantine review at 13:00; unlist over argue. |
| GSC indexing shallow by Monday | Expected; WhatsApp + Version One carry Monday traffic; SEO compounds. |
| Sync run overruns with new stores | SKU budgets; staggered lanes; 17:00 dry run measures the real duration. |
| Launch-night regression | 15:00 freeze; runbook rollback ladder; monitoring window. |

## Definition of Done — Sunday 21:00

- [ ] Site: Cyber Monday theme live, all categories rendering with verified offers
- [ ] Catalog: 8-9 stores, ~400+ products, prices synced < 2h old
- [ ] Sitemap live with new products; robots.txt correct
- [ ] Poster pack v3 + content pack in the founder's hands
- [ ] Version One v0.3 shipped
- [ ] CI green incl. provenance tests + browser smoke
- [ ] Rollback ladder rehearsed
- [ ] WhatsApp assets on the founder's phone

## Open decisions needed from founder

1. Merge order sign-off: #27 → #28 → #29 → #19 (Saturday morning).
2. Confirm repo visibility (public = unlimited CI minutes).
3. All six stores in-scope per founder call (Evetech, Loot, iStore, Samsung.com/za,
   Raru, Computer Mania). Modularity rule unchanged: a store that fails its probe
   or sync gate simply does not launch — the site goes live Sunday 21:00 with
   whichever stores are green. No store is a dependency.
   Build order: Evetech → Loot → iStore → Samsung → Raru → Computer Mania
   (gaming/budget coverage first, RRP anchors second, niches last).
   Playwright SKU budgets tighten accordingly: each new store ≤ 40 SKUs at
   launch; fast-lane (JSON/API) stores unlimited.

