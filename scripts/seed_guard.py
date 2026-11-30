#!/usr/bin/env python3
"""
SEED BAN - integrity rule: offers may ONLY originate from scraper fetches.

Seeds are allowed to create products, stores, schema and quarantine state.
Seeds are NEVER allowed to fabricate prices. Any SQL file that INSERTs into
store_offers or price_history is rejected by this guard, which runs in CI
(security-checks.yml) on every pull request.

Exit 0 = clean, exit 1 = violation (CI fails).
"""

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# Tables whose rows may only be written by the sync pipeline (real fetches).
FABRICATION_TABLES = ("store_offers", "price_history")

# Statements that mutate these tables - seeds may not INSERT them at all.
INSERT_RE = re.compile(
    r"INSERT\s+(?:OR\s+\w+\s+)?INTO\s+([\"'`\[\]\w.]+)", re.IGNORECASE
)


def strip_sql_comments(sql: str) -> str:
    return re.sub(r"--[^\n]*", "", sql)


def scan_file(path: Path):
    """Return a list of (file, line_no, table) violations."""
    violations = []
    sql = strip_sql_comments(path.read_text(encoding="utf-8", errors="replace"))
    for i, line in enumerate(sql.splitlines(), start=1):
        m = INSERT_RE.search(line)
        if not m:
            continue
        table = m.group(1).strip('"`[]\'').split(".")[-1].lower()
        if table in FABRICATION_TABLES:
            violations.append((path, i, table))
    return violations


def scan_generator(path: Path):
    """Python scripts that emit fabricated offer INSERTs are also a
    fabrication channel (e.g. generate_*_sql.py writing seed SQL)."""
    violations = []
    text = path.read_text(encoding="utf-8", errors="replace")
    for i, line in enumerate(text.splitlines(), start=1):
        if re.search(r"INSERT\s+(?:OR\s+\w+\s+)?INTO\s+[\"'`\[\]]?\b(store_offers|price_history)\b", line, re.IGNORECASE):
            table = "store_offers" if "store_offers" in line.lower() else "price_history"
            violations.append((path, i, table))
    return violations


def main() -> int:
    sql_files = sorted((REPO / "backend").glob("*.sql"))
    py_files = sorted((REPO / "backend").glob("*.py"))
    violations = []
    for f in sql_files:
        violations.extend(scan_file(f))
    for f in py_files:
        violations.extend(scan_generator(f))

    if violations:
        print("SEED BAN VIOLATIONS - prices may only originate from scraper fetches:")
        for path, line, table in violations:
            print(f"  {path.relative_to(REPO)}:{line}  INSERT INTO {table}")
        print(
            "\nSeeds must not fabricate offers or price history.\n"
            "Remove these INSERTs - prices enter D1 only via sync_prices.py "
            "(provenance-guarded) or an explicit quarantine UPDATE."
        )
        return 1

    print(f"SEED BAN: clean ({len(sql_files)} SQL + {len(py_files)} PY files scanned, 0 fabricated-price INSERTs).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
