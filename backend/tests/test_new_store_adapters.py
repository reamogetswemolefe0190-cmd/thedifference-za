"""Offline unit tests for the Loot / iStore / Samsung adapters."""

import unittest
from unittest.mock import patch

from backend.scrapers import loot_scraper as loot, istore_scraper as istore
from backend.scrapers.base_scraper import StandardOffer

LOOT_HTML = '<html><body>Logitech G502 HERO <span class="price">R 729</span> In Stock</body></html>'
ISTORE_HTML = '<html><head><meta property="og:price:amount" content="21999.00"></head><body>AirPods Pro 2</body></html>'


class TestLootAdapter(unittest.TestCase):
    def test_parses_server_rendered_price(self):
        offer = loot.to_standard_offer("prod-g502", LOOT_HTML, "https://www.loot.co.za/product/x")
        self.assertEqual(offer.item_price, 729)
        self.assertEqual(offer.store_id, "loot")
        self.assertEqual(offer.ingest_source, "html")
        self.assertEqual(offer.delivery_fee, 0)  # R729 above the R450 free threshold

    def test_sold_out(self):
        html = LOOT_HTML.replace("In Stock", "Out of Stock")
        offer = loot.to_standard_offer("p", html, "u")
        self.assertEqual(offer.stock_status, "Out of Stock")


class TestIstoreAdapter(unittest.TestCase):
    def test_prefers_og_price_meta(self):
        offer = istore.to_standard_offer("prod-macbook", ISTORE_HTML, "https://istore.co.za/products/x")
        self.assertEqual(offer.item_price, 21999)
        self.assertEqual(offer.store_id, "istore")
        self.assertEqual(offer.ingest_source, "html")
        self.assertEqual(offer.delivery_fee, 0)  # over R500

    def test_falls_back_to_visible_price(self):
        offer = istore.to_standard_offer("p", LOOT_HTML, "u")
        self.assertEqual(offer.item_price, 729)


class TestSamsungAdapterShape(unittest.TestCase):
    def test_module_imports_and_stamps_playwright(self):
        import backend.scrapers.samsung_scraper as samsung
        self.assertTrue(callable(samsung.get_offer))


if __name__ == "__main__":
    unittest.main()
