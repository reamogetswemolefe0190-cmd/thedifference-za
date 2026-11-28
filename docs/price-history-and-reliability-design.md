# Price History & Data Reliability — Design

Status: proposed. Builds on the provenance contract (PR #27).

## Goals

1. Store price history as research-grade data — immutable, exportable, queryable.
2. Keep match quality (product ↔ store listing relevance) as the catalog grows.
3. Detect and surface scrape failures; verify stored prices against the live source.

## Non-goals

- Real-time streaming. The 6-hour sync cadence is sufficient; history is batch.
- Rewriting the current offer tables. `store_offers` remains the source of truth for
  "now"; history and verification are additive.

---

## 1. Price history: append-only observation ledger

Prices are facts observed in time. Never update a history row; append a new one.

### `price_observations` (new table, append-only)

| column | type | notes |
|---|---|---|
| id | integer pk | |
| sync_run_id | integer | joins to existing `sync_runs` |
| product_id | text | e.g. `prod-sony-xm5` |
| store_id | text | e.g. `takealot` |
| observed_at | text | ISO-8601 UTC |
| item_price | integer | ZAR cents-free rand (int, as existing) |
| delivery_fee | integer | rand |
| stock_state | text | normalised value |
| ingest_source | text | html / json / api / playwright (provenance) |

Indexes: `(product_id, store_id, observed_at)`, `(observed_at)` for retention pruning.

### `daily_price_summary` (rollup table)

Per `(product_id, store_id, day)`: `min_price, max_price, open_price, close_price,
in_stock_fraction, observation_count`. Charts and research queries read rollups;
raw observations are the audit trail.

### Derived research value

- Landed-price (item + delivery) time series per product per store.
- **Gap history**: max(landed) − min(landed) across stores over time — the site's
  core story, publishable as a dataset.
- MAP-compliance history per brand (for the Price Watch product).
- Retailer price-set behaviour (who moves first, who follows).

### Retention

- Raw `price_observations`: hot in D1 for 90 days.
- Older rows: exported to R2 as gzipped JSONL (partitioned by month), then pruned.
  R2 cost for this volume is negligible; exports are the research archive.
- `daily_price_summary`: kept indefinitely.

### Volume budget

5,000 offers × 4 syncs/day = 20,000 rows/day ≈ 600k rows/month. Hot window (90
days) ≈ 1.8M rows — comfortably within D1 storage; write quota (100k/day free)
is not approached (20k/day). Rollup job runs after each sync; idempotent by
(product, store, day).

---

## 2. AI match verifier (relevance of product ↔ store listings)

Nightly job over all active matches in the match registry:

- Input per match: expected product (title, brand, model, expected price band)
  and the fetched page result (title, price, URL).
- A small LLM scores relevance: same-brand/model/variant match + price sanity +
  category consistency. Returns score + short reason.
- Score below threshold → quarantined for human review. AI never deletes or
  edits matches; it flags. Human decides.
- Existing AI plumbing in the Workers backend is reused; unit tests include a
  golden set (hardened prompts, schema-validated responses) mirroring the AI
  assistant hardening pattern.

Cost: ~5,000 matches nightly on a small model — a few rand per day.

---

## 3. Scrape failure monitoring

Existing: per-run logging (`sync_runs`), circuit breaker, quarantine tests.

Additions:

- `sync_run_results` per store per run: attempts, successes, failures,
  latency, error classes.
- Failure taxonomy: `timeout`, `no-match`, `price-drift`, `stale-url`,
  `blocked`, `parse-error`, `schema-reject`.
- Daily ops digest (one email + optional WhatsApp): per-store success rates,
  new quarantine entries with reason, verification mismatch count, and a
  plain-language AI summary of grouped failure causes (narration optional;
  detection is rules-based and deterministic).

---

## 4. Independent verification (data matches the website source)

Cross-transport spot checks, enabled by provenance:

- After each sync, sample ~5% of offers.
- Re-fetch each sampled offer through a *different transport* than the one that
  produced it (api → playwright page check; playwright → re-parse), or at
  minimum re-fetch through the same transport after a delay.
- Compare landed price within tolerance (exact, or ±1% for fee drift).
- On success: stamp `last_verified_at` (column already exists in offers).
- Per-store verification rate rolls up to a public trust score
  ("99.2% of prices independently verified this week").

---

## Pipeline (end to end)

```
sync (existing)
  → append price_observations
  → daily_price_summary rollup
  → anomaly detection + quarantine (existing, extended)
  → nightly AI relevance check → quarantine queue
  → verification sampler → last_verified_at stamps
  → morning ops digest
```

Deterministic everywhere data is written; AI only flags relevance and narrates
causes. No AI path can alter a stored price.

## Phasing

| Phase | Deliverable |
|---|---|
| 1 | `price_observations` + rollup job + retention export (R2) |
| 2 | `sync_run_results` + failure taxonomy + daily digest |
| 3 | Verification sampler + trust scores |
| 4 | AI match verifier (golden-set tested) |

Phase 1 is the foundation for research exports and the Price Watch product.
