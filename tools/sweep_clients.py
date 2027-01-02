#!/usr/bin/env python3
"""The client sweeper: the thing that makes the platform's pages real.

Every watch in the database has a URL, an interval, a keep rule and a drop rule. This walks the watches that
are due, fetches each page, normalises it to lines, compares against the lines it saw last time, and writes
one event per change: what appeared, what disappeared, what the rules held back, and whether anything was
actually sent. Then it moves the watch's last_sweep and last_lines forward.

Design choices worth knowing:
  * state lives in the database, not a json file per client, so the platform and the sweeper cannot disagree
    about what a watch last saw.
  * one host is never hit more often than once every FIVE seconds, across every client and every watch. Two
    clients watching gov.uk must not add up to a hammer.
  * a fetch that fails is not a change. It is logged, the watch's state is left untouched, and the next run
    tries again; a broken source must never look like an empty page.
  * quiet hours are honoured at write time: inside the window the event is recorded with sent=0 and a why
    that says so, so "we held it" is a fact in the data rather than a promise on a page.

Usage:
  python3 tools/sweep_clients.py                 # one pass over everything due
  python3 tools/sweep_clients.py --all           # ignore intervals, sweep every active watch once
  python3 tools/sweep_clients.py --client slug    # one client (useful when a client reports a problem)
  python3 tools/sweep_clients.py --dry            # fetch and print, write nothing
"""
import argparse
import gzip
import threading
import subprocess
import tempfile
import hashlib
import html as _html
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
PRODUCT = os.path.dirname(HERE)
DB = os.environ.get("QW_DB") or os.path.join(PRODUCT, "platform", "data", "quietwatch.db")
LOG = os.environ.get("QW_SWEEP_LOG") or os.path.join(PRODUCT, "platform", "data", "sweep.log")
UA = "QuietWatch/0.2 (+client watcher; contact techyyy000@gmail.com)"
SNAPSHOTS = os.environ.get("QW_SNAPSHOT_DIR") or os.path.join(HERE, "..", "platform", "data", "snapshots")
SNAPSHOT_MAX_BYTES = 1_000_000     # one page, not a mirror
KEEP_PER_WATCH = 50                # snapshots kept per watch, newest first
HOST_SPACING_S = 5
SWEEP_WORKERS = 4         # how many watches are read at once; spacing per host still holds across them
MAX_LINES = 4000          # what we remember per watch: enough for a listing page, small enough for a row
FETCH_TIMEOUT = 30


def now():
    return datetime.now(timezone.utc)


def _stdout_is_log():
    """True when stdout is already the log file (cron runs `... >> sweep.log 2>&1`).

    Writing the line twice made every sweep appear twice in the log, which read like two sweeps running at
    once and sent me looking for a lock problem that did not exist (2027-01-01)."""
    try:
        a, b = os.fstat(sys.stdout.fileno()), os.stat(LOG)
        return a.st_dev == b.st_dev and a.st_ino == b.st_ino
    except (OSError, ValueError, AttributeError):
        return False


def log(msg):
    line = f'{now().strftime("%Y-%m-%dT%H:%M:%SZ")} {msg}'
    print(line, flush=True)
    if _stdout_is_log():
        return
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            f.write(line + "\n")
    except OSError:
        pass


def connect():
    import sqlite3
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=30000")
    return con


def ensure_columns(con):
    """last_lines is what makes a diff possible; add it to older databases in place."""
    cols = {r["name"] for r in con.execute("PRAGMA table_info(sources)")}
    if "last_lines" not in cols:
        con.execute("ALTER TABLE sources ADD COLUMN last_lines TEXT")
        con.commit()
    for col, decl in (("kind", "TEXT NOT NULL DEFAULT 'html'"), ("price_rule", "TEXT"),
                      ("last_error", "TEXT"),
                      ("error_kind", "TEXT"), ("error_count", "INTEGER NOT NULL DEFAULT 0"),
                      ("last_attempt", "TEXT"), ("paused_until", "TEXT"), ("etag", "TEXT"),
                      ("alert_below", "REAL"), ("alert_above", "REAL"), ("alert_currency", "TEXT"),
                      # a size turns one product into one variant ("this shoe in UK 9"), and
                      # price_note is how "we looked and that size is not on the page" is said out
                      # loud instead of being recorded as a neighbour's price
                      ("size", "TEXT"), ("price_note", "TEXT")):
        if col not in cols:
            con.execute(f"ALTER TABLE sources ADD COLUMN {col} {decl}")
            con.commit()
    con.execute("""CREATE TABLE IF NOT EXISTS prices (id INTEGER PRIMARY KEY,
                   client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                   source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
                   at TEXT NOT NULL, value REAL NOT NULL, line TEXT)""")
    con.execute("CREATE INDEX IF NOT EXISTS prices_source ON prices(source_id, id)")
    pcols = {r["name"] for r in con.execute("PRAGMA table_info(prices)")}
    if "currency" not in pcols:
        # what the page quoted in: without it a 1,328 in kroner sits in a column of pounds (NOTES §97)
        con.execute("ALTER TABLE prices ADD COLUMN currency TEXT")
    if "until" not in pcols:
        # the last day a quoted price holds, when the page says (a promotion is a fact with an end date)
        con.execute("ALTER TABLE prices ADD COLUMN until TEXT")
    con.commit()
    ecols = {r["name"] for r in con.execute("PRAGMA table_info(events)")}
    if "links" not in ecols:
        con.execute("ALTER TABLE events ADD COLUMN links TEXT NOT NULL DEFAULT '{}'")
        con.commit()


# ---------------------------------------------------------------- fetch + normalise

class FetchError(Exception):
    """A failed read, with the part that decides what to do about it: how bad, and how soon to retry.

    Not every failure is the same thing and treating them the same is how a watcher rots: a 404 is an
    answer, a Cloudflare challenge is a wall, a parked domain is a death, a timeout is the weather.
    """

    def __init__(self, kind, detail, retry_hours=1.0, permanent=False):
        super().__init__(detail)
        self.kind = kind                 # blocked | challenge | not_found | moved | tls | timeout | http
        self.detail = detail
        self.retry_hours = retry_hours
        self.permanent = permanent


# words a challenge page says and a real page does not
CHALLENGE_SIGNS = ("just a moment", "attention required", "checking your browser", "enable javascript and cookies",
                   "cf-chl", "captcha", "access denied", "request blocked", "are you a robot",
                   "performing security verification", "verifying you are human", "unusual traffic",
                   "verify you are human", "press and hold", "ray id", "target url returned error")

# A wall does not always come with an error status, and the free reader answers 200 with its own apology.
# These are checked against the top of the body, before anything is turned into lines: a wall recorded as a
# change is worse than a wall recorded as a wall, because it is *sent* to a client as news.
WALL_MARKERS = ("just a moment...", "performing security verification", "target url returned error",
                "verifying you are human", "attention required", "checking your browser",
                "enable javascript and cookies to continue", "unusual traffic from your computer")


def _wall_in_body(text):
    """True when the beginning of a 200 response is a bot wall rather than the page. The markers are phrased
    the way the walls themselves are, and only the first 1500 characters count, so a page that merely
    mentions bots somewhere is not thrown away."""
    low = (text or "")[:1500].lower()
    return sum(1 for m in WALL_MARKERS if m in low) >= 1


def _looks_like_challenge(headers, body):
    if (headers.get("cf-mitigated") or "").lower() == "challenge":
        return True
    if (headers.get("x-datadome") or headers.get("x-akamai-bot") or "").strip():
        return True
    low = (body or "")[:4000].lower()
    return any(sig in low for sig in CHALLENGE_SIGNS)


LOCAL_RENDER_PY = os.environ.get("QW_RENDER_PY", "/home/agent/.venv-render/bin/python")
LOCAL_RENDER_SCRIPT = os.path.join(HERE, "render_page.py")


