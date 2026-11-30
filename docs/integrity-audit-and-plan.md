# Price Integrity Incident + Audit Plan

**Incident:** 2026-11-30 — founder discovered product "JVC 32-Inch HD LED TV
(LT-32N355)" listed with verified prices at 4 stores (Amazon R1379, HiFi Corp
R1389, Takealot R1389, Hirsch's R1649, "4/4 verified in stock today").
Manual checks: no such product exists at Hirsch's, HiFi Corp or Amazon SA.
The offers were fabricated at seed time (uniform R10 increments; no real
matches at any store).

## Root cause (honest)

1. **Seeded offers were never verified against reality.** The catalog was
   populated with plausible-looking store offers; the sync pipeline only
   refreshes products it can match, so unmatchable products retain their
   fabricated offers indefinitely.
2. **All controls are downstream of ingestion.** Price bounds, schema
   validation, anomaly detection and quarantine police data in transit. None
   of them perform an EXISTENCE CHECK: does this product exist at this store
   at this price, right now?
3. **"Verified" over-claims.** The badge means "written by the last sync",
   which for never-matched offers means "written by nobody, ever."

## Blast radius (unknown — must be measured)

- Highest risk: seeded budget tier (100+ products, R149–R1,499) — includes
  this incident.
- Not exempt without evidence: the full 310-product catalog.
- No count of affected products can be claimed until the Full-Catalog Sweep
  (below) has executed. Any number stated before that would be a guess.

## Bulletproof plan (defense in depth: seed → display)

### Phase 0 — Containment (immediately)
1. Unlist the JVC LT-32N355 (quarantine its offers in D1; cache invalidate).
2. Run the Full-Catalog Sweep (next section) — every product × every store.

### Phase 1 — Full-Catalog Sweep (existence check, 100%)
- CI job: for each catalog product, search each of the 7 stores for the
  product title; confirm the product exists; where it exists, confirm the
  recorded landed price within tolerance.
- Outcomes per offer: VERIFIED / PRICE-MISMATCH / NOT-FOUND / STALE.
- NOT-FOUND offers are quarantined (hidden from frontend) pending re-match.
- Report: count of fabricated/mismatched offers per store and per category.
  This produces the honest blast-radius number.

### Phase 2 — The rules that make recurrence impossible
1. **Seeds may never carry offers.** Product records can be seeded; offers
   may only originate from a scraper fetch (enforced: seed scripts insert
   into products, never store_offers).
2. **Existence check is part of verification.** An offer is "verified" only
   if an independent recheck confirmed BOTH existence and price. Anything
   else is "recorded".
3. **No match, no listing.** Products with zero live-scraped offers are
   unlisted from the frontend (they currently linger with stale offers).
4. **Sunset rule.** Any offer not independently re-verified within 7 days
   degrades to "unavailable" and is hidden.
5. **Weekly 100% sweep + daily 5% sample** (verification sampler core already
   built) — the sampler catches drift; the sweep catches zombies.

### Phase 3 — Trust surfacing
- Per-store verification rate published ("99.2% of prices independently
  re-verified this week"). The badge tells the truth about HOW a price was
  verified, not just when.

## Execution order
1. NOW: containment + sweep script in CI (blast-radius report within a day).
2. Quarantine NOT-FOUND offers; publish the honest count.
3. Enforce seed rule + sunset rule in the sync pipeline.
4. Wire the sampler into the post-sync flow with per-store recheck transports.
5. Weekly sweep workflow on cron.

## PHASE 2 IMPLEMENTATION STATUS (2026-11-30, this PR)

All four structural rules are now built and enforced in CI:

1. **SEED BAN - DONE.** `scripts/seed_guard.py` rejects any `INSERT INTO
   store_offers` / `price_history` in `backend/*.sql` and `backend/*.py`
   (including `INSERT OR REPLACE` variants). Runs in `security-checks.yml`
   on every PR. Findings from the first run:
   - `seed_budget.sql` (the live production seeder) contained 952 fabricated
     offer/history lines with prices that were never fetched - stripped to
     products-only.
   - `seed.sql`, `seed_50.sql`, `seed_200.sql`, `add_hificorp.sql` and the
     three `generate_*.py` fabricators moved to `backend/legacy-seeds-quarantined/`
     (inert, documented, blocked from CI by the scan scope).
2. **PROVENANCE WRITE-GUARD - DONE.** `backend/scrapers/provenance_guard.py`
   is the single admission chokepoint: an offer enters D1 only if its
   `ingest_source` is a real fetch lane (api/json/html/playwright). Seeds,
   manual writes and tests are rejected at the write boundary. Reconciliation
   remains source-blind (test_provenance still green).
3. **NO-MATCH DEGRADE + SUNSET RULE - DONE.** `sync_prices.py` now:
   - degrades a recorded offer to `unverified` whenever a store was actively
     queried and returned nothing (`mark_offer_missing`);
   - force-hides any offer not re-verified within 7 days at the end of every
     sync (`apply_sunset_rule`) - OfferPolicy hides them everywhere.
4. **WEEKLY SWEEP - DONE.** `.github/workflows/integrity-sweep.yml`: weekly
   cron (Mon 03:00 UTC) + manual dispatch with an optional one-click
   `apply_quarantine` flag that runs the generated `sweep-quarantine.sql`
   against production D1.

Tests: `backend/tests/test_pipeline_integrity.py` (8 tests) lock all of the
above in; they run in `security-checks.yml` alongside the seed guard.

Still open (Phase 2 remainder): existence checks for the Playwright-lane
stores (Amazon, Makro, Hirsch's, Game) in the sweep, and wiring the
verification sampler into the post-sync flow.

## What we tell users (if asked)
The badge now means what it says; legacy listings that could not be
re-verified against the store were removed. Trust is the product.
