"""Unit tests for the Evetech adapter — offline, contract-faithful."""

import unittest
from dataclasses import fields
from unittest.mock import patch

from backend.scrapers.base_scraper import StandardOffer
from backend.scrapers import evetech_scraper as ev

SAMPLE_ROW = {"ProductId": 38481, "objectID": "L38481", "AppPrice": 28999,
              "PriceIncVat": 28999, "OldPrice": 34999,
              "Stock": "In Stock With Evetech", "IsSoldOut": False}

SAMPLE_REGISTRY = {"prod-test-laptop": {"catalog_id": "prod-test-laptop",
                                         "evetech_objectid": "L38481",
                                         "evetech_url": "https://www.evetech.co.za/x/1"}}


class TestToStandardOffer(unittest.TestCase):
    def test_maps_contract_fields(self):
        offer = ev.to_standard_offer("prod-test-laptop", SAMPLE_ROW, "https://www.evetech.co.za/x/1")
        self.assertEqual(offer.item_price, 28999)
        self.assertEqual(offer.store_id, "evetech")
        self.assertEqual(offer.product_id, "prod-test-laptop")
        self.assertEqual(offer.stock_status, "In Stock With Evetech")
        self.assertEqual(offer.delivery_fee, 0)  # >= R500 threshold

    def test_stamps_api_provenance(self):
        offer = ev.to_standard_offer("prod-test-laptop", SAMPLE_ROW, "https://www.evetech.co.za/x/1")
        self.assertEqual(offer.ingest_source, "api")
        self.assertTrue(offer.fetched_at)

    def test_sold_out_maps_to_out_of_stock(self):
        row = dict(SAMPLE_ROW, IsSoldOut=True)
        offer = ev.to_standard_offer("prod-test-laptop", row, "https://www.evetech.co.za/x/1")
        self.assertEqual(offer.stock_status, "Out of Stock")

    def test_price_bounds_rejected(self):
        self.assertIsNone(ev.to_standard_offer("p", dict(SAMPLE_ROW, PriceIncVat=5), "u"))
        self.assertIsNone(ev.to_standard_offer("p", dict(SAMPLE_ROW, PriceIncVat=0, AppPrice=0), "u"))

    def test_delivery_fee_below_threshold(self):
        offer = ev.to_standard_offer("p", dict(SAMPLE_ROW, PriceIncVat=449), "u")
        self.assertEqual(offer.delivery_fee, ev.STANDARD_COURIER_FEE)


class TestFetchLoop(unittest.TestCase):
    def test_registry_to_offers_end_to_end(self):
        with patch.object(ev, "post_prices", return_value=[SAMPLE_ROW]):
            offers = ev.fetch_evetech_offers(SAMPLE_REGISTRY)
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0].item_price, 28999)


if __name__ == "__main__":
    unittest.main()