def render_with_browser(url, timeout=None):
    """Get the page after JavaScript has run, in a real browser.

    Two backends, in order: a paid rendering service when QW_RENDER_URL/QW_RENDER_TOKEN are set (it costs
    per fetch), else the local Playwright Chromium that is already on this box for the site audit
    (`tools/render_page.py`, run through the Playwright venv's python; QW_RENDER_PY overrides the
    interpreter, QW_RENDER_LOCAL=0 turns the local backend off). Nothing loaded means `no_renderer`,
    never a pretend success. The local browser is what passes a Cloudflare managed challenge such as
    dobbies.com's; it does not pass an interactive verification, and the caller falls back to the reader.
    """
    base = os.environ.get("QW_RENDER_URL")
    token = os.environ.get("QW_RENDER_TOKEN")
    if base and token and "{url}" in base:
        # proxy-style unblocking service (ScraperAPI, ScrapingBee, ZenRows, ...): the URL is a GET
        # template with {url} and {key}; this is the paid route for sites that refuse a real browser
        tmpl = base.replace("{url}", urllib.parse.quote(url, safe="")).replace("{key}", token)
        try:
            with urllib.request.urlopen(urllib.request.Request(tmpl, headers={"User-Agent": UA}),
                                        timeout=FETCH_TIMEOUT * 2) as r:
                return r.read(4_000_000).decode("utf-8", "replace")
        except Exception as e:
            raise FetchError("render_failed", f"unblocker: {e.__class__.__name__}: {str(e)[:120]}", 2, False)
    if not base or not token:
        if os.environ.get("QW_RENDER_LOCAL", "1") != "0" and os.path.exists(LOCAL_RENDER_PY) and \
                os.path.exists(LOCAL_RENDER_SCRIPT):
            try:
                out = subprocess.run(
                    [LOCAL_RENDER_PY, LOCAL_RENDER_SCRIPT, url, str(int(timeout or FETCH_TIMEOUT))],
                    capture_output=True, text=True, timeout=(timeout or FETCH_TIMEOUT) + 20)
            except (OSError, subprocess.SubprocessError) as e:
                raise FetchError("render_failed", f"local browser: {str(e)[:100]}", 2, False)
            if out.returncode == 0 and out.stdout.strip():
                return out.stdout
            why = (out.stderr or "").strip().splitlines()[-1:] or ["empty page"]
            raise FetchError("render_failed", f"local browser: {why[0][:120]}", 2, False)
        raise FetchError("no_renderer", "kind=render but no renderer is configured (paid or local)", 24, False)
    req = urllib.request.Request(base, data=json.dumps({"url": url}).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f"Bearer {token}", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT * 2, context=ssl.create_default_context()) as r:
            return r.read(4_000_000).decode("utf-8", "replace")
    except Exception as e:
        raise FetchError("render_failed", f"{e.__class__.__name__}: {str(e)[:120]}", 2, False)


READER_BASE = os.environ.get("QW_READER_URL", "https://r.jina.ai/")


def read_with_jina(url, fmt=None):
    """A free reader that renders the page in its own browser and hands back text.

    Measured from this box: HTTP 200 on both Cloudflare-walled hosts, about 0.6s, and a documented free
    rate limit of 20 requests per 60 seconds per IP (x-ratelimit-limit: 20;w=60). That is enough for a
    handful of watches and no key is needed. The cost is a dependency: someone else's browser is doing
    the work, so it can start requiring a key, and that is why it is a per-watch choice, not the default.

    `fmt="html"` asks for the page's own HTML instead of markdown. That matters for the price: the
    structured reader (tagging.structured_price) needs the JSON-LD or the price meta tags, and the
    markdown the reader gives by default has neither, so a watch on the reader had no price of its own
    and fell back to guessing among the amounts in the text (NOTES §118).
    """
    headers = {"User-Agent": UA, "Accept": "text/plain"}
    if fmt:
        headers["X-Return-Format"] = fmt
    req = urllib.request.Request(READER_BASE + url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT * 2, context=ssl.create_default_context()) as r:
            return r.read(4_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise FetchError("reader_busy", "the free reader is rate limited (20/min)", 0.25, False)
        raise FetchError("reader_failed", f"reader HTTP {e.code}", 2, False)
    except Exception as e:
        raise FetchError("reader_failed", f"{e.__class__.__name__}: {str(e)[:100]}", 2, False)


INTERSTITIAL_SIGNS = ("refresh this page", "troubleshooting documentation", "checking your browser",
                      "just a moment", "enable javascript", "access denied",
                      "performing security verification", "target url returned error", "verifying you are human",
                      "unusual traffic", "warning: target url")


def _strip_entities(text):
    """Decode entities, then blank only the ones that survived decoding.

    The old code replaced every entity with a space *before* unescaping, so a page that wrote
    &#39; or &amp; had the character itself thrown away: "Jobseeker&#39;s" was stored as
    "Jobseeker s". Decoding first keeps the apostrophe; the blanking pass is only for stray
    entity-shaped noise left in a page."""
    text = _html.unescape(text)
    return re.sub(r"&(?:[a-z]+|#\d+);", " ", text)


def looks_like_a_page(lines):
    """The reader can answer 200 with a bot wall's apology. Content, not status, decides."""
    if not lines or len(lines) < 20:
        return False
    head = " ".join(lines[:40]).lower()
    return not any(sig in head for sig in INTERSTITIAL_SIGNS)


def _lines_from_markdown(text, url):
    """The reader answers in markdown, so links are [label](href) and headings are #."""
    links = {}
    for m in re.finditer(r"\[([^\]]{4,200})\]\((https?://[^)\s]+)\)", text):
        label = re.sub(r"\s+", " ", m.group(1)).strip()
        if label and not label.lower().startswith("image"):
            links.setdefault(label, urllib.parse.urljoin(url, m.group(2)))
    body = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)                 # images carry no meaning here
    body = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", body)             # keep the label, drop the target
    body = re.sub(r"(?m)^\s*#{1,6}\s*", "", body)
    body = re.sub(r"(?m)^\s*[-*+]\s+", "", body)
    lines = [re.sub(r"\s+", " ", l).strip() for l in body.split("\n")]
    return [l for l in lines if len(l) > 2 and not _boilerplate(l)][:MAX_LINES], links, None


