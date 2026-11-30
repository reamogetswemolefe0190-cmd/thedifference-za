#!/usr/bin/env python3
"""Verify catalog seed SQL integrity - PRODUCTS ONLY.

Seeds may no longer carry offers or price history (seed ban,
scripts/seed_guard.py). This validator checks product uniqueness,
base-catalog collision, hero_image paths, and the hero-fix coverage.

Run:  python3 scripts/verify_seed.py
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(ROOT, "backend")

STORE_RULES = {
    "takealot": {"free_at": 650, "fee": 70},
    "amazon": {"free_at": 500, "fee": 70},
    "makro": {"free_at": None, "fee": 95},
    "incredible": {"free_at": None, "fee": 0},
    "hirschs": {"free_at": None, "fee": 150},
    "hificorp": {"free_at": 500, "fee": 75},
}

failures = []

def fail(msg):
    failures.append(msg)

def parse_products(sql):
    pat = re.compile(r"INSERT OR REPLACE INTO products \(([^)]*)\) VALUES \((.*)\);")
    out = []
    for line in sql.splitlines():
        m = pat.match(line.strip())
        if m:
            out.append(m.group(2))
    return out

def unquote(row):
    fields, buf, in_quote = [], [], False
    i = 0
    while i < len(row):
        ch = row[i]
        if in_quote:
            if ch == "'" and i + 1 < len(row) and row[i + 1] == "'":
                buf.append("'")
                i += 2
                continue
            if ch == "'":
                in_quote = False
                i += 1
                continue
            buf.append(ch)
        else:
            if ch == "'":
                in_quote = True
            elif ch == ",":
                fields.append("".join(buf).strip())
                buf = []
        i += 1
    fields.append("".join(buf).strip())
    return fields

def main():
    with open(os.path.join(BACKEND, "products_200_frontend.json")) as f:
        base = json.load(f)
    base_ids = {p["id"] for p in base}
    base_titles = {re.sub(r"\s+", " ", p["title"].lower()).strip() for p in base}

    with open(os.path.join(BACKEND, "seed_budget.sql")) as f:
        budget = f.read()
    with open(os.path.join(BACKEND, "fix_hero_images.sql")) as f:
        fixes = f.read()

    # 1. Budget seed product rows
    prod_rows = parse_products(budget)
    if len(prod_rows) != 110:
        fail(f"expected 110 product INSERTs in seed_budget.sql, got {len(prod_rows)}")
    ids = []
    for row in prod_rows:
        vals = unquote(row)
        pid, title, hero = vals[0], vals[1], vals[5]
        ids.append(pid)
        if pid in base_ids:
            fail(f"id collides with existing catalog: {pid}")
        if re.sub(r"\s+", " ", title.lower()).strip() in base_titles:
            fail(f"title collides with existing catalog: {title}")
        if not hero.startswith("images/products/"):
            fail(f"hero_image outside packshot library: {pid} -> {hero}")
        if not os.path.exists(os.path.join(ROOT, hero)):
            fail(f"hero_image missing on disk: {pid} -> {hero}")
    if len(set(ids)) != len(ids):
        fail("duplicate product ids in seed_budget.sql")

    # 2. (offers banned from seeds - validated by scripts/seed_guard.py)

    # 3. fix_hero_images.sql: every existing product corrected, paths valid
    fix_rows = re.findall(r"UPDATE products SET hero_image = '([^']+)' WHERE id = '([^']+)';", fixes)
    if len(fix_rows) != len(base):
        fail(f"expected {len(base)} UPDATEs in fix_hero_images.sql, got {len(fix_rows)}")
    fixed_ids = {pid for _, pid in fix_rows}
    if fixed_ids != base_ids:
        missing = base_ids - fixed_ids
        fail(f"fix_hero_images.sql missing {len(missing)} product ids, e.g. {sorted(missing)[:3]}")
    for hero, pid in fix_rows:
        if not os.path.exists(os.path.join(ROOT, hero)):
            fail(f"fix hero_image missing on disk: {pid} -> {hero}")

    if failures:
        for f_ in failures:
            print(f"FAIL: {f_}")
        print(f"\n{len(failures)} seed integrity check(s) failed")
        sys.exit(1)
    print("ok - seed_budget.sql: %d products (offers banned from seeds), all checks passed" % len(prod_rows))
    print("ok - fix_hero_images.sql: %d hero image corrections, all paths valid" % len(fix_rows))

if __name__ == "__main__":
    main()
