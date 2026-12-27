#!/usr/bin/env python3
"""How the grid behaves at the size Jonas asked about: 500 products, several rivals each.

Builds a scratch database (never the live one), seeds products, one linked watch per product per site,
and a history of price readings per watch, then times the pages that read them and counts the SQL they
issue. The query count is the interesting number: a page that issues one query per cell is fine at 40
products and hopeless at 2,000 watches.

    python3 tools/bench_grid.py                      # 500 products, 4 sites, 40 readings a watch
    python3 tools/bench_grid.py --products 100 --history 5
    python3 tools/bench_grid.py --keep               # leave the scratch database on disk to look at
"""

import argparse
import os
import random
import sqlite3
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PRODUCT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PRODUCT, "platform"))
os.environ.setdefault("QW_DB", os.path.join(tempfile.gettempdir(), "qw-bench.db"))

SITES = ["perrywood.co.uk", "thompson-morgan.com", "dobbies.com", "crocus.co.uk", "suttons.co.uk",
         "rhs.org.uk"]
WORDS1 = ["Melcourt", "Westland", "Levington", "Koda", "Acer", "Sneeboer", "Miracle-Gro", "Tomorite",
          "Vitax", "Doff", "Gardena", "Hozelock"]
WORDS2 = ["Bark Nuggets", "Farmyard Manure", "Multi Purpose Compost", "Landscape Bark", "Soil Improver",
          "Pizza Oven", "Barbecue", "Japanese Maple", "Spade", "Seed Mix", "Lawn Seed", "Rose Feed"]
SIZES = ["40L", "50L", "60L", "100L", "1kg", "2kg", "20kg", "1.2m", ""]


def build(db, products, sites, history):
    if os.path.exists(db):
        os.unlink(db)
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    con.executescript(open(os.path.join(PRODUCT, "platform", "schema.sql")).read())
    # the price history table and its index live in the code, not schema.sql, because a database can
    # predate them; created here exactly as platform/app.py creates them on the live one
    con.execute("""CREATE TABLE IF NOT EXISTS prices (id INTEGER PRIMARY KEY,
                   client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                   source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
                   at TEXT NOT NULL, value REAL NOT NULL, line TEXT)""")
    con.execute("CREATE INDEX IF NOT EXISTS prices_source ON prices(source_id, id)")
    con.execute("INSERT INTO clients (slug, name, contact, timezone, created) VALUES "
                "('bench','Bench','bench@example.test','Europe/London','2026-12-01T00:00:00+00:00')")
    con.execute("INSERT INTO clients (slug, name, contact, timezone, created) VALUES "
                "('other','Other','other@example.test','Europe/London','2026-12-01T00:00:00+00:00')")
    cid = con.execute("SELECT id FROM clients WHERE slug='bench'").fetchone()[0]
    rnd = random.Random(7)
    site_hosts = SITES[:sites]
    t0 = "2026-01-01T09:00:00+00:00"
    n_watch = 0
    for i in range(products):
        name = f"{rnd.choice(WORDS1)} {rnd.choice(WORDS2)} {rnd.choice(SIZES)}".strip()
        pid = con.execute("INSERT INTO products (client_id, code, name, created) VALUES (?,?,?,?)",
                          (cid, f"B-{i:04d}", f"{name} {i}", t0)).lastrowid
        for host in site_hosts:
            sid = f"bench-{i:04d}-{host.replace('.', '-')}"
            wid = con.execute(
                "INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, created, "
                "product_id) VALUES (?,?,?,?,?,?,?,?)",
                (cid, sid, f"https://{host}/products/{sid}", 720, "", "", t0, pid)).lastrowid
            n_watch += 1
            base = rnd.uniform(3, 120)
            rows = []
            for k in range(history):
                value = round(base * (1 + rnd.uniform(-0.06, 0.06)), 2)
                rows.append((cid, wid, f"2026-11-{1 + k % 28:02d}T09:{k % 60:02d}:00+00:00", value,
                             f"{name} £{value:.2f}"))
            con.executemany("INSERT INTO prices (client_id, source_id, at, value, line) VALUES (?,?,?,?,?)", rows)
    # one unlinked watch per site, and a second client so the isolation filter has something to exclude
    for host in site_hosts:
        con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, created) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (cid, f"bench-page-{host.replace('.', '-')}", f"https://{host}/news", 60, "", "", t0))
    other = con.execute("SELECT id FROM clients WHERE slug='other'").fetchone()[0]
    con.execute("INSERT INTO products (client_id, code, name, created) VALUES (?,?,?,?)",
                (other, "X-1", "someone else's product", t0))
    con.commit()
    n_prices = con.execute("SELECT COUNT(*) FROM prices").fetchone()[0]
    return con, cid, n_watch, n_prices


def timed(label, fn, con):
    calls = {"n": 0}

    def trace(_sql):
        calls["n"] += 1

    con.set_trace_callback(trace)
    t = time.time()
    out = fn()
    secs = time.time() - t
    con.set_trace_callback(None)
    print(f"  {label:<28} {secs * 1000:8.0f} ms   {calls['n']:6d} queries   "
          f"{len(out) if hasattr(out, '__len__') else '-'} bytes")
    return secs, calls["n"], out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--products", type=int, default=500)
    ap.add_argument("--sites", type=int, default=4)
    ap.add_argument("--history", type=int, default=40)
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--db", default=os.path.join(tempfile.gettempdir(), "qw-bench.db"))
    a = ap.parse_args()
    con, cid, n_watch, n_prices = build(a.db, a.products, a.sites, a.history)
    print(f"seeded {a.products} products, {n_watch} linked watches ({a.sites} sites), "
          f"{n_prices} price rows")
    import app  # imported after QW_DB is set
    app.ensure_schema(con)   # the same migrations the live database gets, so the columns all exist
    u = {"client_id": cid, "view_as": None, "role": "owner", "username": "bench", "csrf": "bench-token",
         "id": 1, "slug": "bench", "is_operator": False, "unseen": 0}
    print("page timings (scratch database, this machine):")
    timed("/grid", lambda: app.view_grid(con, u), con)
    timed("/grid.csv", lambda: app.view_grid_csv(con, u), con)
    timed("/prices", lambda: app.view_prices(con, u), con)
    timed("one pair's history", lambda: app.view_price_one(
        con, dict(u, role="owner"), {"sid": ["bench-0000-perrywood-co-uk"]}), con)
    timed("movers strip only", lambda: app.grid_movers(
        con, con.execute("SELECT * FROM products WHERE client_id=?", (cid,)).fetchall(),
        con.execute("SELECT * FROM sources WHERE client_id=? AND product_id IS NOT NULL",
                    (cid,)).fetchall()), con)
    if not a.keep:
        con.close()
        os.unlink(a.db)
        print(f"(scratch database {a.db} removed)")
    else:
        print(f"(scratch database kept at {a.db})")


if __name__ == "__main__":
    main()
