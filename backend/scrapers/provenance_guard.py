"""
Provenance admission control for offer writes.

INTEGRITY RULE 1 (provenance write-guard): an offer may only enter D1 if it
was produced by a real fetch lane (api/json/html/playwright). This is the
single chokepoint for offer admission - seeds, manual edits and tests can
never fabricate a verified price.

Architectural note: this module is NOT a reconciler. Reconciliation
(sync_prices, anomaly_detector, stock_normalizer) stays source-blind -
provenance is only consulted at the write boundary.
"""

from typing import Tuple

VALID_INGEST_SOURCES = {"api", "json", "html", "playwright"}


def admit(offer) -> Tuple[bool, str]:
    """Returns (admitted, reason). Rejects any offer that did not come
    from a real fetch lane."""
    source = getattr(offer, "ingest_source", None)
    if source not in VALID_INGEST_SOURCES:
        return False, (
            f"invalid ingest_source '{source}' - offers may only originate "
            f"from scraper fetches ({sorted(VALID_INGEST_SOURCES)})"
        )
    return True, ""
