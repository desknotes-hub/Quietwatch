#!/usr/bin/env python3
"""Accept suggested matches in bulk, through the platform's own route, as the account's owner.

Discovery finds; a person clicks "It is this" on /grid. When discovery has just proposed twenty pages at
once (the brand-browse route for a shop with no open catalogue), clicking twenty times is not review, it
is typing, so this does the same POST the button does - one per row, same slug rules, same
`sources` insert, same CSRF token - and prints what it added.

  QW_USER=shoe-demo QW_PASS=... python3 tools/accept_suggestions.py --client stride-shoe-demo --site offspring.co.uk
  ... --dry     lists what it would accept, changes nothing

Only rows in state `suggested` for that client and site, and it never touches a `confirmed` or `rejected`
row. The account must be the client's owner (or an operator): a member gets 403 from the route itself.
"""
import argparse
import http.cookiejar
import os
import re
import sqlite3
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PRODUCT = os.path.dirname(HERE)
DB = os.environ.get("QW_DB") or os.path.join(PRODUCT, "platform", "data", "quietwatch.db")
BASE = os.environ.get("QW_BASE") or "http://127.0.0.1:8099"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--client", required=True)
    ap.add_argument("--site", default=None, help="only this site, e.g. offspring.co.uk")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    user = os.environ.get("QW_USER") or ""
    pw = os.environ.get("QW_PASS") or ""
    if not user or not pw:
        print("set QW_USER and QW_PASS (an owner or operator account)")
        return 2
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row
    cl = con.execute("SELECT id FROM clients WHERE slug = ?", (a.client,)).fetchone()
    if not cl:
        print(f"no client {a.client}")
        return 2
    q = """SELECT m.id, m.site, m.url, p.name FROM matches m JOIN products p ON p.id = m.product_id
           WHERE m.client_id = ? AND m.state = 'suggested'"""
    args = [cl["id"]]
    if a.site:
        q += " AND m.site = ?"
        args.append(a.site)
    q += " ORDER BY m.site, p.name"
    rows = list(con.execute(q, args))
    if a.limit:
        rows = rows[:a.limit]
    if not rows:
        print("nothing suggested to accept")
        return 0
    print(f"{len(rows)} suggestion(s) to accept")
    for r in rows:
        print(f"  {r['name']:32} {r['site']:20} {r['url']}")
    if a.dry:
        return 0
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    try:
        op.open(BASE + "/login", urllib.parse.urlencode({"username": user, "password": pw}).encode(),
                timeout=30).read()
    except Exception as e:
        print(f"login failed: {e}")
        return 2
    html = op.open(BASE + "/grid", timeout=30).read().decode("utf-8", "replace")
    # the platform renders form fields unquoted (`name=csrf value=...`), so a quoted-only pattern found
    # nothing and the tool reported "not added" for every row (found 2026-12-30)
    m = re.search(r"""name=["']?csrf["']?\s+value=["']?([^"'\s>]+)""", html)
    if not m:
        print("no csrf token on /grid (is that account allowed to change the product list?)")
        return 2
    csrf = m.group(1)
    added = failed = 0
    for r in rows:
        body = urllib.parse.urlencode({"csrf": csrf, "id": r["id"], "action": "accept"}).encode()
        try:
            out = op.open(BASE + "/grid/match", body, timeout=60).read().decode("utf-8", "replace")
        except Exception as e:
            print(f"  failed {r['name']} ({e})")
            failed += 1
            continue
        # the accept route answers with the grid and a notice; the markup around it has changed once
        # already, so success is read from the sentence it always contains, not from a class name
        note = re.search(r"(?is)(Added [^<]{10,200})", out)
        said = re.sub(r"\s+", " ", note.group(1)).strip() if note else ""
        if "Added" in said:
            added += 1
            print(f"  added    {said[:100]}")
        else:
            failed += 1
            print(f"  not added {r['name']} ({said[:80] or 'no notice'})")
    print(f"{added} watch(es) added, {failed} not")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
