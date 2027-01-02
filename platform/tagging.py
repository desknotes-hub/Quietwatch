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


# ---- structured prices: what a product page says about itself --------------------------------
# Most product pages print several amounts (delivery, related products, a struck-through old price), so
# the text default in extract_price finds the page ambiguous. The same pages carry the price in JSON-LD
# (`"offers": {"price": ...}`) or a meta tag; that number is the shop's own statement of the product's
# price and beats anything guessed from the visible lines. A watch's own `price_rule` still wins over
# this, because it is the one thing a person chose deliberately.

_LDJSON = re.compile(r'(?is)<script[^>]+type\s*=\s*["\']application/ld\+json["\'][^>]*>(.*?)</script>')
_META_TAG = re.compile(r"(?is)<meta\b[^>]*>")
_ITEMPROP_TAG = re.compile(r"(?is)<[^>]+itemprop\s*=\s*[\"']price[\"'][^>]*>")
_CONTENT_ATTR = re.compile(r"""(?is)\bcontent\s*=\s*["']([^"']+)["']""")


def _price_float(v):
    if isinstance(v, (int, float)):
        f = float(v)
    elif isinstance(v, str):
        s = re.sub(r"[^\d.,]", "", v).replace(",", "")
        if not s or not re.search(r"\d", s):
            return None
        try:
            f = float(s)
        except ValueError:
            return None
    else:
        return None
    return f if f > 0 else None


def _offer_prices(obj, out, name=None):
    """Collect (name, price) pairs out of every `offers` block in a JSON-LD document.

    The name is the one that sits on the same object as the offers, which is what makes variant choice
    possible: a page selling 40L and 60L lists them as separate Product entries, each with its own name."""
    if isinstance(obj, list):
        for x in obj:
            _offer_prices(x, out, name)
        return
    if not isinstance(obj, dict):
        return
    own = obj.get("name")
    if isinstance(own, str) and own.strip():
        name = own.strip()
    offers = obj.get("offers")
    if offers is not None:
        for off in (offers if isinstance(offers, list) else [offers]):
            if not isinstance(off, dict):
                continue
            for key in ("price", "lowPrice", "highPrice"):
                f = _price_float(off.get(key))
                if f:
                    out.append((name, f))
            spec = off.get("priceSpecification")
            for sp in (spec if isinstance(spec, list) else [spec]):
                if isinstance(sp, dict):
                    f = _price_float(sp.get("price"))
                    if f:
                        out.append((name, f))
    for key in ("@graph", "mainEntity", "itemListElement", "item", "hasVariant", "isVariantOf"):
        if key in obj:
            _offer_prices(obj[key], out, name)


_SIZE_SYS = re.compile(r"(?i)\b(UK|EU|US|CM)\s*(\d+(?:\.\d+)?)\b")


_DATE_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


def currency_of(raw_html):
    """The ISO code the page quotes in ("DKK"), or None.

    A price without its currency is half a fact: tower-london.com switched to Danish kroner and its 1,328
    read as £1,328 in a column of pounds, which invented an outlier no shop had (NOTES §97). Read from the
    page's own data - JSON-LD `priceCurrency`, then the price meta tags - and never assumed."""
    if not raw_html:
        return None
    if isinstance(raw_html, bytes):
        raw_html = raw_html.decode("utf-8", "replace")
    codes = []
    for m in _LDJSON.finditer(raw_html):
        body = m.group(1).strip().replace("<![CDATA[", "").replace("]]>", "")
        if not body or "priceCurrency" not in body and "currency" not in body:
            continue
        try:
            data = __import__("json").loads(body)
        except ValueError:
            continue
        stack = [data]
        while stack:
            o = stack.pop()
            if isinstance(o, list):
                stack.extend(o)
            elif isinstance(o, dict):
                for key in ("priceCurrency", "currencyCode"):
                    v = o.get(key)
                    if isinstance(v, str) and re.fullmatch(r"[A-Za-z]{3}", v.strip()):
                        codes.append(v.strip().upper())
                stack.extend(o.values())
    for tag in _META_TAG.findall(raw_html):
        low = tag.lower()
        if "price:currency" in low or 'itemprop="pricecurrency"' in low or "itemprop='pricecurrency'" in low:
            cm = _CONTENT_ATTR.search(tag)
            if cm and re.fullmatch(r"[A-Za-z]{3}", (cm.group(1) or "").strip()):
                codes.append(cm.group(1).strip().upper())
    if not codes:
        return None
    # the mode, not the first: a page carries the same code dozens of times and one stray widget once
    return max(sorted(set(codes)), key=codes.count)


