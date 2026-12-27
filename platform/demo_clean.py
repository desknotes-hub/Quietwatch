#!/usr/bin/env python3
"""The clean demo account: a second retail demo that is only ever seeded, never worked in.

Why: the Bramble account (demo_retail.py) is also the account sessions have been tested on, so its
history carries bot walls, a test request, garbled rows and raw navigation text. All of that is real
record and belongs on an account kept for internal testing. A prospect should be shown an account whose
rows are all demo rows, clean from the first page.

This is the same retail story with the same five competitor watches (real pages, swept for real by cron,
so the account also fills itself with genuine changes over time), seeded by the demo machinery with
`demo = 1` on every row so re-running replaces only its own rows (demo.clear).

  python3 platform/demo_clean.py            # seed, print the owner passphrase once
  python3 platform/demo_clean.py --clear    # remove the seeded rows again (the account stays)

Do not run anything as a client on this account. That is what Bramble is for.
"""
import argparse
import os
import secrets
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))

import demo_retail as R                                    # noqa: E402

D = R.D          # the demo module, with the retail constants demo_retail already set on it

SLUG = "kent-garden-demo"
NAME = "Kent Garden Centre (demo)"
OWNER = "kent-demo"
MEMBER = "kent-demo-buyer"

# Two category pages with a "From £X.XX" entry price, so /prices has something real to show. The rule
# takes the number out of that line; the same page printed "From £8.99" on the day this was written.
PRICE_WATCHES = [
    ("crocus-perennials", "https://www.crocus.co.uk/plants/_/perennials/plcid.2/", 360,
     r"From £([\d,.]+)", "the perennials entry price, tracked against our own bench price"),
    ("crocus-shrubs", "https://www.crocus.co.uk/plants/_/shrubs/plcid.1/", 360,
     r"From £([\d,.]+)", "the shrub range's starting price before the spring season"),
]


# The grid, for show: a pasted product list with two products linked to the priced Crocus watches and
# one with no watch at all, so the demo shows a real cell, a real move and an honest dash.
PRODUCTS = [
    ("KGC-101", "Perennial plants, entry price", "crocus-perennials"),
    ("KGC-102", "Shrubs, entry price", "crocus-shrubs"),
    ("KGC-110", "Peat-free multipurpose compost 40L", None),
    # two SKU-level products a rival really lists by name, so discovery has something it can find
    ("KGC-120", "Westland Farmyard Manure 50L", None),
    ("KGC-121", "Melcourt Bark Nuggets 60L", None),
    # a wider list to see how discovery fares: more real rival products across two sites, and a few
    # the rivals do not sell, so the not-found side is measured too
    ("KGC-122", "Melcourt Ornamental Bark Mulch 60L", None),
    ("KGC-123", "Westland Landscape Bark 100L", None),
    ("KGC-124", "Westland Soil Improver 50L", None),
    ("KGC-125", "Levington Multi Purpose with added JI 50L", None),
    ("KGC-126", "Koda 16 Gas Powered Pizza Oven", None),
    ("KGC-127", "Traveler Compact Gas Barbecue B75", None),
    ("KGC-128", "Acer Palmatum Beni Maiko", None),
    ("KGC-129", "Calathea Makoyana", None),
    ("KGC-130", "Camellia Japonica Lovelight", None),
    ("KGC-131", "Alcea Ficifolia", None),
    ("KGC-132", "Acer Palmatum Trompenburg", None),
    ("KGC-140", "RHS Perfect for Pollinators Seed Mix 1kg", None),
    ("KGC-141", "Burgon & Ball Sneeboer Border Spade", None),
]


def ensure_products(con, cid):
    con.execute("""CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY,
                   client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                   code TEXT, name TEXT NOT NULL, created TEXT NOT NULL,
                   demo INTEGER NOT NULL DEFAULT 0)""")
    scols = {r[1] for r in con.execute("PRAGMA table_info(sources)")}
    if "product_id" not in scols:
        con.execute("ALTER TABLE sources ADD COLUMN product_id INTEGER")
    con.execute("DELETE FROM products WHERE client_id = ? AND demo = 1", (cid,))
    t = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for code, name, sid in PRODUCTS:
        pid = con.execute("INSERT INTO products (client_id, code, name, created, demo) VALUES (?,?,?,?,1)",
                          (cid, code, name, t)).lastrowid
        if sid:
            con.execute("UPDATE sources SET product_id = ? WHERE client_id = ? AND sid = ?",
                        (pid, cid, sid))
    con.commit()


def ensure_price_watches(con, cid):
    t = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for sid, url, every, rule, note in PRICE_WATCHES:
        con.execute("""INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, note,
                       price_rule, active, created) VALUES (?,?,?,?,?,?,?,?,1,?)
                       ON CONFLICT(client_id, sid) DO UPDATE SET price_rule = excluded.price_rule,
                       url = excluded.url, interval_min = excluded.interval_min""",
                    (cid, sid, url, every, "price|from|offer|sale", "cookie|newsletter|basket",
                     note, rule, t))
    con.commit()


def ensure_client(con):
    row = con.execute("SELECT * FROM clients WHERE slug = ?", (SLUG,)).fetchone()
    if row:
        return row["id"]
    t = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cur = con.execute("""INSERT INTO clients (slug, name, contact, status, setup_usd, monthly_usd,
                         quiet_from, quiet_to, timezone, api_token, max_sources, max_alerts, created)
                         VALUES (?,?,'demo@quietwatch.example','pilot',199,25,'18:00','07:00',
                                 'Europe/London',?,25,10,?)""",
                      (SLUG, NAME, secrets.token_urlsafe(16), t))
    con.commit()
    return cur.lastrowid


def ensure_owner(con, cid):
    from seed import passphrase, hash_pw
    row = con.execute("SELECT id FROM users WHERE username = ?", (OWNER,)).fetchone()
    if row:
        return None
    pw = passphrase()
    salt, h = hash_pw(pw)
    con.execute("""INSERT INTO users (client_id, username, pw_salt, pw_hash, is_operator, role, created)
                   VALUES (?,?,?,?,0,'owner',?)""",
                (cid, OWNER, salt, h, datetime.now(timezone.utc).isoformat(timespec="seconds")))
    con.commit()
    return pw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clear", action="store_true")
    ap.add_argument("--db", default=None)
    a = ap.parse_args()
    if a.db:
        D.DB = a.db
    con = D.connect()
    D.ensure_demo_columns(con)
    cid = ensure_client(con)
    if a.clear:
        D.clear(con, cid)
        print(f"cleared the demo rows for {SLUG} (the account stays)")
        return 0
    # the retail story, pointed at this account
    D.SLUG = SLUG
    D.DEMO_NAME = NAME
    D.MEMBER = MEMBER
    # WATCHES and NOTES are already on D from demo_retail; only the requester has to change, because
    # the retail story names the Bramble account it was written for
    D.REQUESTS = [(m, SLUG, body, lvl, q, st, res)
                  for (m, _who, body, lvl, q, st, res) in R.D.REQUESTS]
    D.EVENTS = R.build_events()
    rc = D.fill(con)
    ensure_price_watches(con, cid)
    ensure_products(con, cid)
    pw = ensure_owner(con, cid)
    if pw:
        print(f"  owner account signed in as {OWNER}: {pw}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
