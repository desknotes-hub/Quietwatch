#!/usr/bin/env python3
"""One plain sentence per change, shared by the live Brief page and the written morning brief.

The brief used to print the first raw diff line of a change as its headline, which on a shop page is a
fragment: "black", "628,00 kr", "1,330.00 kr and 7 more new lines". A person reading the morning brief
wants the sentence underneath those fragments: which product, on which shop, and what happened to it —
the price it was and the price it is, or what left the page and what arrived.

Nothing here touches HTML: the callers escape it. `what_changed` returns (kind, sentence) where kind is
one of price | gone | new | changed | noise, so a caller can label, group or drop on it.
"""
import json
import re
import urllib.parse
from datetime import datetime


# A line that every page on the same shop says is the shop's furniture, never news about one product.
# Jonas, 2027-01-01: the changes page read "Store Locator My Account @OffspringHQ / Currency / Store
# Locator My Account £ GBP @OffspringHQ" as three separate changes. Those lines are on all twelve offspring
# pages, so they are chrome. Detected, not listed: a line that appears in at least CHROME_SHARE of the other
# watches on that host (and at least three of them) is furniture, whatever the shop is.
CHROME_SHARE = 0.4
CHROME_MIN_WATCHES = 3
CHROME_MIN_LINES = 20
_CHROME_CACHE = {}


def chrome_lines(con, r, exclude_self=True):
    """The lines this shop puts on every page: page chrome, not a change to this product."""
    url = r["url"] if "url" in r.keys() else ""
    host = urllib.parse.urlsplit(url or "").netloc.lower()
    key = (r["client_id"] if "client_id" in r.keys() else None, host)
    if key in _CHROME_CACHE:
        return _CHROME_CACHE[key]
    counts = {}
    n = 0
    try:
        others = con.execute("SELECT id, url, last_lines FROM sources WHERE client_id = ?",
                             (key[0],)).fetchall()
    except Exception:
        others = []
    for o in others:
        if exclude_self and "id" in r.keys() and o["id"] == r["id"]:
            continue
        if urllib.parse.urlsplit(o["url"] or "").netloc.lower() != host:
            continue
        try:
            ls = json.loads(o["last_lines"] or "[]")
        except Exception:
            continue
        if len(ls) < CHROME_MIN_LINES:
            continue
        n += 1
        for line in set(ls):
            counts[line] = counts.get(line, 0) + 1
    chrome = set()
    if n >= CHROME_MIN_WATCHES:
        need = max(CHROME_MIN_WATCHES, int(CHROME_SHARE * n + 0.999))
        chrome = {line for line, c in counts.items() if c >= need}
    _CHROME_CACHE[key] = chrome
    return chrome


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
    """The figure in pounds. A page that quoted another currency is converted; the reading keeps its own."""
    cur = (cur or "GBP").upper()
    if cur != "GBP":
        try:
            import fx as _fx                       # platform/ is on the path wherever this is imported
            conv, _note = _fx.to_home(value, cur)
            if conv is not None:
                return "\u00a3" + f"{conv:,.2f}"
        except Exception:
            pass
        return f"{value:,.2f}"
    return "\u00a3" + f"{value:,.2f}"


def _short_date(iso):
    try:
        d = datetime.fromisoformat(iso)
        return f"{d.day} {d.strftime('%b')}"
    except Exception:
        return ""


_DIGITS = re.compile(r"\d+")


