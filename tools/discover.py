#!/usr/bin/env python3
"""Discovery: find each of a client's products in a competitor's own catalogue.

Runs by hand or on the weekly refresh, not on the sweep path. For each target site (by default every
host the client already has a watch on) it pulls the catalogue the cheapest way that exists (NOTES §38):

  1. Shopify's own feed: /products.json?limit=250&page=N. One candidate per *variant*, so a 40L and a
     60L bag are two candidates and the numeric rule in matching.py can tell them apart.
  2. The sitemap: robots.txt's Sitemap lines (else /sitemap.xml), product maps first, URLs as candidates
     with the title read off the URL slug. No price here; a confirmed URL becomes an ordinary watch and
     the sweeper reads the price with its pattern or the unambiguous default.

Every product gets a row in `matches`: `suggested` (top candidate cleared the matching threshold, waits
for one click on /grid), `not_found` (nothing cleared it; retried next run), or left alone if a person
already confirmed or rejected that (product, site) pair.

  python3 tools/discover.py --client kent-garden-demo
  python3 tools/discover.py --client kent-garden-demo --site https://www.perrywood.co.uk --dry
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PRODUCT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PRODUCT, "platform"))
from matching import best, score as match_score, slugify  # noqa: E402

DB = os.environ.get("QW_DB") or os.path.join(PRODUCT, "platform", "data", "quietwatch.db")
UA = "QuietWatch/0.2 (+client watcher; contact techyyy000@gmail.com)"
TIMEOUT = 20
SHOPIFY_PAGES = 8          # 250 a page: 2,000 products, enough for a garden centre's whole range
SITEMAP_URLS = 20000
FETCH_GAP_S = 1.0
PRODUCT_SEGMENTS = {"product", "products", "plant_finder", "shop", "item", "items", "buy", "p"}
# the paths a shop's own search tends to sit on, in the order tried. Guessed, not vendor-specific: the
# first one that comes back with product links wins, so a new site needs no configuration.
SEARCH_PATHS = ("/search?q={q}", "/search?query={q}", "/search/?q={q}", "/search?search={q}",
                "/catalogsearch/result/?q={q}", "/?s={q}&post_type=product")
SEARCH_PER_SITE = 30       # a site gets at most this many search fetches in one run
SEARCH_HITS = 80           # links a single results page may contribute
SEARCH_MISSES = 2          # fruitless searches in a row before the site's search is left alone


def _product_like(path, last):
    """A URL that is a product page on the shapes seen so far: a product path segment (/products/,
    /plant_finder/, /p/<slug>/<code> for Thompson-Morgan) or a Dynamics 365 commerce product id
    (<slug>/<number>.c on Dobbies). Anything else is a page, a tag or a listing."""
    segs = {sg.lower() for sg in path.split("/") if sg}
    if segs & PRODUCT_SEGMENTS:
        return True
    if re.match(r"^\d+\.c$", last, re.I):
        return True
    return False
MATCH_THRESHOLD = 0.8


def now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get(url):
    """Catalogue bytes, through the same ladder the sweeper uses: plain fetch, curl --http2 on a 429,
    then the local headless browser for a Cloudflare challenge (thompson-morgan, dobbies, suttons put
    even robotics.txt and sitemap.xml behind it). Raises on anything that still fails."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*",
                                               "Accept-Language": "en-GB,en;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.read(4_000_000)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            try:
                import sweep_clients as _sw
                got = _sw._curl_http2(url)
                if got is not None:
                    return got[0]
            except Exception:
                pass
        if e.code in (403, 503):
            try:
                import sweep_clients as _sw
                page = _sw.render_with_browser(url, timeout=25)
                if page and not _sw._wall_in_body(page[:1500]):
                    return page.encode("utf-8", "replace")
            except Exception:
                pass
        raise
    except urllib.error.URLError:
        raise


def host_of(site):
    h = (urllib.parse.urlsplit(site).hostname or site).lower()
    return re.sub(r"^www\.", "", h)


def origin(site):
    u = urllib.parse.urlsplit(site)
    return f"{u.scheme or 'https'}://{u.netloc}"