def promo_until(raw_html):
    """The last day a quoted price holds ("2026-12-28"), from the page's own priceValidUntil, or None.

    A garden centre advertising five lines at £6.99 that revert the next morning is not wrong and not a
    scraping fault: it is a different fact from a list price, and a buyer acting on it needs the date.
    Read separately from the price itself so the reading stays what it is, with a date attached."""
    if not raw_html:
        return None
    if isinstance(raw_html, bytes):
        raw_html = raw_html.decode("utf-8", "replace")
    best = None
    for m in _LDJSON.finditer(raw_html):
        body = m.group(1).strip().replace("<![CDATA[", "").replace("]]>", "")
        if not body or "priceValidUntil" not in body:
            continue
        try:
            data = __import__("json").loads(body)
        except ValueError:
            continue
        stack = [data]
        while stack:
            o = stack.pop()
            if isinstance(o, list):
                stack.extend(o)
            elif isinstance(o, dict):
                v = o.get("priceValidUntil")
                if isinstance(v, str):
                    d = _DATE_ISO.search(v)
                    if d and (best is None or d.group(0) > best):
                        best = d.group(0)
                stack.extend(o.values())
    return best


def size_key(text):
    """{("UK","9")} for "UK 9" or a variant called "... - UK 9 / EU 43 / US 10".

    A shoe size is a pair, not a number: 9 is not 9 for long if one shop means UK and another means US,
    and a size run repeats the same product at one price per size. Kept separate from `_size_tokens`,
    which is the pack/size gate used when choosing a page, because "UK 9" and "9 litres" must never be
    confused for each other."""
    return {(m.group(1).upper(), m.group(2)) for m in _SIZE_SYS.finditer(text or "")}


def _size_tokens(text):
    """The numeric size/pack tokens of a name, through the matcher's own tokeniser so 40L and 40 litre
    can never be treated differently here than they are when a candidate page is chosen."""
    try:
        import os
        import sys
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from matching import tokens
        return tokens(text)[1]
    except Exception:
        return set()


_MONEY_OPT = re.compile(r"""(?:(?P<pre>[£$€])\s?(?P<a>\d[\d.,]*))"""
                        r"""|(?:(?P<b>\d[\d.,]*)\s?(?P<cur>kr|DKK|SEK|NOK|EUR|CHF|PLN|GBP|USD)\b)""",
                        re.IGNORECASE)


def _money_number(s):
    """"1.328,00" -> 1328.0, "1,328.00" -> 1328.0, "1,328" -> 1328.0, "9,99" -> 9.99.

    A shop quoting kroner or euros prints the number the other way round, and tower-london.com's own size
    list reads "UK 6 / EU 39 / US 8 - 1.328,00 kr": a parser that assumed an English decimal point would
    read that as 1.328 kroner and be wrong by a factor of a thousand (NOTES §99).
    """
    s = (s or "").strip().replace("\u00a0", " ")
    if not s:
        return None
    if "." in s and "," in s:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
        s = s.replace("," if dec == "." else ".", "").replace(dec, ".")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        if len(tail) == 3 and head.replace(",", "").replace(" ", "").isdigit():
            s = s.replace(",", "")            # 1,328 -> a thousands separator
        else:
            s = head.replace(",", "") + "." + tail
    elif s.count(".") >= 2:
        s = s.replace(".", "")
    try:
        v = float(s)
    except ValueError:
        return None
    return v if v > 0 else None


