#!/usr/bin/env python3
"""A second demo, this one for a retailer.

Bramble Garden Centre is a fictional garden centre in Kent. It does not care about HMRC: it cares what
Squires, Bents, Perrywood and the rest are advertising this week, because a competitor's offer that nobody
noticed is a weekend of lost margin. The watches are the front page of five competitors, which is exactly
what a retailer would ask for first.

The point of a second demo is the sales conversation: the accountant demo answers "will this find a change
I would have missed", this one answers "does this understand my trade". The changed lines are taken from
the competitor pages as they stand right now, so the links on them go where a shopkeeper would want to go.

Usage:  python3 platform/demo_retail.py [--clear] [--db PATH]
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))

import demo as D                                        # noqa: E402

D.SLUG = "bramble-garden-centre"
D.DEMO_NAME = "Bramble Garden Centre (kent) (demo)"
D.MEMBER = "shop-floor-bramble"

D.WATCHES = [
    ("squires-offers", "https://www.squiresgardencentres.co.uk/", 120, "offer|sale|price|event|caf",
     "cookie|newsletter|sign in|basket|delivery", "nearest competitor, 3 miles: offers move on Thursdays"),
    ("bents-offers", "https://www.bents.co.uk/", 180, "offer|sale|price|event|restaurant",
     "cookie|newsletter|sign in|basket", "the one that discounts hardest before bank holidays"),
    ("perrywood-offers", "https://www.perrywood.co.uk/", 240, "offer|sale|price|event|cafe",
     "cookie|newsletter|basket|account", "watch the Christmas and spring ranges specifically"),
    ("british-garden-centres", "https://www.britishgardencentres.com/", 360, "offer|sale|price|new",
     "cookie|newsletter|sign in|vacanc", "the buying group: what the group promotes lands in every member shop"),
    ("crocus-new-in", "https://www.crocus.co.uk/", 180, "new|launch|collection|offer",
     "cookie|newsletter|basket|wishlist", "online-only range, used as the price signal for plants"),
]

D.NOTES = [
    (2600, "Started with the four nearest shops plus the buying group. Quiet hours 18:00-07:00 so nothing "
           "lands on the shop floor iPad overnight."),
    (820, "Branch manager asked for the Thursday offers to arrive before 10:00 on Thursday. The 120 minute "
          "watch on Squires covers it."),
    (300, "Second user added: the buyer. She reads the new-in range every morning and never opens email, "
          "which is exactly why this is a page."),
]

D.REQUESTS = [
    (2700, "bramble-garden-centre",
     "Can we watch the two shops in the next town too? Same thing, offers and events.", "L1", 0, "shipped",
     "two watches added on 2026-12-21; both under the same account, no extra charge"),
    (1400, "bramble-garden-centre",
     "Would it be possible to get a Friday message that sums up the week's competitor offers rather than "
     "reading five pages?", "L2", 0, "quoted",
     "weekly digest: a single Friday page, no new machinery needed"),
    (600, "bramble-garden-centre",
     "We want competitor price changes fed into our EPOS/stock sheet so the buyer sees them next to our "
     "own margin.", "L3", 120, "accepted",
     "webhook into the stock sheet: a week of work, priced as a one-off"),
    (4200, "bramble-garden-centre",
     "Can you also price-match for us automatically?", "L4", 900, "declined",
     "repricing is a decision, not a notification; declined with the reason rather than half-built"),
]


def real_lines(url, want=3):
    """Take actual headlines off the competitor page, so the demo's clickable lines are true ones."""
    from sweep_clients import fetch
    try:
        _lines, links, _etag = fetch(url)
    except Exception:
        return [], {}          # the caller unpacks two values; an empty list crashed the whole seed
    junk = ("cookie", "newsletter", "sign in", "basket", "privacy", "delivery", "cart", "item",
            "wishlist", "account", "£", "checkout", "search")
    # a demo line has to read like the thing a shopkeeper would want to click: prefer the page's own
    # offer/range/event headlines over whatever link happens to be first
    scored = []
    for label, href in links.items():
        low = label.lower()
        if not (14 <= len(label) <= 95) or any(j in low for j in junk):
            continue
        score = sum(2 for w in ("offer", "sale", "christmas", "price", "event", "new", "range", "collection")
                    if w in low)
        scored.append((-score, len(label), label))
    out = [label for _s, _l, label in sorted(scored)[:want]]
    # the labels alone were a half-fix: the line said "Christmas Sale" and went nowhere. Keep the URL the
    # fetch captured against each label so the demo's change pages link like a real one.
    return out, {label: links.get(label, "") for label in out if links.get(label)}


def build_events():
    """One 'a competitor changed something' event per watch, built from the live page, then a few held and
    noise-only records so the 'what we did not send' half of the product is visible too."""
    events = []
    minutes = [90, 210, 480, 900, 1320]
    for (sid, url, *_rest), mins in zip(D.WATCHES, minutes):
        lines, links = real_lines(url, 2)
        if lines:
            events.append((sid, mins, lines, [], ["Cookie banner", "Newsletter pop-up"], 1,
                           "matched the offer rule on the front page", links))
        else:
            events.append((sid, mins, ["Homepage headline changed"], [], [], 1,
                           "the front page moved but nothing matched the offer rule", {}))
    events.append(("squires-offers", 1500, [], [], ["Two 'free delivery over £50' strips",
                                                    "Cookie banner"], 0,
                   "all of it matched the drop rule, so nothing was sent"))
    events.append(("bents-offers", 2000, [], [], ["Restaurant menu PDF replaced"], 0,
                   "held inside quiet hours: nothing was sent between 18:00 and 07:00"))
    events.append(("crocus-new-in", 300, [], [], ["Cookie banner"], 0, "only noise changed"))
    events.append(("perrywood-offers", 2400, ["Christmas trees: pre-order now open",
                                              "Order deadline for guaranteed Christmas delivery: 18 December 2026"],
                   ["Christmas trees: coming soon"], [], 1,
                   "the seasonal page flipped from 'soon' to 'open': the one change worth acting on"))
    return events


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clear", action="store_true")
    ap.add_argument("--db", default=None)
    a = ap.parse_args()
    if a.db:
        D.DB = a.db
    con = D.connect()
    row = con.execute("SELECT id FROM clients WHERE slug = ?", (D.SLUG,)).fetchone()
    if not row:
        print(f"no client {D.SLUG}: run platform/seed.py first", file=sys.stderr)
        return 1
    if a.clear:
        D.clear(con, row["id"])
        print(f"cleared demo rows for {D.SLUG}")
        return 0
    D.EVENTS = build_events()
    return D.fill(con)


if __name__ == "__main__":
    sys.exit(main())