def _humanise(slug):
    s = urllib.parse.unquote(slug)
    s = re.sub(r"\.(html?|php|aspx?)$", "", s, flags=re.I)
    return re.sub(r"[-_+]+", " ", s).strip()


def shopify_candidates(site):
    """(candidates, via_url) or (None, via_url). `via` is the feed address, so the client can see it."""
    base = origin(site)
    via = f"{base}/products.json"
    out, page = [], 1
    while page <= SHOPIFY_PAGES:
        try:
            data = json.loads(get(f"{base}/products.json?limit=250&page={page}") or b"{}")
        except (urllib.error.URLError, ValueError, OSError):
            return None, via
        prods = data.get("products")
        if not isinstance(prods, list):
            return (None, via) if page == 1 else (out, via)
        if not prods:
            break
        for p in prods:
            handle = p.get("handle") or ""
            purl = f"{base}/products/{handle}"
            title = (p.get("title") or "").strip()
            variants = p.get("variants") or []
            if not variants:
                out.append({"title": title, "url": purl, "price": None, "sku": None})
            for v in variants:
                vt = (v.get("title") or "").strip()
                ct = title if vt.lower() in ("", "default title") else f"{title} - {vt}"
                try:
                    price = float(v.get("price")) if v.get("price") not in (None, "") else None
                except (TypeError, ValueError):
                    price = None
                out.append({"title": ct, "url": purl, "price": price, "sku": v.get("sku") or None})
        if len(out) >= 4000:
            break
        page += 1
        time.sleep(FETCH_GAP_S)
    return out, via


def _sitemap_locs(raw):
    return re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", raw.decode("utf-8", "replace"))


def _cand_for(u):
    """A product candidate from a URL, or None when the URL is not a product page.

    The one filter shared by the sitemap route and the search route, so a results page's "blog" and "tag"
    links cannot become matches, and both routes judge a URL the same way."""
    path = urllib.parse.urlsplit(u).path.rstrip("/")
    last = path.rsplit("/", 1)[-1] if path else ""
    # a slug with readable words is the only thing a URL gives us. Machine ids (crocus's vid.4119,
    # plcid.8) and files (agents.md) are not product titles and would only produce false candidates.
    # a sitemap carries the whole site: blogs, event listings, tag pages. Only a product-ish path
    # is a candidate, or a rival's news post becomes a "match" for a product with the same words.
    if not _product_like(path, last):
        return None
    if re.search(r"\.(md|xml|pdf|jpe?g|png|webp|gif|gz|txt|docx?)$", last, re.I):
        return None
    if re.match(r"^(vid|plcid|pid|cat|page|product)[-._]?\d+$", last, re.I):
        return None
    # the title comes from the most word-like segment: /p/<slug>/<code> and /<slug>/<id>.c put an
    # identifier last, and "pl-001bTM" is not a product name
    segs_h = [_humanise(sg) for sg in path.split("/") if sg]
    segs_h = [t for t in segs_h if len(t) >= 4 and re.search(r"[a-z]{3,}", t, re.I)]
    if not segs_h:
        return None
    title = max(segs_h, key=lambda t: len(re.findall(r"[A-Za-z]{2,}", t)) * 10 + len(t))
    return {"title": title, "url": u, "price": None, "sku": None}


def _search_hits(raw, page_url):
    """Product candidates out of one search results page: same-host links that are product pages."""
    txt = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else (raw or "")
    host = re.sub(r"^www\.", "", urllib.parse.urlsplit(page_url).hostname or "")
    out, seen = [], set()
    for m in re.finditer(r"""(?is)href\s*=\s*["']([^"'#]+)["']""", txt):
        u = urllib.parse.urljoin(page_url, m.group(1))
        parts = urllib.parse.urlsplit(u)
        if parts.scheme not in ("http", "https"):
            continue
        if re.sub(r"^www\.", "", parts.hostname or "") != host:
            continue
        u = urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ""))
        if u in seen:
            continue
        seen.add(u)
        c = _cand_for(u)
        if c:
            out.append(c)
        if len(out) >= SEARCH_HITS:
            break
    return out or None