class SameSiteRedirects(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only while it stays on the site it started from.

    A watch that quietly starts reading somebody else's page is the worst kind of success: it reports
    changes, so nobody looks. Parked domains and acquisitions both do this, and neither resolves to
    anything worth watching.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        want = urllib.parse.urlsplit(req.full_url).netloc.lower().lstrip("www.")
        got = urllib.parse.urlsplit(newurl).netloc.lower().lstrip("www.")
        if got and want != got:
            raise FetchError("moved", f"redirected off-site to {got}", 168, True)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(SameSiteRedirects,
                                     urllib.request.HTTPSHandler(context=ssl.create_default_context()))


class _PageState(threading.local):
    """The page this thread just fetched: raw HTML and final URL.

    It was a plain module dict until 2027-01-01, and the sweep reads several watches at once, so a thread
    that had no raw page of its own (a reader watch) read the raw HTML another worker had just fetched.
    That is where 535 kroner on an offspring watch came from: it was tower-london's Vans page in the next
    thread, and the price it published was booked against a completely different product (NOTES §118).
    One buffer per thread, never shared.
    """
    raw = None
    url = None

    def get(self, key, default=None):
        return getattr(self, key, default)

    def __getitem__(self, key):
        return getattr(self, key)

    def __setitem__(self, key, value):
        setattr(self, key, value)


LAST_PAGE = _PageState()   # set by fetch(); read right after, in the same thread


# A shop that answers 429 is not asking for a retry, it is asking for fewer reads. Six sweeps an hour over
# thirty watches on one host spent perrywood's allowance and left the demo blind for a day (2027-01-01), so
# a 429 now silences that host for the rest of the run and the queue moves on to the other shops.
HOST_BACKOFF_S = int(os.environ.get("QW_HOST_BACKOFF_S", str(45 * 60)))
HOST_CAP = int(os.environ.get("QW_HOST_CAP", "8"))     # reads per host per run, so one shop cannot eat it
# on disk, because a cron run is a new process every ten minutes: an in-memory backoff meant a host that
# said 429 was asked again six times an hour and never recovered (2027-01-01)
SWEEP_LOCK = os.environ.get("QW_SWEEP_LOCK") or (DB + ".sweep.lock")


def take_lock():
    """Hold an exclusive lock for this run, or return None when another sweep is still going.

    Cron starts a sweep every ten minutes and one full run measured 125 s for 108 watches, so they do not
    overlap yet - but there was nothing stopping them. Two sweeps at once would read every page twice, write
    two readings and two events for one change, and double the rate on a host that already asks us to slow
    down. The lock is next to the database, so the suite's scratch run never blocks the live one, and a
    crashed run releases it with its descriptor (2027-01-02)."""
    try:
        import fcntl
    except ImportError:                    # not a POSIX box: run unlocked rather than not at all
        return True
    try:
        handle = open(SWEEP_LOCK, "w")
    except OSError:
        return True
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    handle.write(f"{os.getpid()} {now().isoformat(timespec='seconds')}\n")
    handle.flush()
    return handle


HOST_SLOW_FILE = os.environ.get("QW_HOST_SLOW_FILE") or os.path.join(
    os.path.dirname(LOG), "host_slow.json")
try:
    with open(HOST_SLOW_FILE) as _f:
        HOST_SLOWED = {k: float(v) for k, v in __import__("json").load(_f).items()}
except (OSError, ValueError, AttributeError):
    HOST_SLOWED = {}
HOST_READS = {}                                        # host -> reads attempted this run
_host_lock = threading.Lock()


def host_slowed(host):
    with _host_lock:
        return HOST_SLOWED.get(host, 0.0) > time.time()


SLOWED_THIS_RUN = set()


def slow_down(host, seconds=None):
    """Leave this host alone for a while, and remember it for the next run."""
    SLOWED_THIS_RUN.add(host)
    with _host_lock:
        HOST_SLOWED[host] = time.time() + (seconds or HOST_BACKOFF_S)
        now_s = time.time()
        keep = {h: t for h, t in HOST_SLOWED.items() if t > now_s}
        try:
            os.makedirs(os.path.dirname(HOST_SLOW_FILE), exist_ok=True)
            tmp = HOST_SLOW_FILE + ".tmp"
            with open(tmp, "w") as f:
                __import__("json").dump(keep, f)
            os.replace(tmp, HOST_SLOW_FILE)
        except OSError:
            pass


def count_read(host):
    """False when this run has already spent its allowance on that host."""
    with _host_lock:
        HOST_READS[host] = HOST_READS.get(host, 0) + 1
        return HOST_READS[host] <= HOST_CAP


def _curl_http2(url):
    """(raw bytes, final url, content type) through curl --http2, or None if curl is missing or fails.

    curl is on the box already (the publish script uses it) and is the one HTTP/2 client the sweeper has;
    it is used only as a retry after a 429 on an html page, never as the first choice."""
    try:
        with tempfile.TemporaryDirectory() as td:
            body = os.path.join(td, "body")
            hdrs = os.path.join(td, "hdrs")
            out = subprocess.run(
                ["curl", "-sS", "--http2", "-L", "--compressed", "-m", str(FETCH_TIMEOUT),
                 "-A", UA, "-H", "Accept: */*", "-H", "Accept-Language: en-GB,en;q=0.9",
                 "-D", hdrs, "-o", body, "-w", "%{http_code} %{url_effective} %{content_type}", url],
                capture_output=True, text=True, timeout=FETCH_TIMEOUT + 5)
            parts = (out.stdout or "").strip().split(" ", 2)
            if len(parts) < 2 or parts[0] != "200":
                return None
            final = parts[1]
            ctype = parts[2] if len(parts) > 2 else ""
            with open(body, "rb") as f:
                raw = f.read(4_000_000)
            return raw, final, ctype
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def fetch(url, kind="html", etag=None):
    LAST_PAGE["raw"] = None
    ctx = ssl.create_default_context()
    headers = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "en-GB,en;q=0.9"}
    if etag:
        headers["If-None-Match"] = etag        # politeness: an unchanged page costs nothing to re-read
    req = urllib.request.Request(url, headers=headers)
    try:
        if kind == "render":
            page = render_with_browser(url)
            if _wall_in_body(page[:1500]):
                raise FetchError("challenge", "the browser returned a bot wall", 6, False)
            # fall through the same path as an html fetch: the raw page is kept (so the structured
            # price reader works on a main product page behind a wall too) and links stay clickable
            raw = page.encode("utf-8", "replace")
            ctype = "text/html; charset=utf-8"
            final = url
            new_etag = None
        if kind == "reader":
            # the reader answers 200 with its own apology when the wall holds, so content decides, not the
            # status: this is the path that put "Title: Just a moment..." into a client's feed.
            # Ask for the page's own HTML: the same request, and the only way the structured price reader
            # (JSON-LD, meta price) can work on a watch this box is blocked from (NOTES §118).
            handed = read_with_jina(url, fmt="html")
            if handed.lstrip()[:200].lower().startswith(("<!doctype html", "<html")):
                badge = handed.decode("utf-8", "replace") if isinstance(handed, bytes) else handed
                if _wall_in_body(badge[:4000]) or "target url returned error" in badge[:2000].lower():
                    raise FetchError("challenge", "the reader got the wall, not the page", 6, False)
                lines, links, _ = _lines_from_html(badge, url)
                if lines:
                    LAST_PAGE["raw"], LAST_PAGE["url"] = badge.encode("utf-8", "replace"), url
                    if len(lines) < 40:
                        # the HTML is the only route to the structured price, but on some shops it is a
                        # shell: endclothing's came back as 26 lines of banners and a cart, while its
                        # markdown carried the £29 and the style code (measured 2027-01-02). Keep the HTML
                        # as the page for the price reader, take the markdown's lines when they say more.
                        try:
                            md = read_with_jina(url)
                        except Exception:
                            md = None
                        if md:
                            mtext = md.decode("utf-8", "replace") if isinstance(md, bytes) else md
                            mlines, mlinks, _ = _lines_from_markdown(mtext, url)
                            if len(mlines) > 4 * len(lines) and not _wall_in_body(" ".join(mlines[:20])):
                                log(f"{urllib.parse.urlsplit(url).netloc}: {len(lines)} lines in the "
                                    f"reader's HTML, {len(mlines)} in its markdown, using the markdown")
                                return mlines, mlinks or links, None
                    return lines, links, None
            lines, links, _ = _lines_from_markdown(read_with_jina(url), url)
            if _wall_in_body(" ".join(lines[:20])) or "target url returned error" in " ".join(lines[:5]).lower():
                raise FetchError("challenge", "the reader got the wall, not the page", 6, False)
            # the same three-part answer as every other kind: the caller unpacks (lines, links, etag) and
            # a bare list made every reader sweep die on ValueError/TypeError instead of being compared
            return lines, links, None
        if kind != "render":
            with _opener.open(req, timeout=FETCH_TIMEOUT) as r:
                raw = r.read(4_000_000)
                ctype = r.headers.get("Content-Type", "")
                final = r.geturl()
                new_etag = r.headers.get("ETag")
    except urllib.error.HTTPError as e:
        if e.code == 429 and kind == "html":
            # Cloudflare answers 429 "local_rate_limited" to plain HTTP/1.1 clients on perrywood.co.uk
            # (a Shopify host) and 200 over HTTP/2: curl --http2 with the same UA gets the page. Python's
            # stdlib has no HTTP/2, so an html watch gets one retry through curl if curl is on the box.
            # Only on 429: a 403 wall or a 404 is the same answer over either protocol.
            got = _curl_http2(url)
            if got is not None:
                raw, final, ctype = got
                new_etag = None
                e = None
            else:
                slow_down(urllib.parse.urlsplit(url).netloc)
                # a 429 that even curl over HTTP/2 cannot get past is this box being told to come from
                # somewhere else, not the page being broken: perrywood.co.uk answered 429 to everything
                # from here for six hours and recorded twelve garden watches as "HTTP 429" the whole time
                # (2027-01-02). That is the free reader's job, so it says so and the reader takes over.
                raise FetchError("rate_limited", f"HTTP 429 from {urllib.parse.urlsplit(url).netloc}, "
                                                 f"not even over HTTP/2", 1, False)
        if e is not None:
            body = ""
            try:
                body = e.read(8000).decode("utf-8", "replace")
            except Exception:
                pass
            if e.code == 304:
                return None, {}, etag
            # a redirect to another host is a moved watch, whatever the destination answers with
            want = urllib.parse.urlsplit(url).netloc.lower().lstrip("www.")
            got = urllib.parse.urlsplit(getattr(e, "url", url) or url).netloc.lower().lstrip("www.")
            if got and want != got:
                raise FetchError("moved", f"redirected off-site to {got}", 168, True)
            if e.code in (404, 410):
                raise FetchError("not_found", f"HTTP {e.code}", 168, True)
            if e.code in (401, 403, 429, 503) and _looks_like_challenge(e.headers, body):
                raise FetchError("challenge", f"HTTP {e.code} bot challenge ({e.headers.get('server') or 'unknown'})",
                                 6, False)
            if e.code in (401, 403):
                raise FetchError("blocked", f"HTTP {e.code}", 12, False)
            raise FetchError("http", f"HTTP {e.code}", 1, False)
    except ssl.SSLError as e:
        raise FetchError("tls", f"TLS: {str(e)[:100]}", 12, False)
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLError):
            raise FetchError("tls", f"TLS: {str(e.reason)[:100]}", 12, False)
        raise FetchError("timeout" if "timed out" in str(e.reason) else "unreachable", str(e.reason)[:100], 1, False)

    # a watch that now redirects somewhere else is not the page it was pointed at
    want, got = urllib.parse.urlsplit(url).netloc.lower(), urllib.parse.urlsplit(final).netloc.lower()
    if want.lstrip("www.") != got.lstrip("www."):
        raise FetchError("moved", f"redirected off-site to {got}", 168, True)

    if kind in ("html", "render", "reader") and _wall_in_body(raw.decode("utf-8", "replace")):
        # the watch stays where it was: last_lines is not moved forward, so the next good read is compared
        # against the last real page instead of against a wall
        raise FetchError("challenge", "the page answered with a bot wall instead of itself", 6, False)

    links = {}
    LAST_PAGE["raw"], LAST_PAGE["url"] = raw, final
    if "json" in ctype or url.rstrip("/").endswith("/api"):
        text = json.dumps(json.loads(raw.decode("utf-8", "replace")), indent=0)
    else:
        page = raw.decode("utf-8", "replace")
        # keep the anchors before the tags go: a changed line that is a link is far more useful as a link,
        # which is the difference between "a consultation opened" and "here is the consultation"
        for m in re.finditer(r"(?is)<a\s[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", page):
            label = re.sub(r"(?s)<[^>]+>", " ", m.group(2))
            label = _strip_entities(label)
            label = re.sub(r"\s+", " ", label).strip()
            href = m.group(1).strip()
            if len(label) > 3 and href and not href.startswith(("javascript:", "#", "mailto:")):
                links.setdefault(label, urllib.parse.urljoin(url, href))
        text = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", page)
        text = re.sub(r"(?s)<!--.*?-->", " ", text)
        text = re.sub(r"(?s)<[^>]+>", "\n", text)
        text = _html.unescape(text)
    # numeric entities were surviving into the feed as "children&#39;s", which looks like a bug because it is
    lines = [_strip_entities(re.sub(r"\s+", " ", l)).strip() for l in text.split("\n")]
    return [l for l in lines if len(l) > 2 and not _boilerplate(l)][:MAX_LINES], links, new_etag


