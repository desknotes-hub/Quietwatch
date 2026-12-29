#!/usr/bin/env python3
"""Daily exchange rates, so two shops that quote in different currencies can be compared.

A rival's page says what it says: Tower London now quotes Danish kroner (its JSON-LD says
`"priceCurrency":"DKK"`, and 1,328 of them are about £149, not £1,328). Presenting that figure in a column
of pounds was wrong twice over - it invented an outlier no shop had, and it made an honest reading look like
a shop error (NOTES §97).

So a reading keeps the number and the currency the page gave, and this module is the only place that knows
what a pound is worth. One request a day to a free service, cached on disk; if the service is unreachable the
last known table is used, and if there is no table at all nothing is converted rather than guessed - a price
shown in the wrong currency is worse than a price with no comparison.
"""
import json
import os
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.environ.get("QW_FX_FILE") or os.path.join(HERE, "data", "fx.json")
# the suite pins its own table and turns the daily refresh off, so a rate moving overnight cannot
# turn a passing check into a failing one (found 2026-12-29: DKK 8.9285 -> 8.9477 broke two checks)
HOME = "GBP"
SYMBOL = {"GBP": "\u00a3", "DKK": "kr ", "EUR": "\u20ac", "USD": "$", "SEK": "kr ", "NOK": "kr ",
          "CHF": "CHF ", "PLN": "z\u0142 ", "AUD": "A$", "CAD": "C$"}
URL = "https://api.frankfurter.app/latest?from=%s&to=DKK,EUR,USD,SEK,NOK,CHF,PLN"


def _read():
    try:
        with open(CACHE) as f:
            d = json.load(f)
        if isinstance(d.get("rates"), dict) and d["rates"].get(HOME) == 1.0:
            return d
    except (OSError, ValueError):
        pass
    return {}


def _refresh(old):
    """Ask once, keep the old table on any failure: a sweep must never fail because a rate service did."""
    try:
        with urllib.request.urlopen(URL % HOME, timeout=10) as r:
            body = json.loads(r.read().decode("utf-8", "replace"))
        rates = {k: float(v) for k, v in (body.get("rates") or {}).items() if v}
        rates[HOME] = 1.0
        d = {"base": HOME, "as_of": body.get("date") or "", "fetched": datetime.now(timezone.utc).isoformat(
            timespec="seconds"), "source": URL % HOME, "rates": rates}
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        with open(CACHE, "w") as f:
            json.dump(d, f, indent=1)
        return d
    except Exception:
        return old


def table():
    """{"base":"GBP","rates":{"GBP":1.0,"DKK":8.93,...}} - refreshed at most once a day, offline-safe."""
    d = _read()
    if d:
        try:
            age_h = (datetime.now(timezone.utc)
                     - datetime.fromisoformat(d.get("fetched") or "")).total_seconds() / 3600
        except ValueError:
            age_h = 999
        if age_h < 24 or os.environ.get("QW_FX_OFFLINE") not in ("", None):
            return d
    return _refresh(d)


def rate(cur):
    """How many units of `cur` one pound buys, or None when that is not known."""
    cur = (cur or HOME).upper()
    if cur == HOME:
        return 1.0
    r = table().get("rates", {}).get(cur)
    try:
        return float(r) if r else None
    except (TypeError, ValueError):
        return None


def to_home(value, cur):
    """(converted or None, sentence-or-"") for a figure quoted in `cur`."""
    cur = (cur or HOME).upper()
    if value is None:
        return None, ""
    if cur == HOME:
        return float(value), ""
    r = rate(cur)
    if not r:
        return None, f"(no {cur} rate available, so this is not compared with pounds)"
    return float(value) / r, ""


def from_home(value, cur):
    """(converted or None, sentence-or-"") for a pound figure in `cur`: the alert-threshold direction."""
    cur = (cur or HOME).upper()
    if value is None:
        return None, ""
    if cur == HOME:
        return float(value), ""
    r = rate(cur)
    if not r:
        return None, f"(no {cur} rate available, so this is not compared with {cur})"
    return float(value) * r, ""


def money(value, cur, decimals=2):
    """The figure in its own currency, with the symbol the shop would use."""
    cur = (cur or HOME).upper()
    sym = SYMBOL.get(cur, cur + " ")
    try:
        return f"{sym}{float(value):,.{decimals}f}"
    except (TypeError, ValueError):
        return ""


def in_home(value, cur):
    """ "£149" for a DKK figure, or "" when no rate is known."""
    conv, _ = to_home(value, cur)
    if conv is None:
        return ""
    return money(conv, HOME)


if __name__ == "__main__":
    t = table()
    print(f"base {t.get('base')} as of {t.get('as_of')} fetched {t.get('fetched')}")
    for k, v in sorted(t.get("rates", {}).items()):
        print(f"  1 GBP = {v:>9.4f} {k}")
    print("DKK 1328 =", in_home(1328, "DKK") or "no rate")