def one_unit_apart(a, b):
    """True when two lines differ only in figures and those figures are a rounding apart.

    The skeleton (every run of digits replaced by "#") has to be identical, so a line that gained or lost a
    word is never swallowed. Then each figure is compared as an integer: 629 vs 628 is one unit, and two
    units (1.781 vs 1.779, the "was" price of a line that moved by one) are allowed only when they are under
    half a percent of the figure, so a cheap product moving by two pounds is still a change. A different
    number of figures is a different line."""
    if a == b:
        return False
    if _DIGITS.sub("#", a) != _DIGITS.sub("#", b):
        return False
    left = [int(x) for x in _DIGITS.findall(a)]
    right = [int(x) for x in _DIGITS.findall(b)]
    if len(left) != len(right) or not left:
        return False
    if not any(x != y for x, y in zip(left, right)):
        return False
    for x, y in zip(left, right):
        d = abs(x - y)
        if d == 0:
            continue
        if d > 2:
            return False
        if d > 1 and d / max(x, y, 1) > 0.005:
            return False
    return True


def drop_noise(added, removed):
    """(added, removed, how many pairs were one-unit differences)."""
    added, removed, pairs = list(added), list(removed), 0
    for gone in list(removed):
        for came in added:
            if one_unit_apart(gone, came):
                removed.remove(gone)
                added.remove(came)
                pairs += 1
                break
    return added, removed, pairs


def trivial_move(now_value, was_value):
    """True when a price "move" is one unit of the page's own currency: 629,00 kr -> 628,00 kr.

    Jonas: "plus minus 1 kroner is likely just an artifact". It is: the sweep reads a re-rendered page, not
    a different price. The reading stays in the history (it is what the page said) but it is not a change
    anybody should read, and the sweeper now drops such a pair before it becomes an event at all
    (NOTES §112). This is the second gate, for events recorded before that rule existed."""
    try:
        a, b = float(now_value), float(was_value)
    except (TypeError, ValueError):
        return False
    return abs(a - b) <= 1.0 + 1e-9


def _price_sentence(cur, prev):
    """The sentence for a price move that is a real move, with the currency the page quoted in."""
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
    return s


def what_changed(con, r, product_name=None):
    """(kind, sentence): what actually happened, in words a shop owner reads without decoding.

    kind can also be "noise": a one-unit price difference, which the caller should drop rather than show."""
    cur, prev = price_at(con, r["source_id"], r["detected_at"]) if "source_id" in r.keys() else (None, None)
    # a reading one unit away from the last one is a re-render, not a price: the sweeper drops such a pair
    # before it becomes an event (NOTES §112), and this is the second gate for events already recorded
    one_unit = bool(cur is not None and prev is not None and prev["value"]
                    and trivial_move(cur["value"], prev["value"]))
    if cur is not None and not one_unit:
        return "price", _price_sentence(cur, prev)
    added = json.loads(r["added"] or "[]")
    removed = json.loads(r["removed"] or "[]")
    if "client_id" in r.keys():
        # a line the shop puts on every page is not what happened to this product: quotes the sentence only
        # the lines that are this page's own (NOTES §119)
        ch = chrome_lines(con, r)
        if ch:
            added = [l for l in added if l not in ch]
            removed = [l for l in removed if l not in ch]
            if not added and not removed:
                return "noise", ""
    if added and removed:
        left, right, pairs = drop_noise(added, removed)
        if pairs and not left and not right:
            # every line that differed differed by a rounding: "1.781,00 kr" for "1.780,00 kr", not a change
            return "noise", ""
        if pairs:
            added, removed = left, right
    added = json.loads(r["added"] or "[]")
    removed = json.loads(r["removed"] or "[]")
    # repeated fragments are one change: a price row repeated six times in a variant list is not six things
    if removed and not added:
        return "gone", "no longer on the page: " + _clip(removed[0])
    if added and not removed:
        return "new", "new on the page: " + _clip(added[0])
    if added and removed:
        return "changed", f"out: {_clip(removed[0])} \u00b7 in: {_clip(added[0])}"
    if one_unit:
        return "noise", ""
    why = (r["why"] or "").strip()
    return "changed", why[:120] if why else "the page changed"


def _clip(line, n=90):
    line = re.sub(r"\s+", " ", line or "").strip()
    return line if len(line) <= n else line[:n - 1].rstrip() + "\u2026"
