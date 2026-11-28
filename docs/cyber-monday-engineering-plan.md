# Cyber Monday Engineering Plan — 30 November 2026

Status: active plan. Owner: founder + agent. Branch/PR discipline as usual.

Cyber Monday is Monday 30 November. Black Friday shipped the site live, verified
in Search Console, indexed pipeline flowing, poster pack v2 (32 posters, live
prices) deployed. This plan covers the three days of runway.

## Goals

1. Ship a bigger, demand-matched catalog for Cyber Monday (stores + products).
2. Re-theme the site from Black Friday to Cyber Monday before Monday morning.
3. Have all marketing assets ready *before* the day (posters v3, content pack).
4. Land the reliability foundations (provenance, design doc) without
   destabilising a live, selling site.

## Non-goals (deliberately deferred to December)

- Samsung.com/za adapter (needs a price-render feasibility probe first).
- Price-history Phase 1 build (design in PR #28; build after Cyber Monday).
- AI match verifier (Phase 4 of PR #28).
- Click-tracking / affiliate restructure (separate revenue workstream).

## Ground rules

- No schema or catalog change goes live without a verified price-sync pass.
- New stores launch with a subset of high-confidence matches, not everything.
- Every PR passes the existing CI gates (frontend integrity, backend units,
  browser smoke) plus the new provenance tests (PR #27).

---

## Track A — Catalog expansion

### A1. New stores (in priority order)

| Store | Adapter lane | Why | Products at launch |
|---|---|---|---|
| Evetech | direct JSON/API probe, else Playwright | Gaming = 30%+ of SA Black Friday tech searches; runs Cyber Monday specials | gaming laptops, monitors, routers, peripherals |
| Loot.co.za | Playwright | broad electronics + budget accessories | budget tier, accessories, small appliances |
| iStore | Playwright | Apple RRP anchor — makes every Apple "was" price bulletproof | Apple SKUs only (~25 products) |

Per store: scraper adapter (stamps `ingest_source`), `schemas.py` domain
whitelist entry, registry entry, logo SVG, delivery-fee model. Reconciliation,
D1 writes and anomaly detection are untouched (O(adapter), enabled by PR #27).

Gates:
- Probe pass: fetch 5 known products per store and confirm prices render.
- Sync pass: one full sync cycle with the new store green before frontend
  exposure.
- Budget check: Playwright stores are slow-lane — limit to listed products
  (iStore = Apple SKUs only) to protect CI minutes.

### A2. New products (~100, both tiers)

Aimed at last year's demand, mapped to current catalog gaps:

- Networking (biggest gap: 0 routers): Wi-Fi 6 routers, mesh kits, 5G
  routers — 8-10 products (Evetech strong here).
- Gaming accessories: controllers, headsets, gaming chairs — 10-12.
- Creator gear: USB mics, ring lights, webcams — 6-8.
- Budget tier: chargers, cables, earphones, power banks — 30-40 (Loot).
- Fill-out: ANC earbuds + Bluetooth speakers (Cyber Monday audio demand).

Products enter via the existing seed pipeline (verified offers only, real
product URLs, real images via the existing fetch pipeline). No invented data.

---

## Track B — Site

- **B1. Cyber Monday re-theme**: promo burner and banner switch from
  "Black Friday · 28 Nov" to "Cyber Monday · 30 November" — merge Saturday
  evening so the weekend leads with the next event. Keep "Black November"
  framing for the ticker (true all month).
- **B2. Sitemap regen** after catalog expansion (script exists; regen from the
  live API, ship via the fixed deploy bundle).
- **B3. No structural changes** to catalog rendering, pricing math or detail
  view between now and Monday. Freeze after B1 except bug fixes.

## Track C — Marketing assets (ready before the day this time)

- **C1. Poster pack v3**: regenerate from live API prices Sunday morning;
  Cyber Monday band text; new-store deals included if stores land.
- **C2. Content pack**: Saturday night = "Cyber Monday tomorrow" posts
  (gaming gear + routers angle); Monday 07:00-09:00 = main push with the
  biggest live gaps; evening = budget-tier push.
- **C3. Version One v0.3** ships Monday morning ( Cyber Monday live, new
  stores, bigger catalog) — one follower email, once.
- **C4. WhatsApp plan**: 3 posters to Status tonight; 5 friend-forwards;
  one group post. Repeated Monday morning with fresh numbers.

## Track D — Foundations (merge order)

1. PR #27 (provenance) — merge first; enables adapters + CI tests.
2. PR #28 (design doc) — merge second; no code, it is the December roadmap.
3. PR #19 (promo footnote) — trivial, merge whenever.
4. This plan — merge to make it the working reference.

---

## Timeline

### Day 1 — Saturday 28 Nov: build

- Merge PR #27, PR #28, this plan.
- Probes: Evetech, Loot, iStore (5 known products each, confirm price render).
- Build + test Evetech adapter; registry/schema/logo; sync gate.
- Seed networking + gaming accessory products (Evetech-sourced where matched).
- Merge B1 Cyber Monday re-theme (evening deploy).

### Day 2 — Sunday 29 Nov: verify + assets

- Build Loot adapter + budget tier seed; sync gate.
- Build iStore adapter (Apple SKUs); sync gate.
- Full price-sync pass across all stores; quarantine review.
- Sitemap regen + deploy.
- Poster pack v3 from live API + content pack written.
- PR #19 merged; final smoke test; freeze (B3).

### Day 3 — Monday 30 Nov: launch

- 06:00: price sync; spot-check top 20 deals by savings.
- 07:00-09:00: WhatsApp push (C4), content pack out, Version One v0.3 (C3).
- Monitor sync digest + site through the day; hotfix only if broken.

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| New-store adapter can't fetch (blocked, JS-walled) | medium | Launch store set is modular — go live with 7 or 8 stores, not 9; adapter merges behind a flag |
| Playwright CI minutes pressure | medium | Confirm repo public (unlimited Actions) or trim slow-lane to listed SKUs |
| Bad matches from new stores | medium | Launch with high-confidence subset; quarantine + anomaly gates already exist; AI verifier deferred by design |
| GSC indexing still shallow by Monday | high | Expected — direct URL Inspection requests continue; WhatsApp + Version One are the Monday traffic, SEO compounds after |
| Sync run longer with new stores | medium | Stagger: fast-lane every 6h, slow-lane (Playwright) on reduced SKU lists |
| Site instability from catalog changes | low | Freeze rule (B3); every catalog change goes through the existing test suite + browser smoke |

## Definition of Done — Monday 06:00

- [ ] Site banner/popup: Cyber Monday, 30 November
- [ ] Catalog: 8-9 stores, ~400+ verified products, prices synced < 6h old
- [ ] Sitemap live, includes new products
- [ ] Poster pack v3 + content pack ready
- [ ] Version One v0.3 queued
- [ ] WhatsApp assets on the founder's phone
- [ ] Green CI: all tests, provenance tests, browser smoke
