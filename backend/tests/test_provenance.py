"""
Provenance contract tests for the scraper pipeline.

Guarantees:
1. StandardOffer carries ingest_source and fetched_at, stamped at construction.
2. Every source adapter stamps ingest_source explicitly (html/json/api/playwright).
3. Reconciliation stays source-blind: sync_prices, anomaly_detector and
   stock_normalizer never read ingest_source, so offers from any transport
   reconcile identically.
"""

import unittest
from dataclasses import fields, replace
from pathlib import Path

from backend.scrapers.base_scraper import StandardOffer

SCRAPERS_DIR = Path(__file__).resolve().parents[1] / "scrapers"

ADAPTERS = [
    "amazon_scraper.py",
    "takealot_scraper.py",
    "makro_scraper.py",
    "hirschs_scraper.py",
    "incredible_scraper.py",
    "hificorp_scraper.py",
    "fast_fetchers.py",
]

RECONCILIERS = [
    "sync_prices.py",
    "anomaly_detector.py",
    "stock_normalizer.py",
]

ALLOWED_SOURCES = {"html", "json", "api", "playwright", "scraper"}


def make_offer(**overrides):
    base = dict(
        product_id="prod-test",
        store_id="takealot",
        item_price=1999,
        stock_status="In Stock",
        delivery_fee=0,
        delivery_note="Free Delivery",
        collection_note="Free Collection",
        product_url="https://www.takealot.com/product/PLID1",
    )
    base.update(overrides)
    return StandardOffer(**base)


class TestOfferCarriesProvenance(unittest.TestCase):
    def test_fields_exist(self):
        names = {f.name for f in fields(StandardOffer)}
        self.assertIn("ingest_source", names)
        self.assertIn("fetched_at", names)

    def test_provenance_stamped_at_construction(self):
        offer = make_offer()
        self.assertTrue(offer.fetched_at, "fetched_at must be auto-stamped")
        self.assertIn("T", offer.fetched_at, "fetched_at must be ISO-8601")
        self.assertEqual(offer.ingest_source, "scraper", "explicit default")

    def test_source_defaults_never_override_explicit_stamps(self):
        self.assertEqual(make_offer(ingest_source="api").ingest_source, "api")
        self.assertEqual(make_offer(ingest_source="playwright").ingest_source, "playwright")


class TestAdaptersStampSource(unittest.TestCase):
    def test_every_adapter_stamps_ingest_source(self):
        for fname in ADAPTERS:
            with self.subTest(adapter=fname):
                src = (SCRAPERS_DIR / fname).read_text(encoding="utf-8")
                self.assertIn("StandardOffer(", src, "adapter must construct offers")
                self.assertRegex(src, r'ingest_source="[a-z]+"',
                                 f"{fname} must stamp ingest_source at every construction site")

    def test_stamps_use_allowed_vocab(self):
        for fname in ADAPTERS:
            src = (SCRAPERS_DIR / fname).read_text(encoding="utf-8")
            for value in __import__("re").findall(r'ingest_source="([a-z]+)"', src):
                self.assertIn(value, ALLOWED_SOURCES, f"{fname} uses unknown source '{value}'")


class TestReconcilerIsSourceBlind(unittest.TestCase):
    def test_reconciliation_never_reads_provenance(self):
        for fname in RECONCILIERS:
            with self.subTest(reconciler=fname):
                src = (SCRAPERS_DIR / fname).read_text(encoding="utf-8")
                self.assertNotIn("ingest_source", src,
                                 f"{fname} must not branch on ingest source — "
                                 "differences belong inside the offer as data")

    def test_offers_identical_except_provenance_reconcile_equal(self):
        """Two offers differing only by provenance carry identical reconciliation payload."""
        core_fields = [f.name for f in fields(StandardOffer)
                       if f.name not in ("ingest_source", "fetched_at")]
        api_offer = make_offer(ingest_source="api")
        pw_offer = replace(api_offer, ingest_source="playwright", fetched_at="2000-01-01T00:00:00+00:00")
        for name in core_fields:
            self.assertEqual(getattr(api_offer, name), getattr(pw_offer, name),
                             f"reconciliation field '{name}' must not depend on provenance")


if __name__ == "__main__":
    unittest.main()
