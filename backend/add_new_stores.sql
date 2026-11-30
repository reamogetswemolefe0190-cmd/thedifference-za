-- New store rows for the expanded catalog (stores only - offers are banned
-- from seeds and enter D1 only via sync_prices.py with provenance stamps).
INSERT OR REPLACE INTO stores (id, name, base_url, free_delivery_threshold, standard_delivery_fee, pargo_pickup_supported) VALUES
  ('evetech', 'Evetech', 'https://www.evetech.co.za', 500.0, 100.0, 0),
  ('loot', 'Loot', 'https://www.loot.co.za', 450.0, 80.0, 0),
  ('istore', 'iStore', 'https://istore.co.za', 500.0, 75.0, 0),
  ('samsung', 'Samsung', 'https://www.samsung.com/za', NULL, 0.0, 0);
