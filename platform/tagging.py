#!/usr/bin/env python3
"""One word for what kind of change a line is.

Used at three places that must agree: the sweeper labels lines as it writes them, the platform labels
lines it reads back, and the brief counts the labels to say "3 price changes, 1 new product" instead
of a flat list. It lived in two copies before (tools/sweep_clients.py and platform/app.py), which is
two answers to one question waiting to drift apart.

The labels are a heuristic and are worded as one: they sort a list, they never hide a line.
"""
import re

# order matters: a line that is both is one thing, and a deadline beats a price
KINDS = ("deadline", "stock", "price", "new", "opens", "moved", "date")

DEADLINE_WORDS = ("deadline", "closes", "close on", "closing date", "response by", "responses by",
                  "submit by", "must be received", "ends on", "last date", "cut-off", "cut off")
OPEN_WORDS = ("now open", "opens", "opening", "launched", "live from", "pre-order", "booking open")
STOCK_WORDS = ("out of stock", "sold out", "back in stock", "in stock", "low stock", "no longer available",
               "unavailable", "discontinued", "only 1 left", "only 2 left", "only 3 left")
NEW_WORDS = ("new product", "new arrival", "new range", "new in", "newly listed", "new item",
             "just launched", "newly added")
MOVED_WORDS = ("has moved", "have moved", "moved to", "now lives at", "page has been moved",
               "has been redirected")
PRICE_RX = re.compile(r"(?:[£$€]\s?\d[\d,]*(?:\.\d{1,2})?"
                      r"|\b\d[\d,]*(?:\.\d{1,2})?\s?(?:gbp|usd|eur|pounds?|dollars?)\b"
                      r"|\b(?:price|was|now|from)\s*[£$€]\s?\d)", re.I)
DATE_RX = re.compile(r"\b(\d{1,2}\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{4}"
                     r"|\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4})\b", re.I)


def tag_line(line):
    """What kind of thing this line is, in one word, or "" when it is just text."""
    low = (line or "").lower()
    if any(w in low for w in DEADLINE_WORDS):
        return "deadline"
    if any(w in low for w in STOCK_WORDS):
        return "stock"
    if PRICE_RX.search(line):
        return "price"
    if any(w in low for w in NEW_WORDS):
        return "new"
    if any(w in low for w in OPEN_WORDS):
        return "opens"
    if any(w in low for w in MOVED_WORDS):
        return "moved"
    if DATE_RX.search(line):
        return "date"
    return ""


def flags_for(lines):
    """{line: tag} for the lines that have one. Stored as JSON in events.flags."""
    return {line: tag for line in lines if (tag := tag_line(line))}


def count_kinds(lines_by_event):
    """{'price': 3, 'new': 1} over every tagged line of every event given, for the brief's summary."""
    out = {}
    for lines in lines_by_event:
        for tag in flags_for(lines).values():
            out[tag] = out.get(tag, 0) + 1
    return out


def words(kind, n):
    """'3 price changes', '1 new product' - the plural is not always an s."""
    names = {"price": ("price change", "price changes"), "stock": ("availability change", "availability changes"),
             "new": ("new product", "new products"), "deadline": ("deadline", "deadlines"),
             "opens": ("opening", "openings"), "moved": ("page moved", "pages moved"),
             "date": ("dated line", "dated lines")}
    one, many = names.get(kind, (kind, kind + "s"))
    return f"{n} {one if n == 1 else many}"


# ---------------------------------------------------------------- price of a line (item 1, first slice)

PRICE_TAKE = re.compile(r"[£$€]\s?(\d[\d,]*(?:\.\d{1,2})?)")
# "£4.4 million government funding" is an amount of money, not the price of a product; a scale word
# right after the number disqualifies it. First live sweep found this on a gov.uk announcement page.
SCALE_AFTER = re.compile(r"^\s*(million|billion|thousand|bn|m\b|k\b|/yr|per year|per month|a year)",
                         re.I)


def extract_price(lines, rule=None):
    """The first price in a page's lines, as (value, line), or None.

    A watch can give its own `price_rule` regex (group 1 is the number) because a page that prints three
    prices needs to say which one is the product's. Without a rule, the first line with a currency
    amount is taken, which is right for a product page and wrong for a range listing: the reason the
    rule exists. The number is parsed here and stored as a float, never as the text.
    """
    if rule:
        try:
            rx = re.compile(rule, re.I)
        except re.error:
            rx = None
        if rx is None:
            return None
        for line in lines:
            m = rx.search(line)
            if not m:
                continue
            raw = re.sub(r"[^\d.,]", "", m.group(1) if m.groups() else m.group(0)).replace(",", "")
            try:
                return float(raw), line
            except (TypeError, ValueError):
                continue
        return None
    # no rule: only when the page is unambiguous. One distinct amount, no scale word after it. A range
    # listing with fifteen prices, or an announcement about millions, both answer None rather than guess.
    found = []
    for line in lines:
        for m in PRICE_TAKE.finditer(line):
            if SCALE_AFTER.match(line[m.end():]):
                continue
            try:
                found.append((float(m.group(1).replace(",", "")), line))
            except ValueError:
                continue
    # a zero is a placeholder, not a price: perrywood's page carries "ITEM)£0.00 GBP" and was being
    # tracked as a 0.00 product
    found = [(v, line) for v, line in found if v > 0]
    values = {v for v, _ in found}
    if len(values) == 1 and found:
        return found[0]
    return None
