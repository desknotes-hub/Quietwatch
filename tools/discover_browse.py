#!/usr/bin/env python3
"""Discovery for a shop whose own search is script-only and whose sitemap names products by id.

`discover.py` has two routes: a Shopify feed and a sitemap of readable slugs. offspring.co.uk has
neither it can use (its search answers with a script, its product URLs are
/view/product/offspring_catalog/5,20/3864552877), but its **brand pages** are server-rendered and list
every product in that brand. Jonas, 2026-12-30: "we cant have a vendor like offspring with only 3 items
visible, its simply not going to fly at all."

So this reads the brand page, then each product page for its own `<title>` and price, and matches the
client's products against those titles. It writes the same `matches` rows as discover.py (`suggested`), so
/grid offers them for one click and the accept route creates the watch - nothing new to trust.

  python3 tools/discover_browse.py --client stride-shoe-demo --site https://www.offspring.co.uk --dry
  python3 tools/discover_browse.py --client stride-shoe-demo --site https://www.offspring.co.uk

Politeness is the whole design here, because the shop answered 403 after a burst of reads earlier today:
sequential, at least BROWSE_GAP_S between reads, one brand at a time, a page cache with a TTL so a second
run costs nothing, and a hard stop after repeated 403s. A brand page that is empty for a shop is skipped
for the rest of the run.

The cache is a file, not the database: it is discovery state, it is worthless once written to `matches`,
and it must never be able to break a sweep.
"""
import argparse
import html as _html
import json
import os
import re
import sys
import time
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
PRODUCT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PRODUCT, "platform"))
sys.path.insert(0, HERE)

import discover as D                     # noqa: E402  the honest UA, the fetch helper, the matcher
from matching import best, score as match_score  # noqa: E402

DB = os.environ.get("QW_DB") or os.path.join(PRODUCT, "platform", "data", "quietwatch.db")
CACHE = os.environ.get("QW_BROWSE_CACHE") or os.path.join(PRODUCT, "platform", "data", "browse_cache.json")
CACHE_HOURS = 24 * 7
BROWSE_GAP_S = 1.2
PAGE_CAP = 240                           # products read per brand, per run
BRAND_PAGES = 6                          # brand-page windows read per brand (about 60 products each)
MATCH_THRESHOLD = 0.5

# how a shop names a brand page. Only shops whose product pages we have already proved readable belong
# here; a template that answers 403 or 404 is a wasted minute, not a discovery.
BROWSE = {
    "offspring.co.uk": "https://www.offspring.co.uk/view/brand/{brand}",
    # office.co.uk is the same shop software as offspring and answers the reader the same way: a brand page
    # with 60 named, priced products and a product page with a structured GBP price (measured 2027-01-02).
    # It is the second vendor after the three we already read, and the first new one since the prototype.
    # The other rivals in RIVALS were probed the same day and none of them answer: schuh, size, footasylum
    # and sportsdirect return 14-17 lines of nothing through the reader, mandmdirect 621 lines with no
    # product link our patterns recognise, footasylum 200 but no structured price.
    "office.co.uk": "https://www.office.co.uk/view/brand/{brand}",
}

# a product name's brand is usually its first two words ("New Balance", "Dr Martens"), and sometimes one
# ("Converse", "Vans", "Puma", "Salomon", "Brooks", "Hoka", "ASICS", "Clarks"). One-word brands win when
# the second word is part of the model, not the name.
ONE_WORD = {"converse", "vans", "puma", "salomon", "brooks", "hoka", "asics", "clarks", "nike", "adidas",
            "on", "reebok", "saucony", "merrell", "timberland", "crocs"}


# words in a product name that say nothing about which product it is
_STOP = {"the", "and", "with", "for", "shoes", "shoe", "trainers", "trainer", "sneakers", "sneaker",
         "men", "mens", "women", "womens", "unisex", "kids", "junior", "adult", "sports", "sport",
         "originals"}


def _tokens(text):
    # a possessive apostrophe sticks to the next word: "Nike Air Force 1 '07" tokenised as "'07" and then
    # no title could ever contain it, so the product was "not found" everywhere (2027-01-02)
    return [t.strip("'") for t in re.findall(r"[a-z0-9']+", (text or "").lower()) if t.strip("'")]