# Navigation furniture is on every page, so when it changes (or a page is read differently) it arrives
# as "news" that nobody wants in a morning brief. A line that IS one of these labels is dropped at
# normalisation, before the diff even sees it; the drop rule on a watch is for its own words. Two Dobbies
# events on 24-25 December went out as "Skip to main content / Search / My FavouritesCart items" this way.
BOILERPLATE_LINES = {
    "skip to main content", "skip to content", "skip navigation", "search", "site search", "menu",
    "close", "home", "back to top", "my account", "sign in", "log in", "basket", "your basket",
    "shopping basket", "my favourites", "wishlist", "accept all", "accept cookies", "toggle navigation",
}
BOILERPLATE_PARTS = ("my favouritescart", "cart items\")", "javascript is disabled")
# the shop's own buttons and nav labels ("Find in store", "Store Locator My Account @OffspringHQ",
# "Currency £ GBP") are one list shared with the sentence writer: platform/brieftext.py, NOTES §119
try:
    import brieftext as _bt_shared
    BOILERPLATE_LINES = BOILERPLATE_LINES | _bt_shared.FURNITURE_LINES
    BOILERPLATE_PARTS = BOILERPLATE_PARTS + _bt_shared.FURNITURE_PARTS
except Exception:
    pass


def _boilerplate(line):
    low = (line or "").strip().lower()
    return low in BOILERPLATE_LINES or any(p in low for p in BOILERPLATE_PARTS)


def _lines_from_html(page, url):
    """Same normaliser as fetch(), for pages we did not request ourselves (a rendering service)."""
    links = {}
    for m in re.finditer(r"(?is)<a\s[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", page):
        label = re.sub(r"(?s)<[^>]+>", " ", m.group(2))
        label = _strip_entities(label)
        label = re.sub(r"\s+", " ", label).strip()
        href = m.group(1).strip()
        if len(label) > 3 and href and not href.startswith(("javascript:", "#", "mailto:")):
            links.setdefault(label, urllib.parse.urljoin(url, href))
    text = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", page)
    text = re.sub(r"(?s)<!--.*?-->", " ", text)
    text = re.sub(r"(?s)<[^>]+>", "\n", text)
    text = _html.unescape(text)
    lines = [_strip_entities(re.sub(r"\s+", " ", l)).strip() for l in text.split("\n")]
    return [l for l in lines if len(l) > 2 and not _boilerplate(l)][:MAX_LINES], links, None