def size_prices(raw_html):
    """{(system, number): (value, in_stock)} from the page's own size list, or {}.

    The last piece of the size question (BACKLOG 0.12). A page that prices sizes apart publishes the map
    in its size selector: tower-london.com's options read "UK 6 / EU 39 / US 8 - 1.328,00 kr", and an
    option carrying disabled="disabled" is the size it does not have. Before this, a watch set to UK 6 on
    that page got the default (UK 3) price, and the only honest thing to say was "the page has UK 3
    selected". Read from the markup, not from JavaScript: the same options are in the page the sweeper
    already fetches, so this costs nothing and needs no browser (NOTES §99).
    """
    if not raw_html:
        return {}
    if isinstance(raw_html, bytes):
        raw_html = raw_html.decode("utf-8", "replace")
    out = {}
    for attrs, text in _OPTION.findall(raw_html):
        text = re.sub(r"(?is)<[^>]+>", " ", text)
        keys = size_key(text)
        if not keys:
            continue
        m = _MONEY_OPT.search(text)
        if not m:
            continue
        value = _money_number(m.group("a") or m.group("b"))
        if not value:
            continue
        stocked = not re.search(r"(?i)\bdisabled\b", attrs)
        for k in keys:
            out[k] = (round(value, 2), stocked)
    return out


_SYMBOLS = {"GBP": "\u00a3", "DKK": "kr ", "EUR": "\u20ac", "USD": "$", "SEK": "kr ", "NOK": "kr ",
            "CHF": "CHF ", "PLN": "z\u0142 ", "AUD": "A$", "CAD": "C$"}


def symbol_for(cur):
    """The symbol a shop quoting in `cur` would print. A figure labelled with the wrong sign is a lie about
    the number, and tower-london.com now quotes kroner (NOTES §97)."""
    return _SYMBOLS.get((cur or "GBP").upper(), (cur or "GBP").upper() + " ")


_SELECT = re.compile(r"(?is)<select\b([^>]*)>(.*?)</select>")
_OPTION = re.compile(r"(?is)<option\b([^>]*)>(.*?)</option>")
_ARIA_SEL = re.compile(r"""(?is)<[^>]+aria-selected\s*=\s*["']true["'][^>]*>([^<]{0,40})""")


def selected_size(raw_html):
    """The size the page says is on screen ("UK 9"), or None.

    A page that prices its sizes apart publishes only the price of the variant it has selected, and the
    selected one is the shop's default, not the size the client watches. Nothing on such a page states
    which size that figure belongs to unless the selector is read, so the reading cannot honestly be
    called "the UK 9 price" (BACKLOG 0.12). Two cheap, specific signals are read: a <select> whose own
    attributes mention size, and the option it marks selected; and any element carrying
    aria-selected="true" whose text is a size. Both must yield a real size token, so a tab or a colour
    swatch cannot be mistaken for a size.
    """
    if not raw_html:
        return None
    if isinstance(raw_html, bytes):
        raw_html = raw_html.decode("utf-8", "replace")
    for attrs, body in _SELECT.findall(raw_html):
        opts = _OPTION.findall(body)
        # the select does not have to say "size" to be a size run: Shopify names it id="id" and prints the
        # size in each option ("UK 6 / EU 39 / US 8 - 1.328,00 kr"). Requiring two sized options keeps a
        # quantity picker or a one-off dropdown out of it.
        sized = [o for o in opts if _SIZE_SYS.search(o[1])]
        if len(sized) < 2 and not re.search(r"(?i)size", attrs):
            continue
        for oattrs, otext in opts:
            if not re.search(r"(?i)\bselected\b", oattrs):
                continue
            m = _SIZE_SYS.search(otext)
            if m:
                return f"{m.group(1).upper()} {m.group(2)}"
    for text in _ARIA_SEL.findall(raw_html):
        m = _SIZE_SYS.search(text)
        if m:
            return f"{m.group(1).upper()} {m.group(2)}"
    return None


