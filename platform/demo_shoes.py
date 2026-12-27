#!/usr/bin/env python3
"""A second demo account: a shoe retailer, for stress rather than for show.

Why a second one: the garden-centre demo is small (27 products, four rivals that mostly publish a
catalogue). A shoe shop is the opposite - thirty models, a dozen big retailers, every product with a
size run, and most of the big sites behind a bot wall or an app-driven catalogue. That is where the
subscription has to hold up, so it gets its own account and its own data.

Every row is seeded with `demo = 1`, so re-running replaces only its own rows and never touches a
client's real record.

  python3 platform/demo_shoes.py            # seed; prints the owner passphrase once
  python3 platform/demo_shoes.py --clear    # remove the seeded products/watches again (account stays)
  python3 platform/demo_shoes.py --pass      # print a fresh passphrase for the owner account

Do not run a real client's work on this account: it is a test bench.
"""
import argparse
import os
import secrets
import sqlite3
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))

DB = os.environ.get("QW_DB") or os.path.join(HERE, "data", "quietwatch.db")
SLUG = "stride-shoe-demo"
NAME = "Stride & Sole (demo)"
OWNER = "shoe-demo"
MEMBER = "shoe-demo-buyer"

# Real models, named the way a shop would name them: the model, not the size. Size is a variant, and a
# page that lists fourteen sizes is the interesting case (what does the scraper read, and does it say
# which size it read?).
PRODUCTS = [
    ("SH-101", "Nike Air Force 1 '07 White"),
    ("SH-102", "Nike Air Max 90"),
    ("SH-103", "Nike Dunk Low Retro White Black"),
    ("SH-104", "Nike Air Zoom Pegasus 41"),
    ("SH-110", "Adidas Samba OG"),
    ("SH-111", "Adidas Gazelle Indoor"),
    ("SH-112", "Adidas Ultraboost 5"),
    ("SH-113", "Adidas Stan Smith"),
    ("SH-120", "New Balance 530"),
    ("SH-121", "New Balance 574"),
    ("SH-122", "New Balance 9060"),
    ("SH-123", "New Balance Fresh Foam 1080v13"),
    ("SH-130", "Converse Chuck Taylor All Star High Top"),
    ("SH-131", "Converse Run Star Hike"),
    ("SH-140", "Vans Old Skool"),
    ("SH-141", "Vans Knu Skool"),
    ("SH-150", "Dr Martens 1460 Smooth"),
    ("SH-151", "Dr Martens Jadon Boot"),
    ("SH-160", "Clarks Desert Boot"),
    ("SH-161", "Clarks Wallabee"),
    ("SH-170", "ASICS Gel-Kayano 14"),
    ("SH-171", "ASICS Gel-Nimbus 26"),
    ("SH-180", "Hoka Clifton 9"),
    ("SH-181", "Hoka Bondi 8"),
    ("SH-190", "On Cloud 5"),
    ("SH-191", "On Cloudmonster"),
    ("SH-200", "Salomon XT-6"),
    ("SH-201", "Salomon Speedcross 6"),
    ("SH-210", "Brooks Ghost 16"),
    ("SH-220", "Puma Suede Classic"),
]

# The rivals worth measuring first: the ones a shoe buyer would actually compare. No watches are seeded
# for them - discovery suggests a page per product per site, and a person accepts what is right.
RIVALS = [
    "https://www.jdsports.co.uk", "https://www.schuh.co.uk", "https://www.footasylum.com",
    "https://www.size.co.uk", "https://www.office.co.uk", "https://www.clarks.co.uk",
    "https://www.drmartens.com", "https://www.sportsdirect.com", "https://www.vans.co.uk",
    "https://www.newbalance.co.uk", "https://www.asos.com", "https://www.very.co.uk",
    "https://www.mandmdirect.com", "https://www.zalando.co.uk",
]


def connect():
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def ensure_schema(con):
    import app
    app.ensure_schema(con)
    cols = {r[1] for r in con.execute("PRAGMA table_info(products)")}
    if "demo" not in cols:
        con.execute("ALTER TABLE products ADD COLUMN demo INTEGER NOT NULL DEFAULT 0")
    cols = {r[1] for r in con.execute("PRAGMA table_info(sources)")}
    if "demo" not in cols:
        con.execute("ALTER TABLE sources ADD COLUMN demo INTEGER NOT NULL DEFAULT 0")
    con.commit()


def ensure_client(con):
    row = con.execute("SELECT * FROM clients WHERE slug = ?", (SLUG,)).fetchone()
    if row:
        return row["id"]
    t = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cur = con.execute("""INSERT INTO clients (slug, name, contact, status, setup_usd, monthly_usd,
                         quiet_from, quiet_to, timezone, api_token, max_sources, max_alerts, created)
                         VALUES (?,?,'demo@quietwatch.example','pilot',199,25,'18:00','07:00',
                                 'Europe/London',?,500,50,?)""",
                      (SLUG, NAME, secrets.token_urlsafe(16), t))
    con.commit()
    return cur.lastrowid


def ensure_users(con, cid):
    from seed import passphrase, hash_pw
    out = {}
    for username, role in ((OWNER, "owner"), (MEMBER, "member")):
        if con.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            continue
        pw = passphrase()
        salt, h = hash_pw(pw)
        con.execute("""INSERT INTO users (client_id, username, pw_salt, pw_hash, is_operator, role, created)
                       VALUES (?,?,?,?,0,?,?)""",
                    (cid, username, salt, h, role,
                     datetime.now(timezone.utc).isoformat(timespec="seconds")))
        out[username] = pw
    con.commit()
    return out


def ensure_products(con, cid):
    """The product list, replaced wholesale on every run so the seed stays the source of truth."""
    con.execute("DELETE FROM products WHERE client_id = ? AND demo = 1", (cid,))
    t = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for code, name in PRODUCTS:
        row = con.execute("SELECT id FROM products WHERE client_id = ? AND name = ?", (cid, name)).fetchone()
        if row:
            con.execute("UPDATE products SET code = ?, demo = 1 WHERE id = ?", (code, row["id"]))
        else:
            con.execute("INSERT INTO products (client_id, code, name, created, demo) VALUES (?,?,?,?,1)",
                        (cid, code, name, t))
    con.commit()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clear", action="store_true")
    ap.add_argument("--pass", dest="newpass", action="store_true", help="print a fresh owner passphrase")
    ap.add_argument("--db", default=None)
    a = ap.parse_args()
    global DB
    if a.db:
        DB = a.db
    con = connect()
    ensure_schema(con)
    cid = ensure_client(con)
    if a.clear:
        con.execute("DELETE FROM products WHERE client_id = ? AND demo = 1", (cid,))
        con.execute("DELETE FROM sources WHERE client_id = ? AND demo = 1", (cid,))
        con.commit()
        print(f"cleared the seeded rows for {SLUG} (the account stays)")
        return 0
    if a.newpass:
        from seed import passphrase, hash_pw
        pw = passphrase()
        salt, h = hash_pw(pw)
        con.execute("UPDATE users SET pw_salt = ?, pw_hash = ? WHERE username = ?", (salt, h, OWNER))
        con.commit()
        print(f"  {OWNER}: {pw}")
        return 0
    ensure_products(con, cid)
    made = ensure_users(con, cid)
    for username, pw in made.items():
        print(f"  signed in as {username}: {pw}")
    print(f"seeded {len(PRODUCTS)} products on {SLUG} (client id {cid})")
    print("rivals to measure:")
    for r in RIVALS:
        print(f"  python3 tools/discover.py --client {SLUG} --site {r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
