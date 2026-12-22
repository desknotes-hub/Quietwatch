#!/usr/bin/env python3
"""Create the platform database and the accounts that go in it.

What this does, and why it works this way:
  * the client directories keep being the truth. clients/<slug>/config.json is what a human edits and what
    tools/clients.py validates, so seeding reads those files instead of asking anyone to type SQL. A new
    client is a directory, then this script, then they have a login.
  * passwords are printed once and never stored in the clear. Rerunning does not reset an existing account,
    because silently changing a live client's passphrase is how you lose a client. --reset-user does it on
    purpose, for one named user.
  * an operator account has client_id NULL. Every client-facing query is filtered by client_id on the
    server, so "operator sees everything" is a deliberate branch, not an accident of a missing WHERE.

Usage:
  python3 platform/seed.py                 # create/refresh from clients/*/config.json, print new logins
  python3 platform/seed.py --demo          # also insert a few sample events so the pages have something
  python3 platform/seed.py --reset-user X  # print a fresh passphrase for one account
"""
import argparse
import json
import os
import secrets
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCHEMA = os.path.join(HERE, "schema.sql")
DB = os.environ.get("QW_DB") or os.path.join(HERE, "data", "quietwatch.db")
CLIENTS = os.path.join(ROOT, "clients")

OPERATOR = "admin"

# short, unambiguous words: a passphrase someone can read off a screen and type on a phone
WORDS = ("amber anchor arbor basalt beacon birch bramble cedar cider clover cobalt comet copper coral "
         "cotton crane delta ember falcon fennel fern flint garnet gecko glacier granite harbor hazel "
         "heron hickory indigo ivory juniper kestrel lantern larch lilac linen maple marble meadow "
         "mesa mica moss nectar nickel oak onyx orchard osprey pebble pine plum quartz quill raven "
         "reed ridge rowan saffron sage slate sorrel spruce summit tamarind thicket thistle thorn "
         "timber topaz tulip umber velvet vetch walnut willow").split()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def hash_pw(pw, salt=None):
    import hashlib
    salt = salt or secrets.token_hex(16)
    h = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32)
    return salt, h.hex()


def passphrase():
    return "-".join(secrets.choice(WORDS) for _ in range(4)) + str(secrets.randbelow(90) + 10)


