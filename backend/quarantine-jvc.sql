-- Known-bad product quarantine (user-verified 29 Nov: product does not exist
-- at these stores). Product-wide on purpose: every offer for it is fabricated.
UPDATE store_offers SET stock_state='unavailable', stock_status='Out of Stock (removed pending verification)', freshness_state='stale', last_updated=CURRENT_TIMESTAMP
WHERE product_id IN (SELECT id FROM products WHERE title LIKE '%JVC%' AND title LIKE '%LT-32N355%');