def fetch_feed(url):
    """RSS or Atom: a feed says what changed about itself, which beats diffing a page for it."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT, context=ssl.create_default_context()) as r:
            raw = r.read(4_000_000)
    except urllib.error.HTTPError as e:
        raise FetchError("not_found" if e.code in (404, 410) else "http", f"HTTP {e.code}",
                         168 if e.code in (404, 410) else 2, e.code in (404, 410))
    except urllib.error.URLError as e:
        raise FetchError("tls" if isinstance(e.reason, ssl.SSLError) else "unreachable", str(e.reason)[:100], 2,
                         False)
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        raise FetchError("bad_feed", f"not XML: {str(e)[:60]}", 12, False)
    out, links = [], {}
    for item in root.iter():
        tag = item.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        title = link = None
        for child in item:
            ctag = child.tag.split("}")[-1]
            if ctag == "title":
                title = (child.text or "").strip()
            elif ctag == "link":
                link = (child.get("href") or child.text or "").strip()
        if title:
            line = title if not link else f"{title}"
            out.append(line)
            if link:
                links[line] = urllib.parse.urljoin(url, link)
    if not out:
        raise FetchError("empty_feed", "feed parsed but has no items", 6, False)
    return out[:MAX_LINES], links, None


def links_for(lines, links):
    """Which of these lines are actually links, and where to. Exact match first, then containment, because
    listing pages wrap a title in a date or a tag."""
    found = {}
    for line in lines:
        if line in links:
            found[line] = links[line]
            continue
        for label, href in links.items():
            if len(label) > 12 and label in line:
                found[line] = href
                break
    return found


# the labeller lives in platform/tagging.py, shared with the platform and the brief: one definition of
# what a "price change" or a "deadline" is, so the archive filter and the brief count the same lines
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "platform"))
from tagging import (flags_for as tags_for, currency_of, extract_price,  # noqa: E402
                     promo_until, structured_price, visible_mismatch, availability)
import fx  # noqa: E402  # daily rates, cached on disk, never a reason for a sweep to fail
import notify as _notify  # noqa: E402  # #clients channel, best effort, never raises
from brieftext import (drop_noise as _drop_noise, chrome_lines as _chrome_lines,  # noqa: E402
                       furniture as _furniture)
# one definition of "one unit" and one of "site furniture", both in platform/brieftext.py


def record_price(con, r, lines, raw=None):
    """One row per price MOVEMENT, from the page just read.

    It gets a row only when the number differs from the last
    one stored, so the table holds a history of moves rather than a row every ten minutes. The first
    reading is stored too, so "we have a price" and "it changed" are both answerable.

    Which number, in order: the watch's own `price_rule` (a person chose it, so it always wins); the
    page's own structured product data (JSON-LD offers or a price meta tag, which is what a shop says
    the product costs and what makes a product page with a dozen amounts readable); and only then the
    unambiguous-text default (one distinct amount, no scale word, so a gov.uk line about "£4.4 million"
    or a listing with fifteen prices is still left alone rather than guessed at).

    When the watch is linked to a product in the grid, the product's name goes with it: a page that
    lists 40L and 60L variants has named prices, so the one carrying this product's size is this
    product's price rather than the cheapest of the two."""
    rule = (r["price_rule"] if "price_rule" in r.keys() else None) or ""
    want = None
    want_size = (r["size"] if "size" in r.keys() else None) or None
    if "product_id" in r.keys() and r["product_id"]:
        row = con.execute("SELECT name, size FROM products WHERE id = ?", (r["product_id"],)).fetchone()
        if row:
            want = row["name"]
            want_size = want_size or (row["size"] if "size" in row.keys() else None)
    found = None
    if rule:
        found = extract_price(lines, rule)
    else:
        if raw:
            try:
                found = structured_price(raw, want=want, want_size=want_size)
            except Exception:
                found = None
        if found and found[0] is None:
            # a size question the page answered with "not that size": that is an answer, not a miss.
            # Falling through to the text default here would record a neighbouring size's price on a
            # size run, which is the one thing this must never do.
            note = (found[1] or "")[:200]
            con.execute("UPDATE sources SET price_note = ? WHERE id = ?", (note, r["id"]))
            con.commit()
            log(f'{r["sid"]}: no price, {note}')
            return
        if not found:
            found = extract_price(lines, None)
    if not found:
        return
    value, line = found
    # what currency the page quoted in, and the same figure in pounds for comparing with other shops. A
    # number is only comparable in one currency; the reading keeps the page's own (NOTES §97).
    cur = (currency_of(raw) if raw else None) or ("GBP" if not rule else None) or "GBP"
    home_value, fx_note = fx.to_home(value, cur)
    if fx_note:
        line = (line or "") + f" ({fx_note.strip('()')})"
    until = promo_until(raw) if raw else None
    if until:
        try:
            from datetime import date
            d = date.fromisoformat(until)
            line = (line or "") + f" (promo until {d.strftime('%-d %b')})"
        except ValueError:
            until = None
    if "price_note" in r.keys() and r["price_note"]:
        con.execute("UPDATE sources SET price_note = NULL WHERE id = ?", (r["id"],))
        con.commit()
    # a number can be faithful to a page and still be wrong: tower-london.com publishes £1,328 for a
    # Dr Martens 1460 that every other shop sells for about £170, in its own JSON-LD. When the same
    # product has two or more other readings, a figure more than three times away from them is flagged
    # rather than presented as a price, and it does not fire an alert.
    outlier = ""
    if "product_id" in r.keys() and r["product_id"]:
        others = []
        for row in con.execute(
                """SELECT (SELECT value FROM prices p WHERE p.source_id = s.id ORDER BY p.id DESC LIMIT 1) AS value,
                          (SELECT currency FROM prices p WHERE p.source_id = s.id
                            ORDER BY p.id DESC LIMIT 1) AS cur
                   FROM sources s WHERE s.product_id = ? AND s.id != ? AND s.active = 1""",
                (r["product_id"], r["id"])):
            if not row["value"]:
                continue
            conv, _ = fx.to_home(row["value"], row["cur"] or "GBP")
            if conv is not None:                 # a shop in a currency we cannot convert is not a witness
                others.append(conv)
        if len(others) >= 2 and home_value is not None:
            others.sort()
            mid = others[len(others) // 2] if len(others) % 2 else (others[len(others) // 2 - 1]
                                                                  + others[len(others) // 2]) / 2
            if mid > 0 and (home_value > mid * 3 or home_value * 3 < mid):
                outlier = (f" (check this: {len(others)} other shops read between "
                           f"\u00a3{others[0]:,.2f} and \u00a3{others[-1]:,.2f})")
                line = (line or "") + outlier
    # a second opinion that does not need a rival shop: the page's own visible text. Only speaks when the
    # page repeats a figure and that figure is not the one we read.
    mismatch = visible_mismatch(lines, value, cur) if not rule else ""
    if mismatch:
        line = (line or "") + f" (check this: {mismatch}, not this figure)"
    # a price on a page nobody can buy from is not a rival's price. The reading stays in the history (the
    # page does publish the figure), but it says so where the doubt is read from, so the grid cell is muted,
    # the percentage is a dash and Lowest/Spread leave it out - the same path a clearance floor takes.
    if not rule and availability(raw) == "out":
        line = (line or "") + (" (check this: out of stock on this page in every size, so this is not a "
                               "price anybody can pay today)")
    last = con.execute("SELECT id, value, line, until, currency FROM prices WHERE source_id = ? "
                       "ORDER BY id DESC LIMIT 1", (r["id"],)).fetchone()
    if last and abs(float(last["value"]) - value) < 1e-9 and (last["currency"] or "GBP") == cur:
        # the price did not move, so it is not a new row; but the line that explains it can change
        # ("£1,328 for UK 6" when yesterday's row said the page's default size), and a label nobody
        # updates is how a size reading gets misread later. Same price, better words, same row.
        if (line or "")[:200] != (last["line"] or "") or (until or None) != (last["until"] or None):
            con.execute("UPDATE prices SET line = ?, until = ?, currency = ? WHERE id = ?",
                        ((line or "")[:200], until, cur, last["id"]))
            con.commit()
        return
    prev_value = None
    if last:
        prev_value, _ = fx.to_home(float(last["value"]), last["currency"] or "GBP")
        if prev_value is None:
            prev_value = float(last["value"])      # no rate for the old currency: compare like with like
    if last and last["until"] and not until:
        # the previous reading was a promotion and this one is not: that is why the number moved, so
        # say it rather than letting a silent jump to full price look like a rival's choice today
        line = (line or "") + " (the promotion has ended)"
    con.execute("INSERT INTO prices (client_id, source_id, at, value, line, until, currency) "
                "VALUES (?,?,?,?,?,?,?)",
                (r["client_id"], r["id"], now().isoformat(timespec="seconds"), value,
                 (line or "")[:200], until, cur))
    con.commit()
    if not outlier and not mismatch:
        _cv, _pv, _acur = _for_alert(r, home_value, value, cur, prev_value)
        _price_alert(con, r, _cv, _pv, _acur)


def _for_alert(r, home_value, shop_value, shop_cur, prev_home):
    """(reading, previous, currency) in the currency the client set their alert in.

    An alert is a number a person typed, so it means what its currency says: 1000 DKK is not 1000 pounds.
    Readings are compared in pounds internally, so the threshold's currency is reached from there. When
    that currency has no rate (offline with a cold cache) the comparison falls back to pounds and the alert
    says "£" rather than pretending a kroner figure was honoured.
    """
    acur = ((r["alert_currency"] if "alert_currency" in r.keys() else None) or "GBP").upper()
    if acur == "GBP":
        return home_value if home_value is not None else shop_value, prev_home, "GBP"
    conv, _ = fx.from_home(home_value, acur)
    if conv is not None:
        prev, _ = fx.from_home(prev_home, acur)
        return conv, prev, acur
    if (shop_cur or "GBP").upper() == acur:
        # the shop quotes in the alert's own currency, so no rate is needed for the reading itself
        return shop_value, None, acur
    return home_value if home_value is not None else shop_value, prev_home, "GBP"


def _money(v, cur=None):
    """The figure with its own sign: "kr 1,328.00" for a kroner alert, "£1,328.00" for a pound one."""
    try:
        return fx.money(float(v), (cur or "GBP").upper())
    except (TypeError, ValueError):
        return ""


def _price_alert(con, r, value, prev, cur="GBP"):
    """A crossing of the client's own threshold becomes a change in the feed, through the same rules as
    everything else: recorded always, sent unless it lands inside quiet hours.

    Crossing, not "is over": the row fires when the price moves from one side of the number to the other
    (or on the first reading, if that is already the side they asked about), so a product that sits under
    the alert for a week is one event, not one every sweep."""
    below = r["alert_below"] if "alert_below" in r.keys() else None
    above = r["alert_above"] if "alert_above" in r.keys() else None
    if below is None and above is None:
        return
    if value is None:
        return
    why = None
    if below is not None and value <= float(below) and (prev is None or prev > float(below)):
        why = f"at or under your alert of {_money(below, cur)}"
    elif above is not None and value >= float(above) and (prev is None or prev < float(above)):
        why = f"at or over your alert of {_money(above, cur)}"
    if not why:
        return
    text = f"Now {_money(value, cur)}, {why}" + (f" (was {_money(prev, cur)})" if prev is not None else "")
    quiet = in_quiet_hours(r)
    reason = "price alert; held inside quiet hours" if quiet else "the price alert you asked for"
    # write only the columns this database has: `flags`/`links` arrived after the first database existed,
    # and an alert must not fail on an old one
    cols = {c[1] for c in con.execute("PRAGMA table_info(events)")}
    row = {"client_id": r["client_id"], "source_id": r["id"],
           "detected_at": now().isoformat(timespec="seconds"), "url": r["url"],
           "added": json.dumps([text]), "removed": "[]", "held": "[]",
           "sent": 0 if quiet else 1, "why": reason}
    if "links" in cols:
        row["links"] = json.dumps({text: r["url"]})
    if "flags" in cols:
        row["flags"] = json.dumps(["price"])
    con.execute(f"INSERT INTO events ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                tuple(row.values()))
    con.commit()


def digest(lines):
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()[:16]


def classify(lines, keep_rule, drop_rule):
    """Split the changed lines into what the client asked to see and what they asked never to see.

    A watch with no keep rule used to send every changed line, which on a shop page means the related-product
    carousel, the "8 others are looking at this" counter and the page's own timing chatter. With no rule, a
    line is sent when it says something a person can act on - a price, availability, a date, a launch, a move
    (the tags in tagging.py) - and the rest is held, where the feed still shows it and the client can promote
    the kind of line they do want (Jonas, 2027-01-02: "even the sent ones are not really useful").
    """
    has_rule = bool((keep_rule or "").strip())
    try:
        keep = re.compile(keep_rule or ".", re.I)
    except re.error:
        keep = re.compile(".")
    try:
        drop = re.compile(drop_rule or r"(?!x)x", re.I)
    except re.error:
        drop = re.compile(r"(?!x)x")
    sent, held = [], []
    for line in lines:
        if drop.search(line):
            held.append(line)
        elif keep.search(line) and (has_rule or tags_for([line])):
            sent.append(line)
        else:
            held.append(line)   # did not match keep: not noise, but not what they asked for either
    return sent, held



def save_snapshot(event_id, raw, url):
    """File the page that produced a change, so a client asking "are you sure that is what it said" gets the
    page, not our word for it. On disk as gzip, not in the database: a page is not a row and must not slow
    the queries that are."""
    if not raw:
        return None
    os.makedirs(SNAPSHOTS, exist_ok=True)
    path = os.path.join(SNAPSHOTS, f"{int(event_id)}.html.gz")
    with gzip.open(path, "wb") as f:
        f.write(raw[:SNAPSHOT_MAX_BYTES])
    return path


def baseline_path(source_id):
    return os.path.join(SNAPSHOTS, f"base-{int(source_id)}.html.gz")


def save_baseline(source_id, raw):
    """File the page as it was on the FIRST read, so "what did it say when we started watching" has an
    answer a client can open, not just a memory. Written once: a later re-baseline (lines cleared by hand)
    must not lose the page the client was first shown."""
    if not raw or os.path.exists(baseline_path(source_id)):
        return None
    os.makedirs(SNAPSHOTS, exist_ok=True)
    with gzip.open(baseline_path(source_id), "wb") as f:
        f.write(raw[:SNAPSHOT_MAX_BYTES])
    return baseline_path(source_id)


def prune_snapshots(con, source_id, keep=KEEP_PER_WATCH):
    """Keep the newest `keep` pages for one watch and delete the files of the rest. Events are untouched: a
    change without its snapshot still says what changed, it just cannot show the page."""
    ids = [r["id"] for r in con.execute(
        "SELECT id FROM events WHERE source_id = ? ORDER BY detected_at DESC, id DESC", (source_id,))]
    gone = 0
    for eid in ids[keep:]:
        path = os.path.join(SNAPSHOTS, f"{int(eid)}.html.gz")
        try:
            os.unlink(path)
            gone += 1
        except OSError:
            pass
    return gone


def in_quiet_hours(client):
    """The client's quiet window in their own timezone; a change inside it is recorded but not sent."""
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(client["timezone"] or "Europe/Copenhagen")
    except Exception:
        tz = timezone.utc
    t = now().astimezone(tz).strftime("%H:%M")
    a, b = (client["quiet_from"] or "18:00"), (client["quiet_to"] or "07:00")
    return (a <= t or t < b) if a > b else (a <= t < b)


# ---------------------------------------------------------------- the sweep

def due_sources(con, all_=False, client_slug=None, limit=None):
    q = """SELECT s.*, c.slug AS client_slug, c.timezone, c.quiet_from, c.quiet_to, c.max_alerts
           FROM sources s JOIN clients c ON c.id = s.client_id
           WHERE s.active = 1 AND c.status != 'closed'"""
    args = []
    if client_slug:
        q += " AND c.slug = ?"
        args.append(client_slug)
    # least recently attempted first, so the per-host allowance in a run rotates across that host's
    # watches instead of always reading the eight whose slugs sort first (2027-01-01)
    q += " ORDER BY c.slug, COALESCE(s.last_attempt, ''), s.sid"
    rows = con.execute(q, args).fetchall()
    if all_:
        return rows[:limit] if limit else rows
    out = []
    t = now()
    for r in rows:
        if not r["last_sweep"]:
            out.append(r)
            continue
        try:
            last = datetime.fromisoformat(r["last_sweep"])
        except ValueError:
            out.append(r)
            continue
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        paused = r["paused_until"] if "paused_until" in r.keys() else None
        if paused:
            try:
                if datetime.fromisoformat(paused) > t:
                    continue                      # waiting out a wall or a human pause
            except ValueError:
                pass
        if t - last >= timedelta(minutes=max(10, int(r["interval_min"] or 60))):
            out.append(r)
    return out[:limit] if limit else out


READER_DISABLED = os.environ.get("QW_READER_DISABLED", "") not in ("", "0", "false")


def read_source(r, kind):
    """One read, with a real browser and the free reader as automatic fallbacks.

    A wall should not need a human and a config edit to get past on the first night: a plain fetch that
    is challenged goes to the local headless Chromium (a real browser, which passes a managed JS
    challenge), and if that fails, the free reader (lighter, but no raw page and it loses on the harder
    walls). A plain fetch that comes back as a JS shell with almost no text is treated the same way: the
    page was readable and still told us nothing. Whichever route works is written to `sources.kind` by
    the caller so later sweeps cost one request. If none does, the wall stands and is recorded as before.
    """
    if kind == "feed":
        return fetch_feed(r["url"]) + (None,)
    if kind == "reader":
        # a watch already on the free reader: when the reader is handed a wall or is rate limited, the
        # real browser on this box is the better route and takes over for good, instead of the watch
        # sitting out a week of backoff against the same wall
        try:
            return fetch(r["url"], kind="reader") + (None,)
        except FetchError as e:
            if e.kind not in ("challenge", "blocked", "reader_busy", "reader_failed"):
                raise
            log(f'{r["client_slug"]}/{r["sid"]}: the free reader did not get through ({e.kind}), trying a real browser')
            try:
                lines, links, _ = fetch(r["url"], kind="render")
            except FetchError as e2:
                log(f'{r["client_slug"]}/{r["sid"]}: the browser did not get through either ({e2.kind})')
                raise e
            log(f'{r["client_slug"]}/{r["sid"]}: the browser got through, using it from now on')
            return lines, links, None, "render"
    etag = r["etag"] if "etag" in r.keys() else None
    wall = None
    try:
        lines, links, etag, switched = fetch(r["url"], kind=kind, etag=etag) + (None,)
    except FetchError as e:
        if kind != "html" or e.kind not in ("challenge", "blocked", "rate_limited"):
            raise
        wall = e
    if wall is None:
        if lines is None:                      # 304: the page said nothing changed, so there is no page
            return lines, links, etag, switched
        if kind == "html" and len(lines) < 40:
            log(f'{r["client_slug"]}/{r["sid"]}: only {len(lines)} lines, looks like a JS shell, trying a browser')
            try:
                rl, rlinks, _ = fetch(r["url"], kind="render")
                if len(rl) > max(40, 2 * len(lines)):
                    log(f'{r["client_slug"]}/{r["sid"]}: the browser got a real page, using it from now on')
                    return rl, rlinks, None, "render"
            except FetchError as e2:
                log(f'{r["client_slug"]}/{r["sid"]}: the browser did not get through either ({e2.kind})')
        return lines, links, etag, switched
    # a wall: a real browser first (it gets past a managed JS challenge and keeps the raw page),
    # then the free reader (lighter, but no raw page and it loses on the harder walls)
    log(f'{r["client_slug"]}/{r["sid"]}: {wall.kind} on a plain fetch, trying a real browser')
    try:
        lines, links, _ = fetch(r["url"], kind="render")
        log(f'{r["client_slug"]}/{r["sid"]}: the browser got through, using it from now on')
        return lines, links, None, "render"
    except FetchError as e2:
        log(f'{r["client_slug"]}/{r["sid"]}: the browser did not get through either ({e2.kind})')
    if READER_DISABLED:
        raise wall
    log(f'{r["client_slug"]}/{r["sid"]}: trying the free reader')
    try:
        lines, links, _ = fetch(r["url"], kind="reader")
    except FetchError as e2:
        log(f'{r["client_slug"]}/{r["sid"]}: the reader did not get through either ({e2.kind})')
        raise wall
    if not looks_like_a_page(lines):
        log(f'{r["client_slug"]}/{r["sid"]}: the reader returned an apology, not the page')
        raise wall
    return lines, links, None, "reader"     # the caller writes the switch


PAUSE_KINDS = ("challenge", "blocked", "not_found", "moved", "tls", "no_renderer")


def record_failure(con, r, err, dry=False):
    """A read that failed: remembered on the watch, backed off, and never fatal to the run.

    This was called from `sweep_one` long before it existed, so any unexpected exception - and any page
    that answered 304, which crashed the caller - took down the whole sweep instead of one watch (found
    2026-12-28 while probing). A failure is per watch: the rest of the clients' pages still get swept.
    """
    kind = getattr(err, "kind", "unknown") or "unknown"
    detail = (getattr(err, "detail", None) or str(err))[:200]
    hours = float(getattr(err, "retry_hours", 1.0) or 1.0)
    log(f'{r["client_slug"]}/{r["sid"]}: {kind}: {detail}')
    if dry:
        return "error"
    count = (int(r["error_count"] or 0) if "error_count" in r.keys() else 0) + 1
    args = [now().isoformat(timespec="seconds"), detail, kind, count, r["id"]]
    if kind in PAUSE_KINDS:
        # a wall or a dead page is not retried every hour: quiet for at least an hour, and longer as the
        # failures add up, so a site that refuses us is not hammered by our own cron
        wait = min(168.0, max(hours, 1.0) * min(count, 8))
        con.execute("UPDATE sources SET last_attempt = ?, last_error = ?, error_kind = ?, "
                    "error_count = ?, paused_until = ? WHERE id = ?",
                    [args[0], args[1], args[2], args[3],
                     (now() + timedelta(hours=wait)).isoformat(timespec="seconds"), args[4]])
    else:
        # the weather: recorded, not paused, tried again on the normal interval
        con.execute("UPDATE sources SET last_attempt = ?, last_error = ?, error_kind = ?, "
                    "error_count = ? WHERE id = ?", args)
    con.commit()
    return "error"


def sweep_one(con, r, dry=False):
    """Fetch, compare, write. Returns 'changed', 'no change', 'baseline' or 'error'."""
    sid = f'{r["client_slug"]}/{r["sid"]}'
    if not dry:
        con.execute("UPDATE sources SET checks = COALESCE(checks, 0) + 1 WHERE id = ?", (r["id"],))
        con.commit()
    kind = (r["kind"] if "kind" in r.keys() else "html") or "html"
    try:
        lines, link_map, new_etag, switched = read_source(r, kind)
        page_url = r["url"]
        uk_switch = False
        if switched:
            if not dry:
                con.execute("UPDATE sources SET kind = ? WHERE id = ?", (switched, r["id"]))
                con.commit()
            log(f'{sid}: switched to {switched} for good')
        # A shop prices per market: tower-london answers this box in kroner and a US address in dollars, and
        # its UK price is a different number (Vans Old Skool: £51 here, 535 kr converted to £59.61 there).
        # The client is a UK shop, so ask for the UK price: Shopify markets answer to ?country=GB. One extra
        # read, once per watch, and if the shop ignores the parameter nothing changes (NOTES §120).
        if not switched and kind != "feed" and "country=" not in (r["url"] or "").lower():
            _raw0 = LAST_PAGE.get("raw")
            _cur0 = (currency_of(_raw0) if _raw0 else None) or ""
            if _cur0.upper() not in ("", "GBP"):
                _uk_url = r["url"] + ("&" if "?" in r["url"] else "?") + "country=GB"
                try:
                    _ukrow = {k: r[k] for k in r.keys()}
                    _ukrow["url"] = _uk_url
                    _ukrow["etag"] = None
                    _l2, _k2, _e2, _s2 = read_source(_ukrow, kind)
                    _cur2 = ((currency_of(LAST_PAGE.get("raw")) if LAST_PAGE.get("raw") else None) or "").upper()
                except Exception as _e:
                    log(f'{sid}: could not ask for the UK price ({_e})')
                    _l2, _cur2 = None, ""
                if _l2 and _cur2 == "GBP":
                    lines, link_map, new_etag, page_url, uk_switch = _l2, _k2, _e2, _uk_url, True
                    log(f'{sid}: the page quoted {_cur0.upper()}; the UK price is at {_uk_url}, so that is the '
                        f'watch URL from now on')
                    if not dry:
                        con.execute("UPDATE sources SET url = ? WHERE id = ?", (_uk_url, r["id"]))
                        con.commit()
        if lines is None:                                  # 304: the page said nothing changed
            if not dry:
                con.execute("UPDATE sources SET last_sweep = ?, last_attempt = ?, error_kind = NULL, "
                            "error_count = 0, last_error = NULL WHERE id = ?",
                            (now().isoformat(timespec="seconds"), now().isoformat(timespec="seconds"), r["id"]))
                con.commit()
            return "no change"
    except FetchError as e:
        return record_failure(con, r, e, dry)
    except Exception as e:
        return record_failure(con, r, FetchError("unknown", f"{e.__class__.__name__}: {str(e)[:120]}", 1), dry)

    if not dry:
        try:
            record_price(con, r, lines, raw=LAST_PAGE.get("raw"))
        except Exception as e:
            log(f'{sid}: price not recorded ({e})')   # a price is a bonus, never the reason a sweep fails

    h = digest(lines)
    prev_lines = []
    if r["last_lines"]:
        try:
            prev_lines = json.loads(r["last_lines"])
        except Exception:
            prev_lines = []
    if uk_switch:
        # the lines are the UK page's now, so comparing them with the kroner page's would be one huge fake
        # "the page changed" in the client's feed
        log(f'{sid}: re-baselining on the UK page')
        prev_lines = []
    if (prev_lines and (r["kind"] if "kind" in r.keys() else "") == "reader"
            and prev_lines[0].startswith("Title: ") and lines and not lines[0].startswith("Title: ")):
        # a reader watch used to be diffed on the reader's markdown; it now gets the page's own HTML,
        # so the two line shapes share almost nothing and comparing them would be one huge fake "the
        # page changed" in the client's feed. Re-baseline instead (NOTES §118).
        log(f'{sid}: reader now hands back the page\'s own HTML, re-baselining on it')
        prev_lines = []

    if not prev_lines:
        log(f'{sid}: baseline, {len(lines)} lines, hash {h}')
        if not dry:
            try:
                save_baseline(r["id"], LAST_PAGE.get("raw"))
            except Exception as e:
                log(f'{sid}: baseline snapshot not written ({e})')   # the watch is still armed
            con.execute("""UPDATE sources SET last_sweep = ?, last_hash = ?, last_lines = ?, last_attempt = ?,
                           etag = ?, last_error = NULL, error_kind = NULL, error_count = 0,
                           paused_until = NULL WHERE id = ?""",
                        (now().isoformat(timespec="seconds"), h, json.dumps(lines),
                         now().isoformat(timespec="seconds"), new_etag, r["id"]))
            con.commit()
        return "baseline"

    if r["last_hash"] == h:
        if not dry:
            con.execute("""UPDATE sources SET last_sweep = ?, last_attempt = ?, etag = ?, last_error = NULL,
                           error_kind = NULL, error_count = 0, paused_until = NULL WHERE id = ?""",
                        (now().isoformat(timespec="seconds"), now().isoformat(timespec="seconds"),
                         new_etag, r["id"]))
            con.commit()
        return "no change"

    old = set(prev_lines)
    new = set(lines)
    added = [l for l in lines if l not in old]
    removed = [l for l in prev_lines if l not in new]
    # a figure that moved by one digit is a rounding artifact of the page, not news: "Save 19%" re-rendered
    # as "Save 20%", "629,00 kr" as "628,00 kr", "1.329,00 kr" as "1.330,00 kr" (Jonas, 2026-12-29: "plus
    # minus 1 kroner is likely just an artifact"). Such a pair is dropped from the diff before anything is
    # classified, so it neither fires an alert nor takes a line in the brief. Reproduced in NOTES §112.
    chrome = _chrome_lines(con, r)
    _n0 = len(added) + len(removed)
    # the shop's own buttons and counters, whether or not they are on every page: "CLOUD,
    # getAggregateRating, 4ms" changes on every read and is never news (NOTES §119)
    added = [l for l in added if not _furniture(l) and l not in chrome]
    removed = [l for l in removed if not _furniture(l) and l not in chrome]
    if len(added) + len(removed) < _n0:
        log(f'{sid}: {_n0 - len(added) - len(removed)} line(s) left out as site furniture '
            f'({urllib.parse.urlsplit(r["url"] or "").netloc})')
    added, removed, noise_pairs = _drop_noise(added, removed)
    if (chrome or _n0) and not added and not removed:
        # the whole difference was the site's own furniture: nothing happened to this product, so there is
        # no event, and the baseline moves on rather than reporting it again every ten minutes
        log(f'{sid}: only site furniture differed, no event')
        if not dry:
            con.execute("UPDATE sources SET last_sweep = ?, last_hash = ?, last_lines = ?, last_attempt = ?, "
                        "last_error = NULL, error_kind = NULL, error_count = 0, paused_until = NULL WHERE id = ?",
                        (now().isoformat(timespec="seconds"), h, json.dumps(lines),
                         now().isoformat(timespec="seconds"), r["id"]))
            con.commit()
        return "no change"
    sent, held = classify(added + removed, r["keep_rule"], r["drop_rule"])
    quiet = in_quiet_hours(r)
    sent_now = bool(sent) and not quiet
    if quiet and sent:
        why = f"held inside quiet hours ({r['quiet_from']}-{r['quiet_to']}); {len(sent)} line(s) will go out after"
    elif sent:
        why = f"matched the keep rule: {r['keep_rule'] or '.'}"
    elif added or removed:
        # say which of the two it was: "every line matched the drop rule" was printed even when nothing had
        # matched any rule at all, which made the feed look arbitrary
        changed = added + removed
        dropped = 0
        if r["drop_rule"]:
            try:
                rx = re.compile(r["drop_rule"], re.I)
                dropped = sum(1 for l in changed if rx.search(l))
            except re.error:
                dropped = 0
        rest = len(changed) - dropped
        if dropped and not rest:
            why = "page changed but every line matched the drop rule"
        elif dropped:
            why = (f"page changed; {dropped} line(s) matched the drop rule, "
                   f"{rest} matched nothing in this watch's pattern")
        else:
            why = "page changed; nothing in it matched this watch's pattern"
    else:
        why = "page changed"
    if noise_pairs and not added and not removed:
        log(f'{sid}: {noise_pairs} line(s) differed by a rounding, no change worth an event')
    else:
        log(f'{sid}: changed, +{len(added)} -{len(removed)} lines, {len(sent)} to send, '
            f'{len(held)} held{", quiet hours" if quiet else ""}'
            + (f" ({noise_pairs} rounding pair(s) left out)" if noise_pairs else ""))
    if dry:
        for line in sent[:3]:
            log(f"   would send: {line[:110]}")
        return "noise" if noise_pairs and not added and not removed else "changed"

    if noise_pairs and not added and not removed:
        # the only difference was one digit ... the reading itself is kept by record_price; the baseline has to
        # move on, or the same one-digit difference would be re-reported on every sweep for ever
        log(f'{sid}: {noise_pairs} line(s) differed by one unit, no change worth an event')
        con.execute("UPDATE sources SET last_sweep = ?, last_hash = ?, last_lines = ?, last_attempt = ?, "
                    "last_error = NULL, error_kind = NULL, error_count = 0, paused_until = NULL WHERE id = ?",
                    (now().isoformat(timespec="seconds"), h, json.dumps(lines),
                     now().isoformat(timespec="seconds"), r["id"]))
        con.commit()
        return "noise"

    _cur = con.execute("""INSERT INTO events (client_id, source_id, detected_at, url, added, removed, held, sent,
                   why, links, flags) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (r["client_id"], r["id"], now().isoformat(timespec="seconds"), page_url,
                 json.dumps(added[:60]), json.dumps(removed[:60]), json.dumps(held[:60]),
                 1 if sent_now else 0, why, json.dumps(links_for(added, link_map)),
                 json.dumps(tags_for(added + held))))
    try:
        save_snapshot(_cur.lastrowid, LAST_PAGE.get("raw"), LAST_PAGE.get("url") or r["url"])
        prune_snapshots(con, r["id"])
    except OSError as e:
        log(f'{sid}: snapshot not written ({e})')   # the change is recorded either way
    con.execute("UPDATE sources SET last_sweep = ?, last_hash = ?, last_lines = ?, last_attempt = ?, "
                "last_error = NULL, error_kind = NULL, error_count = 0, paused_until = NULL WHERE id = ?",
                (now().isoformat(timespec="seconds"), h, json.dumps(lines),
                 now().isoformat(timespec="seconds"), r["id"]))
    con.commit()
    return "changed"


class HostGate:
    """One read per host per HOST_SPACING_S, enforced across every worker.

    Politeness is per host, not per run: five seconds between two requests to the same shop is the thing
    that keeps an IP unblocked, and it says nothing about two different shops. The old loop slept between
    every pair of watches and so spent most of a large sweep asleep waiting on a host it was not reading.
    """

    def __init__(self, spacing=None):
        self.spacing = HOST_SPACING_S if spacing is None else spacing
        self.next_at = {}
        self.lock = threading.Lock()

    def take(self, host):
        """Block until this host may be read, then reserve the next slot. Returns at once when free."""
        while True:
            if self.try_take(host):
                return
            with self.lock:
                wait = self.next_at.get(host, 0.0) - time.time()
            time.sleep(min(max(wait, 0.01), 0.25))   # short naps, so a freed slot is picked up promptly

    def try_take(self, host):
        """Reserve the next slot for this host if it is free right now; False if it is not."""
        with self.lock:
            now_s = time.time()
            if self.next_at.get(host, 0.0) > now_s:
                return False
            self.next_at[host] = now_s + self.spacing
            return True


def sweep_rows(rows, workers=None, dry=False, opener=None, spacing=None):
    """Read every due watch, up to `workers` at a time, with one connection per worker.

    A connection is not shared between threads (sqlite3 objects belong to the thread that made them), so
    each worker opens its own; the writes are short and WAL plus the 30 s busy timeout handles the overlap.
    A watch that fails is recorded and does not end the run (NOTES §93).
    """
    workers = max(1, int(workers or SWEEP_WORKERS))
    opener = opener or connect
    gate = HostGate(spacing)
    counts = {"changed": 0, "no change": 0, "baseline": 0, "error": 0, "noise": 0, "deferred": 0,
              "other": 0}
    lock = threading.Lock()
    queue = list(rows)
    taken = [False] * len(queue)
    pos_lock = threading.Lock()

    def next_job():
        """The first watch whose host is free right now, or None when the queue is empty.

        First-come order inside a host, but a worker never sits on a host it has just read: it moves on to
        another shop and comes back, which is the whole point of having workers (the first cut walked the
        list in order and put four workers to sleep on the same three shops).
        """
        with pos_lock:
            for i, r in enumerate(queue):
                if taken[i]:
                    continue
                host = urllib.parse.urlsplit(r["url"]).netloc
                if host_slowed(host):
                    # the shop asked us to slow down earlier in this run: leave it for the next one, which
                    # is kinder than retrying it now and losing the whole host for the hour
                    taken[i] = True
                    return ("deferred", r)
                if gate.try_take(host):
                    taken[i] = True
                    return r
            return None

    def work():
        con = opener()
        try:
            idle = 0
            while True:
                r = next_job()
                if isinstance(r, tuple):
                    with lock:
                        counts["deferred"] += 1
                    log(f'{r[1]["client_slug"]}/{r[1]["sid"]}: left for the next run, '
                        f'{urllib.parse.urlsplit(r[1]["url"]).netloc} asked us to slow down')
                    continue
                if r is None:
                    with pos_lock:
                        if all(taken):
                            return
                    idle += 1
                    time.sleep(min(0.05 * idle, 0.5))
                    continue
                idle = 0
                host = urllib.parse.urlsplit(r["url"]).netloc
                if not count_read(host):
                    with lock:
                        counts["deferred"] += 1
                    log(f'{r["client_slug"]}/{r["sid"]}: left for the next run, this run has read '
                        f'{HOST_CAP} pages on {host}')
                    continue
                try:
                    out = sweep_one(con, r, dry)
                except Exception as e:                  # one watch, never the run
                    log(f'{r["client_slug"]}/{r["sid"]}: sweep failed ({e.__class__.__name__}: {e})')
                    out = "error"
                with lock:
                    counts[out if out in counts else "other"] += 1
        finally:
            try:
                con.close()
            except Exception:
                pass

    if workers == 1:
        work()
    else:
        threads = [threading.Thread(target=work, daemon=True) for _ in range(min(workers, len(queue)))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    return counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="ignore intervals and sweep every active watch")
    ap.add_argument("--client", default=None, help="only this client slug")
    ap.add_argument("--limit", type=int, default=None, help="at most this many watches")
    ap.add_argument("--dry", action="store_true", help="fetch and report, write nothing")
    ap.add_argument("--workers", type=int, default=None,
                    help=f"watches read at once (default {SWEEP_WORKERS}, QW_SWEEP_WORKERS); "
                         f"{HOST_SPACING_S}s between two reads on the same host always applies")
    a = ap.parse_args()

    if not os.path.exists(DB):
        log(f"no database at {DB}: run platform/seed.py first")
        return 1
    lock = take_lock()
    if lock is None:
        log("another sweep is still running, so this run does nothing (it will be read by the next one)")
        return 0
    con = connect()
    ensure_columns(con)
    rows = due_sources(con, a.all, a.client, a.limit)
    if not rows:
        log("nothing due")
        con.close()
        return 0
    con.close()

    counts = sweep_rows(rows, a.workers, a.dry)
    log(f"swept {len(rows)} watches: {counts['changed']} changed, {counts['no change']} unchanged, "
        f"{counts['noise']} rounding only, {counts['baseline']} baseline, {counts['error']} errors"
        + (f", {counts['deferred']} left for a later run" if counts["deferred"] else ""))
    if HOST_SLOWED:
        now_s = time.time()
        # say which is which: a host slowed by an earlier run was skipped, not refused, and reading that
        # as "asked us in this run" made a quiet sweep look like a fight (2027-01-01)
        asked = sorted(h for h, t in HOST_SLOWED.items() if t > now_s and h in SLOWED_THIS_RUN)
        carried = sorted(h for h, t in HOST_SLOWED.items() if t > now_s and h not in SLOWED_THIS_RUN)
        if asked:
            log(f"shops that asked us to slow down in this run: {', '.join(asked)}")
        if carried:
            log(f"still left alone from an earlier run: {', '.join(carried)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