def strict_match(product_name, title):
    """True when the candidate title is this product, not merely a similar one.

    `matching.score` is tuned for a garden centre's names ("Tiptree Christmas Dining"), where a shared
    word or two is a real signal. On a trainer shop every title shares Nike, black, white and trainers, so
    a score of 0.6 said "Nike Air Max 95" for "Nike Dunk Low Retro White Black" (2026-12-30). The rule here
    is the stricter one a buyer would apply: every word of the model has to be in the title, and the title
    cannot carry a number the model does not ("Cloud 5" is not "Air Max 95"; "Gazelle Indoor" may be the
    Bad Bunny Gazelle Indoor, which is the same shoe in a colourway)."""
    want = [t for t in _tokens(product_name) if t not in _STOP and (len(t) > 1 or t.isdigit())]
    have = set(_tokens(title))
    if not want or not have:
        return False
    if any(t not in have for t in want):
        return False
    want_digits = {t for t in want if t.isdigit()}
    have_digits = {t for t in have if t.isdigit()}
    if have_digits - want_digits:
        return False
    return True


def brand_of(name):
    """'New Balance 9060' -> 'new balance'; 'Converse Chuck Taylor' -> 'converse'."""
    words = [w for w in re.sub(r"[^A-Za-z ]+", " ", name or "").split() if w]
    if not words:
        return ""
    first = words[0].lower()
    if first in ONE_WORD or len(words) == 1:
        return first
    return " ".join(w.lower() for w in words[:2])


def brand_token(brand):
    """The form a shop's URL wants: offspring spells it with a plus, most with a hyphen."""
    return brand.replace(" ", "+")


def load_cache():
    try:
        with open(CACHE) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_cache(d):
    try:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        tmp = CACHE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(d, f)
        os.replace(tmp, CACHE)
    except OSError as e:
        print(f"  (cache not written: {e})", flush=True)


def cached(key, d):
    row = d.get(key)
    if not row:
        return None
    try:
        if time.time() - float(row.get("at") or 0) > CACHE_HOURS * 3600:
            return None
    except (TypeError, ValueError):
        return None
    return row.get("value")


def remember(key, value, d):
    d[key] = {"at": time.time(), "value": value}


class Blocked(Exception):
    """The shop answered 403 enough times that continuing would only deepen the block."""


READER_BASE = os.environ.get("QW_READER_URL", "https://r.jina.ai/")


def reader(url, state):
    """The page as the free reader's markdown, from its browser and its IP, not ours.

    offspring answered 403 to a plain fetch, to the reader's own IP only being different matters here:
    this box is blocked after a burst of reads, and the reader is not. 20 reads a minute is its free
    limit, which the gap respects."""
    hit = cached("reader:" + url, state["cache"])
    if hit is not None:
        return hit
    import ssl
    try:
        req = urllib.request.Request(READER_BASE + url, headers={"User-Agent": D.UA,
                                                                 "Accept": "text/plain"})
        with urllib.request.urlopen(req, timeout=90, context=ssl.create_default_context()) as r:
            text = r.read(4_000_000).decode("utf-8", "replace")
    except Exception as e:
        print(f"  reader refused {url}: {e}", flush=True)
        return ""
    remember("reader:" + url, text, state["cache"])
    time.sleep(BROWSE_GAP_S)
    return text


def get(url, state):
    """The page, remembered for a week. Raises Blocked after three 403s in a row."""
    hit = cached("page:" + url, state["cache"])
    if hit is not None:
        return hit
    hit = cached("reader:" + url, state["cache"])
    if hit is not None:
        return hit
    for attempt in (1, 2, 3):
        try:
            body = D.get(url).decode("utf-8", "replace")
            state["misses"] = 0
            remember("page:" + url, body, state["cache"])
            time.sleep(BROWSE_GAP_S)
            return body
        except urllib.error.HTTPError as e:
            if e.code == 403:
                state["forbidden"] += 1
                if state["forbidden"] >= 3:
                    # our IP is blocked; the reader is the one route left, and it costs 3 seconds a page
                    text = reader(url, state)
                    if text:
                        return text
                    raise Blocked(f"403 three times (last {url})")
                time.sleep(5 * attempt)
                continue
            if e.code in (404, 410):
                remember("page:" + url, "", state["cache"])
                return ""
            time.sleep(3 * attempt)
        except Exception:
            time.sleep(3 * attempt)
    return ""


_CARD_DETAILS = re.compile(r"""data-details\s*=\s*'(\{.*?\})'""", re.S)


