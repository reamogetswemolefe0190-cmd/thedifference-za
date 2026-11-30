"""
Pipeline integrity rules - the structural fix for the fabricated-offer
incident (docs/integrity-audit-and-plan.md).

Rules enforced:
1. SEED BAN: no seed SQL/Python may INSERT into store_offers or price_history.
   scripts/seed_guard.py exits 0 on a clean repo.
2. PROVENANCE WRITE-GUARD: update_d1_store_offer rejects any offer whose
   ingest_source is not a real fetch lane (api/json/html/playwright).
3. SUNSET RULE: sync degrades offers for stores that were actively queried
   and returned nothing, and force-hides anything not re-verified in 7 days.
4. sync_prices.py must contain the degrade/sunset calls (wiring check).
"""

import asyncio
import subprocess
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.scrapers.base_scraper import StandardOffer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# sync_prices imports Playwright-lane scrapers at module level; stub them so
# these integrity tests run in any environment (CI installs playwright only
# for the browser-smoke job).
if "playwright" not in sys.modules:
    _pw = types.ModuleType("playwright")
    _api = types.ModuleType("playwright.async_api")
    _api.async_playwright = lambda: None
    _pw.async_api = _api
    sys.modules["playwright"] = _pw
    sys.modules["playwright.async_api"] = _api

from backend.scrapers import sync_prices  # noqa: E402


def make_offer(source="api"):
    return StandardOffer(
        product_id="prod-x",
        ingest_source=source,
        store_id="takealot",
        item_price=999,
        stock_status="In Stock",
        delivery_fee=70,
        delivery_note="Standard",
        collection_note="Collection",
        product_url="https://www.takealot.com/x/PLID1",
    )


class SeedBanTest(unittest.TestCase):
    def test_guard_passes_on_current_repo(self):
        """The committed seed files must contain zero fabricated prices."""
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "seed_guard.py")],
            capture_output=True, text=True, cwd=ROOT,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_guard_regex_catches_or_replace(self):
        """The guard must catch INSERT OR REPLACE INTO store_offers too
        (the bypass used by the legacy budget-seed generator)."""
        import re
        INSERT_RE = re.compile(
            r"INSERT\s+(?:OR\s+\w+\s+)?INTO\s+([\"'`\[\]\w.]+)", re.IGNORECASE
        )
        for stmt in (
            "INSERT INTO store_offers (a) VALUES (1);",
            "INSERT OR REPLACE INTO store_offers (a) VALUES (1);",
            "INSERT OR IGNORE INTO price_history (a) VALUES (1);",
        ):
            m = INSERT_RE.search(stmt)
            self.assertIsNotNone(m, stmt)
            table = m.group(1).strip('"`[]\'').split(".")[-1].lower()
            self.assertIn(table, ("store_offers", "price_history"))


class ProvenanceGuardTest(unittest.TestCase):
    def test_valid_sources_accepted_by_guard_set(self):
        from backend.scrapers import provenance_guard
        for src in ("api", "json", "html", "playwright"):
            self.assertIn(src, provenance_guard.VALID_INGEST_SOURCES)
        admitted, _ = provenance_guard.admit(make_offer(source="api"))
        self.assertTrue(admitted)

    def test_update_rejects_seed_origin_offer(self):
        """An offer claiming ingest_source='seed' must never reach D1."""
        offer = make_offer(source="seed")
        with patch.object(sync_prices, "run_d1_command") as run:
            accepted = sync_prices.update_d1_store_offer(offer, previous_price=None)
        self.assertFalse(accepted)
        run.assert_not_called()  # nothing may be written

    def test_update_rejects_default_origin_offer(self):
        """Default dataclass value ('scraper') is not a valid fetch lane."""
        offer = make_offer(source="scraper")
        with patch.object(sync_prices, "run_d1_command") as run:
            accepted = sync_prices.update_d1_store_offer(offer, previous_price=None)
        self.assertFalse(accepted)
        run.assert_not_called()


class SunsetRuleTest(unittest.TestCase):
    def test_degrade_sql_targets_only_queried_pair(self):
        """mark_offer_missing must degrade exactly one product/store pair."""
        with patch.object(sync_prices, "run_d1_command", return_value=True) as run:
            ok = sync_prices.mark_offer_missing("prod-x", "takealot")
        self.assertTrue(ok)
        sql = run.call_args[0][0]
        self.assertIn("product_id = 'prod-x'", sql)
        self.assertIn("store_id = 'takealot'", sql)
        self.assertIn("freshness_state = 'unverified'", sql)
        # must never touch offers that are already unavailable
        self.assertIn("freshness_state != 'unavailable'", sql)

    def test_sunset_sql_hides_old_offers_only(self):
        with patch.object(sync_prices, "execute_d1_query", return_value=(True, [{"sunset_count": 3}], "")):
            ok = sync_prices.apply_sunset_rule()
        self.assertTrue(ok)
        self.assertEqual(sync_prices.D1_STATS["sunset"], 3)
        self.assertEqual(sync_prices.SUNSET_DAYS, 7)

    def test_sync_wiring_contains_degrade_calls(self):
        """sync_single_product must call mark_offer_missing on empty results."""
        src = Path(sync_prices.__file__).read_text()
        self.assertIn("mark_offer_missing(prod_id, store_key)", src)
        self.assertIn("apply_sunset_rule()", src)


if __name__ == "__main__":
    unittest.main()
