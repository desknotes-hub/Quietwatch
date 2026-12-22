#!/usr/bin/env python3
"""Fill in the link map for changes recorded before we started keeping one.

A change is written once, at the moment the page moved. The anchor that led to the changed line only
exists on the page, so for older rows the only honest way to recover it is to fetch the page again and
match the label to the anchor text. That is what this does: one fetch per watch, not per change, and
whatever it cannot match stays plain text.

    python3 tools/backfill_links.py [--db PATH] [--dry-run]
"""
import argparse
import json
import os
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from sweep_clients import HOST_SPACING_S, fetch, links_for   # noqa: E402

DB = os.environ.get("QW_DB") or os.path.join(os.path.dirname(HERE), "platform", "data", "quietwatch.db")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=None)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    db = a.db or DB
    if not os.path.exists(db):
        print(f"no database at {db}", file=sys.stderr)
        return 1

    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    rows = con.execute("""SELECT e.id, e.added, e.links, COALESCE(s.url, e.url) AS url
                          FROM events e LEFT JOIN sources s ON s.id = e.source_id
                          ORDER BY e.id""").fetchall()

    todo = [r for r in rows if (r["links"] or "{}") in ("{}", "") and json.loads(r["added"] or "[]")]
    if not todo:
        print(f"{len(rows)} changes already carry their links")
        return 0

    pages = {}
    last_host = {}
    filled = total = 0
    for r in todo:
        url = r["url"]
        if not url:
            continue
        if url not in pages:
            host = url.split("/")[2] if "://" in url else url
            wait = last_host.get(host, 0) + HOST_SPACING_S - time.time()
            if wait > 0:
                time.sleep(wait)
            try:
                pages[url] = fetch(url)[1]
            except Exception as e:                       # a dead page is not a reason to stop
                print(f"  {url}: {e}")
                pages[url] = {}
            last_host[host] = time.time()
        found = links_for(json.loads(r["added"]), pages[url])
        total += 1
        if found:
            filled += 1
            if not a.dry_run:
                con.execute("UPDATE events SET links = ? WHERE id = ?", (json.dumps(found), r["id"]))
    if not a.dry_run:
        con.commit()
    print(f"{filled} of {total} changes now have a link on at least one changed line"
          + (" (dry run, nothing written)" if a.dry_run else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