def structured_price(raw_html, want=None, want_size=None):
    """(value, line) from the page's own product data (JSON-LD offers, meta tags), or None.

    One distinct price is the product's price. Several (a variant range, or a list and a sale price)
    gives the lowest, labelled "from": the page has not told us which one is the product in the CSV.
    When `want` is the product's name and the page lists named variants, the variants that carry every
    size token of that name are the product itself (60L is not 40L), so one surviving variant is read
    as its price and stated as that variant rather than the cheapest thing on the page.

    `want_size` ("UK 9") is a question about one variant, not the cheapest one, so when the page lists
    named variants and none of them is that size the answer is `(None, "<size> is not on this page")`
    rather than the price of a different size. That None is deliberately not the "nothing found" None:
    the caller must not fall through to a text guess, which on a size run would record a neighbour's
    price (found 2026-12-27: a UK 9 request on a page listing UK 3 to UK 8 returned the UK 3 price).
    """
    if not raw_html:
        return None
    if isinstance(raw_html, bytes):
        raw_html = raw_html.decode("utf-8", "replace")
    sym = symbol_for(currency_of(raw_html))
    vals = []
    for m in _LDJSON.finditer(raw_html):
        body = m.group(1).strip().replace("<![CDATA[", "").replace("]]>", "")
        if not body:
            continue
        try:
            data = __import__("json").loads(body)
        except ValueError:
            continue
        _offer_prices(data, vals)
    for tag in _META_TAG.findall(raw_html):
        low = tag.lower()
        if ("product:price:amount" in low or "og:price:amount" in low or
                re.search(r"""(?:name|property|itemprop)\s*=\s*["']price["']""", low)):
            cm = _CONTENT_ATTR.search(tag)
            f = _price_float(cm.group(1)) if cm else None
            if f:
                vals.append((None, f))
    for tag in _ITEMPROP_TAG.findall(raw_html):
        cm = _CONTENT_ATTR.search(tag)
        f = _price_float(cm.group(1)) if cm else None
        if f:
            vals.append((None, f))
    vals = [(n, v) for n, v in vals if v and v > 0]
    if not vals:
        return None
    # the same money written twice: a shop that publishes both 115.00 and 11500 (cents) in its product
    # data is giving one price, not two. Left in, it read as "several prices, take the lowest" and once as
    # a hundredfold gap (endclothing's Adidas Samba OG read kr 1.33, 2026-12-29). The smaller figure is the
    # one in currency units, so the hundredfold partner is dropped.
    _uniq = sorted({round(v, 2) for _, v in vals})
    distinct = [v for v in _uniq if not any(abs(v / 100 - o) < 0.01 for o in _uniq if o != v)]
    if want_size:
        # a size the client asked for beats everything else: "the price of this shoe in UK 9" is the
        # question a shoe shop asks, and the page may list one price per size. It is checked before the
        # single-price shortcut, because one price for seven sizes still does not answer "do you have
        # a UK 9".
        desired = size_key(want_size)
        per_size = size_prices(raw_html) if desired else {}
        if per_size:
            # the page's own size list, complete with which sizes it does not have: the strongest answer
            # available, and the one shape a live page actually shows (tower-london.com, NOTES §99)
            hit = [k for k in sorted(desired) if k in per_size]
            if hit:
                v, stocked = per_size[hit[0]]
                label = (f"{sym}{v:,.2f} for {want_size.strip()} (the page's own size list"
                         f"{'' if stocked else ', sold out on this page'})")
                return v, label
            systems = {s for s, _ in desired}
            have = [(s_, n) for s_, n in per_size if s_ in systems]
            listed = ", ".join(f"{s_} {n}" for s_, n in sorted(have, key=lambda k: (k[0], float(k[1]))))
            return None, (f"{want_size.strip()} is not on this page (it lists {listed}), so no price "
                          f"was read")
        named = [(n, round(v, 2)) for n, v in vals if n]
        if desired and named:
            fit = [(n, v) for n, v in named if desired.issubset(size_key(n))]
            if fit:
                prices = sorted({v for _, v in fit})
                label = f'{sym}{prices[0]:.2f} for {want_size.strip()}'
                if len(fit) == 1:
                    label += f' ("{fit[0][0][:60]}")'
                else:
                    label += f" (the same price in {len(fit)} sizes the page lists)"
                return prices[0], label
            systems = {s for s, _ in desired}
            have = sorted({s for n, _ in named for s in size_key(n) if s[0] in systems},
                          key=lambda s: (s[0], float(s[1])))
            if have:
                # the page names its variants and none of them is this size: say so, and say which
                # sizes it does have, instead of answering with a different size's price
                listed = ", ".join(f"{sys_} {num}" for sys_, num in have)
                return None, (f"{want_size.strip()} is not on this page (it lists {listed}), so no "
                              f"price was read")
            # variants named, but not by size (a colourway, a bundle): the page does not price sizes
            # separately, so a size question cannot be answered either way. Say that rather than
            # pretending the size is missing - jdsports, which is the best shoe source we have, looks
            # exactly like this (found 2026-12-28: "UK 9 is not on this page" on a page selling UK 9)
    sizeless = bool(want_size)
    if len(distinct) == 1:
        label = f"{sym}{distinct[0]:.2f} from the page's own product data"
        if sizeless:
            shown = selected_size(raw_html)
            if shown and desired and size_key(shown) & desired:
                label += f" (this is the size the page has selected, {shown}, the one asked for)"
            elif shown:
                # the page picks a default size and publishes that one price. Recording it as the
                # watched size would be a guess that reads like a fact, so the reading says which size
                # the page is showing (BACKLOG 0.12). Not a refusal: the figure is real, and refusing
                # would repeat the "not on this page" mistake of NOTES §94.
                label += (f" (the page has {shown} selected, so this may be that size's price: "
                          f"{want_size.strip()} is not shown on its own)")
            else:
                label += (f" (one price for the whole size run: the page does not price sizes apart, so "
                          f"{want_size.strip()} is not checked one by one)")
        return distinct[0], label
    if want:
        wsize = _size_tokens(want)
        named = [(n, round(v, 2)) for n, v in vals if n]
        if wsize and named:
            fit = [(n, v) for n, v in named if wsize.issubset(_size_tokens(n))]
            if fit:
                prices = sorted({v for _, v in fit})
                if len(prices) == 1:
                    return prices[0], (f'{sym}{prices[0]:.2f}, the page\'s own price for "{fit[0][0][:80]}"')
                # several variants of this product at different prices: the lowest is recorded as a floor
                # and flagged, because which variant it is is not something the page told us
                return prices[0], (f'from {sym}{prices[0]:.2f} (lowest of {len(prices)} variants of this '
                                   f'product the page lists) check this: a floor, not necessarily '
                                   f'{want_size.strip()}\'s own')
    # several prices in the page's product data and nothing tying any of them to this product. The lowest
    # was read as if it were the price, which is what put a 760% "move" on Koda 16 and a 244% spread
    # between shops on the Adidas Gazelle Indoor (€33 against a €110 product) - BACKLOG §0, 2026-12-29.
    # It is still recorded (the page does say it) but it is flagged, so the prices page dashes the change
    # and the brief does not read it as a move.
    if distinct[-1] >= distinct[0] * 10:
        # a hundredfold gap is not a size run or a sale, it is a unit confusion: endclothing's Adidas
        # Samba OG read kr 1.33 next to a 4,000% spread because one structured figure was in cents and
        # the other in units. Nothing here can be the product's price, so nothing is recorded.
        return None, (f"the page's own prices disagree by a factor of {distinct[-1] / distinct[0]:.0f} "
                      f"({sym}{distinct[0]:.2f} against {sym}{distinct[-1]:.2f}), so no price was read")
    return distinct[0], (f"from {sym}{distinct[0]:.2f} (lowest of {len(distinct)} prices the page gives "
                         f"for the product) check this: the page gives more than one price and this is the "
                         f"lowest, so it may be another variant")


