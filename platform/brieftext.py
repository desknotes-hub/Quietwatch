#!/usr/bin/env python3
"""One plain sentence per change, shared by the live Brief page and the written morning brief.

The brief used to print the first raw diff line of a change as its headline, which on a shop page is a
fragment: "black", "628,00 kr", "1,330.00 kr and 7 more new lines". A person reading the morning brief
wants the sentence underneath those fragments: which product, on which shop, and what happened to it —
the price it was and the price it is, or what left the page and what arrived.

Nothing here touches HTML: the callers escape it. `what_changed` returns (kind, sentence) where kind is
one of price | gone | new | changed, so a caller can label or group on it.
"""
import json
import re
from datetime import datetime


def _dt(s):
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None


def price_at(con, source_id, when, window_s=900):
    """(reading, the one before it) when a price was recorded for this change, else (None, None).

    The sweeper writes a price row in the same sweep as the event when the figure moved, so the times
    match to the second; a 15-minute window is slack for a slow sweep, not a guess.
    """
    t = _dt(when)
    if source_id is None or t is None:
        return None, None
    try:
        rows = con.execute('SELECT at, value, currency, line, "until" FROM prices WHERE source_id = ? '
                           'ORDER BY id DESC LIMIT 6', (source_id,)).fetchall()
    except Exception:
        return None, None
    for i, row in enumerate(rows):
        d = _dt(row["at"])
        if d is None:
            continue
        if abs((d - t).total_seconds()) <= window_s:
            return row, (rows[i + 1] if i + 1 < len(rows) else None)
    return None, None


def _money(value, cur):
    cur = (cur or "GBP").upper()
    return {"GBP": "\u00a3", "DKK": "kr ", "EUR": "\u20ac", "USD": "$", "SEK": "kr ", "NOK": "kr ",
            "CHF": "CHF ", "PLN": "z\u0142 "}.get(cur, cur + " ") + f"{value:,.2f}"


def _short_date(iso):
    try:
        d = datetime.fromisoformat(iso)
        return f"{d.day} {d.strftime('%b')}"
    except Exception:
        return ""


def what_changed(con, r, product_name=None):
    """(kind, sentence): what actually happened, in words a shop owner reads without decoding."""
    cur, prev = price_at(con, r["source_id"], r["detected_at"]) if "source_id" in r.keys() else (None, None)
    if cur is not None:
        s = "now " + _money(cur["value"], cur["currency"] if "currency" in cur.keys() else None)
        if prev is not None and prev["value"]:
            pct = 100 * (cur["value"] / prev["value"] - 1)
            s += (f", was {_money(prev['value'], prev['currency'] if 'currency' in prev.keys() else None)}"
                  f" ({pct:+.1f}%)")
        else:
            s += " (the first reading)"
        try:
            until = cur["until"]
        except (KeyError, IndexError):
            until = None
        if until:
            s += f", the page says until {_short_date(until)}"
        return "price", s
    added = json.loads(r["added"] or "[]")
    removed = json.loads(r["removed"] or "[]")
    # repeated fragments are one change: a price row repeated six times in a variant list is not six things
    if removed and not added:
        return "gone", "no longer on the page: " + _clip(removed[0])
    if added and not removed:
        return "new", "new on the page: " + _clip(added[0])
    if added and removed:
        return "changed", f"out: {_clip(removed[0])} \u00b7 in: {_clip(added[0])}"
    why = (r["why"] or "").strip()
    return "changed", why[:120] if why else "the page changed"


def _clip(line, n=90):
    line = re.sub(r"\s+", " ", line or "").strip()
    return line if len(line) <= n else line[:n - 1].rstrip() + "\u2026"
