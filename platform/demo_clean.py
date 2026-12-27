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
    pw = ensure_owner(con, cid)
    if pw:
        print(f"  owner account signed in as {OWNER}: {pw}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
