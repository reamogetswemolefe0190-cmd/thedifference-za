# QUARANTINED - DO NOT APPLY

These legacy seed files fabricated `store_offers` and `price_history` rows with
prices that were never fetched from any retailer. They are the origin of the
fabricated-offer incident (see `docs/integrity-audit-and-plan.md`).

Kept for audit history only. Applying them to any D1 environment will
re-poison the catalog with unverified prices. The seed ban
(`scripts/seed_guard.py`, enforced in CI) blocks any `backend/*.sql` from
INSERTing into `store_offers` or `price_history`; files here are outside that
scan scope but must never be executed.

Prices enter D1 only via `backend/scrapers/sync_prices.py` (provenance-guarded:
every offer must carry `ingest_source` in {api, json, html, playwright}).