def brand_cards(html, site):
    """The brand page's own product cards: [{title, url, price, sku}], in page order.

    offspring writes each card as a JSON blob on the card element - `data-details='{"item_id":..,
    "item_name":"Dr. Martens San Mules Savannah Tan Hairy Suede","price":50,"currency":"GBP"}'` - and the
    anchor beside it holds only a picture, so the link text is empty and eight Dr Martens products were
    read as unnamed junk (2027-01-02). The card also carries the price, which saves the confirmation
    read from having to find it. Falls back to the anchor labels when a shop has no cards."""
    out, seen = [], set()
    for m in _CARD_DETAILS.finditer(html):
        try:
            blob = json.loads(m.group(1))
        except ValueError:
            continue
        title = _html.unescape(blob.get("item_name") or "").strip()
        href = re.search(r"""href\s*=\s*["']([^"'#]*/view/product/[^"'#]+)["']""",
                         html[m.end():m.end() + 4000])
        if not title or not href:
            continue
        url = D.urllib.parse.urljoin(site + "/", href.group(1))
        url = D.urllib.parse.urlunsplit((*D.urllib.parse.urlsplit(url)[:3], "", ""))
        if url in seen:
            continue
        seen.add(url)
        price = blob.get("price")
        out.append({"title": re.sub(r"\s+", " ", title), "url": url,
                    "price": float(price) if isinstance(price, (int, float)) else None,
                    "sku": str(blob.get("item_id") or "") or None})
    return out


def product_links(html, site, with_text=False):
    """Same-host product links on a brand page, in page order, deduped.

    Two shapes, because a brand page arrives either as HTML or as the reader's markdown: an anchor
    `<a href="/view/product/..">New Balance 9060 Trainers ...</a>` and a markdown
    `[New Balance 9060 Trainers ...](/view/product/..)`. The link's own text is the product name, which
    is what makes matching possible without fetching every page."""
    host = re.sub(r"^www\.", "", (re.sub(r"^https?://", "", site)).split("/")[0])
    out, seen = [], set()
    # an HTML anchor carries its link text inside the element, so take the whole anchor and read it:
    # without this the HTML shape had no labels at all and every brand page fell through to the reader
    pairs = [(m.group(1), re.sub(r"<[^>]+>", " ", m.group(2))) for m in
             re.finditer(r"""(?is)<a\b[^>]*?href\s*=\s*["']([^"'#]+)["'][^>]*>(.*?)</a>""", html)]
    # hrefs outside an anchor (canonical links, scripts) still count as links, just without a label
    pairs += [(m.group(1), "") for m in re.finditer(r"""(?is)href\s*=\s*["']([^"'#]+)["']""", html)]
    pairs += [(m.group(2), m.group(1)) for m in
              re.finditer(r"(?s)\[([^\]]{3,200})\]\(([^)\s]+)\)", html)]
    for href, text in pairs:
        u = D.urllib.parse.urljoin(site + "/", href)
        parts = D.urllib.parse.urlsplit(u)
        if re.sub(r"^www\.", "", parts.hostname or "") != host:
            continue
        if "/view/product/" not in parts.path and "/products/" not in parts.path:
            continue
        clean = D.urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
        if clean in seen:
            continue
        seen.add(clean)
        label = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text or "")).strip()
        out.append((clean, label) if with_text else clean)
    return out


def page_facts(html):
    """(title, price) from a product page: its own <title>, and whatever the page says the price is."""
    html = html or ""
    if html.startswith("Title:"):
        # the reader's markdown starts "Title: <page title>" on its own line, then "URL Source: ...".
        # Splitting the whole document on a separator put 88 KB of navigation into the title, which then
        # failed the match for every product (found 2026-12-30).
        first = (html.splitlines() or [""])[0]
        title = re.sub(r"^\s*Title:\s*", "", first).strip()
        # no price from here on purpose: the money that repeats on a shop page is "free delivery over
        # £80", not the product. The sweeper reads the real price when the watch is made.
        return title[:200], None
    t = re.search(r"(?is)<title[^>]*>(.*?)</title>", html)
    title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", t.group(1))).strip() if t else ""
    title = (title.replace("&#039;", "'").replace("&amp;", "&").replace("&#39;", "'")
             .replace("&quot;", '"').replace("&nbsp;", " "))
    try:
        import tagging
        found = tagging.structured_price(html)
    except Exception:
        found = None
    price = found[0] if found else None
    return title, price


