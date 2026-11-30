-- Containment (Phase 0): quarantine fabricated/unverified offers.
-- JVC LT-32N355 incident 2026-11-30: product does not exist at the seeded
-- stores. Marks offers unavailable + stale so the offer policy hides them,
-- and records the anomaly for the audit trail.
UPDATE store_offers
SET stock_state = 'unavailable',
    stock_status = 'Out of Stock (removed pending verification)',
    freshness_state = 'stale',
    last_updated = CURRENT_TIMESTAMP
WHERE product_id IN (SELECT id FROM products WHERE title LIKE '%JVC%' AND title LIKE '%LT-32N355%');

INSERT INTO price_anomalies (product_id, store_id, suspect_price, previous_price, percentage_change, reason, status)
SELECT o.product_id, o.store_id, o.item_price, o.item_price, 0,
       'Containment: offer failed manual existence check at store (incident 2026-11-30)', 'quarantined'
FROM store_offers o
WHERE o.product_id IN (SELECT id FROM products WHERE title LIKE '%JVC%' AND title LIKE '%LT-32N355%');