_MONEY = re.compile(r"[£$€]\s?(\d[\d,]*(?:\.\d{1,2})?)")
# shop furniture that repeats an amount without being a price: a price-range filter ("UP TO £50",
# "£50 - £100"), a delivery threshold, a spend-and-save banner. Found live: three tower-london pages
# flagged "(the page itself shows £50.00)" because the sidebar's band filter says £50 four times.
_FURNITURE = re.compile(r"(?i)(\b(up to|above|under|over|between|from|spend|orders? (over|above))\b\s*[£$€]"
                        r"|[£$€]\s?\d[\d,.]*\s*[-–—]\s*[£$€]?\s*\d"
                        r"|\b(delivery|shipping|postage|free|reviews?|ratings?|rated|stars?)\b)")


_AVAILABILITY = re.compile(r'"availability"\s*:\s*"([^"]+)"', re.I)
_AVAILABLE_FLAG = re.compile(r'"available"\s*:\s*(true|false)', re.I)


def availability(raw_html):
    """"out" when the page says this product cannot be bought, "in" when it says it can, "" when it does not say.

    A price on a page nobody can buy from is not a competitor's price: endclothing's Adidas Gazelle Indoor ran
    out in every size and still published 29.00 in its own product data, so the watch filed it as a price
    while the page said "Out of stock" thirty-nine times and offered no buy button (2027-01-02, BACKLOG §0).

    The page answers this in several voices and they disagree on that very page: eighteen variant offers say
    OutOfStock, one aggregate offer says InStock, eighteen variant flags say available false and five say
    true. So a mixed answer is settled by the one thing a shopper would look for, the buy control: a page with
    "add to bag" can be bought from and a page without it cannot. Nothing is guessed when the page says
    nothing."""
    if not raw_html:
        return ""
    if isinstance(raw_html, bytes):
        raw_html = raw_html.decode("utf-8", "replace")
    low = raw_html.lower()
    words = [w.lower() for w in _AVAILABILITY.findall(low)]
    out_n = sum(1 for w in words if "outofstock" in w or "soldout" in w or "out_of_stock" in w)
    in_n = sum(1 for w in words if "instock" in w or "limitedavailability" in w or "onlineonly" in w)
    flags = _AVAILABLE_FLAG.findall(low)
    if flags:
        out_n += sum(1 for f in flags if f == "false")
        in_n += sum(1 for f in flags if f == "true")
    # the buy control first, because it is the shopper's own test: a page with a real "Add to bag" button can
    # be bought from, whatever its variants say. tower-london publishes 99 variant flags (14 available, 85
    # sold out) and a buy button on a Vans Old Skool it sells for GBP 51 - reading that as out of stock would
    # have muted a price that is perfectly good (caught 2027-01-02, an hour after the first version).
    buy = re.search(r"<button[^>]*>[^<]{0,60}(?:add to (?:bag|basket|cart)|buy it now)", low)
    if buy:
        return "in"
    if out_n or in_n:
        if not in_n:
            return "out"
        if not out_n:
            return "in"
        # no buy control and a split answer: the variants outvote a lone summary offer (endclothing's page
        # ran out in every size and its JSON-LD still carried one aggregate "InStock" beside eighteen
        # variant "OutOfStock" offers). A close split is left unanswered rather than guessed at.
        return "out" if out_n >= 3 * in_n else ""
    per_size = size_prices(raw_html)
    if per_size:
        return "in" if any(stocked for _value, stocked in per_size.values()) else "out"
    outs = len(re.findall(r"out of stock|sold out", low))
    if outs >= 3:
        return "out"
    return ""


def visible_mismatch(lines, value, currency=None):
    """"the page itself shows £170.00" when the page's text never mentions the price we read, or "".

    Some pages keep a correct structured price; some publish a wrong one in their own data (tower-london:
    £1,328 for a £170 boot). With one shop selling a product there is nothing to compare against, so the
    page's own visible text is the second opinion. The rule is deliberately narrow: only a figure that
    appears at least twice counts as "what the page shows", because a single £70 in a delivery line is not
    a product price, and a page with no repeated figure is left alone (a JS-rendered price shows nothing
    at all, and guessing from that would flag every Shopify product page).
    """
    if value is None:
        return ""
    seen = {}
    for line in lines or []:
        if _FURNITURE.search(line or ""):
            continue
        for m in _MONEY_OPT.finditer(line):
            v = _money_number(m.group("a") or m.group("b"))
            if v and v > 1:
                v = round(v, 2)
                seen[v] = seen.get(v, 0) + 1
    if not seen:
        return ""
    if any(abs(v - value) < 0.01 for v in seen):
        return ""
    repeats = sorted((v for v, n in seen.items() if n >= 2), key=lambda v: -seen[v])
    if not repeats:
        return ""
    return f"the page itself shows {symbol_for(currency)}{repeats[0]:,.2f}"