def connect():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def check_db(path):
    """One line, non-zero on trouble, for the audit: does the database exist and can a client log in?"""
    if not os.path.exists(path):
        print(f"FAIL no database at {path}")
        return 1
    try:
        con = sqlite3.connect(path, timeout=10)
        con.row_factory = sqlite3.Row
        tables = {r["name"] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        need = {"clients", "users", "sessions", "sources", "events", "requests", "client_notes"}
        missing = need - tables
        if missing:
            print(f"FAIL missing tables: {', '.join(sorted(missing))}")
            return 1
        clients = con.execute("SELECT COUNT(*) n FROM clients").fetchone()["n"]
        ops = con.execute("SELECT COUNT(*) n FROM users WHERE is_operator = 1").fetchone()["n"]
        orphans = con.execute("SELECT COUNT(*) n FROM users u WHERE u.client_id IS NOT NULL "
                              "AND NOT EXISTS (SELECT 1 FROM clients c WHERE c.id = u.client_id)"
                              ).fetchone()["n"]
        nologin = con.execute("SELECT COUNT(*) n FROM clients c WHERE NOT EXISTS "
                              "(SELECT 1 FROM users u WHERE u.client_id = c.id)").fetchone()["n"]
        con.close()
        if ops < 1:
            print("FAIL no operator account: nobody can reach /admin")
            return 1
        if orphans:
            print(f"FAIL {orphans} users point at a client that does not exist")
            return 1
        print(f"ok db {clients} clients, {ops} operator, {nologin} client(s) with no login")
        return 0 if nologin == 0 else 1
    except Exception as e:
        print(f"FAIL {path}: {e.__class__.__name__}: {e}")
        return 1


def apply_schema(con):
    with open(SCHEMA) as f:
        con.executescript(f.read())
    con.commit()


def client_configs():
    out = []
    if not os.path.isdir(CLIENTS):
        return out
    for slug in sorted(os.listdir(CLIENTS)):
        if slug.startswith("_"):
            continue
        p = os.path.join(CLIENTS, slug, "config.json")
        if not os.path.exists(p):
            continue
        try:
            with open(p) as f:
                cfg = json.load(f)
        except Exception as e:
            print(f"skip {slug}: config.json does not parse ({e})", file=sys.stderr)
            continue
        out.append((slug, cfg))
    return out


def upsert_client(con, slug, cfg):
    plan = cfg.get("plan") or {}
    lim = cfg.get("limits") or {}
    quiet = cfg.get("quiet_hours") or {}
    feed = ((cfg.get("delivery") or {}).get("json_feed") or {})
    row = con.execute("SELECT * FROM clients WHERE slug = ?", (slug,)).fetchone()
    token = (feed.get("token") if feed.get("enabled") else None)
    if row:
        con.execute("""UPDATE clients SET name=?, contact=?, status=?, setup_usd=?, monthly_usd=?,
                       quiet_from=?, quiet_to=?, timezone=?, max_sources=?, max_alerts=?
                       WHERE slug=?""",
                    (cfg.get("name") or slug, cfg.get("contact") or "", plan.get("status") or "pilot",
                     float(plan.get("setup_usd") or 0), float(plan.get("monthly_usd") or 0),
                     quiet.get("from") or "18:00", quiet.get("to") or "07:00",
                     quiet.get("timezone") or "Europe/Copenhagen",
                     int(lim.get("max_sources") or 25), int(lim.get("max_alerts_per_day") or 10), slug))
        cid = row["id"]
        if token and not row["api_token"]:
            con.execute("UPDATE clients SET api_token=? WHERE id=?", (token, cid))
    else:
        cur = con.execute("""INSERT INTO clients (slug, name, contact, status, setup_usd, monthly_usd,
                             quiet_from, quiet_to, timezone, api_token, max_sources, max_alerts, created)
                             VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (slug, cfg.get("name") or slug, cfg.get("contact") or "",
                           plan.get("status") or "pilot", float(plan.get("setup_usd") or 0),
                           float(plan.get("monthly_usd") or 0), quiet.get("from") or "18:00",
                           quiet.get("to") or "07:00", quiet.get("timezone") or "Europe/Copenhagen",
                           token, int(lim.get("max_sources") or 25),
                           int(lim.get("max_alerts_per_day") or 10), now()))
        cid = cur.lastrowid
    # an older database restored from a backup predates these columns and CREATE TABLE IF NOT EXISTS will
    # not add them; seeding a client then fails on a column nobody remembers adding
    scols = {r[1] for r in con.execute("PRAGMA table_info(sources)")}
    for col, decl in (("kind", "TEXT NOT NULL DEFAULT 'html'"), ("last_lines", "TEXT"), ("etag", "TEXT"),
                      ("last_attempt", "TEXT"), ("last_error", "TEXT"), ("error_kind", "TEXT"),
                      ("error_count", "INTEGER NOT NULL DEFAULT 0"), ("paused_until", "TEXT")):
        if col not in scols:
            con.execute(f"ALTER TABLE sources ADD COLUMN {col} {decl}")
    con.commit()
    for w in cfg.get("watch") or []:
        sid = w.get("id") or w.get("sid")
        if not sid or not w.get("url"):
            continue
        con.execute("""INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, note,
                       kind, active, created) VALUES (?,?,?,?,?,?,?,?,1,?)
                       ON CONFLICT(client_id, sid) DO UPDATE SET url=excluded.url,
                       interval_min=excluded.interval_min, keep_rule=excluded.keep_rule,
                       drop_rule=excluded.drop_rule, note=excluded.note, kind=excluded.kind""",
                    (cid, sid, w["url"], int(w.get("interval_min") or 60), w.get("keep") or "",
                     w.get("drop") or "", w.get("note") or "", w.get("kind") or "html", now()))
    con.commit()
    return cid


def ensure_user(con, username, client_id, is_operator, out):
    row = con.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if row:
        return row["id"], False
    pw = passphrase()
    salt, h = hash_pw(pw)
    cur = con.execute("""INSERT INTO users (client_id, username, pw_salt, pw_hash, is_operator, role, created)
                         VALUES (?,?,?,?,?,?,?)""",
                      (client_id, username, salt, h, 1 if is_operator else 0,
                       "operator" if is_operator else "owner", now()))
    con.commit()
    out.append((username, "operator" if is_operator else "client", pw))
    return cur.lastrowid, True


def reset_user(con, username, out):
    row = con.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if not row:
        print(f"no such user: {username}", file=sys.stderr)
        return False
    pw = passphrase()
    salt, h = hash_pw(pw)
    con.execute("UPDATE users SET pw_salt=?, pw_hash=? WHERE id=?", (salt, h, row["id"]))
    con.execute("DELETE FROM sessions WHERE user_id=?", (row["id"],))   # a reset also ends open sessions
    con.commit()
    out.append((username, "reset", pw))
    return True


def demo_events(con):
    """A handful of records so the pages are not empty on a first look. Marked with why=demo."""
    for slug in ("phantom-accountant",):
        c = con.execute("SELECT id FROM clients WHERE slug=?", (slug,)).fetchone()
        if not c:
            continue
        have = con.execute("SELECT COUNT(*) n FROM events WHERE client_id=?", (c["id"],)).fetchone()["n"]
        if have:
            print(f"demo: {slug} already has {have} events, not touching them")
            continue
        srcs = con.execute("SELECT id, sid FROM sources WHERE client_id=? ORDER BY sid", (c["id"],)).fetchall()
        if not srcs:
            continue
        base = datetime.now(timezone.utc)
        samples = [
            (srcs[0]["id"], 40, ["Future of company reporting: consultation opened"],
             ["cookie banner"], ["Older consultation closed"], 1, "demo row"),
            (srcs[1]["id"], 200, ["Confirmation statement made on 2026-12-20"],
             [], ["Accounts for period ending 2025-12-31"], 1, "demo row"),
            ((srcs[2]["id"] if len(srcs) > 2 else srcs[0]["id"]), 900,
             ["HMRC publishes revised guidance index"], ["accept all cookies"],
             ["Two items about farming subsidies"], 0, "demo row: held by the drop rule"),
        ]
        for sid, mins, added, held, removed, sent, why in samples:
            con.execute("""INSERT INTO events (client_id, source_id, detected_at, url, added, removed, held,
                           sent, why) VALUES (?,?,?,?,?,?,?,?,?)""",
                        (c["id"], sid, (base - timedelta(minutes=mins)).isoformat(timespec="seconds"),
                         con.execute("SELECT url FROM sources WHERE id=?", (sid,)).fetchone()["url"],
                         json.dumps(added), json.dumps(removed), json.dumps(held), sent, why))
        con.execute("INSERT INTO requests (client_id, asked_at, asked_by, body, level, quote_usd, status) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (c["id"], now(), seed_user_name(con, c["id"]),
                     "Can you also tell me when the filing history shows a change of accounting reference date?",
                     "L1", 0, "quoted"))
        con.commit()
        print(f"demo: inserted 3 events and 1 request for {slug}")


def seed_user_name(con, client_id):
    r = con.execute("SELECT username FROM users WHERE client_id=? LIMIT 1", (client_id,)).fetchone()
    return r["username"] if r else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=None)
    ap.add_argument("--demo", action="store_true", help="insert sample events so the pages are not empty")
    ap.add_argument("--reset-user", metavar="USERNAME", action="append", default=[],
                    help="print a fresh passphrase for one account (ends its sessions)")
    ap.add_argument("--operator", default=OPERATOR)
    ap.add_argument("--rename-user", nargs=2, metavar=("OLD", "NEW"), action="append", default=[],
                    help="rename an account, keeping its password and its sessions")
    ap.add_argument("--check", action="store_true",
                    help="verify the database exists and is consistent; exit 1 if not (used by the audit)")
    a = ap.parse_args()

    global DB
    DB = a.db or DB
    if a.check:
        return check_db(DB)
    con = connect()
    apply_schema(con)

    created = []
    for old, new in a.rename_user:
        row = con.execute("SELECT id FROM users WHERE username = ?", (old,)).fetchone()
        if not row:
            print(f"no such user: {old}", file=sys.stderr)
            continue
        if con.execute("SELECT 1 FROM users WHERE username = ?", (new,)).fetchone():
            print(f"rename refused: {new} already exists", file=sys.stderr)
            continue
        con.execute("UPDATE users SET username = ? WHERE id = ?", (new, row["id"]))
        con.commit()
        print(f"renamed {old} -> {new}")
        if old == a.operator:
            a.operator = new
    op_id, is_new = ensure_user(con, a.operator, None, True, created)
    for slug, cfg in client_configs():
        cid = upsert_client(con, slug, cfg)
        ensure_user(con, slug, cid, False, created)
        # a feed token per client, so the JSON path works on day one; docs page shows it
        if not con.execute("SELECT api_token FROM clients WHERE id=?", (cid,)).fetchone()["api_token"]:
            con.execute("UPDATE clients SET api_token=? WHERE id=?", (secrets.token_urlsafe(24), cid))
    con.commit()

    for name in a.reset_user:
        reset_user(con, name, created)

    if a.demo:
        demo_events(con)

    print(f"database: {DB}")
    print(f"clients:  {con.execute('SELECT COUNT(*) n FROM clients').fetchone()['n']}"
          f"  users: {con.execute('SELECT COUNT(*) n FROM users').fetchone()['n']}"
          f"  sources: {con.execute('SELECT COUNT(*) n FROM sources').fetchone()['n']}"
          f"  events: {con.execute('SELECT COUNT(*) n FROM events').fetchone()['n']}")
    if created:
        print("\nnew credentials, shown once. Put them somewhere real:")
        w = max(len(u) for u, _, _ in created)
        for user, kind, pw in created:
            print(f"  {user.ljust(w)}  {kind.ljust(8)}  {pw}")
        print("\n  (these are not stored anywhere; rerunning this script will not show them again)")
    else:
        print("\nno new accounts. Rerun with --reset-user <name> to issue a fresh passphrase.")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