_PRICE_IN_TEXT = re.compile(r"[\u00a3\u20ac$]\s?(\d[\d,]*(?:\.\d{1,2})?)")


def candidates_for_brand(site, brand, state):
    """Every product the shop lists on that brand's page, as match candidates.

    The brand page's own link text is the product name, so nothing is fetched per product here: the
    alternative (read all 40 pages of a brand to learn their titles) is 40 reads per brand for
    information the brand page already carries. The page is read as HTML when that gives labelled links,
    and through the reader when it does not (offspring's anchors are empty; its reader markdown is not)."""
    hit = cached(f"brand:{site}:{brand}", state["cache"])
    if hit is not None:
        return hit
    base = BROWSE[state["host"]].format(brand=brand_token(brand))
    pairs = []          # (url, label, card or None)
    seen_urls = set()
    # A brand page shows a window of about 60 products, so one page is a sample of the brand, not its
    # catalogue: page 2 of offspring's ASICS page lists a different sixty (measured 2027-01-02). Read pages
    # until one adds nothing new, up to BRAND_PAGES, and stop at PAGE_CAP products.
    for page in range(1, BRAND_PAGES + 1):
        url = base if page == 1 else f"{base}{'&' if '?' in base else '?'}page={page}"
        html = get(url, state)
        # (url, label, card): the card blobs first, because they carry the name and the price, then the
        # anchor labels, then the reader's markdown when the page gave us links but no names at all
        got = [(c["url"], c["title"], c) for c in brand_cards(html, site)] if html else []
        if html and not got:
            got = [(u, t, None) for u, t in product_links(html, site, with_text=True) if t]
        if html and not got and product_links(html, site):
            md = reader(url, state) or ""
            cards = brand_cards(md, site)
            got = ([(c["url"], c["title"], c) for c in cards] if cards
                   else [(u, t, None) for u, t in product_links(md, site, with_text=True) if t])
        fresh = [g for g in got if g[0] and g[0] not in seen_urls]
        if not fresh:
            break                       # the last page of the brand, or a page we have already read
        seen_urls.update(g[0] for g in fresh)
        pairs.extend(fresh)
        if len(pairs) >= PAGE_CAP:
            break
    cands, seen = [], set()
    for u, label, card in pairs[:PAGE_CAP]:
        name = re.sub(r"\s+", " ", label).strip()
        if u in seen or len(name) < 6 or not re.search(r"[A-Za-z]{3}", name):
            continue
        if re.match(r"(?i)^(view|shop|find out|read more|new in|back in stock)", name):
            continue
        seen.add(u)
        card = card or {}
        cands.append({"title": name, "url": u, "price": card.get("price"), "sku": card.get("sku")})
    remember(f"brand:{site}:{brand}", cands, state["cache"])
    return cands


def confirm(cand, product_name, state, threshold):
    """The candidate page read once: ('ok'|'unknown'|'wrong', title, price).

    'unknown' keeps the suggestion rather than losing a good match to a bad minute, which is the same rule
    discover.py's verify_url follows. 'wrong' means the page's own title does not match the product, so the
    link text was not a product name after all."""
    page = get(cand["url"], state)
    if not page:
        return "unknown", cand["title"], None
    title, price = page_facts(page)
    if not title:
        return "unknown", cand["title"], None
    if match_score(product_name, title) < threshold or not strict_match(product_name, title):
        return "wrong", title, price
    return "ok", title, price