def _relevant(hits, product_name, floor=0.5):
    """The results page's links that are worth scoring against the product at all.

    A shop's search answers with its own idea of "close enough": asking Crocus for bark nuggets returned
    nest baskets. Keeping only the links that share half the product's words (before the 0.8 bar that
    decides a suggestion) means a search that finds nothing useful says so, instead of seeding the
    matcher with unrelated pages."""
    out = []
    for h in hits or []:
        sc = match_score(product_name, h.get("title") or "")
        if sc is not None and sc >= floor:
            out.append(h)
    return out or None


def _render(url):
    """The page through the sweeper's headless browser, as bytes, or None. Used for search results that
    a plain fetch returns as an empty shell."""
    try:
        import sweep_clients as _sw
        page = _sw.render_with_browser(url, timeout=25)
        if page:
            return page.encode("utf-8", "replace")
    except Exception:
        return None
    return None


def search_candidates(site, product_name):
    """(candidates, via_url) from the site's own search for one product, or (None, None).

    The third discovery route, and the only one that works where a sitemap lists machine ids instead of
    slugs (Crocus `vid.N`) or where the shop has no feed at all. It is per product, so it is only tried
    for a product the catalogue could not place, and only within SEARCH_PER_SITE fetches a site."""
    base = origin(site)
    q = urllib.parse.quote_plus(product_name)
    rendered = False
    for tpl in SEARCH_PATHS:
        u = tpl.format(q=q)
        url = base + u if u.startswith("/") else u
        try:
            raw = get(url)
        except (urllib.error.URLError, OSError):
            continue
        time.sleep(FETCH_GAP_S)
        hits = _relevant(_search_hits(raw, url), product_name)
        if not hits and not rendered:
            # a search is the page most likely to be built by JavaScript (crocus answers 200 with a shell
            # and fills the results in after the fact), so the browser is tried once per product
            rendered = True
            page = _render(url)
            if page:
                hits = _relevant(_search_hits(page, url), product_name)
        if hits:
            return hits, url
    return None, None


def sitemap_candidates(site):
    base = origin(site)
    maps = []
    try:
        robots = get(f"{base}/robots.txt").decode("utf-8", "replace")
        maps = re.findall(r"(?im)^\s*sitemap:\s*(\S+)", robots)
    except (urllib.error.URLError, OSError):
        maps = []
    if not maps:
        maps = [f"{base}/sitemap.xml"]
    via = maps[0]
    urls, seen = [], set()
    queue = list(maps[:20])
    while queue and len(urls) < 60000:
        m = queue.pop(0)
        try:
            raw = get(m)
        except (urllib.error.URLError, OSError):
            continue
        time.sleep(FETCH_GAP_S)
        locs = _sitemap_locs(raw)
        if b"<sitemapindex" in raw[:4000]:
            # index: product maps first by name, then the rest
            locs.sort(key=lambda u: 0 if re.search(r"product|shop|item", u, re.I) else 1)
            queue = locs[:20] + queue
            continue
        # every map's URLs are collected and the product filter runs on each URL: a site can name its
        # product map anything (Dobbies: _msdyn365/sitemap/MDD1z), so the map's name cannot decide
        for u in locs:
            if u in seen or not u.startswith("http"):
                continue
            seen.add(u)
            urls.append(u)
    out = []
    for u in urls[:SITEMAP_URLS]:
        c =_cand_for(u)
        if c:
            out.append(c)
    return (out or None), via


