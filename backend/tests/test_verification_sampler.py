"""Unit tests for the verification sampler core (offline, deterministic)."""

import unittest

from backend.scrapers.verification_sampler import sample_offers, price_matches, evaluate


def offer(pid, store, price, ship=0):
    return {"product_id": pid, "store": store, "item_price": price,
            "shipping_fee": ship, "product_url": "https://x.example/p"}


class TestSampler(unittest.TestCase):
    def test_sample_is_deterministic_and_fra(self):
        offers = [offer(f"p{i}", "Takealot", 1000 + i) for i in range(100)]
        s1 = sample_offers(offers, 0.05)
        s2 = sample_offers(offers, 0.05)
        self.assertEqual(len(s1), 5)
        self.assertEqual([o["product_id"] for o in s1], [o["product_id"] for o in s2])

    def test_price_matches_absolute_tolerance(self):
        self.assertTrue(price_matches(10000, 10040))    # within R50
        self.assertFalse(price_matches(10000, 10200))    # beyond R50 and 1%
        self.assertFalse(price_matches(10000, None))     # unavailable = not verified

    def test_price_matches_pct_band_for_big_prices(self):
        # 1% of R50,000 = R500, so R200 drift is fine
        self.assertTrue(price_matches(50000, 50200))

    def test_evaluate_report_counts(self):
        sample = [offer("p1", "Takealot", 10000), offer("p2", "Takealot", 20000),
                  offer("p3", "Makro", 15000)]
        results = {("p1", "Takealot"): 10020, ("p2", "Takealot"): 21000, ("p3", "Makro"): None}
        report = evaluate(sample, results)
        self.assertEqual(report["verified"], 1)
        self.assertEqual(report["mismatched"], 1)
        self.assertEqual(report["unavailable"], 1)
        self.assertEqual(len(report["mismatch_details"]), 1)
        self.assertEqual(report["mismatch_details"][0]["delta"], 1000)


if __name__ == "__main__":
    unittest.main()