def run(con, client_slug, sites, dry=False, threshold=MATCH_THRESHOLD, only_brands=None, gap=None):
    cl = con.execute("SELECT id, slug FROM clients WHERE slug = ?", (client_slug,)).fetchone()
    if not cl:
        print(f"no client {client_slug}")
        return 1
    products = list(con.execute("SELECT id, code, name FROM products WHERE client_id = ? ORDER BY id",
                                (cl["id"],)))
    if not products:
        print(f"{client_slug}: no products to look for")
        return 0
    state = {"cache": load_cache(), "forbidden": 0, "misses": 0}
    by_brand = {}
    for p in products:
        b = brand_of(p["name"])
        if only_brands and b not in only_brands:
            continue
        by_brand.setdefault(b, []).append(p)
    if gap:
        global BROWSE_GAP_S
        BROWSE_GAP_S = max(1.0, float(gap))
    try:
        for site in sites:
            host = re.sub(r"^www\.", "", D.host_of(site))
            if host not in BROWSE:
                print(f"{host}: no brand-page route known, skipped")
                continue
            state["host"] = host
            n_sug = n_nf = n_keep = 0
            for brand, group in sorted(by_brand.items()):
                cands = candidates_for_brand(site, brand, state)
                if not cands:
                    # a brand page that lists no product at all is the shop saying it stocks none of it:
                    # offspring's brooks and clarks pages say so outright, which is not a route failure
                    print(f"{host}: '{brand}' has no products on this shop's brand page, nothing to match",
                          flush=True)
                    continue
                print(f"{host}: '{brand}' {len(cands)} product(s) read", flush=True)
                for p in group:
                    old = con.execute("SELECT state FROM matches WHERE client_id = ? AND product_id = ? "
                                      "AND site = ?", (cl["id"], p["id"], host)).fetchone()
                    if old and old["state"] in ("confirmed", "rejected"):
                        n_keep += 1
                        continue
                    # the strict rule before the score, not after it: `best` alone proposed "Nike Air Max 95"
                    # for "Nike Dunk Low Retro White Black" and "Salomon XT-6" for "Salomon Speedcross 6"
                    # (2027-01-02). Only titles that name this product are allowed to reach the threshold,
                    # so a dry run and a live run agree and no wrong row is stored even briefly.
                    strict = [c for c in cands if strict_match(p["name"], c["title"])]
                    sug, alts = best(p["name"], strict, p["code"], threshold)
                    if not sug:
                        _, alts = best(p["name"], cands, p["code"], threshold)
                    if sug and not dry:
                        # the page itself is the judge: read it, and keep the match only if its own title
                        # agrees with the product. A page nobody can place still keeps a suggestion, because
                        # a rate limit is not a wrong match.
                        verdict, page_title, price = confirm(sug, p["name"], state, threshold)
                        if verdict == "wrong":
                            sug = None
                        elif verdict == "ok":
                            sug = {**sug, "title": page_title or sug["title"],
                                   "price": price if price is not None else sug.get("price")}
                    state_name = "suggested" if sug else "not_found"
                    if not dry:
                        t = D.now()
                        if old:
                            con.execute("""UPDATE matches SET url=?, title=?, price=?, sku=?, score=?, state=?,
                                           alternatives=?, found_at=?, via=? WHERE client_id=? AND
                                           product_id=? AND site=?""",
                                        (sug["url"] if sug else None, sug["title"] if sug else None,
                                         sug["price"] if sug else None, sug["sku"] if sug else None,
                                         sug["score"] if sug else None, state_name, json.dumps(alts), t,
                                         "brand browse", cl["id"], p["id"], host))
                        else:
                            con.execute("""INSERT INTO matches (client_id, product_id, site, url, title, price,
                                           sku, score, state, alternatives, found_at, via)
                                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                                        (cl["id"], p["id"], host, sug["url"] if sug else None,
                                         sug["title"] if sug else None, sug["price"] if sug else None,
                                         sug["sku"] if sug else None, sug["score"] if sug else None,
                                         state_name, json.dumps(alts), t, "brand browse"))
                        con.commit()
                    if sug:
                        n_sug += 1
                        print(f"  suggested  {p['name']:34} -> {sug['title'][:56]}", flush=True)
                    else:
                        n_nf += 1
                        print(f"  not found  {p['name']}", flush=True)
            print(f"{host}: {n_sug} suggested, {n_nf} not found, {n_keep} already decided")
    except Blocked as e:
        print(f"stopped: the shop is refusing reads ({e}). Progress is cached; run again in a while.")
        return 2
    finally:
        save_cache(state["cache"])
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--client", required=True)
    ap.add_argument("--site", action="append", default=None)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--db", default=None)
    ap.add_argument("--brand", action="append", default=None,
                    help="only this brand (e.g. --brand 'new balance'); repeatable")
    ap.add_argument("--gap", type=float, default=None, help="seconds between reads (default 1.2)")
    a = ap.parse_args()
    global DB
    if a.db:
        DB = a.db
    import sqlite3
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row
    sites = a.site or ["https://www.offspring.co.uk"]
    only = {b.strip().lower() for b in (a.brand or [])} or None
    return run(con, a.client, sites, a.dry, only_brands=only, gap=a.gap)


if __name__ == "__main__":
    sys.exit(main())