def verify_url(url):
    """('ok'|'gone'|'unknown', detail, final_url) for a suggested page.

    A sitemap can outlive the pages it lists: Squires' plant_finder URLs now 301 to the homepage. A
    suggestion is only offered when its URL answers as the same product. 'unknown' (rate limit, timeout)
    keeps the suggestion rather than throwing away a good match on a bad minute; 'gone' (404/410, or a
    redirect that lands somewhere else) drops it, and its alternatives are tried in order. The final URL
    comes back with an 'ok', because a locale prefix is a URL to use, not a reason to reject a match."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*",
                                               "Accept-Language": "en-GB,en;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            final = r.geturl()
            r.read(2048)
        up, uf = urllib.parse.urlsplit(url), urllib.parse.urlsplit(final)
        if re.sub(r"^www\.", "", (up.hostname or "")) != re.sub(r"^www\.", "", (uf.hostname or "")):
            return "gone", f"redirected off-site to {uf.hostname}", None
        p1, p2 = up.path.rstrip("/"), uf.path.rstrip("/")
        if p1 and p2 != p1:
            # a locale or region prefix is not a moved page: endclothing answers /products/<slug> with
            # /en-eu/products/<slug>, the same product. Calling that "gone" threw away a perfect match for
            # every one of its 30 products (2026-12-29). The last segment is the product, so if it is the
            # same the page is the same page and the redirect target is the URL the watch should use.
            if p2.rsplit("/", 1)[-1] == p1.rsplit("/", 1)[-1]:
                return "ok", f"redirected to {p2}", final
            return "gone", f"redirected to {p2 or '/'}", None
        return "ok", "", final
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return "gone", f"HTTP {e.code}", None
        return "unknown", f"HTTP {e.code}", None
    except Exception as e:
        return "unknown", str(e)[:80], None


def catalogue(site, cap=None):
    """(candidates, route, via). Shopify feed first, sitemap second; (None, why, None) if neither."""
    c, via = shopify_candidates(site)
    if c:
        return (c[:cap] if cap else c), "shopify", via
    time.sleep(FETCH_GAP_S)
    c, via = sitemap_candidates(site)
    if c:
        return (c[:cap] if cap else c), "sitemap", via
    return None, "no product catalogue (no feed; sitemap without product pages)", None


ENSURE = """CREATE TABLE IF NOT EXISTS matches (id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    site TEXT NOT NULL, url TEXT, title TEXT, price REAL, sku TEXT, score REAL,
    state TEXT NOT NULL, alternatives TEXT, found_at TEXT NOT NULL,
    demo INTEGER NOT NULL DEFAULT 0, via TEXT, UNIQUE (client_id, product_id, site))"""


def run(con, client_slug, sites=None, dry=False, cap=None):
    con.execute(ENSURE)
    if "via" not in {r[1] for r in con.execute("PRAGMA table_info(matches)")}:
        con.execute("ALTER TABLE matches ADD COLUMN via TEXT")
    c = con.execute("SELECT id, slug FROM clients WHERE slug = ?", (client_slug,)).fetchone()
    if not c:
        print(f"no client {client_slug}", file=sys.stderr)
        return 1
    cid = c["id"]
    products = con.execute("SELECT id, code, name FROM products WHERE client_id = ? ORDER BY id",
                           (cid,)).fetchall()
    if not products:
        print(f"{client_slug} has no products on the grid yet", file=sys.stderr)
        return 1
    if not sites:
        sites = sorted({"https://" + host_of(r["url"]) for r in
                        con.execute("SELECT url FROM sources WHERE client_id = ? AND active = 1", (cid,))})
    if not sites:
        print(f"{client_slug} has no watches, so no target sites to search", file=sys.stderr)
        return 1
    for site in sites:
        h = host_of(site)
        cands, route, via = catalogue(site, cap)
        if cands:
            # a catalogue can be a list of URLs with no product names in them (office.co.uk:
            # /view/product/office_catalog/2,17/5507900078), which makes every candidate the same
            # title. That is not a catalogue we can match against, whatever its size.
            titles = {(c.get("title") or "").strip().lower() for c in cands}
            if len(cands) >= 50 and len(titles) < max(5, len(cands) // 10):
                print(f"{h}: {len(cands)} candidates but only {len(titles)} distinct names; "
                      f"asking the shop's own search instead", flush=True)
                cands, route, via = [], "search", None
        if not cands:
            # no feed and no usable sitemap is the case the search route was built for: a shop that names
            # its pages with machine ids, or publishes no catalogue at all. Matching starts empty and each
            # product asks the site's own search once.
            print(f"{h}: {route}; asking the shop's own search", flush=True)
            cands, route, via = [], "search", None
        t = now()
        n_sug = n_nf = n_keep = n_gone = n_search = 0
        search_misses = 0
        for p in products:
            old = con.execute("SELECT state FROM matches WHERE client_id = ? AND product_id = ? AND site = ?",
                              (cid, p["id"], h)).fetchone()
            if old and old["state"] in ("confirmed", "rejected"):
                n_keep += 1
                continue
            via_p = via
            sug, alts = best(p["name"], cands, p["code"], MATCH_THRESHOLD)
            if not sug and not dry and n_search < SEARCH_PER_SITE:
                # nothing in the catalogue fits: ask the shop's own search, which reaches the pages a
                # sitemap cannot name (machine ids) and the shops that publish no feed at all
                n_search += 1
                hits, via_s = search_candidates(site, p["name"])
                search_misses = 0 if hits else search_misses + 1
                if search_misses >= SEARCH_MISSES:
                    # two products in a row and the site's search found nothing: it is walled, script-only
                    # or answers somewhere else. Stop spending fetches on it for the rest of this run.
                    n_search = SEARCH_PER_SITE
                if hits:
                    s2, a2 = best(p["name"], hits, p["code"], MATCH_THRESHOLD)
                    if s2:
                        sug, alts, via_p = s2, a2, via_s
            if sug and not dry:
                verdict, _why, final = verify_url(sug["url"])
                if verdict == "ok" and final and final != sug["url"]:
                    sug = {**sug, "url": final}      # the redirect target is where the page lives
                if verdict == "gone":
                    n_gone += 1
                    picked = None
                    for a in alts:
                        if not a.get("url"):
                            continue
                        v2, _w2, f2 = verify_url(a["url"])
                        if v2 == "ok":
                            picked = {"title": a.get("title", ""), "url": f2 or a["url"],
                                      "price": a.get("price"), "sku": None, "score": a.get("score")}
                            break
                        if v2 == "gone":
                            continue
                    if picked:
                        alts = [a for a in alts if a.get("url") != picked["url"]]
                        sug = picked
                    else:
                        sug = None
            state = "suggested" if sug else "not_found"
            if not dry:
                if old:
                    con.execute("""UPDATE matches SET url=?, title=?, price=?, sku=?, score=?, state=?,
                                   alternatives=?, found_at=?, via=? WHERE client_id=? AND product_id=? AND site=?""",
                                (sug["url"] if sug else None, sug["title"] if sug else None,
                                 sug["price"] if sug else None, sug["sku"] if sug else None,
                                 sug["score"] if sug else None, state, json.dumps(alts), t, via_p,
                                 cid, p["id"], h))
                else:
                    con.execute("""INSERT INTO matches (client_id, product_id, site, url, title, price, sku,
                                   score, state, alternatives, found_at, via) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                                (cid, p["id"], h, sug["url"] if sug else None, sug["title"] if sug else None,
                                 sug["price"] if sug else None, sug["sku"] if sug else None,
                                 sug["score"] if sug else None, state, json.dumps(alts), t, via_p))
            if not dry:
                # one commit per product: a write transaction held open across the verify_url fetches
                # (seconds each) is what made a second discovery run die with "database is locked"
                con.commit()
            if sug:
                n_sug += 1
            else:
                n_nf += 1
        print(f"{h}: {route}, {len(cands)} candidates; {n_sug} suggested, {n_nf} not found, "
              f"{n_keep} already decided" + (f", {n_gone} page(s) gone" if n_gone else "")
              + (f", {n_search} search(es)" if n_search else ""), flush=True)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--client", required=True)
    ap.add_argument("--site", action="append", default=None)
    ap.add_argument("--cap", type=int, default=None, help="use only the first N candidates (debugging)")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--db", default=None)
    a = ap.parse_args()
    con = __import__("sqlite3").connect(a.db or DB, timeout=60)
    # another writer (the ten-minute sweep, a second discovery run) must wait rather than fail: with WAL
    # and a 60 s busy timeout the only cost of overlapping work is that one of them waits
    con.execute("PRAGMA busy_timeout = 60000")
    con.row_factory = __import__("sqlite3").Row
    return run(con, a.client, a.site, a.dry, a.cap)


if __name__ == "__main__":
    sys.exit(main())
