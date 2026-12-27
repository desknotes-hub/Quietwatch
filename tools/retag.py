#!/usr/bin/env python3
"""Recompute events.flags for rows written before a new kind existed.

The labels are a pure function of the lines kept on the event, so this is idempotent and safe to run
any time; it exists because the sweeper only labels what it writes from now on, and the archive from
before the price/stock/new/moved kinds would otherwise be unsearchable by those chips.

  python3 tools/retag.py [--dry]
"""
import json
import os
import sqlite3
import sys

PRODUCT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.environ.get("QW_DB") or os.path.join(PRODUCT, "platform", "data", "quietwatch.db")
sys.path.insert(0, os.path.join(PRODUCT, "platform"))
from tagging import flags_for  # noqa: E402


def main():
    con = sqlite3.connect(DB, timeout=20)
    con.row_factory = sqlite3.Row
    changed = 0
    for r in con.execute("SELECT id, added, held, flags FROM events").fetchall():
        lines = json.loads(r["added"] or "[]") + json.loads(r["held"] or "[]")
        new = json.dumps(flags_for(lines))
        if new != (r["flags"] or "{}"):
            changed += 1
            if "--dry" not in sys.argv:
                con.execute("UPDATE events SET flags = ? WHERE id = ?", (new, r["id"]))
    if "--dry" not in sys.argv:
        con.commit()
    print(f"retagged {changed} event(s)")


if __name__ == "__main__":
    main()
