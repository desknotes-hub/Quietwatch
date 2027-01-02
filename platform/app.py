#!/usr/bin/env python3
"""Quiet Watch platform: the central page clients go to.

Design decisions, and why:
  * stdlib only. This box has no Flask and no FastAPI, and a web app that needs a pip install to start is a
    web app that falls over on the one night nobody is watching. http.server plus sqlite3 is enough for
    well under a hundred users, and everything here is readable in one sitting.
  * server-rendered HTML, no JavaScript required. The product is "a page that tells you what changed"; it
    should load on a phone in a bad signal area, which also means no framework and no build step.
  * accounts are username and passphrase, not magic links. Email is a notification, never a dependency:
    a client must be able to log in when their mail is down or our sender is rate limited.
  * every query a client can reach is filtered by their own client_id on the server side. The token feed is
    a separate path with its own secret, for clients who want the data in their own tooling.

Run:   python3 platform/app.py --port 8099          (binds 127.0.0.1; put a TLS proxy in front)
Seed:  python3 platform/seed.py                    (creates the DB and prints one password per account)
"""
import argparse
import csv
import hashlib
import hmac
import math
import html
import io
import json
import os
import re
import secrets
import sqlite3
import sys
import time
import traceback
import ipaddress
import socket
import urllib.error
import urllib.parse
from xml.sax.saxutils import escape
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# the one place a line is given a kind; the sweeper writes the same labels at capture time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tagging import tag_line, flags_for, count_kinds, words, KINDS  # noqa: E402
import brieftext  # noqa: E402  one plain sentence per change, shared with tools/build_digests.py
import notify as _notify  # noqa: E402  # the #clients channel; never raises, never in the repo

HERE = os.path.dirname(os.path.abspath(__file__))
PRODUCT = os.path.dirname(HERE)   # assets/ and fonts/ live beside platform/, shared with the public site
DB = os.environ.get("QW_DB") or os.path.join(HERE, "data", "quietwatch.db")
SECRET_FILE = os.environ.get("QW_SECRET") or os.path.join(HERE, "data", "secret.key")
SCHEMA = os.path.join(HERE, "schema.sql")
SESSION_DAYS = 7


# ---------------------------------------------------------------- storage

_SCHEMA_OK = False


def db():
    global _SCHEMA_OK
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=30000")   # a slow discovery run must be waited for, not failed on
    if not _SCHEMA_OK:
        ensure_schema(con)
        _SCHEMA_OK = True
    return con


def passphrase():
    """Four words and two digits: something a person can read off a screen and type on a phone."""
    sys.path.insert(0, HERE)
    from seed import passphrase as make
    return make()


def ensure_schema(con):
    """Columns added after the first database existed. Cheap, idempotent, and it means a live platform
    never needs a migration step that somebody has to remember to run."""
    cols = {r[1] for r in con.execute("PRAGMA table_info(users)")}
    ecols = {r[1] for r in con.execute("PRAGMA table_info(events)")}
    if "links" not in ecols:
        con.execute("ALTER TABLE events ADD COLUMN links TEXT NOT NULL DEFAULT '{}'")
        con.commit()
    for col, decl in (("note", "TEXT"), ("note_by", "TEXT"), ("note_at", "TEXT"), ("flags", "TEXT"),
                      ("demo", "INTEGER NOT NULL DEFAULT 0")):
        if col not in ecols:
            con.execute(f"ALTER TABLE events ADD COLUMN {col} {decl}")
    for table in ("requests", "client_notes"):
        tcols = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        if "demo" not in tcols:
            con.execute(f"ALTER TABLE {table} ADD COLUMN demo INTEGER NOT NULL DEFAULT 0")
    con.commit()
    for row in con.execute("SELECT id, added, held FROM events WHERE flags IS NULL").fetchall():
        try:
            lines = json.loads(row[1] or "[]") + json.loads(row[2] or "[]")
        except Exception:
            lines = []
        con.execute("UPDATE events SET flags = ? WHERE id = ?", (json.dumps(flags_for(lines)), row[0]))
    con.commit()
    if "seen_at" not in cols:
        con.execute("ALTER TABLE users ADD COLUMN seen_at TEXT")
        con.commit()
    if "role" not in cols:
        con.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'member'")
        con.execute("UPDATE users SET role = 'owner' WHERE is_operator = 0")
        con.commit()
    # the sweeper's failure ladder and the pause control live on sources; the pages that read them must
    # work on a database the sweeper has not touched yet
    con.execute("""CREATE TABLE IF NOT EXISTS digests (id INTEGER PRIMARY KEY,
                   client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                   day TEXT NOT NULL, at TEXT NOT NULL, body TEXT NOT NULL, opened_at TEXT,
                   UNIQUE (client_id, day))""")
    # a share link: a token that opens one change or one day's brief without an account, with an expiry.
    # Separate table rather than a column on the token, because these are meant to leak: they get pasted into
    # WhatsApp, and revoking one must not touch the feed the client's own tooling polls.
    con.execute("""CREATE TABLE IF NOT EXISTS shares (id INTEGER PRIMARY KEY,
                   client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                   kind TEXT NOT NULL, ref TEXT NOT NULL, token TEXT NOT NULL UNIQUE,
                   created_by TEXT, created TEXT NOT NULL, expires_at TEXT NOT NULL,
                   opened INTEGER NOT NULL DEFAULT 0, revoked INTEGER NOT NULL DEFAULT 0)""")
    # one row per price MOVEMENT, not per sweep: a product that sits at 12.50 for a month is one row,
    # and the table stays small enough to keep in the same file as everything else. The first reading
    # is stored too, so "we have a price" and "it changed" are both answerable.
    con.execute("""CREATE TABLE IF NOT EXISTS prices (id INTEGER PRIMARY KEY,
                   client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                   source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
                   at TEXT NOT NULL, value REAL NOT NULL, line TEXT)""")
    con.execute("CREATE INDEX IF NOT EXISTS prices_source ON prices(source_id, id)")
    prcols = {r[1] for r in con.execute("PRAGMA table_info(prices)")}
    if "currency" not in prcols:
        # what the page quoted in; a column of pounds that silently holds kroner is worse than two columns
        con.execute("ALTER TABLE prices ADD COLUMN currency TEXT")
        con.commit()
    if "until" not in prcols:
        # the last day a quoted price holds, when the page says so (a promotion is a fact with a date)
        con.execute("ALTER TABLE prices ADD COLUMN until TEXT")
        con.commit()
    # item 1, the CSV half: a client's own product list, and a link from a watch to one product. A cell
    # of the price grid is "this product, on this competitor's host", so the link is what makes a watch
    # a cell; a watch with no product stays a plain watch and only shows on /prices.
    con.execute("""CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY,
                   client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                   code TEXT, name TEXT NOT NULL, created TEXT NOT NULL,
                   demo INTEGER NOT NULL DEFAULT 0)""")
    # discovery (item 1's matching half): one row per (product, target site). suggested waits for one
    # click on /grid; confirmed has become an ordinary watch; rejected is remembered; not_found is retried.
    con.execute("""CREATE TABLE IF NOT EXISTS matches (id INTEGER PRIMARY KEY,
                   client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                   product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
                   site TEXT NOT NULL, url TEXT, title TEXT, price REAL, sku TEXT, score REAL,
                   state TEXT NOT NULL, alternatives TEXT, found_at TEXT NOT NULL,
                   demo INTEGER NOT NULL DEFAULT 0, UNIQUE (client_id, product_id, site))""")
    mcols = {r[1] for r in con.execute("PRAGMA table_info(matches)")}
    if "via" not in mcols:
        con.execute("ALTER TABLE matches ADD COLUMN via TEXT")
        con.commit()
    con.execute("""CREATE TABLE IF NOT EXISTS views (id INTEGER PRIMARY KEY,
                   client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                   name TEXT NOT NULL, qs TEXT NOT NULL, created_by TEXT, created TEXT NOT NULL,
                   UNIQUE (client_id, name))""")
    # a request raised by the operator while looking as a client is a test of the flow, not something
    # the client asked for; it is kept on the record but hidden from their pages (item 0, 2026-12-27)
    rcols = {r[1] for r in con.execute("PRAGMA table_info(requests)")}
    if "visible_to_client" not in rcols:
        con.execute("ALTER TABLE requests ADD COLUMN visible_to_client INTEGER NOT NULL DEFAULT 1")
        con.commit()
    scols = {r[1] for r in con.execute("PRAGMA table_info(sources)")}
    for col, decl in (("kind", "TEXT NOT NULL DEFAULT 'html'"), ("price_rule", "TEXT"),
                      ("product_id", "INTEGER"), ("alert_below", "REAL"), ("alert_above", "REAL"), ("alert_currency", "TEXT"),
                      ("last_error", "TEXT"), ("error_kind", "TEXT"),
                      ("error_count", "INTEGER NOT NULL DEFAULT 0"), ("last_attempt", "TEXT"),
                      ("paused_until", "TEXT"), ("etag", "TEXT"), ("checks", "INTEGER NOT NULL DEFAULT 0"),
                      # a size makes one watch mean one variant ("this shoe in UK 9"), and price_note
                      # carries the page's answer when it does not have that size at all
                      ("size", "TEXT"), ("price_note", "TEXT")):
        if col not in scols:
            con.execute(f"ALTER TABLE sources ADD COLUMN {col} {decl}")
    pcols = {r[1] for r in con.execute("PRAGMA table_info(products)")}
    if "size" not in pcols:
        # the size a product is compared in, when the product itself has one (shoes, not compost)
        con.execute("ALTER TABLE products ADD COLUMN size TEXT")
    con.commit()


def secret():
    os.makedirs(os.path.dirname(SECRET_FILE), exist_ok=True)
    if not os.path.exists(SECRET_FILE):
        with open(SECRET_FILE, "w") as f:
            f.write(secrets.token_hex(32))
        os.chmod(SECRET_FILE, 0o600)
    return open(SECRET_FILE).read().strip()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32)
    return salt, h.hex()


def check_pw(pw, salt, expected):
    return hmac.compare_digest(hash_pw(pw, salt)[1], expected)


# ---------------------------------------------------------------- html shell

NAV = [("/", "Overview"), ("/brief", "Brief"), ("/events", "Changes"), ("/sources", "Watches"),
       ("/prices", "Prices"), ("/grid", "Grid"), ("/numbers", "Numbers"), ("/requests", "Requests"),
       ("/team", "Team"), ("/docs", "Your data")]


def asset_version(name):
    """A hash of the file, so the URL changes when the file does. Learned the hard way: a cached copy of an
    old theme.css makes a page look broken and there is no way to see why from here."""
    if name == "manifest.webmanifest":
        import hashlib as _h
        return _h.sha256(b"quietwatch-manifest-v1" + str(os.path.getmtime(os.path.join(HERE, "app.py"))).encode()
                         ).hexdigest()[:10]
    try:
        st = os.stat(os.path.join(HERE, name) if os.path.exists(os.path.join(HERE, name))
                     else os.path.join(PRODUCT, "assets", name))
        key = f"{name}:{st.st_mtime_ns}:{st.st_size}"
    except OSError:
        return "0"
    return hashlib.sha256(key.encode()).hexdigest()[:10]


def page(title, body, user=None, nav=True, here=None):
    """`here` decides which nav item is lit. Guessed from the page title when a view does not say."""
    if here is None:
        guess = {"Search": "/search", "Brief": "/brief", "Changes": "/events", "Watches": "/sources", "Numbers": "/numbers",
                 "Prices": "/prices", "Grid": "/grid",
                 "Requests": "/requests",
                 "Your data": "/docs", "All clients": "/admin", "Not found": None,
                 "Brief archive": "/brief"}
        here = guess.get(title, "/")
    links = ""
    if user:
        def link(href, text):
            if href == "/events" and user.get("unseen"):
                text = f'{text}<b class="badge">{user["unseen"]}</b>'
            return f'<a href="{href}"{" aria-current=page" if here == href else ""}>{text}</a>'
        nav = [x for x in NAV if x[0] != "/team" or user.get("role") == "owner" or user["is_operator"]]
        links = "".join(link(h, t) for h, t in nav)
        if user["is_operator"]:
            links += link("/admin", "All clients")
        # search from wherever you are: the one thing you want when you half-remember a phrase and cannot
        # remember which watch said it
        links += ('<form method=get action="/search" class="barfind" role="search">'
                  '<input name=q placeholder="search" aria-label="Search changes, requests and notes">'
                  '<button class="onlysr">Search</button></form>')
    right = ""
    if user:
        right = (f'<a class="who" href="/account" title="your account and passphrase">'
                 f'{html.escape(user["username"])}</a>'
                 f'<form method="post" action="/logout" class="inline">'
                 f'<input type="hidden" name="csrf" value="{user["csrf"]}">'
                 f'<button class="quiet">Sign out</button></form>')
    head = (f'<header class="bar"><b>Quiet <i>Watch</i></b>{links}'
            f'<span style="flex:1"></span>{right}</header>') if nav else ""
    banner = ""
    if user and user.get("view_as"):
        banner = (f'<div class="viewas">Viewing as <b>{esc(user["view_slug"])}</b>, as an operator. '
                  f'You can pause their watches and raise a request as them; both are recorded against '
                  f'<b>{esc(user["username"])}</b>, not the client. '
                  f'<a href="/admin/view?clear=1">Back to all clients</a></div>')
    # sticky as one object. The previous attempt stuck both pieces separately with two hand-typed offsets,
    # which is why the banner crept up a few pixels the moment the page scrolled
    bar = (f'<div class="topstack{" withviewas" if banner else ""}">{head}{banner}</div>'
           if (head or banner) else "")
    return (f"<!doctype html><html lang=en><head><meta charset=utf-8>"
            f"<meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)} · Quiet Watch</title>"
            f'<meta name="theme-color" content="#04070b">'
            f'<link rel="manifest" href="/manifest.webmanifest?v={asset_version("manifest.webmanifest")}">'
            f'<link rel="icon" href="/assets/qw-icon.svg?v={asset_version("qw-icon.svg")}" type="image/svg+xml">'
            f'<link rel="apple-touch-icon" href="/assets/qw-icon.svg">'
            f'<link rel="stylesheet" href="/theme.css?v={asset_version('theme.css')}"></head><body>'
            f'<div class="city"></div><div class="grain"></div>{bar}<main>{body}</main></body></html>')


def esc(v):
    return html.escape("" if v is None else str(v))


def rows_to_html(rows, cols, empty="Nothing here yet."):
    if not rows:
        return f'<p class="mut">{esc(empty)}</p>'
    head = "".join(f"<th>{esc(c[1])}</th>" for c in cols)
    body = ""
    for r in rows:
        cells = "".join(f"<td>{c[2](r)}</td>" for c in cols)
        body += f"<tr>{cells}</tr>"
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


# ---------------------------------------------------------------- sessions

def current_user(handler):
    cookie = handler.headers.get("Cookie", "")
    m = re.search(r"qw_sid=([A-Za-z0-9_-]+)", cookie)
    if not m:
        return None
    con = db()
    row = con.execute("""SELECT u.id, u.username, u.is_operator, u.client_id, u.role, u.seen_at,
                                s.sid, s.expires
                         FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.sid = ?""",
                      (m.group(1),)).fetchone()
    con.close()
    if not row or row["expires"] < now():
        return None
    u = dict(row)
    u["csrf"] = hmac.new(secret().encode(), (u["sid"] + ":csrf").encode(), hashlib.sha256).hexdigest()[:24]
    u["view_as"] = None
    u["view_slug"] = None
    if u["is_operator"]:
        vm = re.search(r"qw_view=(\d+)", cookie)
        if vm:
            con = db()
            v = con.execute("SELECT id, slug, name FROM clients WHERE id = ?", (int(vm.group(1)),)).fetchone()
            con.close()
            if v:
                u["view_as"], u["view_slug"] = v["id"], v["slug"]
    # the answer to "do I need to check this today": a count, not a hope
    scope = u["view_as"] or u["client_id"]
    q = "SELECT COUNT(*) c FROM events WHERE detected_at > ?"
    args = [u["seen_at"] or "1970-01-01T00:00:00+00:00"]
    if scope:
        q += " AND client_id = ?"
        args.append(scope)
    con = db()
    u["unseen"] = con.execute(q, args).fetchone()["c"]
    con.close()
    return u


def cid_of(u):
    """Which client's data this request should show. Operator with no view set means "all of them"."""
    return u["view_as"] or u["client_id"]


def require_client(u):
    if u is None:
        return None
    return u["client_id"]


# ---------------------------------------------------------------- views

def view_login(err=""):
    body = f"""<h1>Sign in</h1>
{'<p class="warn">' + esc(err) + '</p>' if err else ''}
<form method=post action=/login class="card login">
<label>Username</label><input name=username autofocus autocapitalize=none>
<label>Passphrase</label><input name=password type=password>
<p><button>Sign in</button></p>
</form>
<p class="hint">Lost your passphrase? Ask us and we will set a new one. There is no reset email, on purpose.</p>"""
    return page("Sign in", body, nav=False)


def fmt_price(v):
    """A price as a person writes it: 12.50, 1,299.00, 0.1385 for the sub-pound ones."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return ""
    return f"{v:,.2f}" if v >= 1 else f"{v:.4f}"


def human_when(iso):
    """22 Dec · 17:42, in the reader's own sense of time (stored UTC, displayed as-is but unambiguous)."""
    try:
        d = datetime.fromisoformat(iso)
    except Exception:
        return esc(iso or "")
    return f'{d.strftime("%d %b")} · {d.strftime("%H:%M")}'


def mark_terms(text, rule):
    """Wrap the words that matched the keep rule. Escaping happens per segment, so a page cannot smuggle
    markup in through the highlight, and a broken regex degrades to plain text rather than a 500."""
    if not rule:
        return esc(text)
    try:
        rx = re.compile(rule, re.I)
    except re.error:
        return esc(text)
    out, pos = [], 0
    for m in rx.finditer(text):
        if m.start() == m.end() or m.end() <= pos:
            continue
        out.append(esc(text[pos:m.start()]))
        out.append(f"<mark>{esc(m.group(0))}</mark>")
        pos = m.end()
    out.append(esc(text[pos:]))
    return "".join(out)


SNAP_DIR = os.environ.get("QW_SNAPSHOT_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                            "data", "snapshots")
# A snapshot is a remote page kept word for word, so it is served under a CSP sandbox: no scripts, no
# forms, an opaque origin. The client can read what the page said; the page cannot run anything here.


def snapshot_path(eid):
    return os.path.join(SNAP_DIR, f"{int(eid)}.html.gz")


def has_snapshot(eid):
    return os.path.exists(snapshot_path(eid))


def baseline_snapshot_path(source_id):
    # the page as it was on the first read; written once by the sweeper (tools/sweep_clients.save_baseline)
    return os.path.join(SNAP_DIR, f"base-{int(source_id)}.html.gz")


def has_baseline(source_id):
    return os.path.exists(baseline_snapshot_path(source_id))


_SWEEPER_MOD = {}


def _sweeper():
    """tools/sweep_clients.py, loaded once: the lines view must cut the page the same way the sweeper did,
    or the highlighted line would not be the line that changed."""
    if "m" in _SWEEPER_MOD:
        return _SWEEPER_MOD["m"]
    import importlib.util
    spec = importlib.util.spec_from_file_location("qw_sweep_view",
                                                  os.path.join(PRODUCT, "tools", "sweep_clients.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    _SWEEPER_MOD["m"] = m
    return m


def snapshot_lines_view(raw, row, url):
    """The kept page as text, with the changed lines shown in their place on the page.

    Why not an overlay on the real page: the snapshot is served in a CSP sandbox with no scripts, which is
    what keeps a stranger's HTML from running on our origin. Marking lines needs no script: the page goes
    through the same normaliser the sweeper used, then the reported lines are found in it and shown in a
    window with the lines around them. A window rather than the whole page: a JD Sports product page is 821
    lines and the changed one can be anywhere, so "the first 400" would be a view that hides the answer.
    """
    try:
        lines, _, _ = _sweeper()._lines_from_html(raw, url or "")
    except Exception:
        lines = []
    def norm(x):
        return re.sub(r"\s+", " ", x or "").strip().lower()
    added = [html.unescape(x).strip() for x in json.loads(row["added"] or "[]")]
    removed = [html.unescape(x).strip() for x in json.loads(row["removed"] or "[]")]
    want, got = {norm(x) for x in added}, {norm(x) for x in removed}
    if not lines:
        return ('<p class="empty">The page was kept, but no readable lines could be taken from it: it may be a '
                'page that draws everything with a script. <a href="/snapshot?id=%d">Open the page itself</a>'
                '.</p>' % int(row["id"]))
    matched = [i for i, l in enumerate(lines) if norm(l) in want]
    if not added and removed:
        # a change that was only lines leaving the page: they are not on this page to mark, so show them
        gone = "".join(f'<li class="was"><s>{esc(x)}</s></li>' for x in removed)
        return (f'<p class="hint">This change was {len(removed)} line(s) that left the page. They are not on '
                f'the page below because they are no longer on it.</p>'
                f'<ul class="lines pagelines">{gone}</ul>'
                f'<p class="hint"><a href="/snapshot?id={int(row["id"])}">Open the page as it is now</a>.</p>')
    if not matched:
        return (f'<p class="hint">None of the {len(added)} reported line(s) appears as a line of this page\'s '
                f'text: a reported line can be a fragment (a size, a price read from the page\'s data) rather '
                f'than a sentence, and a line can also be a join of two. '
                f'<a href="/snapshot?id={int(row["id"])}">Open the page itself</a> to see it in full.</p>')
    spans, before, after = [], 12, 12
    for i in matched[:6]:
        a, b = max(0, i - before), min(len(lines), i + after + 1)
        if spans and a <= spans[-1][1]:
            spans[-1] = (spans[-1][0], max(spans[-1][1], b))
        else:
            spans.append((a, b))
    out = []
    for n, (a, b) in enumerate(spans):
        if n:
            out.append('<li class="gap" aria-hidden="true">…</li>')
        for i in range(a, b):
            l = lines[i]
            if i in matched:
                out.append(f'<li class="hl"><mark>{esc(l)}</mark></li>')
            elif norm(l) in got:
                out.append(f'<li class="was"><s>{esc(l)}</s></li>')
            else:
                out.append(f"<li>{esc(l)}</li>")
    body = (f'<p class="hint">{len(matched)} line(s) of this page are the change that was reported '
            f'(marked), with {before} lines either side so you can see where they sit. '
            f'{len(lines)} lines in the whole page.</p>'
            f'<ul class="lines pagelines">' + "".join(out) + "</ul>")
    if len(matched) > 6:
        body += (f'<p class="hint">Showing 6 of {len(matched)} matching lines. '
                 f'<a href="/snapshot?id={int(row["id"])}">Open the page itself</a> for all of it.</p>')
    return body



def event_links(r):
    """The label -> URL map captured when the page was fetched, or an empty map."""
    try:
        return json.loads(r["links"] or "{}") if "links" in r.keys() else {}
    except Exception:
        return {}


def safe_href(url):
    """The URL if it is an http(s) address, otherwise an empty string.

    Every link on these pages that comes from somewhere else (a rival's catalogue entry, a suggestion's
    alternative, a watch's own URL) goes through this: a page must never be able to put a javascript: or
    data: URL on this screen. Found during the 2026-12-27 testing pass with a match row whose url was
    `javascript:alert(document.cookie)`, which rendered as a clickable link."""
    return url if (url or "").startswith(("http://", "https://")) else ""


def href_for(links, line):
    """Only http(s) is honoured: a page must never be able to put a javascript: URL on this screen."""
    return safe_href(links.get(line, ""))

def judge(line, keep_rule, drop_rule):
    """Which of the three answers the rules give to one line: sent, dropped on purpose, or not in the pattern.

    The page used to call every line in `added` a change sent to the client and every unmatched line in
    `held` a line "the rules kept out", which read as randomness: on the live data 550 of 584 held lines
    had simply never matched anything the client asked for.
    """
    for rule in (drop_rule,):
        if rule:
            try:
                if re.search(rule, line, re.I):
                    return "dropped"
            except re.error:
                pass
    if keep_rule:
        try:
            return "sent" if re.search(keep_rule, line, re.I) else "unmatched"
        except re.error:
            pass
    return "sent"


def split_lines(lines, r):
    out = {"sent": [], "unmatched": [], "dropped": []}
    keep_rule = r["keep_rule"] if "keep_rule" in r.keys() else ""
    drop_rule = r["drop_rule"] if "drop_rule" in r.keys() else ""
    for line in lines:
        out[judge(line, keep_rule, drop_rule)].append(line)
    return out



def lines_html(lines, r, cls=""):
    """Render changed lines, following any link we captured for them."""
    links = event_links(r)
    out = []
    for line in lines:
        line = html.unescape(line)     # rows written before the sweeper decoded entities
        href = href_for(links, line)
        rule = r["keep_rule"] if "keep_rule" in r.keys() and cls != "gone" else ""
        shown = mark_terms(line, rule)
        if href:
            out.append(f'<li><a href="{esc(href)}" target="_blank" rel="noopener noreferrer">{shown}</a></li>')
        else:
            out.append(f"<li>{shown}</li>")
    return f'<ul class="lines {cls}">' + "".join(out) + "</ul>"


def lines_with_tuning(lines, r, u, mode):
    """The same lines, each with a button that changes the rule that judged it.

    mode="keep" is for a held line: "this sort of thing should reach me". mode="drop" is for a line that was
    sent: "this one is noise". The phrase is regex-escaped, so a line full of brackets cannot widen a rule
    into something that matches everything, and the button says plainly that it applies from now on.
    """
    label = "always send this" if mode == "keep" else "treat this as noise"
    links = event_links(r)     # the detail page is where you go to read the line, so it has to link too
    out = []
    for line in lines:
        href = href_for(links, line)
        shown = esc(line)
        if href:
            shown = f'<a href="{esc(href)}" target="_blank" rel="noopener noreferrer">{shown}</a>'
        out.append(
            f'<li><span class="linetext">{shown}</span>'
            f'<form method=post action=/rule class="tune">'
            f'<input type=hidden name=csrf value="{u["csrf"]}">'
            f'<input type=hidden name=id value="{r["id"]}">'
            f'<input type=hidden name=rule value="{mode}">'
            f'<input type=hidden name=phrase value="{esc(line[:80])}">'
            f'<button class="small">{label}</button></form></li>')
    return '<ul class="lines tune">' + "".join(out) + "</ul>"


def feed_item(r, con=None):
    """One change, said in a sentence first: what happened, to which product, then the lines behind a fold.

    Jonas, 2027-01-01: "these are not useful at a glance ... we need to make the data more digestible".
    The card used to open with four raw page lines ("Store Locator My Account @OffspringHQ / Currency"),
    which is a diff, not a change. It now leads with the same one-line sentence the morning brief uses
    (brieftext.what_changed: "now £120.00, was £95.00"), and the page's own lines are one click away."""
    added = json.loads(r["added"] or "[]")
    removed = json.loads(r["removed"] or "[]")
    held = json.loads(r["held"] or "[]")
    badge = ('<span class="pill sent">sent</span>' if r["sent"]
             else '<span class="pill held">held</span>')
    prod = (r["product_name"] if "product_name" in r.keys() else "") or ""
    name = esc(prod or r["source_sid"] or r["url"] or "watch")
    tags = ""
    try:
        fl = json.loads(r["flags"] or "{}") if "flags" in r.keys() else {}
    except Exception:
        fl = {}
    # one badge per kind on the card, in the order of the kinds: deadline keeps the loud pill because it
    # is the one that decides whether the morning needs a person. A bare date gets no badge of its own.
    badge_label = {"deadline": "deadline", "price": "price", "stock": "availability", "new": "new",
                   "opens": "now open", "moved": "page moved"}
    vals = set(fl.values())
    for k in KINDS:
        if k in vals and k in badge_label:
            cls = "pill act" if k == "deadline" else "tag"
            tags += f'<span class="{cls}">{badge_label[k]}</span>'
    bits = [f'<div class="feedhead"><b>{name}</b>{tags}{badge}</div>']
    what, kind = "", ""
    if con is not None:
        try:
            kind, what = brieftext.what_changed(con, r, prod or None)
        except Exception:
            kind, what = "", ""
        if kind == "noise":
            what = ""
    if what:
        bits.append(f'<p class="what {esc(kind)}">{esc(what)}</p>')
        if prod and r["source_sid"]:
            bits.append(f'<p class="watchline">{esc(r["source_sid"])}</p>')
    if held:
        hp = split_lines(held, r)
        dropped, unmatched = len(hp["dropped"]), len(hp["unmatched"])
        if dropped:
            bits.append(f'<p class="heldline">{len(held)} other new line'
                        f'{"s" if len(held) != 1 else ""}: {dropped} by your stop words, '
                        f'{unmatched} not in your pattern</p>')
        else:
            bits.append(f'<p class="heldline">{len(held)} other new line'
                        f'{"s" if len(held) != 1 else ""}, none of them in your pattern</p>')
    if r["why"]:
        bits.append(f'<p class="why">{esc(r["why"])}</p>')
    if "note" in r.keys() and r["note"]:
        bits.append(f'<p class="means"><b>What this means:</b> {esc(r["note"])}</p>')
    # the raw lines are the evidence, not the headline: one fold, closed by default
    raw = ""
    if added:
        raw += lines_html(added[:8], r)
        if len(added) > 8:
            raw += f'<p class="moreline">and {len(added) - 8} more new line' \
                   f'{"s" if len(added) - 8 != 1 else ""}, on the change itself</p>'
    if removed:
        raw += lines_html(removed[:4], r, "gone")
        if len(removed) > 4:
            raw += f'<p class="moreline">{len(removed) - 4} more line' \
                   f'{"s" if len(removed) - 4 != 1 else ""} went</p>'
    if raw:
        n_lines = len(added) + len(removed)
        bits.append(f'<details class="rawlines"><summary>{n_lines} line'
                    f'{"s" if n_lines != 1 else ""} on the page</summary>{raw}</details>')
    when = human_when(r["detected_at"])
    return (f'<li><div class="gutter"><span class="when">{when}</span></div>'
            f'<div class="feedbody">{"".join(bits)}'
            f'<p class="open"><a href="/event?id={r["id"]}">open this change →</a></p></div></li>')


def view_event(con, u, eid, msg="", err=""):
    cid = cid_of(u)
    r = con.execute("""SELECT e.*, s.sid AS source_sid, s.keep_rule, s.drop_rule, s.url AS source_url
                       FROM events e LEFT JOIN sources s ON s.id = e.source_id
                       WHERE e.id = ?""", (eid,)).fetchone()
    if not r or (cid and r["client_id"] != cid):
        return None                      # not found and not yours look identical on purpose
    added = json.loads(r["added"] or "[]")
    removed = json.loads(r["removed"] or "[]")
    held = json.loads(r["held"] or "[]")

    def block(title, lines, cls, note=""):
        if not lines:
            return ""
        return (f'<div class="sect"><h2>{title}</h2><span class="tag">{len(lines)} lines</span></div>'
                + (f'<p class="hint">{note}</p>' if note else "") + lines_html(lines, r, cls))

    body = f"""<section class="hero"><div>
<p class="eyebrow">{esc(r["source_sid"] or "watch")} · {human_when(r["detected_at"])}</p>
<h1>{"Sent" if r["sent"] else "Held back"}</h1>
<p class="sub">{esc(r["why"] or "")}</p></div>
<div class="badges"><span class="pill {'sent' if r["sent"] else 'held'}">{'sent' if r["sent"] else 'held'}</span>
{f'<a class="chip" href="/snapshot?id={r["id"]}">see the page as it was</a>' if has_snapshot(r["id"]) else ""}
{f'<a class="chip" href="/snapshot?id={r["id"]}&view=lines">the lines it changed, marked</a>' if has_snapshot(r["id"]) else ""}
</div>
</section>"""
    body += f'<p class="kv"><span>Page</span><code>{esc(r["source_url"] or r["url"] or "")}</code></p>'
    body += (f'<form method=post action=/share/new class="sharerow">'
             f'<input type=hidden name=csrf value="{u["csrf"]}"><input type=hidden name=id value="{r["id"]}">'
             f'<label for=sh-days>Send this to someone</label>'
             f'<select id=sh-days name=days><option value=7>for a week</option>'
             f'<option value=14 selected>for two weeks</option><option value=30>for a month</option></select>'
             f'<button class=small>Make a read-only link</button>'
             f'<span class=hint>No account needed, nothing to click that needs one, and it stops working '
             f'on its own.</span></form>')
    if msg:
        body += f'<p class="ok">{esc(msg)}</p>'
    if err:
        body += f'<p class="problem"><b>That did not save.</b> {esc(err)}</p>'
    if r["note"]:
        body += (f'<div class="card notecard"><div class="sect"><h2>What this means</h2>'
                 f'<span class="tag">{esc(r["note_by"] or "us")} · {human_when(r["note_at"] or "")}</span></div>'
                 f'<p>{esc(r["note"])}</p></div>')
    sp = split_lines(added, r)
    quiet = not r["sent"] and sp["sent"]
    if added:
        if sp["sent"]:
            head = ("Reported to you" if r["sent"] else "Would have been reported")
            note = ("Lines that matched this watch's pattern." if r["sent"] else
                    "These matched the pattern but landed inside quiet hours, so they were held. They go out "
                    "with the next digest, or immediately if you widen the window.")
            body += (f'<div class="sect"><h2>{head}</h2><span class="tag">{len(sp["sent"])} lines</span></div>'
                     f'<p class="hint">{note}</p>' + lines_with_tuning(sp["sent"][:12], r, u, "drop"))
        if sp["unmatched"]:
            body += (f'<div class="sect"><h2>Also changed, not reported</h2>'
                     f'<span class="tag">{len(sp["unmatched"])} lines</span></div>'
                     '<p class="hint">New lines that matched nothing in this watch\'s pattern. Reported here so '
                     'you can see the pattern is not hiding a change you wanted.</p>'
                     + lines_html(sp["unmatched"][:12], r))
    if removed:
        body += block("Gone from the page", removed, "gone")
    hp = split_lines(held, r)
    if hp["dropped"]:
        body += (f'<div class="sect"><h2>Held back by your stop words</h2>'
                 f'<span class="tag">{len(hp["dropped"])} lines</span></div>'
                 '<p class="hint">These matched a word on the watch\'s drop list, which always wins over the '
                 'pattern. Any line you promote is sent from the next change onward.</p>'
                 + lines_with_tuning(hp["dropped"][:12], r, u, "keep"))
    if hp["unmatched"]:
        body += (f'<div class="sect"><h2>Held back, not in the pattern</h2>'
                 f'<span class="tag">{len(hp["unmatched"])} lines</span></div>'
                 '<p class="hint">Not a filter decision: these never matched the pattern, and one press adds '
                 'the line to it.</p>' + lines_with_tuning(hp["unmatched"][:12], r, u, "keep"))
    if u["is_operator"]:
        body += (f'<div class="sect"><h2>Say what it means</h2><span class="tag">operator note</span></div>'
                 f'<form method=post action=/event/note class="card notebox">'
                 f'<input type=hidden name=csrf value="{u["csrf"]}">'
                 f'<input type=hidden name=id value="{r["id"]}">'
                 f'<textarea name=note rows=3 placeholder="One line the client can read without opening the '
                 f'page: what changed, and whether it needs them today.">{esc(r["note"] or "")}</textarea>'
                 f'<p><button>Save the note</button></p></form>')
    if not (added or removed or held):
        body += '<p class="empty">Nothing was added, removed or held: the page changed in a way the diff could '
        body += 'not express as lines.</p>'
    body += '<p class="morelink"><a href="/events">← all changes</a></p>'
    return page("Change", body, u)


def view_dashboard(con, u):
    if u["is_operator"] and not u["view_as"]:
        return view_admin(con, u)
    cid = cid_of(u)
    c = con.execute("SELECT * FROM clients WHERE id = ?", (cid,)).fetchone()
    srcs = con.execute("SELECT * FROM sources WHERE client_id = ? AND active = 1 ORDER BY sid", (cid,)).fetchall()
    ev = con.execute("""SELECT e.*, s.sid AS source_sid FROM events e
                        LEFT JOIN sources s ON s.id = e.source_id
                        WHERE e.client_id = ? ORDER BY e.detected_at DESC LIMIT 6""", (cid,)).fetchall()
    n_sent = con.execute("SELECT COUNT(*) c FROM events WHERE client_id = ? AND sent = 1", (cid,)).fetchone()["c"]
    n_held = con.execute("SELECT COUNT(*) c FROM events WHERE client_id = ? AND sent = 0", (cid,)).fetchone()["c"]
    n_ev = n_sent + n_held
    open_req = con.execute("SELECT COUNT(*) c FROM requests WHERE client_id = ? AND visible_to_client = 1 "
                           "AND status IN ('new','quoted','accepted')", (cid,)).fetchone()["c"]
    last = max((s["last_sweep"] or "" for s in srcs), default="")
    fastest = min((s["interval_min"] or 60 for s in srcs), default=60)
    load = host_load(srcs)
    busy = (f" · {load[0][1]} of them on {esc(load[0][0])}, so that shop is read {_pace(load[0][3])}"
            if load else "")

    body = f"""<section class="hero">
<div>
  <p class="eyebrow">client since {esc((c["created"] or "")[:10])}</p>
  <h1>{esc(c["name"])}</h1>
  <p class="sub">{len(srcs)} watches, checked as often as every {fastest} minutes{busy} ·
  quiet hours {esc(c["quiet_from"])}–{esc(c["quiet_to"])} {esc(c["timezone"])}</p>
</div>
<div class="badges"><span class="tag live">watching</span><span class="pill">{esc(c["status"])}</span></div>
</section>"""
    today = con.execute("""SELECT * FROM digests WHERE client_id = ? ORDER BY day DESC LIMIT 1""",
                        (cid,)).fetchone()
    if today and not today["opened_at"]:
        body += (f'<p class="ok"><b>Your {esc(today["day"])} brief is waiting.</b> '
                 f'<a href="/digest?day={esc(today["day"])}">Read it →</a></p>')

    watched = sum(1 for s in srcs if not (s["error_kind"] if "error_kind" in s.keys() else None))
    body += f"""<div class="strip">
<div class="s"><p class="n">{len(srcs)}<small>watches</small></p><p class="l">{watched} readable, seen at
least every {fastest} minutes</p></div>
<div class="s"><p class="n">{n_sent}<small>sent</small></p><p class="l">changes that reached you</p></div>
<div class="s"><p class="n">{n_held}<small>held</small></p><p class="l">changed, judged not worth your day</p></div>
<div class="s"><p class="n">{open_req}<small>requests</small></p><p class="l">open, each one answered in writing</p></div>
</div>"""

    body += '<div class="split"><div class="col-main">'
    body += (f'<div class="sect"><h2>What changed lately</h2><span class="tag">newest six of {n_ev}</span></div>')
    body += '<ul class="feed">' + "".join(feed_item(r, con) for r in ev) + "</ul>" if ev else (
        '<p class="empty">Nothing yet. A quiet day is the product working, but if this stays empty for a '
        'day, tell us.</p>')
    body += '<p class="morelink"><a href="/events">See every change, including what was held →</a></p>'
    body += '</div><aside class="col-side">'

    body += f"""<div class="card panel">
<header><h2>Where it lands</h2><span class="tag">{esc(c["status"])}</span></header>
<p class="kv"><span>Quiet hours</span><b>{esc(c["quiet_from"])} – {esc(c["quiet_to"])}</b></p>
<p class="kv"><span>Daily cap</span><b>{c["max_alerts"]} alerts</b></p>
<p class="kv"><span>Last sweep</span><b>{esc((last or "not yet").replace("T", " ")[:16])}</b></p>
<p class="hint">Email is a notification, never the record. Everything here is also on this page when mail
fails.</p>
</div>"""

    body += f"""<div class="card panel">
<header><h2>Your data</h2></header>
<p class="kv"><span>Plan</span><b>${c["monthly_usd"]:.0f}/mo</b></p>
<p class="kv"><span>Open requests</span><b>{open_req}</b></p>
<p class="hintline"><a href="/docs">Feed token and CSV export</a></p>
</div>"""

    body += """<div class="card panel">
<header><h2>Ask for something</h2></header>
<p class="hint">A new page to watch, a narrower rule, or your data in another shape. Everything is
classified and quoted before work starts.</p>
<p class="hintline"><a href="/requests">Open a request →</a></p>
</div>"""
    body += "</aside></div>"
    return page(c["name"], body, u)


def src_name(r):
    return r["source_name"] if "source_name" in r.keys() and r["source_name"] else (r["url"] or "watch")


def event_summary(r):
    added = json.loads(r["added"] or "[]")
    held = json.loads(r["held"] or "[]")
    bits = []
    if added:
        bits.append(f'{len(added)} new: {esc("; ".join(x[:70] for x in added[:2]))}')
    if held:
        bits.append(f'<span class="mut">{len(held)} filtered</span>')
    return "<br>".join(bits) or "<span class=mut>page changed</span>"


def day_label(iso):
    try:
        d = datetime.fromisoformat(iso)
    except Exception:
        return "Unknown date"
    today = datetime.now(timezone.utc).date()
    if d.date() == today:
        return "Today"
    if (today - d.date()).days == 1:
        return "Yesterday"
    return d.strftime("%d %B %Y").lstrip("0")



def view_brief(con, u, qs):
    """The answer to "tell me what to read", in one screen.

    The Changes page is the archive: complete, searchable, and useless first thing in the morning. This is
    the ten-second version: what moved, why it was sent, and the watches that were checked and found quiet,
    which is the half of the story a bare alert feed never tells.
    """
    cid = cid_of(u)
    try:
        hours = int((qs.get("hours") or ["24"])[0])
    except ValueError:
        hours = 24
    hours = hours if hours in (6, 24, 72, 168) else 24
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="seconds")

    base, args = ("e.client_id = ?", [cid]) if cid else ("1=1", [])
    rows = con.execute(f"""SELECT e.*, s.sid AS source_sid, s.keep_rule, s.product_id,
                                  p.name AS product_name FROM events e
                           LEFT JOIN sources s ON s.id = e.source_id
                           LEFT JOIN products p ON p.id = s.product_id
                           WHERE {base} AND e.detected_at >= ?
                           ORDER BY e.sent DESC, e.detected_at DESC""", args + [cutoff]).fetchall()
    sent = [r for r in rows if r["sent"]]
    held = [r for r in rows if not r["sent"]]

    srcq = ("SELECT * FROM sources WHERE client_id = ? AND active = 1" if cid
            else "SELECT * FROM sources WHERE active = 1")
    sources = con.execute(srcq + " ORDER BY sid", args[:1]).fetchall()
    moved = {r["source_sid"] for r in rows}
    checked = [s for s in sources if (s["last_sweep"] or "") >= cutoff]
    quiet = [s for s in sources if s["sid"] not in moved]
    unreadable = [s for s in sources if "error_kind" in s.keys() and s["error_kind"]]

    if cid:
        crow = con.execute("SELECT name FROM clients WHERE id = ?", (cid,)).fetchone()
        who = crow["name"] if crow else "this account"
    else:
        who = "every client"
    window = {6: "six hours", 24: "day", 72: "three days", 168: "week"}[hours]
    # lead with the thing a person can act on. "Nothing was sent" is true and useless when twenty lines are
    # sitting in a quiet-hours queue: the same twenty lines are the first thing they should see.
    waiting = [r for r in held if "quiet" in (r["why"] or "").lower()]
    dated = []
    for r in rows:
        try:
            fl = json.loads(r["flags"] or "{}")
        except Exception:
            fl = {}
        for line, tag in fl.items():
            if tag == "deadline":
                dated.append((r, line))

    # The page answered "here is a day" when the question is "is there anything I have to do". So the verdict
    # is the headline, and the only things under it are the things that need a person: a watch that cannot be
    # read (which means he is blind there, not quiet), and a line with a date on it.
    needs = len(unreadable) + len(dated)
    if needs:
        verdict = f"{needs} thing{'s' if needs != 1 else ''} need{'s' if needs == 1 else ''} you today"
    else:
        verdict = "Nothing needs you today"
    newest = (max((r["detected_at"] for r in rows), default="") or "").replace("T", " ")[:16]
    facts = [f"{len(sources)} watch{'es' if len(sources) != 1 else ''}",
             f"{len(checked)} check{'s' if len(checked) != 1 else ''} in the last {window}"]
    if newest:
        facts.append(f"newest {newest}")
    sub = " · ".join(facts) + "."
    sentline = (f"{len(sent)} sent, {len(held)} held back." if sent else
                f"Nothing sent, {len(held)} held back." if held else "Nothing changed anywhere.")
    body = f"""<section class="hero"><div><p class="eyebrow">brief</p><h1>{esc(verdict)}</h1>
<p class="sub">{esc(sub)} {esc(sentline)}</p>
</div><div class="badges">{''.join(f'<a class="chip"{" aria-current=true" if hours == h else ""} href="/brief?hours={h}">{label}</a>' for h, label in ((6, "6h"), (24, "day"), (72, "3 days"), (168, "week")))}</div></section>"""

    if cid:
        dg = con.execute("SELECT day FROM digests WHERE client_id = ? ORDER BY day DESC LIMIT 1",
                         (cid,)).fetchone()
        if dg:
            body += (f'<p class="hintline">The 07:30 brief for {esc(dg["day"])} was written and kept: '
                     f'<a href="/digest?day={esc(dg["day"])}">read that one</a>. This page is live and can '
                     f'differ from what you were sent.</p>')

    if needs:
        body += '<div class="sect"><h2>Needs you</h2><span class="tag">the only urgent things here</span></div>'
        body += '<ul class="needlist">'
        for s2 in unreadable:
            kind = s2["error_kind"] if "error_kind" in s2.keys() else "error"
            body += (f'<li><a href="/sources">{esc(s2["sid"])}</a> cannot be read '
                     f'({esc(kind)}): you are blind on that page until it clears or someone looks.</li>')
        for r, line in dated[:8]:
            body += (f'<li><a href="/event?id={r["id"]}">{esc(line[:110])}</a>'
                     f'<span class="tag">{esc(r["source_sid"] or "watch")} · '
                     f'{human_when(r["detected_at"])}</span></li>')
        if len(dated) > 8:
            body += f'<li><a href="/events?show=deadline">and {len(dated) - 8} more with a date on them</a></li>'
        body += '</ul>'

    # the brief used to list a flat run of lines, so "3 price changes and 1 new product" had to be worked
    # out by the reader. Counted from the labels on the lines themselves (platform/tagging.py), same tags
    # the sweeper writes and /events filters on.
    kinds = count_kinds([json.loads(r["added"] or "[]") for r in sent])
    if sum(kinds.values()) >= 2:
        see = ", ".join(words(k, n) for k, n in sorted(kinds.items(), key=lambda p: (-p[1], p[0]))[:5])
        body += (f'<p class="hintline">In the {len(sent)} change{"s" if len(sent) != 1 else ""} we sent: '
                 f'{esc(see)}.</p>')
    if sent:
        # One sentence per change, from brieftext: a price move when there was one ("now kr 1,330.00, was
        # kr 1,329.00 (+0.1%)"), else what left or arrived. Grouped by those lines, so thirteen pages
        # losing the same menu line stay one row. Printing added[0] made the brief read "black" and
        # "628,00 kr" — raw fragments of a variant list, not a thing that happened (2026-12-29, second pass).
        items, index = [], {}
        dropped_kr = 0
        dropped_furniture = 0
        for r in sent:
            kind, what = brieftext.what_changed(con, r, r["product_name"] if "product_name" in r.keys() else None)
            if kind == "furniture":
                dropped_furniture += 1
                continue
            if kind == "noise":
                # one unit of the page's own currency: a re-render, not a price. The sweeper no longer makes
                # an event of it (NOTES §112); this skips the ones recorded before that rule existed.
                dropped_kr += 1
                continue
            key = (("price", r["id"]) if kind == "price"
                   else (kind, tuple(json.loads(r["added"] or "[]")), tuple(json.loads(r["removed"] or "[]"))))
            if key not in index:
                index[key] = {"evs": [], "kind": kind, "what": what}
                items.append(index[key])
            index[key]["evs"].append(r)
        # prices first, then what left the page, then the rest: the morning question is "did anything
        # move", and a swatch that lost its colour should not sit above a price
        rank = {"price": 0, "gone": 1, "changed": 2, "new": 3}
        items.sort(key=lambda it: rank.get(it["kind"], 9))
        kept = len(sent) - dropped_kr - dropped_furniture
        if len(items) < kept:
            tag = f"{kept} change" + ("" if kept == 1 else "s") + f", {len(items)} distinct"
        else:
            tag = f"{len(items)} change" + ("" if len(items) == 1 else "s")
        body += (f'<div class="sect"><h2>Worth reading</h2><span class="tag">{tag}</span></div>'
                 '<ul class="brieflist">')
        if dropped_kr:
            w = "difference" if dropped_kr == 1 else "differences"
            body += (f'<li class="noise"><span class="what">{dropped_kr} further {w} of one unit in a '
                     'figure on a page, left out: too small to be a price.</span></li>')
        for it in items:
            evs = it["evs"]
            first = evs[0]
            prod = (first["product_name"] if "product_name" in first.keys() else "") or ""
            name = prod or (first["source_sid"] or "watch").replace("-", " ")
            host = _host(first["url"] or "") or ""
            where = (f"{len(evs)} page" + ("" if len(evs) == 1 else "s") + f" on {host}") if host else "changed"
            names = []
            for e in evs:
                nm = e["source_sid"] or ""
                if nm and nm not in names:
                    names.append(nm)
            tail = ""
            if len(evs) > 1:
                tail = ('<span class="sub">' + esc(", ".join(names[:3]))
                        + (f" and {len(names) - 3} more" if len(names) > 3 else "") + '</span>')
            elif names:
                tail = f'<span class="sub">{esc(names[0])}</span>'
            body += (f'<li><a href="/event?id={first["id"]}">{esc(name)}</a> '
                     f'<span class="what {it["kind"]}">{esc(it["what"])}</span>'
                     f'<span class="tag">{esc(where)} · {human_when(first["detected_at"])}</span>'
                     + tail + '</li>')
        body += '</ul>'
    elif not held:
        body += ('<p class="empty">Nothing was sent in this window, and nothing is waiting. That is the product '
                 'working: the watches were checked and had nothing worth your morning.</p>')

    if waiting:
        n = len(waiting)
        body += (f'<p class="hintline">{n} change{"s" if n != 1 else ""} matched your filters and landed '
                 f'inside quiet hours. {"They go" if n != 1 else "It goes"} out on {"their" if n != 1 else "its"} '
                 f'own at the end of them: <a href="/events">nothing to do</a>.</p>')
    if held and not waiting:
        body += (f'<p class="hintline">{len(held)} other change'
                 f'{"s" if len(held) != 1 else ""} matched nothing in your filters, so nothing was sent. '
                 f'<a href="/events?show=held">See what was held back</a>. Nothing to do.</p>')

    quiet_n = len([s2 for s2 in quiet if s2 not in unreadable])
    if quiet_n:
        body += (f'<p class="hintline">{quiet_n} watch{"es" if quiet_n != 1 else ""} were checked and found '
                 f'unchanged. <a href="/numbers">The numbers behind that</a>.</p>')

    # plain text, for the person who wants to paste it into an email or a group chat
    lines = [f"Quiet Watch: {verdict.lower()} for {who}", "", sub, sentline, ""]
    if needs:
        lines.append("Needs you:")
        for s2 in unreadable:
            lines.append(f"  {s2['sid']} cannot be read ({(s2['error_kind'] if 'error_kind' in s2.keys() else 'error')})")
        for r, line in dated[:8]:
            lines.append(f"  {line[:110]}  [{r['source_sid'] or 'watch'}]")
        lines.append("")
    if sent:
        lines.append("Worth reading:")
        for r in sent[:20]:
            kind, what = brieftext.what_changed(con, r, r["product_name"] if "product_name" in r.keys() else None)
            nm = ((r["product_name"] if "product_name" in r.keys() else "") or
                  (r["source_sid"] or "watch").replace("-", " "))
            if kind in ("furniture", "noise"):
                continue
            lines.append(f"  {human_when(r['detected_at'])} · {nm} ({r['source_sid'] or 'watch'}): "
                         f"{what[:140]}")
    elif held:
        lines.append(f"Nothing was sent. {len(held)} change{'s' if len(held) != 1 else ''} were held back, "
                     f"none of them needing you.")
    else:
        lines.append("Nothing was sent. Every watch was checked and found unchanged.")
    lines.append("")
    lines.append(f"{len(checked)} checks run over {len(sources)} watches.")
    extra = "\n".join(lines)
    body += (f'<div class="sect"><h2>Take it with you</h2><span class="tag">plain text</span></div>'
             f'<details class="copybox"><summary>Copy this brief as text</summary>'
             f'<textarea rows="8" readonly>{esc(extra)}</textarea></details>')
    return page("Brief", body, u)

def view_events(con, u, qs, msg="", err=""):
    cid = cid_of(u)
    show = (qs.get("show", ["all"])[0] or "all").lower()
    src = (qs.get("src", [""])[0] or "").strip()
    # a product filter is the useful one now: a watch is (product, shop), so "this shoe" is one chip and
    # not three nearly identical slugs (2027-01-02)
    product = (qs.get("product", [""])[0] or "").strip()
    q = (qs.get("q", [""])[0] or "").strip()[:120]
    date_from = (qs.get("from", [""])[0] or "").strip()
    date_to = (qs.get("to", [""])[0] or "").strip()
    for name, val in (("from", date_from), ("to", date_to)):
        if val and not re.match(r"^\d{4}-\d{2}-\d{2}$", val):
            date_from = date_to = ""        # a bad date is not an error page, it is no filter
            break
    try:
        page_no = max(1, int(qs.get("page", ["1"])[0]))
    except Exception:
        page_no = 1
    lim, off = 25, (page_no - 1) * 25

    base, args = ("e.client_id = ?", [cid]) if cid else ("1=1", [])
    counts = {}
    for key, extra in ([("all", ""), ("sent", " AND e.sent = 1"), ("held", " AND e.sent = 0")]
                       + [(k, f" AND e.flags LIKE '%\"{k}\"%'") for k in KINDS]):
        counts[key] = con.execute(f"SELECT COUNT(*) c FROM events e WHERE {base}{extra}", args).fetchone()["c"]

    where, wargs = base, list(args)
    if src:
        where += " AND s.sid = ?"
        wargs.append(src)
    if product:
        where += " AND s.product_id = ?"
        wargs.append(product)
    if q:
        where += (" AND (e.url LIKE ? OR e.added LIKE ? OR e.removed LIKE ? OR e.held LIKE ? OR e.why LIKE ?"
                  " OR s.sid LIKE ?)")
        wargs += [f"%{q}%"] * 6
    if date_from:
        where += " AND substr(e.detected_at,1,10) >= ?"
        wargs.append(date_from)
    if date_to:
        where += " AND substr(e.detected_at,1,10) <= ?"
        wargs.append(date_to)
    if show == "sent":
        where += " AND e.sent = 1"
    elif show == "held":
        where += " AND e.sent = 0"
    elif show in KINDS:
        where += f" AND e.flags LIKE '%\"{show}\"%'"

    total = con.execute(f"""SELECT COUNT(*) c FROM events e LEFT JOIN sources s ON s.id = e.source_id
                            WHERE {where}""", wargs).fetchone()["c"]
    rows = con.execute(f"""SELECT e.*, s.sid AS source_sid, s.keep_rule, p.name AS product_name
                           FROM events e LEFT JOIN sources s ON s.id = e.source_id
                           LEFT JOIN products p ON p.id = s.product_id
                           WHERE {where}
                           ORDER BY e.detected_at DESC LIMIT ? OFFSET ?""", wargs + [lim, off]).fetchall()
    # the chip row is grouped by product, because a product watched on three shops is one thing to pick,
    # not three slugs that differ in their last twenty characters (2027-01-02)
    watches = con.execute("""SELECT s.sid, s.url, s.product_id, p.name AS pname FROM sources s
                             LEFT JOIN products p ON p.id = s.product_id
                             WHERE s.client_id = ? ORDER BY lower(COALESCE(p.name, s.sid)), s.sid""",
                          (cid,)).fetchall() if cid else []
    groups = []
    for w in watches:
        key = w["product_id"] or w["sid"]
        if not groups or groups[-1]["key"] != key:
            groups.append({"key": key, "name": w["pname"] or w["sid"], "sids": []})
        if w["pname"]:
            groups[-1]["name"] = w["pname"]
        groups[-1]["sids"].append(w["sid"])

    product_name = ""
    if product and cid:
        _pn = con.execute("SELECT name FROM products WHERE id = ? AND client_id = ?",
                          (product, cid)).fetchone()
        product_name = _pn["name"] if _pn else ""

    def url_for(**over):
        keep = {"show": show, "src": src, "product": product, "q": q, "from": date_from,
                "to": date_to, "page": ""}
        keep.update(over)
        parts = [f"{k}={urllib.parse.quote(str(v))}" for k, v in keep.items() if v]
        return "/events" + ("?" + "&".join(parts) if parts else "")

    body = f"""<section class="hero"><div><p class="eyebrow">changes</p>
<h1>What changed</h1>
<p class="sub">{total} record{'s' if total != 1 else ''}{f" matching “{esc(q)}”" if q else ""}{f" in {esc(src)}" if src else ""}{f" in {esc(product_name)}" if product and product_name else ""}
{"" if (q or src or product or show != "all") else f" · {counts['sent']} sent, {counts['held']} held back"}.</p></div>
<div class="badges"><span class="pill">{'filtered' if (q or src or show != 'all') else 'everything'}</span></div></section>"""

    body += '<div class="split"><div class="col-main">'
    body += f"""<form method=get action=/events class="filters">
<input type="hidden" name="show" value="{esc(show)}">
<div class="searchwrap"><input name=q value="{esc(q)}" placeholder="search the lines, the page, or the reason"
 autocomplete=off><button>Search</button></div>
<div class="dates"><label><span class="dl">from</span><input type=date name=from value="{esc(date_from)}"
 aria-label="from date"></label>
<label><span class="dl">to</span><input type=date name=to value="{esc(date_to)}" aria-label="to date"></label>
{(f'<span class="tag">showing {esc(date_from or "the start")} to {esc(date_to or "today")}</span>'
  '<a class="clear" href="' + url_for(**{"from": "", "to": ""}) + '">clear dates</a>') if (date_from or date_to) else ''}
</div>
{'<a class="clear" href="' + url_for(q='') + '">clear</a>' if q else ''}
</form>"""

    chips = [f'<a class="chip" href="{url_for(show="all", page="")}"{" aria-current=true" if show == "all" else ""}>'
             f'everything<b>{counts["all"]}</b></a>',
             f'<a class="chip" href="{url_for(show="sent", page="")}"{" aria-current=true" if show == "sent" else ""}>'
             f'sent<b>{counts["sent"]}</b></a>',
             f'<a class="chip" href="{url_for(show="held", page="")}"{" aria-current=true" if show == "held" else ""}>'
             f'held back<b>{counts["held"]}</b></a>']
    # one chip per kind that has rows, so the row never fills with zeros. Deadline keeps its own words
    # ("needs a date") because that is how the brief talks about it.
    kind_chip = {"deadline": "needs a date", "price": "price", "stock": "availability", "new": "new",
                 "opens": "opens", "moved": "page moved", "date": "has a date"}
    for k in KINDS:
        if counts.get(k):
            chips.append(f'<a class="chip" href="{url_for(show=k, page="")}"'
                         f'{" aria-current=true" if show == k else ""}>{kind_chip.get(k, k)}'
                         f'<b>{counts[k]}</b></a>')
    body += '<div class="chips">' + "".join(chips)
    if len(groups) > 1:
        body += '<span class="chipgap"></span>'
        body += (f'<a class="chip"{"" if (src or product) else " aria-current=true"} '
                 f'href="{url_for(src="", product="", page="")}">all watches</a>')
        for g in groups:
            # one chip per product; a product on several shops asks for all of them at once. A product on
            # one shop keeps the exact watch, so the link stays a single source.
            if len(g["sids"]) == 1:
                href, on = url_for(src=g["sids"][0], product="", page=""), src == g["sids"][0]
            else:
                href, on = url_for(product=str(g["key"]), src="", page=""), product == str(g["key"])
            shops = len(g["sids"])
            body += (f'<a class="chip"{" aria-current=true" if on else ""} href="{href}">'
                     f'{esc(_short_name(g["name"]))}'
                     + (f'<b>{shops}</b>' if shops > 1 else '') + '</a>')
        if len(watches) > 1:
            # the individual watches live behind one control instead of filling the row: on a phone that row
            # was most of the first screen (BACKLOG §0)
            body += (f'<details class="watchpick"><summary>{len(watches)} single watches</summary>'
                     '<p class="picklist">' + "".join(
                         f'<a class="chip"{" aria-current=true" if src == w["sid"] else ""}" '
                         f'href="{url_for(src=w["sid"], product="", page="")}">'
                         f'{esc(_watch_label(w))}</a>' for w in watches) + '</p></details>')
    body += "</div>"

    if cid:
        saved = con.execute("SELECT * FROM views WHERE client_id = ? ORDER BY name", (cid,)).fetchall()
        body += '<div class="chips saved"><span class="chiplabel">saved</span>'
        for v in saved:
            body += (f'<a class="chip" href="/events?{esc(v["qs"])}">{esc(v["name"])}</a>'
                     f'<form method=post action=/views/delete class="chipdel">'
                     f'<input type=hidden name=csrf value="{u["csrf"]}"><input type=hidden name=id value="{v["id"]}">'
                     f'<button title="remove this view">×</button></form>')
        if show != "all" or src or q or date_from or date_to:
            hidden = "".join(f'<input type=hidden name={k} value="{esc(v)}">' for k, v in
                             (("show", show), ("src", src), ("q", q), ("from", date_from), ("to", date_to)) if v)
            body += (f'<form method=post action=/views/save class="saveview">'
                     f'<input type=hidden name=csrf value="{u["csrf"]}">{hidden}'
                     f'<input name=name placeholder="name this view" maxlength=40 required>'
                     f'<button class="small">Save view</button></form>')
        elif not saved:
            body += '<span class="hintline">Filter something, then give it a name.</span>'
        body += '</div>'
    if msg:
        body += f'<p class="ok">{esc(msg)}</p>'
    if err:
        body += f'<p class="problem"><b>That did not save.</b> {esc(err)}</p>'

    if not rows:
        body += ('<p class="empty">Nothing matches that. Try a shorter word, or clear the filter.</p>'
                 if (q or src or show != "all" or date_from or date_to) else
                 '<p class="empty">No records yet. A quiet day is the product working, but if this stays empty '
                 'for a day, tell us.</p>')
    else:
        body += '<ul class="feed grouped">'
        current = None
        for r in rows:
            label = day_label(r["detected_at"])
            if label != current:
                n_day = con.execute(
                    f"SELECT COUNT(*) c FROM events e LEFT JOIN sources s ON s.id = e.source_id "
                    f"WHERE {where} AND substr(e.detected_at,1,10)=?", wargs + [r["detected_at"][:10]]).fetchone()["c"]
                body += f'<li class="dayrow"><span>{label}</span><i>{n_day}</i></li>'
                current = label
            body += feed_item(r, con)
        body += "</ul>"

    if total > lim:
        pages = (total + lim - 1) // lim
        parts = []
        if page_no > 1:
            parts.append(f'<a href="{url_for(page=page_no-1)}">← newer</a>')
        parts.append(f"page {page_no} of {pages}")
        if page_no * lim < total:
            parts.append(f'<a href="{url_for(page=page_no+1)}">older →</a>')
        body += '<p class="pager">' + " · ".join(parts) + "</p>"

    body += '<p class="morelink"><a href="/events.csv">Download every record as CSV</a></p>'
    body += "</div><aside class=\"col-side\">"

    per_watch = con.execute(f"""SELECT s.sid AS sid, COUNT(*) c, SUM(e.sent) sent FROM events e
                                LEFT JOIN sources s ON s.id = e.source_id
                                WHERE {where} GROUP BY s.sid ORDER BY c DESC""", wargs).fetchall()
    body += f"""<div class="card panel"><header><h2>This view</h2><span class="tag">{show}</span></header>
<p class="kv"><span>Records</span><b>{total}</b></p>
<p class="kv"><span>Sent</span><b>{counts['sent']}</b></p>
<p class="kv"><span>Held back</span><b>{counts['held']}</b></p>
{f'<p class="kv"><span>Search</span><b>{esc(q)}</b></p>' if q else ''}
{'<p class="hintline"><a href="/events">Clear the filters</a></p>' if (q or src or show != 'all') else ''}
</div>"""
    if per_watch:
        rows_html = "".join(
            f'<p class="kv"><span><a href="{url_for(src=w["sid"], page="")}">{esc(w["sid"])}</a></span>'
            f'<b>{w["c"]}</b></p>' for w in per_watch[:6])
        body += (f'<div class="card panel"><header><h2>By watch</h2><span class="tag">{len(per_watch)}</span>'
                 f'</header>{rows_html}</div>')
    if rows:
        span = f'{human_when(rows[-1]["detected_at"])} to {human_when(rows[0]["detected_at"])}'
        body += (f'<div class="card panel"><header><h2>On this page</h2></header>'
                 f'<p class="kv"><span>Newest</span><b>{human_when(rows[0]["detected_at"])}</b></p>'
                 f'<p class="kv"><span>Oldest</span><b>{human_when(rows[-1]["detected_at"])}</b></p>'
                 f'<p class="hint">Showing {len(rows)} of {total}.</p></div>')
    body += '<div class="card panel"><header><h2>Your data</h2></header>' \
            '<p class="hintline"><a href="/events.csv">CSV of every record</a></p>' \
            '<p class="hintline"><a href="/docs">Feed token for your tooling</a></p>' \
            '<p class="hintline"><a href="/search">Search everything</a></p></div>'
    body += "</aside></div>"
    return page("Changes", body, u)



def view_digest(con, u, qs, msg=""):
    """The morning brief as it was written, not as it would look now.

    A digest is a dated record: what we said on that morning, with the counts that were true then. The page
    marks it opened, which is what stops the Overview nagging about it.
    """
    cid = cid_of(u)
    if not cid:
        return page("Brief", "<h1>Pick a client first.</h1>", u)
    want = (qs.get("day") or [""])[0]
    row = (con.execute("SELECT * FROM digests WHERE client_id = ? AND day = ?", (cid, want)).fetchone()
           if want else
           con.execute("SELECT * FROM digests WHERE client_id = ? ORDER BY day DESC LIMIT 1", (cid,)).fetchone())
    if not row:
        return page("Brief archive", '<section class="hero"><div><p class="eyebrow">brief archive</p><h1>No brief yet</h1>'
                             '<p class="sub">The morning brief is built at 07:30 in your own timezone. Until '
                             'then, the live view is on <a href="/brief">Brief</a>.</p></div></section>', u)
    if not row["opened_at"]:
        con.execute("UPDATE digests SET opened_at = ? WHERE id = ?", (now(), row["id"]))
        con.commit()
    older = con.execute("SELECT day FROM digests WHERE client_id = ? AND day < ? ORDER BY day DESC LIMIT 5",
                        (cid, row["day"])).fetchall()
    body = (f'<section class="hero"><div><p class="eyebrow">brief · {esc(row["day"])}</p>'
            f'<h1>{esc(row["day"])}</h1><p class="sub">Written at 07:30 that morning and kept as it was, so it '
            f'is the page you were sent, not a page that changed under you. The live view is on '
            f'<a href="/brief">Brief</a>.</p>'
            f'</div></section><pre class="digest">{esc(row["body"])}</pre>')
    if msg:
        body += f'<p class="ok">{esc(msg)}</p>'
    body += (f'<form method=post action=/share/new class="sharerow">'
             f'<input type=hidden name=csrf value="{u["csrf"]}"><input type=hidden name=kind value="brief">'
             f'<input type=hidden name=day value="{esc(row["day"])}">'
             f'<label for=sh-bdays>Send this brief to someone</label>'
             f'<select id=sh-bdays name=days><option value=7>for a week</option>'
             f'<option value=14 selected>for two weeks</option><option value=30>for a month</option></select>'
             f'<button class=small>Make a read-only link</button>'
             f'<span class=hint>Opens the brief as it was written, no account needed, and stops working '
             f'on its own.</span></form>')
    if older:
        body += '<p class="hintline">Earlier: ' + " · ".join(
            f'<a href="/digest?day={esc(o["day"])}">{esc(o["day"])}</a>' for o in older) + "</p>"
    return page("Brief archive", body, u)


def view_search(con, u, qs):
    """One box over everything this account has: changes, requests and working notes."""
    cid = cid_of(u)
    q = (qs.get("q") or [""])[0].strip()[:120]
    if not q:
        return page("Search", '<section class="hero"><div><p class="eyebrow">search</p><h1>Find anything</h1>'
                              '<p class="sub">Changes, requests and notes, in one place.</p></div></section>'
                              '<form method=get action=/search class="filters"><div class="searchwrap">'
                              '<input name=q autofocus placeholder="a word from a page, a request or a note">'
                              '<button>Search</button></div></form>', u)
    like = f"%{q}%"
    # the client filter has to carry the alias: events and sources both have a client_id, so a bare
    # `client_id = ?` next to the join is ambiguous and sqlite refuses the whole query
    base, args = ("AND client_id = ?", [cid]) if cid else ("", [])
    ev_base, ev_args = (f"AND e.client_id = ?", [cid]) if cid else ("", [])
    ev = con.execute(f"""SELECT e.*, s.sid AS source_sid FROM events e LEFT JOIN sources s ON s.id = e.source_id
                         WHERE (e.added LIKE ? OR e.removed LIKE ? OR e.held LIKE ? OR e.why LIKE ?
                                OR e.note LIKE ? OR e.url LIKE ? OR s.sid LIKE ?) {ev_base}
                         ORDER BY e.detected_at DESC LIMIT 40""", [like] * 7 + ev_args).fetchall()
    reqs = con.execute(f"""SELECT * FROM requests WHERE (body LIKE ? OR resolution LIKE ? OR asked_by LIKE ?)
                           {base}{" AND visible_to_client = 1" if cid else ""}
                           ORDER BY asked_at DESC LIMIT 20""", [like] * 3 + args).fetchall()
    notes = con.execute(f"""SELECT * FROM client_notes WHERE body LIKE ? {base}
                            ORDER BY at DESC LIMIT 20""", [like] + args).fetchall()
    total = len(ev) + len(reqs) + len(notes)
    body = (f'<section class="hero"><div><p class="eyebrow">search</p><h1>“{esc(q)}”</h1>'
            f'<p class="sub">{total} match{"es" if total != 1 else ""}: {len(ev)} change(s), {len(reqs)} '
            f'request(s), {len(notes)} note(s).</p></div></section>')
    body += ('<form method=get action=/search class="filters"><div class="searchwrap">'
             f'<input name=q value="{esc(q)}" autofocus><button>Search</button></div></form>')
    if ev:
        body += '<div class="sect"><h2>Changes</h2><span class="tag">newest first</span></div><ul class="feed grouped">'
        for r in ev:
            body += feed_item(r, con)
        body += "</ul>"
    if reqs:
        body += '<div class="sect"><h2>Requests</h2><span class="tag">all statuses</span></div><div class="cards2">'
        for r in reqs:
            body += (f'<div class="card req"><header><h2>{human_when(r["asked_at"])}</h2>'
                     f'<span class="pill">{esc(r["status"])}</span></header><p>{esc(r["body"])}</p></div>')
        body += "</div>"
    if notes:
        body += '<div class="sect"><h2>Working notes</h2><span class="tag">ours</span></div><div class="cards2">'
        for r in notes:
            body += (f'<div class="card"><header><h2>{human_when(r["at"])}</h2></header>'
                     f'<p>{esc(r["body"])}</p></div>')
        body += "</div>"
    if not total:
        body += '<p class="empty">Nothing matches that. Try a shorter word.</p>'
    return page("Search", body, u)


def view_numbers(con, u, qs):
    """The page a client reads before asking "is this worth $39 a month?".

    Everything here is counted from what the platform already recorded: checks, changes, what was sent and
    held, days with nothing at all, and how long a request takes to close. No estimates, no sample data, and
    the check counter says when it started so it cannot pretend to be older than it is.
    """
    cid = cid_of(u)
    try:
        days = int((qs.get("days") or ["30"])[0])
    except ValueError:
        days = 30
    days = days if days in (7, 30, 90) else 30
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
    base, args = ("client_id = ?", [cid]) if cid else ("1=1", [])

    ev = con.execute(f"""SELECT COUNT(*) c, COALESCE(SUM(sent),0) s FROM events
                         WHERE {base} AND detected_at >= ?""", args + [cutoff]).fetchone()
    total, sent = ev["c"], ev["s"]
    held = total - sent
    dayset = {r["d"] for r in con.execute(
        f"SELECT DISTINCT substr(detected_at,1,10) d FROM events WHERE {base} AND detected_at >= ?",
        args + [cutoff])}
    srcq = ("SELECT * FROM sources WHERE client_id = ? AND active = 1" if cid
            else "SELECT * FROM sources WHERE active = 1")
    sources = con.execute(srcq + " ORDER BY sid", args[:1]).fetchall()

    rows = ""
    for src in sources:
        st = con.execute("""SELECT COUNT(*) c, COALESCE(SUM(sent),0) s, MAX(detected_at) last FROM events
                            WHERE source_id = ? AND detected_at >= ?""", (src["id"], cutoff)).fetchone()
        checks = src["checks"] if "checks" in src.keys() else 0
        rate = f'{100.0 * st["c"] / checks:.0f}%' if checks else "—"
        share = f'{100.0 * st["s"] / st["c"]:.0f}%' if st["c"] else "—"
        last = (st["last"] or "nothing").replace("T", " ")[:16]
        rows += (f'<tr><td><b>{esc(src["sid"])}</b></td><td>{checks}</td><td>{st["c"]}</td>'
                 f'<td>{st["s"]}</td><td>{st["c"] - st["s"]}</td><td>{rate}</td><td>{share}</td>'
                 f'<td>{esc(last)}</td></tr>')

    rbase = base + (" AND visible_to_client = 1" if cid else "")
    req = con.execute(f"""SELECT COUNT(*) c, SUM(CASE WHEN status IN ('new','quoted','accepted') THEN 1 ELSE 0 END) o
                          FROM requests WHERE {rbase}""", args).fetchone()
    closed = [datetime.fromisoformat(r["closed_at"]) - datetime.fromisoformat(r["asked_at"])
              for r in con.execute(f"""SELECT asked_at, closed_at FROM requests
                                       WHERE {rbase} AND closed_at IS NOT NULL""", args) if r["closed_at"]]
    median = "—"
    if closed:
        secs = sorted(d.total_seconds() for d in closed)
        half = secs[len(secs) // 2]
        median = ("same day" if half < 86400 else
                  f"{half / 86400:.1f} days" if half < 10 * 86400 else f"{half / 86400:.0f} days")
    sent_share = f"{100.0 * sent / total:.0f}%" if total else "—"
    quiet_days = max(0, days - len(dayset))

    body = f"""<section class="hero"><div><p class="eyebrow">numbers</p><h1>What the watches are doing</h1>
<p class="sub">{total} changes in {days} days across {len(sources)} watches: {sent} sent, {held} held back.
{sent_share} of what moved was worth your attention.</p></div>
<div class="badges">{''.join(f'<a class="chip"{" aria-current=true" if days == d else ""} href="/numbers?days={d}">{d}d</a>' for d in (7, 30, 90))}</div></section>"""
    body += ('<table class="summary"><thead><tr><th>Watch</th><th>Checks</th><th>Changes</th><th>Sent</th>'
             '<th>Held</th><th>Moved %</th><th>Sent %</th><th>Last change</th></tr></thead><tbody>'
             + rows + "</tbody></table>")
    body += ('<p class="hint">"Moved" is how often a check found anything, "Sent" how much of what moved '
             'reached you. The check counter starts at the day it was added, so an old watch can show fewer checks '
             'than it has really had.</p>')
    body += f"""<div class="cards2">
<div class="card panel"><header><h2>Quiet days</h2><span class="tag">{days} day window</span></header>
<p class="kv"><span>Days with nothing at all</span><b>{quiet_days}</b></p>
<p class="kv"><span>Days with a change</span><b>{len(dayset)}</b></p>
<p class="hint">A quiet day is the product working. This is how many you got.</p></div>
<div class="card panel"><header><h2>Requests</h2><span class="tag">all time</span></header>
<p class="kv"><span>Raised</span><b>{req["c"]}</b></p>
<p class="kv"><span>Still open</span><b>{req["o"] or 0}</b></p>
<p class="kv"><span>Median time to close</span><b>{median}</b></p></div></div>"""
    return page("Numbers", body, u)

def watch_state(r):
    """ok | paused | blocked | stale | never.

    blocked is not the same as stale, and telling them apart is the difference between "we will fix it"
    and "the site has put a wall up". A wall gets its own word on the page.
    """
    keys = r.keys()
    # a wall first: its backoff leaves a paused_until behind, and calling that "paused" would hide the
    # one thing a client has to make a decision about
    if "error_kind" in keys and r["error_kind"]:
        return "blocked"
    if "paused_until" in keys and r["paused_until"]:
        try:
            if datetime.fromisoformat(r["paused_until"]) > datetime.now(timezone.utc):
                return "paused"
        except ValueError:
            pass
    if not r["last_sweep"]:
        return "never"
    try:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(r["last_sweep"])).total_seconds() / 60
    except Exception:
        return "never"
    return "stale" if age > max(45, 3 * int(r["interval_min"] or 60)) else "ok"


def explain_block(kind):
    """The sentence a client needs when a watch stops being readable. Never "error 403"."""
    return {
        "challenge": "The site protects itself with a browser check that a plain fetch cannot pass. "
                     "Options: a feed from the site, an affiliate/product feed, or a rendering service "
                     "(costs per page, so we price it before switching it on).",
        "blocked": "The site refused us. Usually a user-agent or IP rule; asking them to allowlist us "
                   "often works, and a feed is better still.",
        "moved": "This address now redirects somewhere else, so what we were watching no longer exists "
                 "in that form. It needs a new address or the watch removed.",
        "not_found": "The page is gone. It needs a new address or the watch removed.",
        "tls": "The site will not complete an encrypted connection. Usually the site is broken or gone.",
        "unreachable": "The host does not answer. Either it is down or this box cannot reach it.",
        "timeout": "The page takes too long to answer. It will be retried.",
        "no_renderer": "This watch is set to use a rendering service, and none is configured.",
    }.get(kind, "We will keep retrying, and it will be looked at.")



PROBE_TIMEOUT_S = 6
PROBE_MAX_BYTES = 200_000
PROBE_UA = "QuietWatch/0.2 (+adding a watch; contact techyyy000@gmail.com)"
PROBE_FAKE = os.environ.get("QW_PROBE_FAKE", "")   # test hook: no live page in the suite


class ProbeRefused(Exception):
    def __init__(self, kind, why):
        super().__init__(why)
        self.kind = kind
        self.why = why


def _public_host(url):
    """A URL typed by a client must not be able to make this box fetch itself or the house LAN. Resolve
    the host and refuse private, loopback and link-local addresses. Refusing is the honest answer: a page
    that is not on the public internet is not a page we can watch anyway."""
    host = urllib.parse.urlsplit(url).hostname
    if not host:
        raise ProbeRefused("not_found", "that address has no host in it")
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        raise ProbeRefused("not_found", f"{host} does not resolve")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ProbeRefused("blocked", f"{host} is on a private network, which we will not fetch")
    return host


def _lines_from_html(raw):
    """The same normalisation the sweeper uses, kept small on purpose: one page, no feed parsing."""
    text = raw.decode("utf-8", "replace")
    text = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", "\n", text)
    text = re.sub(r"&[a-z]+;", " ", text)
    lines = [html.unescape(re.sub(r"\s+", " ", l)).strip() for l in text.split("\n")]
    return [l for l in lines if len(l) > 2]


def probe(url, kind="html"):
    """Read a page once, at the moment a watch is added, so the client sees what we see instead of
    waiting ten minutes to find out the address was wrong. Returns (lines, None) or raises ProbeRefused."""
    if PROBE_FAKE:
        if "/blocked" in url:
            raise ProbeRefused("challenge", "the page answered with a bot wall")
        return ["Consultation opened on 1 January 2027", "Closing date 14 February 2027",
                "Guidance updated"], None
    _public_host(url)
    req = urllib.request.Request(url, headers={"User-Agent": PROBE_UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=PROBE_TIMEOUT_S) as r:
            raw = r.read(PROBE_MAX_BYTES + 1)
            ctype = (r.headers.get("Content-Type") or "").lower()
            final = r.geturl()
    except urllib.error.HTTPError as e:
        kind_ = "challenge" if e.code in (401, 403, 429, 503) else "not_found"
        raise ProbeRefused(kind_, f"the page answered {e.code}")
    except urllib.error.URLError as e:
        raise ProbeRefused("tls" if "ssl" in str(e).lower() else "blocked", str(getattr(e, "reason", e))[:120])
    except (socket.timeout, TimeoutError):
        raise ProbeRefused("blocked", f"the page did not answer within {PROBE_TIMEOUT_S} seconds")
    if final != url:
        _public_host(final)
    if "json" in ctype or kind == "feed":
        try:
            text = json.dumps(json.loads(raw.decode("utf-8", "replace")), indent=0)
        except ValueError:
            text = raw.decode("utf-8", "replace")
        lines = [l.strip() for l in text.splitlines() if len(l.strip()) > 2]
    else:
        lines = _lines_from_html(raw)
    if not lines:
        raise ProbeRefused("not_found", "we read the page and found no text in it")
    return lines[:4000], None

STOPWORDS = {"the", "and", "for", "with", "from", "that", "this", "your", "you", "are", "was", "were",
             "have", "has", "had", "not", "all", "can", "will", "our", "any", "may", "but", "they", "them",
             "their", "there", "which", "when", "what", "who", "how", "its", "also", "into", "than", "then",
             "cookie", "cookies", "accept", "reject", "privacy", "settings", "skip", "menu", "search",
             "home", "contact", "about", "login", "sign", "javascript", "use", "using", "page", "site",
             "website", "click", "here", "more", "read", "view", "back", "next", "previous", "share"}


def suggest_words(lines, limit=8):
    """The words that keep appearing in what we just read, so a client can point at one instead of writing
    a pattern. Frequency only, no judgement: the list is offered, never applied."""
    counts = {}
    for line in lines:
        seen = set()
        for w in re.findall(r"[a-z]{4,}", line.lower()):
            if w in STOPWORDS or w in seen:
                continue
            seen.add(w)
            counts[w] = counts.get(w, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    # a listing page repeats its signal words, a short page may not: on a short read, one mention is all
    # there is, so the bar drops rather than returning nothing at the moment someone wants a suggestion
    floor = 2 if len(lines) >= 20 else 1
    return [w for w, n in ranked if n >= floor][:limit]



def guess_kind(url):
    """A feed is a feed by its address. Everything else is read as HTML, which is the only kind of page
    this watcher can honestly claim to read, and the sweeper records the reason when it cannot."""
    low = (url or "").lower().split("?")[0]
    if low.endswith((".rss", ".xml", ".atom", "/feed", "/rss")) or "/feed/" in low or low.endswith(".json"):
        return "feed"
    return "html"


def client_max_sources(con, cid):
    """The client's own plan limit, from clients/<slug>/config.json, which is what a human edits. Falls
    back to the template default rather than to no limit: a limit that silently disappears is worse than
    a wrong one, because the bill stops following the data."""
    row = con.execute("SELECT slug FROM clients WHERE id = ?", (cid,)).fetchone() if cid else None
    if row:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "clients", row["slug"], "config.json")
        try:
            return int((json.load(open(path)).get("limits") or {}).get("max_sources") or 25)
        except (OSError, ValueError, TypeError):
            return 25
    return 25


def _short_date(iso):
    """ "28 Dec" for a stored date, or the text as it came if it is not a date."""
    try:
        return datetime.fromisoformat(iso).strftime("%-d %b")
    except (TypeError, ValueError):
        return iso or ""


def _promo_until(row):
    """The ISO date a reading was quoted until, or ""."""
    try:
        return row["until"] or ""
    except (KeyError, IndexError):
        return ""


def price_spark(rows, width=220, height=44):
    """An inline SVG of the price history, newest last. No library, no JavaScript, no request.

    A reading the page quoted "until" a date is shaded across the stretch it was in force, so a promotion is
    visible as a period rather than only as a date on one row: the drop and its end date are one story, and
    the shape of the line alone cannot tell a promo from a rival's cut (BACKLOG §0, "the history page does not
    draw the promo window"). The shading uses opacity on currentColor, so no rule in the stylesheet has to move.
    """
    vals = [r["value"] for r in rows]
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or (hi * 0.01) or 1
    step = width / (len(vals) - 1)
    pts = " ".join(f"{i * step:.1f},{height - 4 - (v - lo) / span * (height - 8):.1f}"
                   for i, v in enumerate(vals))
    bands = ""
    for i, r in enumerate(rows):
        if not _promo_until(r):
            continue
        x0 = i * step
        x1 = min(width, x0 + step)
        bands += (f'<rect x="{x0:.1f}" y="0" width="{max(1.0, x1 - x0):.1f}" height="{height}" '
                  f'fill="currentColor" opacity=".13"/>')
    up = vals[-1] >= vals[0]
    cls = "up" if up else "down"
    return (f'<svg class="spark {cls}" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            f'role="img" aria-label="price history, {len(vals)} readings, from {fmt_price(vals[0])} '
            f'to {fmt_price(vals[-1])}{"" if not bands else ", shaded where the page quoted an end date"}"'
            f'>{bands}<polyline points="{pts}" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linejoin="round"/></svg>')


def view_price_one(con, u, qs):
    """One pair's price history: every recorded movement, the line it was read from, a sparkline.

    The cell in the grid is the last number; this is where a buyer checks whether 12.99 is a rise or
    the price it has always been. Client-filtered like everything else: a watch that is not on this
    client's list is a 404, not an empty page."""
    cid = cid_of(u)
    sid = (qs.get("sid") or [""])[0].strip()
    w = con.execute("SELECT * FROM sources WHERE client_id = ? AND sid = ?", (cid, sid)).fetchone() if cid else None
    if not w:
        return None
    prod = None
    if "product_id" in w.keys() and w["product_id"]:
        prod = con.execute("SELECT name, code FROM products WHERE client_id = ? AND id = ?",
                           (cid, w["product_id"])).fetchone()
    rows = con.execute('SELECT value, at, line, currency, "until" FROM prices '
                       'WHERE client_id = ? AND source_id = ? ORDER BY id', (cid, w["id"])).fetchall()
    name = f'“{prod["name"]}”' if prod else esc(w["sid"])
    head = (f'<section class="hero"><div><p class="eyebrow">price history</p><h1>{name}</h1>'
            f'<p class="sub">{esc(_host(w["url"]))} · {esc(w["sid"])} · '
            f'{(f"""<a href="{esc(safe_href(w["url"]))}" rel="noopener">the page</a>.""" if safe_href(w["url"]) else "")} '
            f'Every movement the sweeper recorded, oldest first.</p></div>'
            f'<div class="badges"><span class="pill">{len(rows)} movement{"" if len(rows) == 1 else "s"}'
            f'</span></div></section>')
    notice = ('<p class="ok">Alert saved. It fires when the price crosses, not on every sweep.</p>'
              if (qs.get("saved") or [""])[0] == "1" else "<!---->")
    below = w["alert_below"] if "alert_below" in w.keys() else None
    above = w["alert_above"] if "alert_above" in w.keys() else None
    # the alert is a number the client typed, so it carries the currency they typed it in: 1,000 DKK is
    # not 1,000 pounds, and a threshold with no currency on it is a threshold that can fire by accident
    acur = ((w["alert_currency"] if "alert_currency" in w.keys() else None) or "GBP").upper()
    told = ", ".join(x for x in (f"under {fmt_money(below, acur)}" if below is not None else "",
                                 f"over {fmt_money(above, acur)}" if above is not None else "") if x)
    alert_html = (f'<div class="sect"><h2>Tell me when it moves</h2>'
                  f'<span class="tag">{("alert set: " + told) if told else "no alert"}</span></div>'
                  f'<form method=post action=/watch/alert class="card">'
                  f'<input type=hidden name=csrf value="{u["csrf"]}">'
                  f'<input type=hidden name=sid value="{esc(w["sid"])}">'
                  f'<label>Alert me in</label>'
                  f'<select name=cur>' + "".join(
                      f'<option value="{c}"{" selected" if c == acur else ""}>{c}'
                      f'{"" if c == "GBP" else " (converted from the shop's price)"}</option>'
                      for c in ("GBP", "EUR", "DKK", "USD", "SEK", "NOK", "CHF", "PLN")) +
                  f'</select>'
                  f'<label>Tell me when the price is under <span class="mut">(that currency, leave empty '
                  f'for none)</span></label>'
                  f'<input name=below type=number step=0.01 min=0 value="{below if below is not None else ""}">'
                  f'<label>And when it is over</label>'
                  f'<input name=above type=number step=0.01 min=0 value="{above if above is not None else ""}">'
                  f'<p class="hint">A crossing becomes a change in your feed, sent outside quiet hours like '
                  f'any other. A price that stays on the same side is not repeated.</p>'
                  f'<p><button>Save alert</button></p></form>')
    if not rows:
        body = notice + head + ('<p class="empty">No price has been read from this page yet. The next sweep '
                                'will record the first one if it can find a price.</p>') + alert_html
        return page("Price history", body, u, here="/grid")
    # the newest reading's currency is what is on screen: converting the history would be inventing numbers
    # the page never showed, and a change of currency shows up as a label, not as a price move
    cur_code = _cur_of(rows[-1])
    cur, first = rows[-1]["value"], rows[0]["value"]
    pct = 100 * (cur / first - 1) if first and _cur_of(rows[0]) == cur_code else 0
    cls = "up" if pct > 0 else "down" if pct < 0 else ""
    home = _home_note(rows[-1])
    body = notice + head + (f'<p class="kv"><span>Now</span><b>{fmt_money(cur, cur_code)}</b>{home} '
                   f'<span class="{cls}">{pct:+.1f}% since the first reading</span> '
                   f'<span class="mut">· last moved {(rows[-1]["at"] or "").replace("T", " ")[:16]}</span></p>'
                   f'<p>{price_spark(rows)}</p>')
    trs = ""
    prev = None
    # the promo column appears only when the page has ever quoted an end date: a table of dashes teaches
    # nothing and pushes the line that matters off a phone screen
    has_promo = any(_promo_until(r) for r in rows)
    for r in rows:
        delta = ""
        if prev:
            p = 100 * (r["value"] / prev - 1) if prev else 0
            delta = f'{p:+.1f}%'
        prev = r["value"]
        promo = ""
        if has_promo:
            u = _promo_until(r)
            promo = f'<td class="mut">{esc(_short_date(u)) if u else "—"}</td>'
        trs += (f'<tr><td>{esc((r["at"] or "").replace("T", " ")[:16])}</td>'
                f'<td><b>{fmt_money(r["value"], _cur_of(r))}</b></td><td>{delta or "first"}</td>'
                f'{promo}<td class="mut">{esc(_pounds_only(r["line"] or ""))}</td></tr>')
    body += alert_html
    body += ('<table class="summary"><thead><tr><th>When</th><th>Price</th><th>Change</th>'
             + ('<th>Promo until</th>' if has_promo else '') +
             '<th>Read from</th></tr></thead><tbody>' + trs + "</tbody></table>"
             '<p class="hint">One row per movement, not per sweep: a price that sits still is a gap in '
             'this table, not a missing reading. A reading with several prices on the page is the '
             "shop's own structured data where it has it.</p>"
             f'<p><a href="/grid">Back to the grid</a> · <a href="/sources#w-{esc(w["sid"])}">the watch</a></p>')
    return page("Price history", body, u, here="/grid")


def _csv_safe(v):
    """A cell a spreadsheet will not execute.

    Excel and Sheets treat a cell beginning =, +, - or @ as a formula, so a product name (or anything else
    a client's CSV import brought with it) can run when the export is opened. Prefixing with an apostrophe
    is the convention the spreadsheets understand: the text is shown, nothing is evaluated."""
    t = "" if v is None else str(v)
    if t[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + t
    return t


def view_grid_csv(con, u):
    """The grid as CSV: what a buyer actually does with it (and a second answer for a spreadsheet)."""
    cid = cid_of(u)
    base, args = ("client_id = ?", [cid]) if cid else ("1=1", [])
    rows = con.execute(f"SELECT * FROM products WHERE {base} ORDER BY lower(name)", args).fetchall()
    watches = con.execute(f"SELECT * FROM sources WHERE {base}", args).fetchall()
    out = io.StringIO()
    wr = csv.writer(out)
    wr.writerow(["product", "code", "site", "price", "previous", "change_pct", "last_move", "watch",
                 "promo_until", "currency", "price_gbp"])
    latest = grid_latest(con, [w["id"] for w in watches])
    for p in rows:
        paired = False
        for w in watches:
            if w["product_id"] != p["id"]:
                continue
            paired = True
            two = latest.get(w["id"], [])
            if not two:
                wr.writerow([_csv_safe(p["name"]), _csv_safe(p["code"] or ""), _host(w["url"]), "", "", "",
                             "", w["sid"], "", "", ""])
                continue
            cur = two[0]["value"]
            prev = two[1]["value"] if len(two) > 1 else None
            pct = f"{100 * (cur / prev - 1):+.1f}" if prev else ""
            try:
                until = two[0]["until"] or ""
            except (KeyError, IndexError):
                until = ""
            cur_code = _cur_of(two[0])
            gbp = _to_gbp(cur, cur_code)
            wr.writerow([_csv_safe(p["name"]), _csv_safe(p["code"] or ""), _host(w["url"]), f"{cur:.2f}",
                         f"{prev:.2f}" if prev is not None else "", pct,
                         (two[0]["at"] or "").replace("T", " ")[:16], w["sid"], until, cur_code,
                         f"{gbp:.2f}" if gbp is not None else ""])
        if not paired:
            # the grid shows this product with a dash across it; the export says the same thing rather
            # than quietly dropping the row (found 2026-12-27: a client's unlinked products vanished)
            wr.writerow([_csv_safe(p["name"]), _csv_safe(p["code"] or ""), "", "", "", "", "", "", "",
                         "", ""])
    return out.getvalue()


def _price_histories(con, ids, per_watch=40):
    """The last `per_watch` readings for every tracked watch, oldest first, in one windowed query."""
    out = {}
    ids = sorted({int(i) for i in ids})
    for i in range(0, len(ids), 400):
        part = ids[i:i + 400]
        q = ("WITH r AS (SELECT source_id, id, value, at, \"until\", currency, line, ROW_NUMBER() OVER "
             "(PARTITION BY source_id ORDER BY id DESC) AS rn FROM prices "
             f"WHERE source_id IN ({','.join('?' * len(part))})) "
             f"SELECT source_id, value, at, \"until\", currency, line FROM r WHERE rn <= {int(per_watch)} "
             "ORDER BY source_id, rn DESC")
        for row in con.execute(q, part):
            out.setdefault(row["source_id"], []).append(row)
    return out


def _price_suspect(row):
    """A reading the sweeper itself said to check (the page's own text disagrees with it)."""
    return row is not None and "check this" in ((row["line"] if "line" in row.keys() else "") or "")


def view_prices(con, u):
    """Every watch that shows a price today, grouped by the shop, with its move and its shape.

    Item 1's first slice: the sweeper writes one row per movement into `prices` and this reads the
    histories in one windowed query (not one per row). Client-filtered server-side unless the operator
    has no client selected, which is the same branch every other list uses.

    Rewritten 2026-12-29: the table used to show the watch's slug (`acer-palmatum-trompenb-marshallsgarden-c`)
    with an unformatted "before" and no room for what the row is. Now each row is the product it is, on the
    shop it is, linked to its history, with the previous figure in the same currency and a sparkline of every
    reading. A move from a reading that was flagged to check is shown as a dash, not a percentage.
    """
    cid = cid_of(u)
    base, args = ("s.client_id = ?", [cid]) if cid else ("1=1", [])
    rows = con.execute(f"""SELECT s.id, s.sid, s.client_id, s.url, s.price_rule, s.price_note,
                                  s.product_id, p.name AS product_name
                           FROM sources s LEFT JOIN products p ON p.id = s.product_id
                           WHERE {base} AND s.active = 1 ORDER BY s.sid""", args).fetchall()
    hist = _price_histories(con, [r["id"] for r in rows])
    tracked = [r for r in rows if hist.get(r["id"])]
    untracked = [r for r in rows if not r["price_rule"] and not hist.get(r["id"])]
    pending = [r for r in rows if r["price_rule"] and not hist.get(r["id"])]

    def label(r):
        name = (r["product_name"] if "product_name" in r.keys() else "") or ""
        return name or r["sid"].replace("-", " ")

    sites = {}
    for r in tracked:
        sites.setdefault(_host(r["url"]) or "other", []).append(r)
    moved7 = promos = checks = 0
    for r in tracked:
        reads = hist[r["id"]]
        cur = reads[-1]
        prev = reads[-2] if len(reads) > 1 else None
        if _promo_until(cur):
            promos += 1
        if _price_suspect(cur):
            checks += 1
        if prev and not _price_suspect(prev) and prev["value"] and _fresh(cur["at"], hours=168):
            if (_pct_between(cur, prev) or 0) and abs(_pct_between(cur, prev)) >= MOVED_PCT:
                moved7 += 1

    body = (f'<section class="hero"><div><p class="eyebrow">prices</p><h1>What it costs today</h1>'
            f'<p class="sub">{len(tracked)} watch{"es" if len(tracked) != 1 else ""} with a price, across '
            f'{len(sites)} shop{"" if len(sites) == 1 else "s"}. Each figure is the last number the page '
            f'showed and the shape is every reading we have. A page with one clear amount is tracked '
            f'without being asked; a range needs a pattern.</p></div>'
            f'<div class="badges"><span class="pill">{len(tracked)} tracked</span>'
            f'<a class="pill" href="/grid">the grid</a></div></section>')
    body += f"""<div class="strip">
<div class="s"><p class="n">{len(tracked)}<small>priced</small></p><p class="l">watches with a figure today</p></div>
<div class="s"><p class="n">{len(sites)}<small>shops</small></p><p class="l">each with at least one price read</p></div>
<div class="s"><p class="n">{moved7}<small>moved 7d</small></p><p class="l">at least half a percent against the reading before</p></div>
<div class="s"><p class="n">{promos}<small>on promo</small></p><p class="l">{checks} reading{"s" if checks != 1 else ""} flagged to check</p></div>
</div>"""

    if tracked:
        for host in sorted(sites):
            group = sites[host]
            gm = 0
            for r in group:
                reads = hist[r["id"]]
                if len(reads) > 1 and reads[-2]["value"] and not _price_suspect(reads[-2]):
                    if abs(100 * (reads[-1]["value"] / reads[-2]["value"] - 1)) >= MOVED_PCT and \
                            (reads[-1]["currency"] or "GBP") == (reads[-2]["currency"] or "GBP"):
                        gm += 1
            trs = ""
            for r in sorted(group, key=lambda x: label(x).lower()):
                reads = hist[r["id"]]
                cur = reads[-1]
                prev = reads[-2] if len(reads) > 1 else None
                delta, cls = "—", ""
                _p = _pct_between(cur, prev) if not _price_suspect(prev) else None
                if _p is not None:
                    pct = _p
                    cls = "up" if pct > 0 else "down" if pct < 0 else ""
                    # under 1% is a conversion artifact, not a move: show the dash, not a fake +0.2%
                    delta = f'{pct:+.1f}%' if abs(pct) >= MOVED_PCT else "—"
                flag = ' <span class="tag">check</span>' if _price_suspect(cur) else ""
                trs += (f'<tr><td><a href="/price?sid={urllib.parse.quote(r["sid"])}"><b>{esc(label(r))}</b></a>'
                        f'{flag}<br><span class="mut">{esc(r["sid"])}</span></td>'
                        f'<td><b>{fmt_money(cur["value"], _cur_of(cur))}</b>{_home_note(cur)}'
                        f'{_until_note(cur)}</td>'
                        f'<td class="{cls}">{delta}</td>'
                        f'<td>' + (fmt_money(prev["value"], _cur_of(prev)) if prev else "—") + '</td>'
                        f'<td>{human_when(cur["at"])}</td>'
                        f'<td>{len(reads)}</td>'
                        f'<td>{price_spark(reads, width=110, height=26)}</td></tr>')
            body += (f'<div class="sect"><h2>{esc(host)}</h2><span class="tag">{len(group)} '
                     f'watch{"es" if len(group) != 1 else ""}'
                     + (f' · {gm} moved' if gm else '') + '</span></div>'
                     '<table class="summary"><thead><tr><th>Product</th><th>Now</th><th>Moved</th>'
                     '<th>Before</th><th>Last move</th><th>Reads</th><th>Trend</th></tr></thead><tbody>'
                     + trs + '</tbody></table>')
        body += ('<p class="hint">A dash under Moved means there is no trustworthy earlier reading to compare '
                 'with: either this is the first reading, or the one before it was flagged check. "check" '
                 "beside a price means the page's own text disagrees with the figure we read.</p>")
    else:
        body += ('<p class="empty">No watch tracks a price yet. On <a href="/sources">Watches</a>, give one a '
                 'price pattern and the sweeper starts recording the number.</p>')
    if pending:
        body += (f'<p class="hintline">{len(pending)} watch{"" if len(pending) == 1 else "es"} ha'
                 f'{"s" if len(pending) == 1 else "ve"} a price pattern and no reading yet: the next sweep fills '
                 f'{"it" if len(pending) == 1 else "them"} in.</p>')
        said = [p for p in pending if "price_note" in p.keys() and p["price_note"]]
        if said:
            body += ('<ul class="movers">' + "".join(
                f'<li><b>{esc(p["sid"])}</b> <span class="mut">{esc(p["price_note"][:110])}</span></li>'
                for p in said[:8]) + '</ul>')
    body += ('<p class="hintline">Have a product list? <a href="/grid">The grid</a> puts your products '
             'against the sites watching them.</p>')
    if untracked:
        body += (f'<p class="hintline">{len(untracked)} other watch{"" if len(untracked) == 1 else "es"} show no '
                 f'single clear price. A page with exactly one amount is tracked by itself; a range or an '
                 f'announcement needs a pattern, which you set on <a href="/sources">Watches</a>.</p>')
    return page("Prices", body, u)


def _paste_delimiter(lines):
    """Which separator a paste uses.

    Not the character that appears most in the first line: a product name with a comma in it ("Compost,
    peat-free") outvoted the tab that actually separates the columns, and the row then parsed as one
    column split through the middle of the name. A tab is a much stronger signal than a comma inside text,
    so tabs win when most lines have one, then semicolons when they are consistent and commas are not,
    then commas."""
    body = [l for l in lines[:50] if l.strip()]
    if not body:
        return ","
    def share(ch):
        return sum(1 for l in body if ch in l) / len(body)
    tab, semi, comma = share("\t"), share(";"), share(",")
    if tab >= 0.5:
        return "\t"
    if semi > 0 and semi >= comma:
        return ";"
    return ","


def parse_product_csv(text):
    """Rows of (code, name) from a pasted product list.

    Friendly to what people actually paste: cells copied from Excel or Sheets (tab separated), a CSV
    file, or a plain list with one product per line and no header at all. When the first row names a
    name column ("name", "product", "product name", "title") that row is a header and an optional
    code column ("code", "sku", "ref", "reference") is read; otherwise every row is a product, its
    first cell the name. Every other column is ignored on purpose: a list pasted out of a spreadsheet
    usually carries stock, cost and category too, and none of that is ours to store."""
    raw = (text or "").lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = [l for l in raw.split("\n") if l.strip()]
    if not lines:
        return [], "Paste the product list first, or choose a CSV file."
    delim = _paste_delimiter(lines)
    rows = [r for r in csv.reader(lines, delimiter=delim) if any((c or "").strip() for c in r)]
    if not rows:
        return [], "No product rows in that paste."
    head = [(c or "").strip().lower() for c in rows[0]]
    has_header = any(c in ("name", "product", "product name", "title") for c in head)
    if not has_header and len({len(r) for r in rows}) > 1:
        # ragged columns and no header is not a table, it is a list of names with commas in them
        # ("Compost, peat-free 40L"): every line is one product
        rows = [[l.strip()] for l in lines]
    ncol = next((i for i, c in enumerate(head) if c in ("name", "product", "product name", "title")), None)
    if ncol is not None:
        ccol = next((i for i, c in enumerate(head) if c in ("code", "sku", "ref", "reference")), None)
        data = rows[1:]
    else:
        # no header: with more than one column, the column with the longest text is the name and a
        # column of short code-like cells is the code (a spreadsheet pasted as "GC-101 <tab> Compost")
        ncols = max(len(r) for r in rows)
        if ncols >= 2:
            means = [sum(len((r[i] if i < len(r) else "").strip()) for r in rows) / len(rows)
                     for i in range(ncols)]
            ncol = max(range(ncols), key=lambda i: means[i])
            cand = [i for i in range(ncols) if i != ncol and all(
                re.fullmatch(r"[A-Za-z0-9._/-]{1,24}", (r[i] if i < len(r) else "").strip())
                for r in rows)]
            ccol = cand[0] if len(cand) == 1 else None
        else:
            ncol, ccol = 0, None
        data = rows
    out, seen = [], set()
    for r in data:
        name = (r[ncol] if ncol < len(r) else "").strip()[:120]
        code = (r[ccol] if ccol is not None and ccol < len(r) else "").strip()[:40]
        if len(name) < 2 or name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append((code, name))
    if not out:
        return [], "No product rows found. Put one product per line, or a header row with a name column."
    return out, ""


def _shop_name(url):
    """'www.offspring.co.uk' -> 'offspring'; 'www.jdsports.co.uk' -> 'jdsports'. The chip says the shop,
    not the whole host: the point is telling three chips apart at a glance (2027-01-02)."""
    host = _host(url)
    if not host:
        return "other"
    parts = host.split(".")
    keep = parts[-2] if len(parts) > 2 and parts[-2] not in ("co", "com", "org", "net") else parts[0]
    return keep or host


def _short_name(name, width=26):
    """A product name that fits a chip, cut on a word boundary so it still reads."""
    name = re.sub(r"\s+", " ", (name or "").strip())
    if len(name) <= width:
        return name
    cut = name[:width].rsplit(" ", 1)[0] or name[:width]
    return cut.rstrip(",·- ") + "…"


def _watch_label(row):
    """A watch as a person reads it: the product, then the shop. The slug is a URL detail, not a name."""
    name = (row["pname"] if "pname" in row.keys() else "") or ""
    shop = _shop_name(row["url"] if "url" in row.keys() else "")
    return f"{_short_name(name, 30)} · {shop}" if name else f'{row["sid"]} · {shop}'


def _host(url):
    try:
        return re.sub(r"^www\.", "", (urllib.parse.urlsplit(url).hostname or "").lower())
    except ValueError:
        return ""


# the sweeper's own politeness rule (tools/sweep_clients.HOST_SPACING_S): one read per host per 5 s
HOST_SPACING_S = 5


def _suggest_interval(srcs):
    """A default a client can keep: the shortest interval they already use, and never under 10 minutes.

    The number in the box is an offer, not a promise, so it is set to something honest for this account
    rather than to 60 regardless of what it is watching."""
    try:
        ivs = [int(s["interval_min"] or 60) for s in (srcs or [])]
    except (TypeError, ValueError):
        ivs = []
    return max(10, min(ivs) if ivs else 60)


def _pace(minutes):
    """'about every 4 minutes', or 'about every 20 seconds' when the answer is under a minute."""
    if minutes >= 1:
        return f"about every {minutes:.0f} minutes"
    return f"about every {max(5, round(minutes * 60))} seconds"


def _load_hint(srcs):
    """The sentence under the interval box: what this account already asks of each shop, and the floor."""
    load = host_load(srcs)
    if not load:
        return ('<p class="hint">We read any one shop at most once every five seconds. Add several watches '
                'on the same shop and that shop sets the pace, not the interval on its own.</p>')
    h, n, each, real = load[0]
    if each / n < HOST_SPACING_S / 60.0:
        # the floor, not the interval, is what decides: asking for less will not be served
        return (f'<p class="hint">You already watch {n} pages on {esc(h)} every {each} minutes, which asks '
                f'for {_pace(each / n)} from one shop. We read any one shop at most once every '
                f'{HOST_SPACING_S} seconds, so that is really {_pace(real)}: a shorter interval there will '
                f'not make it quicker.</p>')
    return (f'<p class="hint">You already watch {n} pages on {esc(h)} every {each} minutes, so that shop is '
            f'read {_pace(real)}. We read any one shop at most once every {HOST_SPACING_S} seconds.</p>')


def host_load(srcs):
    """[(host, watches, minutes each, real minutes between reads)] for the shops with more than one watch.

    "Every 60 minutes" on its own is misleading once a client watches fourteen pairs on one shop: that is
    fourteen reads an hour on one host, one about every four minutes, and the sweeper's 5-second-per-host
    spacing is what really decides the pace. Measured with tools/bench_sweep.py: 600 reads across 30 hosts
    land on the per-host floor, not on the sum of the intervals. So the page says the truth a client can
    act on, and flags the case the floor cannot serve at all (BACKLOG §0, interval hint).
    """
    by = {}
    for s in srcs or []:
        h = _host(s["url"] if "url" in s.keys() else "")
        if not h:
            continue
        by.setdefault(h, []).append(int(s["interval_min"] or 60))
    out = []
    for h, ivs in by.items():
        if len(ivs) < 2:
            continue
        shortest = min(ivs)
        want = shortest / len(ivs)          # minutes between two reads if everything ran on time
        real = max(want, HOST_SPACING_S / 60.0)
        out.append((h, len(ivs), shortest, real))
    out.sort(key=lambda t: t[3])
    return out


def _fresh(iso, hours=24):
    try:
        t = datetime.fromisoformat(iso)
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - t) < timedelta(hours=hours)
    except (TypeError, ValueError):
        return False


def grid_movers(con, products, watches, days=7, limit=4):
    """The few prices that moved most in the window, newest reading against the oldest inside it.

    The grid shows every cell, which answers "what is it now" but not "what changed". One line of
    verdict at the top is the difference between a table and a report: a product only appears when
    the watch actually has two readings inside the window, so a single reading is never a move.

    One query for the whole window, grouped here: at 2,000 watches the per-watch version was 2,002
    queries for four lines of output."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
    ids = sorted({w["id"] for w in watches})
    if not ids:
        return []
    pname = {p["id"]: p["name"] for p in products}
    watch_of = {w["id"]: w for w in watches}
    span = {}
    cur_of = {}
    for i in range(0, len(ids), 400):
        part = ids[i:i + 400]
        q = (f"SELECT source_id, value, currency, line FROM prices WHERE at >= ? AND value > 0 AND "
             f"source_id IN ({','.join('?' * len(part))}) ORDER BY source_id, id")
        for r in con.execute(q, [cutoff] + part):
            # a reading flagged as a check is not a move: a kroner figure against a pound one is how this
            # list came to show "-84.9%, £629.00 to £95.00" for an offspring watch (2027-01-01)
            if "check this" in (r["line"] or ""):
                span.pop(r["source_id"], None)
                continue
            home, _ = _fx().to_home(r["value"], (r["currency"] or "GBP").upper())
            if home is None:
                continue
            first, _last = span.get(r["source_id"], (None, None))
            span[r["source_id"]] = (home if first is None else first, home)
            cur_of[r["source_id"]] = "GBP"
    out = []
    for sid_w, (was, cur) in span.items():
        if not was or not cur or sid_w not in watch_of:
            continue
        pct = 100 * (cur / was - 1)
        if abs(pct) < MOVED_PCT:
            continue
        w = watch_of[sid_w]
        out.append({"pct": pct, "cur": cur, "was": was, "sid": w["sid"], "currency": cur_of.get(sid_w),
                    "name": pname.get(w["product_id"], w["sid"]), "host": _host(w["url"])})
    out.sort(key=lambda m: -abs(m["pct"]))
    return out[:limit]


PER_PAGE = 60             # products on one page of the grid
LINKS_PER_PAGE = 25       # unlinked watches listed at a time
# what counts as "moved" on the grid and in the movers list: a figure under 1% away from the one before it
# is a conversion artifact, not a price change (Jonas, 2027-01-02; brieftext.SUB_PCT, NOTES §120)
MOVED_PCT = 1.0
PRODUCTS_PER_PAGE = 40    # rows of the client's own product list
SUGGEST_SHOWN = 20        # suggestions rendered at once; the rest wait behind a decision


def grid_latest(con, watch_ids, per_watch=2):
    """The newest `per_watch` readings for every watch, in one query.

    This is the difference between a page that works at 2,000 watches and one that does not: the first
    version asked the database once per cell (4,003 queries and 2.3 s for 500 products on 4 sites), and
    the fix is one windowed query in chunks small enough for SQLite's variable limit."""
    ids = sorted({int(i) for i in watch_ids if i is not None})
    out = {}
    for i in range(0, len(ids), 400):
        part = ids[i:i + 400]
        q = ("WITH r AS (SELECT source_id, value, at, \"until\", currency, line, ROW_NUMBER() OVER "
             f"(PARTITION BY source_id ORDER BY id DESC) AS rn FROM prices "
             f"WHERE source_id IN ({','.join('?' * len(part))})) "
             f"SELECT source_id, value, at, \"until\", currency, line FROM r WHERE rn <= {int(per_watch)} "
             "ORDER BY source_id, rn")
        for row in con.execute(q, part):
            out.setdefault(row["source_id"], []).append(row)
    return out


_FX = {}


def _fx():
    """platform/fx.py, loaded by path: the platform is imported as a module by the tests and run as a script
    by the service, and a plain `import fx` only works in one of those worlds."""
    if "m" in _FX:
        return _FX["m"]
    try:
        import fx as _m
    except ImportError:
        import importlib.util
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fx.py")
        spec = importlib.util.spec_from_file_location("qw_fx", path)
        _m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_m)
    _FX["m"] = _m
    return _m


def fmt_money(value, cur=None):
    """The figure in pounds. A reading the page quoted in another currency is converted at today's rate.

    The site is read by UK shops and by us; a figure in kroner beside a column of pounds read as a price
    collapse, and Jonas asked for no kroner anywhere on the site (2027-01-01). The reading keeps the
    page's own currency in the database - that is the fact - and only what is shown is in pounds.
    """
    if value is None:
        return "—"
    cur = (cur or "GBP").upper()
    if cur != "GBP":
        conv = _to_gbp(value, cur)
        if conv is not None:
            return _fx().money(conv, "GBP")
        return f"{value:,.2f}"            # no rate: the number alone, never another currency's symbol
    try:
        return _fx().money(value, "GBP")
    except Exception:
        return fmt_price(value)


def _cur_of(row):
    try:
        return row["currency"] or "GBP"
    except (KeyError, IndexError):
        return "GBP"


_KR_AMOUNT = re.compile(r"\bkr\s?(\d[\d,]*(?:\.\d{1,2})?)")


def _pounds_only(text):
    """A stored label with any kroner figure replaced by its pounds equivalent (one definition, in brieftext)."""
    return brieftext.pounds_text(text or "")


def _line_of(row):
    try:
        return row["line"] or ""
    except (KeyError, IndexError):
        return ""


def _flagged_row(row):
    """True when the reading itself carries our own 'check this' doubt (a clearance floor, a shop that
    publishes a wrong figure). grid_latest() does not always select the line, hence the guard."""
    return "check this" in _line_of(row)


def _pct_between(cur, prev):
    """The percentage move, or None when the two readings are in different currencies.

    A watch that moved from a kroner page to the shop's UK page reads 1303 DKK and then £124: comparing the
    numbers would print -90.5% for a price that did not move (found 2027-01-02 on tower-london).
    """
    try:
        if not prev or not prev["value"] or not cur["value"]:
            return None
        if (cur["currency"] or "GBP").upper() != (prev["currency"] or "GBP").upper():
            return None
        return 100 * (cur["value"] / prev["value"] - 1)
    except (KeyError, IndexError, TypeError):
        return None


def _home_note(row):
    """ "", or a plain warning when the page quoted a currency we have no rate for.

    The figure above it is already in pounds (fmt_money), so there is no second number under it any more:
    the "~£149" line under "kr 1,328.00" was the site mentioning kroner, which is what Jonas asked to
    stop (2027-01-01)."""
    try:
        cur = row["currency"] or "GBP"
        value = row["value"]
    except (KeyError, IndexError):
        return ""
    if cur == "GBP":
        return ""
    try:
        conv, note = _fx().to_home(value, cur)
    except Exception:
        conv, note = None, "no rate"
    if conv is None:
        return '<br><small class="mut">no rate: shown without conversion</small>'
    return ""


def _to_gbp(value, cur):
    """The figure in pounds, or None when the currency is unknown or has no rate."""
    try:
        conv, _ = _fx().to_home(value, cur)
        return conv
    except Exception:
        return None


def _until_note(row):
    """ "promo until 28 Dec" under a price, when the page said the figure expires."""
    try:
        u = row["until"]
    except (KeyError, IndexError):
        return ""
    if not u:
        return ""
    try:
        d = datetime.fromisoformat(u)
        return f'<br><small class="mut">promo until {d.strftime("%-d %b")}</small>'
    except ValueError:
        return f'<br><small class="mut">promo until {esc(u)}</small>'


def _pages(n, per):
    return max(1, (n + per - 1) // per)


def _qs_int(qs, key, default=1):
    try:
        v = int((qs or {}).get(key, [default])[0])
    except (TypeError, ValueError):
        return default
    return max(1, v)


def _pager(here, page_n, pages, q="", extra=""):
    """Previous / Next plus the count, keeping the filter. Plain links, so it works without JavaScript."""
    if pages <= 1:
        return ""
    bits = []
    qq = f"&q={urllib.parse.quote(q)}" if q else ""
    if page_n > 1:
        bits.append(f'<a class="pill" href="{here}?page={page_n - 1}{qq}{extra}">Previous</a>')
    bits.append(f'<span class="pill">{page_n} of {pages}</span>')
    if page_n < pages:
        bits.append(f'<a class="pill" href="{here}?page={page_n + 1}{qq}{extra}">Next</a>')
    return '<p class="pager">' + " ".join(bits) + "</p>"


def view_grid(con, u, notice="", err="", qs=None):
    """The price grid: the client's products down the side, the competitor sites across the top.

    Item 1's CSV half. A cell is a watch linked to a product, so the number is the newest row in
    `prices` for that watch, the delta is against the row before it, and a move in the last 24 hours
    is flagged. Matching a product list to pages is not automatic yet: the watches are linked here
    by hand, and the unmatched pairs stay visible as an empty cell rather than a guess.

    Built for 500 products, not 40: the grid is one windowed query (not one per cell) and one page of
    products at a time (`?page`, `?q`), the product picker is a single datalist rather than 500 options
    repeated in every row, and the suggestion and pairing lists are capped and paginated. The same page
    at 500 products x 4 sites measured 57 MB before that and 2.3 s of database work."""
    cid = cid_of(u)
    base, args = ("client_id = ?", [cid]) if cid else ("1=1", [])
    products = con.execute(f"SELECT * FROM products WHERE {base} ORDER BY lower(name), id", args).fetchall()
    watches = con.execute(f"SELECT * FROM sources WHERE {base} ORDER BY sid", args).fetchall()
    linked = [w for w in watches if w["product_id"]]
    cells = {}
    for w in linked:
        cells.setdefault((w["product_id"], _host(w["url"])), w)
    hosts = sorted({h for (_p, h) in cells if h})
    latest = grid_latest(con, [w["id"] for w in linked])
    q = ((qs or {}).get("q") or [""])[0].strip()
    page_n = _qs_int(qs, "page")
    if q:
        ql = q.lower()
        hits = [p for p in products
                if ql in (p["name"] or "").lower() or ql in (p["code"] or "").lower()]
    else:
        hits = products
    pages = _pages(len(hits), PER_PAGE)
    page_n = min(page_n, pages)
    shown = hits[(page_n - 1) * PER_PAGE: page_n * PER_PAGE]
    body = (f'<section class="hero"><div><p class="eyebrow">price grid</p><h1>Products by rival</h1>'
            f'<p class="sub">{len(products)} product{"" if len(products) == 1 else "s"}, '
            f'{len(hosts)} site{"" if len(hosts) == 1 else "s"} with a watch on a product. Each cell is the '
            f'last number the page showed; a move in the last day is flagged.</p></div>'
            f'<div class="badges"><span class="pill">{len(linked)} linked watch'
            f'{"" if len(linked) == 1 else "es"}</span>'
            f'<a class="pill" href="/grid.csv">CSV</a></div></section>')
    if notice:
        body += f'<p class="ok">{esc(notice)}</p>'
    if err:
        body += f'<p class="problem"><b>Not added.</b> {esc(err)}</p>'

    # how much of the grid actually has a number in it, and what that number says about the row: a
    # wall of dashes with no totals reads as "nothing works"; the same table with counts reads as
    # "25 of 108 pairs priced, 6 moved, 9 on promo" (2026-12-29).
    priced_cells = moved_cells = promo_cells = 0
    cell_stats = {}
    for p in products:
        vals = []
        for h in hosts:
            w = cells.get((p["id"], h))
            reads = latest.get(w["id"], []) if w else []
            if not reads:
                continue
            cur = reads[0]
            prev = reads[1] if len(reads) > 1 else None
            priced_cells += 1
            if prev and prev["value"] and (_pct_between(cur, prev) or 0) and abs(_pct_between(cur, prev)) >= MOVED_PCT:
                moved_cells += 1
            if _promo_until(cur):
                promo_cells += 1
            gbp = _to_gbp(cur["value"], _cur_of(cur))
            if _flagged_row(cur):
                # the reading is flagged: it is not the price of this product in any size a buyer can
                # use (a clearance on the last two sizes, a shop publishing a wrong figure). It stays a
                # cell you can open, but it does not set the row's lowest price or its spread: endclothing's
                # €33 on two tiny sizes made the Gazelle Indoor read "336% spread" (2027-01-01).
                continue
            if gbp:
                vals.append((gbp, cur["value"], _cur_of(cur), h))
        cell_stats[p["id"]] = vals
    if products and hosts:
        body += (f'<div class="strip">'
                 f'<div class="s"><p class="n">{priced_cells}<small>prices</small></p><p class="l">cells '
                 f'with a figure today, of {len(products) * len(hosts)} product × shop pairs</p></div>'
                 f'<div class="s"><p class="n">{moved_cells}<small>moved</small></p><p class="l">cells that '
                 f'differ from the reading before them</p></div>'
                 f'<div class="s"><p class="n">{promo_cells}<small>on promo</small></p><p class="l">figures '
                 f'a page quoted with an end date</p></div>'
                 f'<div class="s"><p class="n">{len(linked)}<small>linked</small></p><p class="l">watches '
                 f'tied to a product on this list</p></div></div>')
        top = grid_movers(con, products, linked)
        if top:
            items = "".join(
                f'<li><a href="/price?sid={urllib.parse.quote(m["sid"])}">{esc(m["name"])}</a> '
                f'<span class="mut">{esc(m["host"])}</span> '
                f'<span class="{"up" if m["pct"] > 0 else "down"}">{m["pct"]:+.1f}%</span> '
                f'<span class="mut">{fmt_money(m["was"], m.get("currency"))} to {fmt_money(m["cur"], m.get("currency"))}</span></li>'
                for m in top)
            body += (f'<div class="sect"><h2>Biggest moves, last 7 days</h2>'
                     f'<span class="tag">{len(top)}</span></div>'
                     f'<ul class="movers">{items}</ul>')
        if len(products) > 12:
            body += (f'<form method=get action=/grid class="gridfind">'
                     f'<input type=search name=q value="{esc(q)}" placeholder="Find a product or code" '
                     f'aria-label="Find a product"><button class="small">Find</button>'
                     + (f' <a class="pill" href="/grid">All {len(products)}</a>' if q else "")
                     + '</form>')
        th = "".join(f"<th>{esc(h)}</th>" for h in hosts)
        th += "<th>Lowest</th><th>Spread</th>"
        trs = ""
        for p in shown:
            tds = ""
            for h in hosts:
                w = cells.get((p["id"], h))
                reads = latest.get(w["id"], []) if w else []
                if not reads:
                    note = (w["price_note"] if w and "price_note" in w.keys() else "") or ""
                    if note:
                        # the page answered "not that size" (or another refusal): show the answer,
                        # not a dash that looks like "no watch here"
                        tds += (f'<td class="mut">—<br><small>{esc(note[:90])}</small></td>')
                    else:
                        tds += '<td class="mut">—</td>'
                    continue
                cur = reads[0]
                prev = reads[1] if len(reads) > 1 else None
                delta, cls = "", ""
                _p = _pct_between(cur, prev)
                if _p is not None:
                    pct = _p
                    cls = "up" if pct > 0 else "down" if pct < 0 else ""
                    # under 1%: a conversion artifact, so no percentage is printed beside the price
                    delta = (f' <span class="{cls}">{pct:+.1f}%</span>' if abs(pct) >= MOVED_PCT else "")
                moved = ' <span class="tag">moved</span>' if _fresh(cur["at"]) else ""
                if _flagged_row(cur):
                    tds += (f'<td class="mut"><a href="/price?sid={urllib.parse.quote(w["sid"])}" '
                            f'title="{esc(_pounds_only(_line_of(cur)))[:300]}">'
                            f'<b>{fmt_money(cur["value"], _cur_of(cur))}</b>?</a> '
                            f'<small>check this</small></td>')
                    continue
                tds += (f'<td><a href="/price?sid={urllib.parse.quote(w["sid"])}" '
                        f'title="history, last moved {(cur["at"] or "").replace("T", " ")[:16]}">'
                        f'<b>{fmt_money(cur["value"], _cur_of(cur))}</b></a>{_home_note(cur)}'
                        f'{delta}{moved}' + _until_note(cur) + '</td>')
            vals = cell_stats.get(p["id"]) or []
            if vals:
                lo = min(vals, key=lambda x: x[0])
                hi = max(vals, key=lambda x: x[0])
                if len(vals) < 2:
                    spread_html = '<td class="mut" title="only one shop prices this here">—</td>'
                else:
                    spread = (100 * (hi[0] / lo[0] - 1)) if lo[0] else 0
                    spread_html = ('<td' + (' class="up"' if spread >= 1 else '') + f'>{spread:.1f}%</td>')
                tds += (f'<td><b>{fmt_money(lo[1], lo[2])}</b><br><span class="mut">{esc(_pounds_only(lo[3]))}</span></td>'
                        + spread_html)
            else:
                tds += '<td class="mut">—</td><td class="mut">—</td>'
            code = f' <span class="mut">{esc(p["code"])}</span>' if p["code"] else ""
            if "size" in p.keys() and p["size"]:
                code += f' <span class="tag">{esc(p["size"])}</span>'
            trs += f'<tr><td>{esc(p["name"])}{code}</td>{tds}</tr>'
        # one footer row, so each shop column says how much of it has a number and how much moved
        foot = '<tr class="tot"><td class="mut">Across the list</td>'
        for h in hosts:
            hn = hm = 0
            for p in products:
                w = cells.get((p["id"], h))
                reads = latest.get(w["id"], []) if w else []
                if not reads:
                    continue
                hn += 1
                prev = reads[1] if len(reads) > 1 else None
                if prev and prev["value"] and abs(100 * (reads[0]["value"] / prev["value"] - 1)) >= MOVED_PCT and \
                        (reads[0]["currency"] or "GBP") == (prev["currency"] or "GBP"):
                    hm += 1
            foot += f'<td class="mut">{hn} priced · {hm} moved</td>'
        foot += '<td></td><td></td></tr>'
        count = (f'<span class="tag">showing {len(shown)} of {len(hits)}'
                 + (f' matching “{esc(q)}”' if q else "") + f' x {len(hosts)}</span>')
        body += (f'<div class="sect"><h2>The grid</h2>{count}</div>'
                 f'<table class="summary"><thead><tr><th>Product</th>{th}</tr></thead><tbody>{trs}'
                 f'</tbody><tfoot>{foot}</tfoot></table>'
                 + _pager("/grid", page_n, pages, q)
                 + '<p class="hint">A dash means no watch is linked for that pair. Not every product is sold '
                 'everywhere, and a blank is left blank rather than filled with a guess. Lowest and Spread '
                 'compare the figures in pounds, so a shop quoting another currency is not called cheapest '
                 'for the wrong reason.</p>')
    elif products:
        body += ('<p class="hintline">No watch is linked to a product yet. Link one below and the grid fills '
                 'in on the next sweep.</p>')
    else:
        body += ('<p class="empty">No products on the list yet. Paste the CSV below, or add watches on '
                 '<a href="/sources">Watches</a> and link them once the products are in.</p>')

    n_sug = n_nf = 0
    sug = []
    if cid:
        n_sug = con.execute("SELECT COUNT(*) c FROM matches m JOIN products p ON p.id = m.product_id "
                            "WHERE m.client_id = ? AND m.state = 'suggested'", (cid,)).fetchone()["c"]
        n_nf = con.execute("SELECT COUNT(*) c FROM matches WHERE client_id = ? AND state = 'not_found'",
                           (cid,)).fetchone()["c"]
        if n_sug:
            sug = con.execute("""SELECT m.*, p.name AS pname FROM matches m
                                 JOIN products p ON p.id = m.product_id
                                 WHERE m.client_id = ? AND m.state = 'suggested'
                                 ORDER BY m.site, lower(p.name) LIMIT ?""", (cid, SUGGEST_SHOWN)).fetchall()
    suggested_here = n_sug > 1
    if n_sug or n_nf:
        body += '<div class="sect"><h2>Pages we think are yours</h2><span class="tag">one click each</span></div>'
    if sug:
        trs = ""
        for m in sug:
            try:
                alts = json.loads(m["alternatives"] or "[]")
            except ValueError:
                alts = []
            alt_html = "".join(
                (f'<br><span class="mut">or <a href="{esc(safe_href(a.get("url")))}" rel="noopener">'
                 f'{esc(a.get("title"))}</a>' if safe_href(a.get("url")) else
                 f'<br><span class="mut">or {esc(a.get("title"))}')
                + f' ({round(100 * (a.get("score") or 0))}%)</span>' for a in alts)
            price = fmt_price(m["price"]) if m["price"] is not None else "—"
            via_l, via_txt = None, ""
            if m["via"]:
                via_l = m["via"]
                via_txt = ("product feed" if "/products.json" in m["via"]
                           else "search" if "/search" in m["via"] else "sitemap")
            via_html = (f'<br><span class="mut">found in the <a href="{esc(safe_href(via_l))}" rel="noopener">'
                        f'{via_txt}</a></span>' if safe_href(via_l) else "")
            trs += (f'<tr><td><b>{esc(m["pname"])}</b></td><td>{esc(m["site"])}{via_html}</td>'
                    f'<td>' + (f'<a href="{esc(safe_href(m["url"]))}" rel="noopener">{esc(m["title"])}</a>'
                              if safe_href(m["url"]) else esc(m["title"])) + ' '
                    f'<span class="mut">({round(100 * (m["score"] or 0))}%)</span>{alt_html}</td>'
                    f'<td>{price}</td>'
                    f'<td><form method=post action=/grid/match class="inline">'
                    f'<input type=hidden name=csrf value="{u["csrf"]}">'
                    f'<input type=hidden name=id value="{m["id"]}">'
                    f'<button class="small" name=action value=accept>It is this</button> '
                    f'<button class="small" name=action value=reject>Not this</button></form></td></tr>')
        body += ('<table class="summary"><thead><tr><th>Your product</th><th>Site</th><th>We think it is</th>'
                 '<th>Price</th><th></th></tr></thead><tbody>' + trs + '</tbody></table>'
                 '<p class="hint">Accepting adds a watch on that page and links it to the product; nothing is '
                 'linked until you press. A price here is the catalogue\'s, not a reading yet.</p>')
        if n_sug > len(sug):
            body += (f'<p class="hintline">{n_sug - len(sug)} more suggestion'
                     f'{"" if n_sug - len(sug) == 1 else "s"} waiting. Accept or reject these and the rest '
                     f'appear.</p>')
    if n_nf:
        body += (f'<p class="hintline">{n_nf} product slip{"" if n_nf == 1 else "s"} found nothing clear '
                 f'enough on their sites. They are recorded as not found and searched again when discovery '
                 f'next runs; nothing is guessed.</p>')
    if products and watches:
        # one product picker for the whole page: 500 options in a datalist, not 500 per row
        datalist = ('<datalist id="prods">'
                    + "".join(f'<option value="{esc(p["name"])}">' for p in products) + '</datalist>')
        open_w = [w for w in watches if not w["product_id"]]
        lp = _qs_int(qs, "lp")
        lpages = _pages(len(open_w), LINKS_PER_PAGE)
        lp = min(lp, lpages)
        trs = ""
        for w in open_w[(lp - 1) * LINKS_PER_PAGE: lp * LINKS_PER_PAGE]:
            trs += (f'<tr><td><a href="/sources#w-{esc(w["sid"])}"><b>{esc(w["sid"])}</b></a></td>'
                    f'<td>{esc(_host(w["url"]) or "—")}</td>'
                    f'<td><form method=post action=/grid/link class="inline">'
                    f'<input type=hidden name=csrf value="{u["csrf"]}">'
                    f'<input type=hidden name=sid value="{esc(w["sid"])}">'
                    f'<input name=product list=prods size=26 placeholder="product name" '
                    f'aria-label="product for {esc(w["sid"])}">'
                    f'<input name=size size=6 placeholder="size" '
                    f'aria-label="size for {esc(w["sid"])}" '
                    f'title="optional: the variant to price, like UK 9">'
                    f'<button class="small">Link</button></form></td></tr>')
        body += ('<div class="sect"><h2>Which watch is which product</h2>'
                 f'<span class="tag">{len(open_w)} watch{"" if len(open_w) == 1 else "es"} not linked</span></div>'
                 + datalist
                 + ('<table class="summary"><thead><tr><th>Watch</th><th>Site</th><th>Product</th></tr>'
                    f'</thead><tbody>{trs}</tbody></table>' if open_w else
                    '<p class="hintline">Every watch is linked to a product.</p>')
                 + _pager("/grid", lp, lpages, q, extra="&page=" + str(page_n))
                 + '<p class="hint">Type the product name and pick it from the list; an exact name links '
                 'it, and a name not on your list is refused rather than guessed at. A watch already linked '
                 'stays linked until the product is removed.</p>')
    may_edit = u.get("role") == "owner" or u.get("is_operator")
    if cid and not may_edit and products:
        body += ('<p class="hintline">The product list is the account owner\'s to change. Ask them to add '
                 'or remove products; you can still link watches and set price alerts.</p>')
    if cid and may_edit:
        if products:
            pp = _qs_int(qs, "pp")
            ppages = _pages(len(products), PRODUCTS_PER_PAGE)
            pp = min(pp, ppages)
            trs = ""
            for p in products[(pp - 1) * PRODUCTS_PER_PAGE: pp * PRODUCTS_PER_PAGE]:
                trs += (f'<tr><td>{esc(p["name"])}</td><td>{esc(p["code"] or "—")}</td>'
                        f'<td><form method=post action=/grid/product/remove class="inline">'
                        f'<input type=hidden name=csrf value="{u["csrf"]}">'
                        f'<input type=hidden name=id value="{p["id"]}">'
                        f'<button class="small">Remove</button></form></td></tr>')
            body += ('<div class="sect"><h2>Your product list</h2>'
                     f'<span class="tag">{len(products)} on the list</span></div>'
                     '<table class="summary"><thead><tr><th>Product</th><th>Code</th><th></th></tr></thead>'
                     f'<tbody>{trs}</tbody></table>'
                     + _pager("/grid", pp, ppages, q, extra="&page=" + str(page_n))
                     + '<p class="hint">Removing a product takes it off the grid and drops its suggestions; '
                     'watches already linked to it stay, just unlinked.</p>')
        body += (f'<div class="sect"><h2>Add products</h2><span class="tag">paste or upload</span></div>'
                 f'<form method=post action=/grid/import class="card">'
                 f'<input type=hidden name=csrf value="{u["csrf"]}">'
                 f'<label>Paste or drop a list here</label>'
                 f'<textarea name=csv id=prodcsv rows=7 '
                 f'placeholder="GC-101\tPeat-free multipurpose compost 40L\nGC-102\tPerennial border pack"></textarea>'
                 f'<p><label class="mut">Or choose a CSV file: '
                 f'<input type=file id=prodfile accept=".csv,text/csv,text/plain"></label></p>'
                 f'<p class="hint">Copy the cells straight out of Excel, Google Sheets or a CSV file and paste '
                 f'them in. A header row with <b>name</b> and, if you have it, <b>code</b> or <b>sku</b> is '
                 f'read when it is there; with no header, each line is a product name. Other columns '
                 f'(price, stock, category) are ignored. A name already on the list is skipped, so pasting '
                 f'twice does no harm.</p>'
                 f'<p><button>Add products</button></p></form>'
                 '<script>(function(){var f=document.getElementById("prodfile"),t=document.getElementById("prodcsv");'
                 'if(!f||!t)return;f.addEventListener("change",function(){var x=f.files&&f.files[0];if(!x)return;'
                 'var r=new FileReader();r.onload=function(){t.value=String(r.result||"");};r.readAsText(x);});})();</script>')
    return page("Grid", body, u)


def view_sources(con, u, notice="", err="", suggest=None):
    cid = cid_of(u)
    # ordered by product, then shop: the list is read to answer "is this shoe covered?", and by slug it
    # answered "what starts with a" (2027-01-02)
    rows = con.execute("""SELECT s.*, p.name AS pname FROM sources s
                          LEFT JOIN products p ON p.id = s.product_id
                          WHERE s.client_id = ?
                          ORDER BY lower(COALESCE(p.name, s.sid)), s.sid""", (cid,)).fetchall()
    states = {r["id"]: watch_state(r) for r in rows}
    # the newest two readings per watch: the price and what it was before, for the delta
    pxs = {}
    for r in rows:
        two = con.execute("SELECT value, at FROM prices WHERE source_id = ? ORDER BY id DESC LIMIT 2",
                          (r["id"],)).fetchall()
        if two:
            pxs[r["id"]] = two
    bad = [r for r in rows if states[r["id"]] != "ok"]
    good = [r for r in rows if states[r["id"]] == "ok"]

    body = f"""<section class="hero"><div><p class="eyebrow">watches</p><h1>What we look at</h1>
<p class="sub">{len(rows)} pages, each with its own rules and its own clock. Changing one is a config edit,
not a rebuild.</p></div><div class="badges">
{'<span class="pill held">' + str(len(bad)) + ' need attention</span>' if bad else '<span class="tag live">all current</span>'}
</div></section>"""
    if notice:
        body += f'<p class="ok">{esc(notice)}</p>'
    if err:
        body += f'<p class="problem"><b>Not added.</b> {esc(err)}</p>'
    if suggest and suggest.get("words"):
        chips = "".join(
            f'<form method=post action=/watch/keep class="inline">'
            f'<input type=hidden name=csrf value="{u["csrf"]}">'
            f'<input type=hidden name=sid value="{esc(suggest["sid"])}">'
            f'<input type=hidden name=word value="{esc(word)}"><button class="chip">{esc(word)} +</button>'
            f'</form>' for word in suggest["words"])
        body += ('<div class="sect"><h2>Words that kept appearing</h2>'
                 f'<span class="tag">{esc(suggest["sid"])}</span></div>'
                 '<p class="hint">Press one to add it to this watch\'s pattern. Only lines containing it are '
                 'reported. Nothing is applied unless you press.</p>'
                 f'<p class="chips">{chips}</p>')

    if rows:
        summary, seen_p = "", None
        for r in rows:
            st = states[r["id"]]
            word = {"ok": "ok", "paused": "paused", "blocked": "blocked"}.get(st, st)
            mark = ('<span class="pill held">' + word + '</span>' if st != "ok"
                    else '<span class="pill sent">ok</span>')
            pkey = r["product_id"] or r["sid"]
            if pkey != seen_p:
                seen_p = pkey
                n_in = sum(1 for x in rows if (x["product_id"] or x["sid"]) == pkey)
                summary += (f'<tr class="grouprow"><td colspan="4"><b>{esc(r["pname"] or "not linked to a product")}</b>'
                            f'<span class="mut"> · {n_in} shop{"" if n_in == 1 else "s"}</span></td></tr>')
            summary += (f'<tr><td><a href="#w-{esc(r["sid"])}">{esc(_shop_name(r["url"]))}</a>'
                        f'<br><span class="mut">{esc(r["sid"])}</span></td>'
                        f'<td>{r["interval_min"]}m</td>'
                        f'<td>{esc((r["last_sweep"] or "never").replace("T", " ")[:16])}</td>'
                        f'<td>{mark}</td></tr>')
        body += ('<table class="summary"><thead><tr><th>Shop</th><th>Every</th><th>Last swept</th>'
                 '<th>State</th></tr></thead><tbody>' + summary + "</tbody></table>")

    def cards(items):
        out = ""
        for r in items:
            st = states[r["id"]]
            problem = ""
            if st == "blocked":
                problem = (f'<p class="problem"><b>We cannot read this page.</b> '
                           f'{esc(r["error_kind"])}: {esc(r["last_error"] or "")}. '
                           f'{esc(explain_block(r["error_kind"]))}</p>')
            elif st == "paused":
                problem = (f'<p class="problem">Paused until '
                           f'{esc((r["paused_until"] or "").replace("T", " ")[:16])}. Nothing will be checked '
                           f'until then, and nothing is lost.</p>')
            pause_form = ""
            if (u["role"] or "") == "owner" or u["is_operator"]:
                if st == "paused":
                    pause_form = (f'<form method=post action=/watch/pause class="inline">'
                                  f'<input type=hidden name=csrf value="{u['csrf']}">'
                                  f'<input type=hidden name=sid value="{esc(r["sid"])}">'
                                  f'<input type=hidden name=days value="0">'
                                  f'<button class="small">Resume now</button></form>')
                else:
                    pause_form = (f'<form method=post action=/watch/pause class="inline">'
                                  f'<input type=hidden name=csrf value="{u['csrf']}">'
                                  f'<input type=hidden name=sid value="{esc(r["sid"])}">'
                                  f'<button class="small" name=days value="7">Pause for a week</button>'
                                  f'<button class="small" name=days value="1">a day</button></form>')
            price_html, price_form = "", ""
            if pxs.get(r["id"]):
                cur = pxs[r["id"]][0]
                prev = pxs[r["id"]][1] if len(pxs[r["id"]]) > 1 else None
                delta = ""
                if prev and prev["value"]:
                    _pp = _pct_between(cur, prev)
                    delta = (f' <span class="mut">({_pp:+.1f}%)</span>' if _pp is not None
                             and abs(_pp) >= MOVED_PCT else "")
                price_html = (f'<p class="kv"><span>Price</span><b>{fmt_price(cur["value"])}</b>{delta}'
                              f'<span class="mut"> · {(cur["at"] or "").replace("T", " ")[:16]}</span></p>')
            price_form = (f'<form method=post action=/watch/price class="inline">'
                          f'<input type=hidden name=csrf value="{u['csrf']}">'
                          f'<input type=hidden name=sid value="{esc(r["sid"])}">'
                          f'<input name=rule value="{esc(r["price_rule"] or "")}" maxlength=200 '
                          f'placeholder="regex for the price, group 1 is the number" '
                          f'aria-label="price pattern for {esc(r["sid"])}">'
                          f'<button class="small">Track price</button></form>')
            # what the last read actually saw, on the card and not only in the moment the watch was added:
            # "we read it" is a claim a client cannot check, two quoted lines are evidence they can. Page
            # text, so escaped like everything else from a stranger's page.
            read_html = ""
            try:
                _read = json.loads(r["last_lines"] or "[]")
            except (TypeError, ValueError):
                _read = []
            if isinstance(_read, list) and _read:
                quoted = " · ".join(f'“{esc(str(l)[:70])}”' for l in _read[:2])
                more = f' <span class="mut">+{len(_read) - 2} more</span>' if len(_read) > 2 else ""
                read_html = f'<p class="kv"><span>Read</span>{quoted}{more}</p>'
            if has_baseline(r["id"]):
                read_html += (f'<p class="hintline"><a href="/snapshot?first='
                              f'{urllib.parse.quote(r["sid"])}">the page as it was when we started</a>'
                              f'</p>')
            _card_title = (f'{esc(r["pname"])} · {esc(_shop_name(r["url"]))}' if r["pname"]
                           else esc(r["sid"]))
            out += f"""<div class="card watch" id="w-{esc(r["sid"])}">
<header><h2>{_card_title}</h2><span class="tag">{st if st != "ok" else "live"}</span>
<span class="tag">{r["interval_min"]} min</span></header>
<p class="url">{(f'<a href="{esc(safe_href(r["url"]))}" rel="noopener">{esc(r["url"])}</a>'
                        if safe_href(r["url"]) else esc(r["url"]))}</p>
{read_html}
<p class="kv"><span>Keep</span><code>{esc(r["keep_rule"] or ".")}</code></p>
<p class="kv"><span>Drop</span><code>{esc(r["drop_rule"] or "—")}</code></p>
{price_html}
{price_form}
{f'<p class="why">{esc(r["note"])}</p>' if r["note"] else ""}
<p class="kv"><span>Last checked</span><b>{esc((r["last_sweep"] or "never").replace("T", " ")[:16])}</b></p>
{problem}
{pause_form}
</div>"""
        return out

    if bad:
        body += '<div class="sect"><h2>Needs attention</h2><span class="tag">not swept on schedule</span></div>'
        body += '<div class="cards2">' + cards(bad) + "</div>"
    if good:
        body += '<div class="sect"><h2>Watching</h2><span class="tag">on schedule</span></div>'
        body += '<div class="cards2">' + cards(good) + "</div>"
    if not rows:
        body += '<p class="empty">No watches yet. Add one below, or send a request and we add it for you.</p>'
    if cid:
        limit = client_max_sources(con, cid)
        body += f"""<div class="sect"><h2>Add a watch</h2><span class="tag">{len(rows)} of {limit}</span></div>
<form method=post action=/watch/new class="card">
<input type=hidden name=csrf value="{u['csrf']}">
<label>Page address</label>
<input name=url required maxlength=400 placeholder="https://example.com/whats-new">
<label>Name for it <span class="mut">(lowercase, dashes)</span></label>
<input name=name maxlength=40 placeholder="whats-new" pattern="[A-Za-z0-9 -]{{3,40}}">
<label>Check it every <span class="mut">(minutes, 10 or more)</span></label>
<input name=interval_min type=number min=10 max=1440 value="{_suggest_interval(rows)}">
{_load_hint(rows)}
<label>Only tell me about lines containing <span class="mut">(optional, a pattern)</span></label>
<input name=keep maxlength=200 placeholder="deadline|closing date|out of stock">
<p class="hint">Leave the pattern empty and every change is reported. We read the page as soon as you
add it and show you what we found.</p>
<label class="check"><input type=checkbox name=anyway value=1> Add it anyway if we cannot read it now</label>
<p><button>Add watch</button></p>
</form>"""
    return page("Watches", body, u)


def view_requests(con, u, msg="", err="", draft=""):
    cid = cid_of(u)
    rows = con.execute("SELECT * FROM requests WHERE client_id = ? AND visible_to_client = 1 "
                       "ORDER BY asked_at DESC", (cid,)).fetchall()
    open_statuses = ("new", "quoted", "accepted")
    open_rows = [r for r in rows if r["status"] in open_statuses]
    done_rows = [r for r in rows if r["status"] not in open_statuses]
    body = f"""<section class="hero"><div><p class="eyebrow">requests</p><h1>Ask for something</h1>
<p class="sub">{len(open_rows)} open, {len(done_rows)} done. Every special request is classified and quoted
before any work starts.</p></div></section>"""
    if msg:
        body += f'<p class="ok">{esc(msg)}</p>'
    if err:
        body += f'<p class="problem"><b>That did not send.</b> {esc(err)}</p>'
    if open_rows:
        body += '<div class="sect"><h2>Open</h2><span class="tag">work in progress</span></div><div class="cards2">'
    for r in open_rows:
        money = f'${r["quote_usd"]:.0f}' if r["quote_usd"] else "no charge"
        body += f"""<div class="card req">
<header><h2>{human_when(r["asked_at"])}</h2><span class="pill">{esc(r["status"])}</span>
{f'<span class="tag">{esc(r["level"])}</span>' if r["level"] else '<span class="tag">unclassified</span>'}
<span class="tag">{money}</span></header>
<p>{esc(r["body"])}</p>
{f'<p class="why">{esc(r["resolution"])}</p>' if r["resolution"] else ""}
</div>"""
    if open_rows:
        body += "</div>"
    if done_rows:
        body += '<div class="sect"><h2>Done</h2><span class="tag">history</span></div><div class="cards2">'
        for r in done_rows:
            money = f'${r["quote_usd"]:.0f}' if r["quote_usd"] else "no charge"
            body += f"""<div class="card req">
<header><h2>{human_when(r["asked_at"])}</h2><span class="pill">{esc(r["status"])}</span>
<span class="tag">{esc(r["level"] or "unclassified")}</span><span class="tag">{money}</span></header>
<p>{esc(r["body"])}</p>
{f'<p class="why">{esc(r["resolution"])}</p>' if r["resolution"] else ""}
</div>"""
    if done_rows:
        body += "</div>"
    if not rows:
        body += '<p class="empty">No requests yet.</p>'
    body += f"""<div class="sect"><h2>New request</h2></div>
<form method=post action=/requests class="card">
<input type=hidden name=csrf value="{u['csrf']}">
<label>What do you need?</label>
<textarea name=body rows=4 required placeholder="Watch this page and tell me when the deadline changes">{esc(draft)}</textarea>
<p class="hint">Plain words are fine. If it is more than a config change we come back with a price before
starting.</p>
<p><button>Send request</button></p>
</form>"""
    return page("Requests", body, u)


def view_team(con, u, created=None, msg="", err=""):
    cid = cid_of(u)
    if not cid:
        return page("Team", "<h1>Team</h1><p class=mut>Pick a client first.</p>", u)
    c = con.execute("SELECT * FROM clients WHERE id = ?", (cid,)).fetchone()
    team = con.execute("""SELECT id, username, role, created, last_login FROM users
                          WHERE client_id = ? ORDER BY (role = 'member'), username""", (cid,)).fetchall()
    owners = sum(1 for t in team if t["role"] == "owner")
    can_manage = bool(u["is_operator"]) or u.get("role") == "owner"

    body = f"""<section class="hero"><div><p class="eyebrow">{esc(c["slug"])}</p><h1>Team</h1>
<p class="sub">{len(team)} account{'s' if len(team) != 1 else ''}, {owners} of them owner.
An owner can add people, set their passphrases and remove them. Everyone else can read the changes and ask
for things.</p></div></section>"""
    if msg:
        body += f'<p class="ok">{esc(msg)}</p>'
    if err:
        body += f'<p class="problem"><b>That did not send.</b> {esc(err)}</p>'
    if err:
        body += f'<p class="warn">{esc(err)}</p>'
    if created:
        who, pw = created
        body += f"""<div class="card panel"><header><h2>Passphrase for {esc(who)}</h2>
<span class="tag">shown once</span></header>
<p>Give this to them directly. It is not stored anywhere and cannot be shown again; if it is lost, set a new
one here.</p>
<pre>{esc(pw)}</pre></div>"""

    rows = ""
    for t in team:
        actions = ""
        if can_manage:
            actions = (f'<form method=post action="/team/reset" class="inline">'
                       f'<input type=hidden name=csrf value="{u["csrf"]}">'
                       f'<input type=hidden name=user value="{t["id"]}">'
                       f'<button class="quiet">new passphrase</button></form>')
            if t["id"] != u["id"]:
                actions += (f'<form method=post action="/team/remove" class="inline" '
                            f'onsubmit="return confirm(&quot;Remove {esc(t["username"])}?&quot;)">'
                            f'<input type=hidden name=csrf value="{u["csrf"]}">'
                            f'<input type=hidden name=user value="{t["id"]}">'
                            f'<button class="quiet">remove</button></form>')
        rows += (f'<tr><td><b>{esc(t["username"])}</b>{" <span class=\'pill\'>you</span>" if t["id"] == u["id"] else ""}</td>'
                 f'<td><span class="pill">{esc(t["role"])}</span></td>'
                 f'<td>{esc((t["last_login"] or "never")[:16].replace("T", " "))}</td>'
                 f'<td>{actions}</td></tr>')
    body += ('<table><thead><tr><th>Account</th><th>Role</th><th>Last sign in</th><th></th></tr></thead><tbody>'
             + rows + "</tbody></table>")

    if can_manage:
        body += f"""<div class="sect"><h2>Add someone</h2><span class="tag">owner only</span></div>
<form method=post action=/team/add class="card">
<input type=hidden name=csrf value="{u['csrf']}">
<div class="row">
<div><label>Username</label><input name=username placeholder="books-at-phantom" autocapitalize=none required></div>
<div><label>Role</label><select name=role><option value=member>member</option><option value=owner>owner</option></select></div>
</div>
<p class="hint">We generate the passphrase and show it once, here, so nothing is sent by email.</p>
<p><button>Add account</button></p>
</form>"""
    return page("Team", body, u)


def view_docs(con, u):
    if u["is_operator"] and not u["view_as"]:
        cs = con.execute("SELECT slug, api_token FROM clients ORDER BY slug").fetchall()
        body = ("<h1>Your data</h1><p class=mut>You are signed in as the operator, so this page lists every "
                "client feed instead of one. Each client sees only their own.</p>")
        body += rows_to_html(cs, [
            ("slug", "Client", lambda r: f'<a href="/admin/client?id={r["id"]}">{esc(r["slug"])}</a>'),
            ("feed", "Feed URL", lambda r: f'<code>/api/feed.json?token={esc(r["api_token"] or "off")}</code>'),
        ], "No clients yet.")
        return page("Your data", body, u)
    c = con.execute("SELECT * FROM clients WHERE id = ?", (cid_of(u),)).fetchone()
    token = c["api_token"] or "no token yet: ask us to enable your feed"
    body = f"""<h1>Your data</h1>
<p>Everything we detect is yours. Three ways to get it, same records in all three.</p>
<h2>1. This page</h2><p class=mut>Changes, holds and requests are all here. No email required.</p>
<h2>2. CSV export</h2><p><a href="/events.csv">Download every change as CSV</a></p>
<h2>3. Live feed</h2>
<p class=mut>For your own tooling. Keep the token private; ask us to rotate it any time.</p>
<pre>GET /api/feed.json?token={esc(token)}</pre>
<p class=mut>Returns the newest 200 events as JSON, including the lines we held back.</p>
<h2>4. A reader (Atom)</h2>
<p class=mut>The changes we sent you, newest first, for any RSS or Atom reader. Paste it where a reader asks for
a feed address. Held-back lines are not in it: this is the reading list, not the record.</p>
<pre>GET /api/feed.rss?token={esc(token)}</pre>"""
    return page("Your data", body, u)


def watch_problems(sid, url, keep, drop, require_url=True):
    """The rules a watch has to pass, in one place.

    They used to live only in the client-page POST, so the wizard had to either duplicate them or trust a form.
    A bad rule left in place is the mistake you live with for weeks, which is why this is not a one-liner."""
    problems = []
    if not re.match(r"^[a-z0-9][a-z0-9-]{1,40}$", sid or ""):
        problems.append("the watch id must be lowercase letters, digits and dashes")
    if require_url and not (url or "").startswith(("https://", "http://127.0.0.1")):
        problems.append("the page address must be an https URL")
    for label, rule in (("keep", keep), ("drop", drop)):
        if rule:
            try:
                re.compile(rule)
            except re.error as e:
                problems.append(f"the {label} rule is not a valid regex: {e}")
    return problems


def sweep_one_now(con, slug, sid):
    """Fetch one watch once and say what happened, from the operator page.

    Onboarding had no proof: a client could be created, given a watch and handed over without anything ever
    having fetched the page. This runs the real sweeper for one watch, so the answer is the same one the cron
    will give, not a separate probe that agrees with itself."""
    import importlib.util
    path = os.path.join(PRODUCT, "tools", "sweep_clients.py")
    spec = importlib.util.spec_from_file_location("qw_sweep_now", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rows = mod.due_sources(con, True, slug)
    row = next((r for r in rows if r["sid"] == sid), None)
    if row is None:
        return {"sid": sid, "status": "not found", "lines": [], "read": 0,
                "error": "no active watch with that id on that client", "kind": "", "at": ""}
    status = mod.sweep_one(con, row)
    back = con.execute("SELECT last_lines, last_error, kind, last_sweep FROM sources WHERE id = ?",
                       (row["id"],)).fetchone()
    try:
        lines = json.loads(back["last_lines"] or "[]")
    except Exception:
        lines = []
    return {"sid": sid, "status": status, "lines": lines[:6], "read": len(lines),
            "error": back["last_error"] or "", "kind": back["kind"] or "", "at": back["last_sweep"] or ""}


def atom_feed(client, events, host):
    """The same changes as the JSON feed, as Atom, so a client can put them in a reader.

    Every alert product eventually gets asked for this, and the answer "use our API" is the one that loses the
    client to whatever sends them an email. Sent changes only: a reader is a place to read, not a place to
    audit, and the held lines are on the platform and in the JSON feed.

    Ids are URLs on purpose, and they are stable: Atom readers key on them, and a reader that thinks every
    entry is new every hour is a reader the client turns off."""
    base = f"http://{host}"
    def x(v):
        return escape(str(v or ""), {'"': "&quot;"})
    updated = (events[0]["detected_at"] if events else now())
    out = ['<?xml version="1.0" encoding="utf-8"?>',
           '<feed xmlns="http://www.w3.org/2005/Atom">',
           f"<title>{x(client['name'] or client['slug'])} · Quiet Watch</title>",
           f"<id>{x(base)}/api/feed.rss?client={x(client['slug'])}</id>",
           f"<link rel=\"alternate\" type=\"text/html\" href=\"{x(base)}/events\"/>",
           f"<link rel=\"self\" type=\"application/atom+xml\" href=\"{x(base)}/api/feed.rss\"/>",
           f"<updated>{x(updated)}</updated>",
           f"<author><name>Quiet Watch</name></author>"]
    for e in events:
        added = []
        try:
            added = json.loads(e["added"] or "[]")
        except Exception:
            added = []
        title = added[0][:110] if added else "A watched page changed"
        body = "".join(f"<li>{x(l)}</li>" for l in added[:8])
        out += ["<entry>",
                f"<title>{x(title)}</title>",
                f"<id>{x(base)}/api/feed.rss#e{x(e['detected_at'])}</id>",
                f"<link rel=\"alternate\" type=\"text/html\" href=\"{x(e['url'] or base)}\"/>",
                f"<updated>{x(e['detected_at'])}</updated>",
                f"<summary>{x(e['why'] or 'sent to you')}</summary>",
                f"<content type=\"html\">{x('<ul>' + body + '</ul>')}</content>",
                "</entry>"]
    out.append("</feed>")
    return "\n".join(out)


def view_share(con, token):
    """One change or one brief, for someone with no account.

    This is the page a buyer gets from a phone: no nav, no sign-out, nothing to click that needs a session, and
    a noindex header so it cannot end up in a search result. It stops working on its own after its expiry, which
    is the whole reason it can be sent at all."""
    row = con.execute("SELECT * FROM shares WHERE token = ?", (token,)).fetchone()
    if not row or row["revoked"]:
        return None, page("Link not found", "<h1>This link is not working.</h1>"
                                             "<p class=mut>It may have been replaced or withdrawn. "
                                             "Ask for a fresh one.</p>", None, nav=False)
    if (row["expires_at"] or "") < now():
        return None, page("Link expired", "<h1>This link has expired.</h1>"
                                          "<p class=mut>Share links last a fortnight so that what is sent stays "
                                          "sent. Ask for a new one if it is still useful.</p>", None, nav=False)
    con.execute("UPDATE shares SET opened = opened + 1 WHERE id = ?", (row["id"],))
    con.commit()
    if row["kind"] == "event":
        r = con.execute("""SELECT e.*, s.sid AS source_sid FROM events e
                           LEFT JOIN sources s ON s.id = e.source_id WHERE e.id = ?""",
                        (row["ref"],)).fetchone()
        if not r or r["client_id"] != row["client_id"]:
            return None, page("Link not found", "<h1>Nothing here any more.</h1>", None, nav=False)
        added = json.loads(r["added"] or "[]")
        held = json.loads(r["held"] or "[]")
        body = (f'<section class="hero"><div><p class="eyebrow">{esc(r["source_sid"] or "a watched page")} · '
                f'{human_when(r["detected_at"])}</p>'
                f'<h1>What changed</h1><p class="sub">{esc(r["why"] or "")}</p></div></section>')
        body += f'<p class="kv"><span>Page</span><code>{esc(r["url"] or "")}</code></p>'
        if added:
            body += '<div class="sect"><h2>New on the page</h2></div><ul class="lines">' + \
                    "".join(f'<li>{esc(l)}</li>' for l in added[:20]) + "</ul>"
        if held:
            body += (f'<p class="hint">{len(held)} other line(s) changed and were judged not worth sending: '
                     f'that is the filter doing its job, and it is the reason there is not a hundred of '
                     f'these.</p>')
        body += ('<p class="hintline">Shared read-only from Quiet Watch. This page needs no account and stops '
                 'working on its own.</p>')
        return row, page("What changed", body, None, nav=False)
    d = con.execute("SELECT * FROM digests WHERE client_id = ? AND day = ?",
                    (row["client_id"], row["ref"])).fetchone()
    if not d:
        return None, page("Link not found", "<h1>Nothing here any more.</h1>", None, nav=False)
    body = (f'<section class="hero"><div><p class="eyebrow">brief · {esc(d["day"])}</p>'
            f'<h1>{esc(d["day"])}</h1><p class="sub">Written that morning and kept as it was.</p></div></section>'
            f'<pre class="digest">{esc(d["body"])}</pre>'
            '<p class="hintline">Shared read-only from Quiet Watch.</p>')
    return row, page("Brief", body, None, nav=False)


def view_account(con, u, msg="", err=""):
    """Your own account: who you are, and the one thing you can change yourself.

    Everything else about an account goes through the owner or the operator, but needing someone else to change
    your own passphrase is a support ticket waiting to happen, and every other page here says the passphrase can
    be rotated on request. This is that request, without a person in the middle."""
    row = con.execute("SELECT * FROM users WHERE id = ?", (u["id"],)).fetchone()
    c = con.execute("SELECT * FROM clients WHERE id = ?", (row["client_id"],)).fetchone()
    body = f"""<section class="hero"><div><p class="eyebrow">account</p><h1>{esc(row["username"])}</h1>
<p class="sub">{esc(c["name"]) if c else "the platform"} · {esc(row["role"])} · last read
{esc((row["seen_at"] or "nothing yet")[:16].replace("T", " "))}</p></div></section>"""
    if msg:
        body += f'<p class="ok">{esc(msg)}</p>'
    if err:
        body += f'<p class="problem"><b>Not changed.</b> {esc(err)}</p>'
    body += f"""<div class="card panel" style="margin-top:1rem">
<header><h2>Change your passphrase</h2><span class="tag">only you can</span></header>
<form method=post action=/account/passphrase class="stack">
<input type=hidden name=csrf value="{u["csrf"]}">
<label for=p-cur>Current passphrase</label>
<input id=p-cur name=current type=password autocomplete=current-password required>
<label for=p-new>New passphrase</label>
<input id=p-new name=new type=password autocomplete=new-password required minlength=12>
<p class=hint>Twelve characters or more. Four words and two digits is the shape we generate, and it is a good
one: it is the only thing standing between the internet and your changes.</p>
<label for=p-two>Again</label>
<input id=p-two name=again type=password autocomplete=new-password required>
<button>Change it</button>
</form></div>"""
    return page("Your account", body, u, here="/account")


def view_admin_today(con, u):
    """The operator's morning: the four things that will not fix themselves.

    Everything here already existed on a different page, which is the problem: a blocked watch was on one
    client's page, a request waiting to be quoted was on another, and nobody opens eleven pages to find out
    whether anything needs them. This is one screen, ordered by what costs money if it waits."""
    now_dt = datetime.now(timezone.utc)
    srcs = con.execute("""SELECT s.*, c.slug AS client_slug FROM sources s
                          JOIN clients c ON c.id = s.client_id WHERE s.active = 1 ORDER BY c.slug, s.sid""").fetchall()
    broken, stale = [], []
    for r in srcs:
        if "error_kind" in r.keys() and r["error_kind"]:
            broken.append(r)
            continue
        if not r["last_sweep"]:
            stale.append(r)
            continue
        try:
            age = (now_dt - datetime.fromisoformat(r["last_sweep"])).total_seconds() / 60
        except Exception:
            continue
        if age > max(45, 3 * int(r["interval_min"] or 60)):
            stale.append(r)
    reqs = con.execute("""SELECT r.*, c.slug FROM requests r JOIN clients c ON c.id = r.client_id
                          WHERE r.status = 'new' ORDER BY r.asked_at""").fetchall()
    # a request raised by us while looking as the client is not one the client asked for: keep it out of
    # "Requests to classify" so the operator screen only shows things a real person is waiting on
    reqs = [r for r in reqs if (r["visible_to_client"] if "visible_to_client" in r.keys() else 1)]
    unread = con.execute("""SELECT d.day, c.slug, c.name FROM digests d JOIN clients c ON c.id = d.client_id
                            WHERE d.opened_at IS NULL AND d.day <= date('now', '-2 day')
                            ORDER BY d.day""").fetchall()
    total = len(broken) + len(stale) + len(reqs) + len(unread)
    verdict = (f"{total} thing{'s' if total != 1 else ''} need{'s' if total == 1 else ''} you today"
               if total else "Nothing needs you today")
    body = (f'<section class="hero"><div><p class="eyebrow">operator · today</p><h1>{esc(verdict)}</h1>'
            f'<p class="sub">{len(srcs)} watches across {len({r["client_slug"] for r in srcs})} clients, '
            f'checked by cron. This page is only what those checks cannot fix themselves.</p></div></section>')

    if broken:
        body += ('<div class="sect"><h2>Cannot be read</h2><span class="tag">the client is blind here</span></div>'
                 '<ul class="needlist">')
        for r in broken:
            body += (f'<li><a href="/admin/client?id={r["client_id"]}">{esc(r["client_slug"])} · '
                     f'{esc(r["sid"])}</a> {esc(r["error_kind"])}: {esc((r["last_error"] or "")[:110])}'
                     f'<span class="tag">{r["error_count"] or 0} in a row · every {r["interval_min"]} min</span></li>')
        body += '</ul>'
    if stale:
        body += ('<div class="sect"><h2>Not swept on schedule</h2><span class="tag">cron or clock</span></div>'
                 '<ul class="needlist">')
        for r in stale:
            last = (r["last_sweep"] or "never").replace("T", " ")[:16]
            body += (f'<li><a href="/admin/client?id={r["client_id"]}">{esc(r["client_slug"])} · '
                     f'{esc(r["sid"])}</a> last looked {esc(last)}'
                     f'<span class="tag">every {r["interval_min"]} min</span></li>')
        body += '</ul>'
    if reqs:
        body += ('<div class="sect"><h2>Requests to classify</h2><span class="tag">nothing moves until quoted</span></div>'
                 '<ul class="needlist">')
        for r in reqs:
            body += (f'<li><a href="/admin">{esc(r["body"][:120])}</a>'
                     f'<span class="tag">{esc(r["slug"])} · {esc(r["asked_by"] or "client")} · '
                     f'{esc(r["asked_at"][:10])}</span></li>')
        body += '</ul>'
    if unread:
        body += ('<div class="sect"><h2>Briefs nobody opened</h2><span class="tag">two days or older</span></div>'
                 '<ul class="needlist">')
        for r in unread:
            body += (f'<li><a href="/admin">'
                     f'{esc(r["slug"])}</a> has not opened the brief for {esc(r["day"])}'
                     f'<span class="tag">a brief nobody reads is a signal about the product, not the client</span></li>')
        body += '</ul>'
    if not total:
        body += ('<p class="empty">Every watch was read, every request is answered, and every brief was '
                 'opened. Nothing to do.</p>')
    return page("Today", body, u, here="/admin")


def view_admin_new(con, u, form=None, err=""):
    """Create a client and its first owner account from the operator page.

    This is the step that used to need someone on the server running seed.py: a sale cost an evening. Step two
    (watches, rules, the note) is the client page that `/admin/client` already is, so the wizard is two pages
    and the second one already existed."""
    f = form or {}
    body = f"""<h1>Add a client</h1>
<p class=mut>One page now, then their own page for watches and rules. The passphrase is generated here and
shown once: nothing is sent by email.</p>
{'<p class=problem><b>Not saved.</b> ' + esc(err) + '</p>' if err else ''}
<form method=post action="/admin/client/new" class="stack">
<input type=hidden name=csrf value="{u['csrf']}">
<label for=n-slug>Client id</label>
<input id=n-slug name=slug placeholder="bramble-garden-centre" required value="{esc(f.get('slug') or '')}">
<p class=hint>Lowercase letters, digits and dashes. It is the name in the URL and in the database.</p>
<label for=n-name>Their name</label>
<input id=n-name name=name placeholder="Bramble Garden Centre" required value="{esc(f.get('name') or '')}">
<label for=n-contact>Contact</label>
<input id=n-contact name=contact placeholder="who to call" value="{esc(f.get('contact') or '')}">
<label for=n-user>First sign-in</label>
<input id=n-user name=user placeholder="leave empty for the client id" value="{esc(f.get('user') or '')}">
<p class=hint>Owner of the account: can add people, reset passphrases and add watches.</p>
<label for=n-fee>Monthly rate, dollars</label>
<input id=n-fee name=monthly type=number min=0 step=1 value="{esc(str(f.get('monthly') or '0'))}">
<fieldset class=firstwatch>
<legend>First watch <span class=mut>(optional)</span></legend>
<p class=hint>Leave this empty to set watches up afterwards on their own page. If you fill it in, the client
has something to read on the day they first sign in.</p>
<label for=n-watch>Watch id</label>
<input id=n-watch name=watch placeholder="uk-consultations" value="{esc(f.get('watch') or '')}">
<label for=n-url>Page address</label>
<input id=n-url name=url type=url placeholder="https://www.gov.uk/government/consultations"
 value="{esc(f.get('url') or '')}">
<label for=n-keep>Keep rule (regex)</label>
<input id=n-keep name=keep placeholder="consultation|call for evidence" value="{esc(f.get('keep') or '')}">
<label for=n-drop>Drop rule (regex)</label>
<input id=n-drop name=drop placeholder="cookie|accept|reject" value="{esc(f.get('drop') or '')}">
<label for=n-every>Every, minutes</label>
<input id=n-every name=every type=number min=10 max=1440 value="{esc(str(f.get('every') or '60'))}">
</fieldset>
<button>Create client</button>
</form>"""
    return page("Add a client", body, u)


def view_admin_client(con, u, cid, msg="", err="", created=None, swept=None):
    c = con.execute("SELECT * FROM clients WHERE id = ?", (cid,)).fetchone()
    if not c:
        return page("Not found", "<h1>No such client</h1>", u)
    srcs = con.execute("SELECT * FROM sources WHERE client_id = ? ORDER BY sid", (cid,)).fetchall()
    ev = con.execute("""SELECT e.*, s.sid AS source_sid FROM events e LEFT JOIN sources s ON s.id = e.source_id
                        WHERE e.client_id = ? ORDER BY e.detected_at DESC LIMIT 8""", (cid,)).fetchall()
    reqs = con.execute("SELECT * FROM requests WHERE client_id = ? ORDER BY asked_at DESC LIMIT 8",
                       (cid,)).fetchall()
    notes = con.execute("SELECT * FROM client_notes WHERE client_id = ? ORDER BY at DESC LIMIT 10",
                        (cid,)).fetchall()
    now_s = now()
    body = f"""<section class="hero"><div>
<p class="eyebrow">{esc(c["slug"])}</p><h1>{esc(c["name"])}</h1>
<p class="sub">{esc(c["contact"]) + " · " if c["contact"] else ""}${c["monthly_usd"]:.0f}/mo · quiet {esc(c["quiet_from"])}–{esc(c["quiet_to"])}</p>
</div><div class="badges"><span class="pill">{esc(c["status"])}</span>
<a class="chip" href="/admin/view?client={cid}">see their page</a></div></section>"""
    if swept:
        word = {"baseline": "first read, and this is the baseline nothing will be sent from",
                "changed": "changed since the last read",
                "no change": "read, nothing changed",
                "error": "could not read it"}.get(swept["status"], swept["status"])
        body += (f'<div class="sect"><h2>Swept {esc(swept["sid"])}</h2><span class="tag">just now</span></div>'
                 f'<p class="{"problem" if swept["status"] == "error" else "ok"}"><b>{esc(swept["sid"])}:</b> '
                 f'{esc(word)}. ' + (f'{swept["read"]} line(s) stored as the page as it is now.'
                                     if swept["read"] else "") + '</p>')
        if swept["error"]:
            body += f'<p class="hint">{esc(swept["error"])}</p>'
        if swept["lines"]:
            body += '<ul class="lines">' + "".join(f'<li>{esc(l)}</li>' for l in swept["lines"]) + "</ul>"
    if created:
        sheet = (f"sign in     {created['base']}/login\n"
                 f"account     {created['user']}\n"
                 f"passphrase  {created['pw']}\n"
                 f"feed        {created['base']}/api/feed.json?token={created['token']}\n"
                 f"quiet hours {c['quiet_from']}–{c['quiet_to']} {c['timezone']}"
                 + (f"\nfirst watch {created['watch']} (swept on the next run)"
                    if created.get("watch") else ""))
        body += (f'<div class="sect"><h2>Hand this over</h2><span class="tag">shown once</span></div>'
                 f'<p>Everything the client needs is below. The passphrase is not stored anywhere readable and '
                 f'is not sent by email: this page is the only copy.</p>'
                 f'<pre>{esc(sheet)}</pre>')
    if msg:
        body += f'<p class="ok">{esc(msg)}</p>'
    if err:
        body += f'<p class="problem"><b>That did not send.</b> {esc(err)}</p>'

    body += '<div class="sect"><h2>Watches</h2><span class="tag">' + str(len(srcs)) + ' active</span></div>'
    rows = ""
    for r in srcs:
        last = (r["last_sweep"] or "")[:16].replace("T", " ")
        stale = ""
        if r["last_sweep"]:
            try:
                age = (datetime.fromisoformat(now_s) - datetime.fromisoformat(r["last_sweep"])).total_seconds() / 60
                if age > max(45, 3 * int(r["interval_min"] or 60)):
                    stale = f'<span class="pill held">{int(age / 60)}h stale</span>'
            except Exception:
                pass
        else:
            stale = '<span class="pill held">never swept</span>'
        rows += (f'<tr><td><b>{esc(r["sid"])}</b></td>'
                 f'<td>' + (f'<a href="{esc(safe_href(r["url"]))}" rel="noopener">{esc(r["url"][:52])}</a>'
                            if safe_href(r["url"]) else esc(r["url"][:52])) + '</td>'
                 f'<td>{r["interval_min"]}m</td>'
                 f'<td><code>{esc((r["keep_rule"] or ".")[:28])}</code></td>'
                 f'<td><code>{esc((r["drop_rule"] or "—")[:24])}</code></td>'
                 f'<td>{esc(last or "never")} {stale}</td>'
                 f'<td><form method=post action=/admin/sweep style="margin:0">'
                 f'<input type=hidden name=csrf value="{u["csrf"]}">'
                 f'<input type=hidden name=client value="{cid}">'
                 f'<input type=hidden name=sid value="{esc(r["sid"])}">'
                 f'<button class=small title="fetch this page once, now">sweep now</button></form></td></tr>')
    body += ('<table><thead><tr><th>Watch</th><th>Page</th><th>Every</th><th>Keep</th><th>Drop</th>'
             '<th>Last swept</th><th></th></tr></thead><tbody>' + rows + "</tbody></table>") if rows else (
        '<p class="empty">No watches yet.</p>')

    body += f"""<div class="card panel" style="margin-top:1rem">
<header><h2>Add or change a watch</h2><span class="tag">config edit, not a rebuild</span></header>
<form method=post action=/admin/watch>
<input type=hidden name=csrf value="{u['csrf']}"><input type=hidden name=client value="{cid}">
<div class="row">
<div><label>Id</label><input name=sid placeholder="uk-consultations" required></div>
<div><label>Every (minutes, min 10)</label><input name=interval type=number value=60 min=10></div>
</div>
<label>Page URL</label><input name=url placeholder="https://www.gov.uk/government/consultations" required>
<div class="row">
<div><label>Keep (regex)</label><input name=keep placeholder="consultation|call for evidence"></div>
<div><label>Drop (regex)</label><input name=drop placeholder="cookie|accept|reject"></div>
</div>
<label>Why this watch exists</label><input name=note placeholder="what they asked for, in their words">
<p><button>Save watch</button></p>
</form></div>"""

    body += '<div class="sect"><h2>Recently detected</h2><span class="tag">' + str(len(ev)) + ' newest</span></div>'
    body += '<ul class="feed">' + "".join(feed_item(r, con) for r in ev) + "</ul>" if ev else '<p class="empty">Nothing yet.</p>'

    body += '<div class="sect"><h2>Requests</h2></div>'
    body += rows_to_html(reqs, [
        ("when", "Asked", lambda r: esc(r["asked_at"][:10])),
        ("body", "Request", lambda r: esc(r["body"][:110])),
        ("level", "Level", lambda r: esc(r["level"] or "—")),
        ("quote", "Quote", lambda r: f'${r["quote_usd"]:.0f}' if r["quote_usd"] else "—"),
        ("status", "Status", lambda r: esc(r["status"])),
    ], "No requests.")

    body += '<div class="sect"><h2>Notes</h2><span class="tag">append only</span></div>'
    body += rows_to_html(notes, [
        ("when", "When", lambda r: esc(r["at"][:10])),
        ("body", "Note", lambda r: esc(r["body"][:200])),
    ], "No notes yet.")
    body += f"""<form method=post action=/admin/note class="card">
<input type=hidden name=csrf value="{u['csrf']}"><input type=hidden name=client value="{cid}">
<label>Add a note (why something changed)</label>
<textarea name=body rows=3 required></textarea>
<p><button>Save note</button></p></form>"""
    return page(c["slug"], body, u)


def view_admin(con, u):
    clients = con.execute("SELECT * FROM clients ORDER BY slug").fetchall()
    reqs = con.execute("""SELECT r.*, c.slug FROM requests r JOIN clients c ON c.id = r.client_id
                          WHERE r.status IN ('new','quoted','accepted') ORDER BY r.asked_at""").fetchall()
    body = "<h1>All clients</h1>"
    body += rows_to_html(clients, [
        ("slug", "Client", lambda r: esc(r["slug"])),
        ("status", "Status", lambda r: esc(r["status"])),
        ("srcs", "Watches", lambda r: str(con.execute("SELECT COUNT(*) c FROM sources WHERE client_id=? AND active=1", (r["id"],)).fetchone()["c"])),
        ("money", "Rate", lambda r: f'${r["monthly_usd"]:.0f}/mo'),
        ("feed", "Feed", lambda r: "on" if r["api_token"] else "off"),
        ("look", "Look", lambda r: f'<a href="/admin/view?client={r["id"]}">see their page</a>'),
    ])
    body += (f'<p class="hintline"><a href="/admin/today">What needs you today →</a> · '
             f'<a href="/admin/client/new">Add a client →</a></p>'
             f"<h2>Request queue ({len(reqs)})</h2>")
    body += rows_to_html(reqs, [
        ("when", "Asked", lambda r: esc(r["asked_at"][:10])),
        ("who", "Client", lambda r: esc(r["slug"])),
        ("by", "Raised by", lambda r: esc(r["asked_by"] or "client")),
        ("body", "Request", lambda r: esc(r["body"][:90])),
        ("level", "Level", lambda r: esc(r["level"] or "—")),
        ("status", "Status", lambda r: esc(r["status"])
         + (' <span class="tag">internal, hidden from client</span>'
            if "visible_to_client" in r.keys() and not r["visible_to_client"] else "")),
        ("act", "", lambda r: f'''<form method=post action="/admin/request" style="display:flex;gap:.3rem;margin:0">
<input type=hidden name=csrf value="{u['csrf']}"><input type=hidden name=id value="{r['id']}">
<select name=level style="width:6rem"><option></option><option>L1</option><option>L2</option><option>L3</option><option>L4</option></select>
<select name=status style="width:8rem"><option></option><option>quoted</option><option>accepted</option><option>shipped</option><option>declined</option></select>
<button style="padding:.2rem .5rem">set</button></form>'''),
    ], "Queue empty.")
    notes = con.execute("""SELECT n.*, c.slug FROM client_notes n JOIN clients c ON c.id = n.client_id
                           ORDER BY n.at DESC LIMIT 8""").fetchall()
    body += "<h2>Working notes</h2>"
    body += rows_to_html(notes, [
        ("when", "When", lambda r: esc(r["at"][:10])),
        ("who", "Client", lambda r: esc(r["slug"])),
        ("body", "Note", lambda r: esc(r["body"][:160])),
    ], "No notes yet.")
    return page("All clients", body, u)


def view_health(con):
    try:
        n = con.execute("SELECT COUNT(*) c FROM clients").fetchone()["c"]
        return f"ok clients={n}"
    except Exception as e:
        return f"db error: {e}"


# ---------------------------------------------------------------- handler

class App(BaseHTTPRequestHandler):
    server_version = "quietwatch/0.1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.log_date_time_string(), fmt % args))

    def send(self, code, body, ctype="text/html; charset=utf-8", extra=None):
        raw = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)

    CTYPES = {".css": "text/css; charset=utf-8", ".webp": "image/webp", ".png": "image/png",
              ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".woff2": "font/woff2", ".ico": "image/x-icon"}

    def static(self, path):
        """Theme, fonts and the city panorama, served from disk. No directory listing, no traversal: the
        name must be a bare basename and the extension must be on the list."""
        if path == "/theme.css":
            return self._static_file(os.path.join(HERE, "theme.css"), "text/css; charset=utf-8")
        kind, _, name = path.strip("/").partition("/")
        if not name or os.path.basename(name) != name or kind not in ("assets", "fonts"):
            return self.send(404, "not found", "text/plain; charset=utf-8")
        ctype = self.CTYPES.get(os.path.splitext(name)[1].lower())
        if not ctype:
            return self.send(404, "not found", "text/plain; charset=utf-8")
        return self._static_file(os.path.join(PRODUCT, kind, name), ctype)

    def _static_file(self, full, ctype):
        try:
            with open(full, "rb") as f:
                raw = f.read()
        except OSError:
            return self.send(404, "not found", "text/plain; charset=utf-8")
        # the URL carries a hash for the stylesheet, so it can be cached hard; anything else by name only
        cache = "public, max-age=31536000, immutable" if "?v=" in self.path else "no-cache"
        return self.send(200, raw, ctype, {"Cache-Control": cache})

    def redirect(self, to, extra=None):
        self.send(303, "", extra={**(extra or {}), "Location": to})

    def form(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 1_000_000:
            return {}
        return {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode()).items()}

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        try:
            self._get()
        except Exception:
            self.boom()

    def do_POST(self):
        try:
            self._post()
        except Exception:
            self.boom()

    def boom(self):
        """One broken page must not drop the connection or take the server down: log it, say so, move on."""
        traceback.print_exc()
        try:
            self.send(500, page("Server error", "<h1>Something broke on our side.</h1>"
                                              "<p class=mut>It is logged. Trying again is safe.</p>"))
        except Exception:
            pass

    def _get(self):
        parts = urllib.parse.urlsplit(self.path)
        path, qs = parts.path, urllib.parse.parse_qs(parts.query)
        self.qs = qs   # the query string, so a view rendered after a POST can keep the page and filter
        if path == "/theme.css" or path.startswith("/assets/") or path.startswith("/fonts/"):
            return self.static(path)
        if path == "/manifest.webmanifest":
            # a client who adds the platform to their phone should get an app, not a bookmark in a tab
            return self.send(200, json.dumps({
                "name": "Quiet Watch", "short_name": "Quiet Watch",
                "description": "What changed on the pages you watch.",
                "start_url": "/", "scope": "/", "display": "standalone",
                "background_color": "#04070b", "theme_color": "#04070b",
                "icons": [{"src": "/assets/qw-icon.svg", "sizes": "any",
                           "type": "image/svg+xml", "purpose": "any maskable"}],
            }), "application/manifest+json; charset=utf-8")
        con = db()
        try:
            if path == "/health":
                return self.send(200, view_health(con), "text/plain; charset=utf-8")
            if path == "/api/feed.rss":
                token = (qs.get("token") or [""])[0]
                row = con.execute("SELECT id, slug, name FROM clients WHERE api_token = ? AND api_token IS NOT NULL",
                                  (token,)).fetchone() if token else None
                if not row:
                    return self.send(401, "bad token", "text/plain; charset=utf-8")
                ev = con.execute("""SELECT detected_at, url, added, why FROM events
                                    WHERE client_id = ? AND sent = 1 ORDER BY detected_at DESC LIMIT 50""",
                                 (row["id"],)).fetchall()
                return self.send(200, atom_feed(row, ev, self.headers.get("Host") or "localhost"),
                                 "application/atom+xml; charset=utf-8")
            if path == "/api/feed.json":
                token = (qs.get("token") or [""])[0]
                row = con.execute("SELECT id, slug FROM clients WHERE api_token = ? AND api_token IS NOT NULL",
                                  (token,)).fetchone() if token else None
                if not row:
                    return self.send(401, '{"error":"bad token"}', "application/json")
                ev = con.execute("""SELECT detected_at, url, added, removed, held, sent, why FROM events
                                    WHERE client_id = ? ORDER BY detected_at DESC LIMIT 200""", (row["id"],)).fetchall()
                out = [{"detected_at": e["detected_at"], "url": e["url"], "sent": bool(e["sent"]),
                        "added": json.loads(e["added"] or "[]"), "removed": json.loads(e["removed"] or "[]"),
                        "held": json.loads(e["held"] or "[]"), "why": e["why"]} for e in ev]
                return self.send(200, json.dumps({"v": 1, "client": row["slug"], "events": out}, indent=1),
                                 "application/json")
            if path.startswith("/s/"):
                row, html_out = view_share(con, path[3:].strip("/"))
                return self.send(200 if row else 404, html_out,
                                 extra={"X-Robots-Tag": "noindex, nofollow"})
            u = current_user(self)
            if path == "/login":
                return self.send(200, view_login())
            if u is None:
                return self.redirect("/login")
            if path == "/":
                return self.send(200, view_dashboard(con, u))
            if path == "/search":
                return self.send(200, view_search(con, u, qs))
            if path == "/digest":
                return self.send(200, view_digest(con, u, qs))
            if path == "/prices":
                return self.send(200, view_prices(con, u))
            if path == "/grid":
                return self.send(200, view_grid(con, u, qs=self.qs))
            if path == "/price":
                page_ = view_price_one(con, u, qs)
                if page_ is None:
                    return self.send(404, page("Not found", "<h1>No such watch.</h1>", u))
                return self.send(200, page_)
            if path == "/grid.csv":
                return self.send(200, view_grid_csv(con, u), ctype="text/csv; charset=utf-8",
                                 extra={"Content-Disposition": 'attachment; filename="price-grid.csv"'})
            if path == "/numbers":
                return self.send(200, view_numbers(con, u, qs))
            if path == "/snapshot" and (qs.get("first") or [""])[0]:
                # the baseline: what the page said when we started watching it. Same sandbox as a change
                # snapshot, same client filter: the watch is looked up inside the caller's own account.
                cid = cid_of(u)
                bs = (qs.get("first") or [""])[0]
                w = con.execute("SELECT id, url FROM sources WHERE client_id = ? AND sid = ?",
                                (cid, bs)).fetchone() if cid else None
                if not w or not has_baseline(w["id"]):
                    return self.send(404, page("No snapshot", "<h1>No page was kept when this watch "
                                               "started.</h1><p class=mut>It is kept from the first read "
                                               "on, so a watch added before that has none.</p>", u))
                import gzip as _gz
                with _gz.open(baseline_snapshot_path(w["id"]), "rb") as f:
                    raw = f.read().decode("utf-8", "replace")
                base = (f'<base href="{esc(safe_href(w["url"]))}">' if safe_href(w["url"]) else "")
                if re.search(r"(?i)<head[^>]*>", raw):
                    raw = re.sub(r"(?i)(<head[^>]*>)", lambda m: m.group(1) + base, raw, count=1)
                else:
                    raw = base + raw
                return self.send(200, raw, "text/html; charset=utf-8", extra={
                    "Content-Security-Policy": "sandbox; default-src 'none'; img-src https: data:; "
                                               "style-src 'unsafe-inline' https:",
                    "Content-Disposition": f'inline; filename="baseline-{w["id"]}.html"'})
            if path == "/snapshot":
                try:
                    eid = int((qs.get("id") or ["0"])[0])
                except ValueError:
                    eid = 0
                cid = cid_of(u)
                row = con.execute("SELECT id, client_id, url FROM events WHERE id = ?", (eid,)).fetchone()
                if not row or (cid and row["client_id"] != cid):
                    return self.send(404, page("Not found", "<h1>No such page.</h1>", u))
                if not has_snapshot(eid):
                    return self.send(404, page("No snapshot", "<h1>No page was kept for this change.</h1>"
                                               "<p class=mut>Snapshots began on 2026-12-26. The lines that "
                                               "changed are still on the change itself.</p>", u))
                import gzip as _gz
                with _gz.open(snapshot_path(eid), "rb") as f:
                    raw = f.read().decode("utf-8", "replace")
                if (qs.get("view") or [""])[0] == "lines":
                    erow = con.execute("SELECT * FROM events WHERE id = ?", (eid,)).fetchone()
                    body = ('<section class="hero"><div><p class="eyebrow">the page, as it was</p>'
                            f'<h1>What changed on it</h1><p class="sub">{esc(erow["url"] or "")}</p></div>'
                            f'<div class="badges"><a class="chip" href="/snapshot?id={eid}">the page '
                            f'itself</a><a class="chip" href="/event?id={eid}">the change</a></div></section>'
                            + snapshot_lines_view(raw, erow, erow["url"] or ""))
                    return self.send(200, page("The page as it was", body, u, here="/events"))
                base = (f'<base href="{esc(safe_href(row["url"]))}">' if safe_href(row["url"]) else "")
                if re.search(r"(?i)<head[^>]*>", raw):
                    raw = re.sub(r"(?i)(<head[^>]*>)", lambda m: m.group(1) + base, raw, count=1)
                else:
                    raw = base + raw
                return self.send(200, raw, "text/html; charset=utf-8", extra={
                    "Content-Security-Policy": "sandbox; default-src 'none'; img-src https: data:; "
                                               "style-src 'unsafe-inline' https:",
                    "Content-Disposition": f'inline; filename="page-{eid}.html"'})
            if path == "/brief":
                con.execute("UPDATE users SET seen_at = ? WHERE id = ?", (now(), u["id"]))
                con.commit()
                u["unseen"] = 0
                return self.send(200, view_brief(con, u, qs))
            if path == "/events":
                con.execute("UPDATE users SET seen_at = ? WHERE id = ?", (now(), u["id"]))
                con.commit()
                u["unseen"] = 0
                return self.send(200, view_events(con, u, qs))
            if path == "/events.csv":
                cid = cid_of(u)
                ev = con.execute("SELECT * FROM events WHERE client_id = ? ORDER BY detected_at DESC",
                                 (cid,)).fetchall() if cid else []
                rows = ["detected_at,sent,url,added,removed,held,why"]
                for e in ev:
                    def q(v):
                        return '"' + str(v).replace('"', '""') + '"'
                    rows.append(",".join([q(e["detected_at"]), "1" if e["sent"] else "0", q(e["url"]),
                                          q("; ".join(json.loads(e["added"] or "[]"))),
                                          q("; ".join(json.loads(e["removed"] or "[]"))),
                                          q("; ".join(json.loads(e["held"] or "[]"))), q(e["why"])]))
                return self.send(200, "\n".join(rows), "text/csv; charset=utf-8",
                                 {"Content-Disposition": 'attachment; filename="quietwatch-changes.csv"'})
            if path == "/sources":
                return self.send(200, view_sources(con, u))
            if path == "/requests":
                return self.send(200, view_requests(con, u))
            if path == "/account":
                return self.send(200, view_account(con, u))
            if path == "/team":
                if u["is_operator"]:
                    want = (qs.get("client") or [""])[0]
                    if want.isdigit():
                        return self.send(200, view_team(con, {**u, "view_as": int(want)}, ))
                if not u.get("role") == "owner" and not u["is_operator"]:
                    return self.send(403, page("Forbidden", "<h1>Owners only</h1>", u))
                return self.send(200, view_team(con, u))
            if path == "/docs":
                return self.send(200, view_docs(con, u))
            if path == "/event":
                want = (qs.get("id") or [""])[0]
                if not want.isdigit() or view_event(con, u, int(want)) is None:
                    return self.send(404, page("Not found", "<h1>No such change</h1>", u))
                return self.send(200, view_event(con, u, int(want)))
            if path == "/admin/client":
                if not u["is_operator"]:
                    return self.send(403, page("Forbidden", "<h1>Not yours</h1>", u))
                want = (qs.get("id") or [""])[0]
                if not want.isdigit():
                    return self.send(404, page("Not found", "<h1>No such client</h1>", u))
                return self.send(200, view_admin_client(con, u, int(want)))
            if path == "/admin/view":
                if not u["is_operator"]:
                    return self.send(403, page("Forbidden", "<h1>Not yours</h1>", u))
                if (qs.get("clear") or [""])[0]:
                    return self.redirect("/admin", {"Set-Cookie": "qw_view=; Path=/; Max-Age=0"})
                want = (qs.get("client") or [""])[0]
                row = con.execute("SELECT id FROM clients WHERE id = ?", (want,)).fetchone() if want else None
                if not row:
                    return self.send(404, page("Not found", "<h1>No such client</h1>", u))
                return self.redirect("/", {"Set-Cookie": f"qw_view={row['id']}; Path=/; HttpOnly; SameSite=Lax"})
            if path == "/admin/today":
                if not u["is_operator"]:
                    return self.send(403, page("Forbidden", "<h1>Not yours</h1>", u))
                return self.send(200, view_admin_today(con, u))
            if path == "/admin/client/new":
                if not u["is_operator"]:
                    return self.send(403, page("Forbidden", "<h1>Not yours</h1>", u))
                return self.send(200, view_admin_new(con, u))
            if path == "/admin":
                if not u["is_operator"]:
                    return self.send(403, page("Forbidden", "<h1>Not yours</h1>", u))
                return self.send(200, view_admin(con, u))
            return self.send(404, page("Not found", "<h1>Not found</h1>", u))
        finally:
            con.close()

    def _post(self):
        parts = urllib.parse.urlsplit(self.path)
        path = parts.path
        self.qs = urllib.parse.parse_qs(parts.query)
        f = self.form()
        con = db()
        try:
            if path == "/login":
                row = con.execute("SELECT * FROM users WHERE username = ?", (f.get("username", ""),)).fetchone()
                if not row or not check_pw(f.get("password", ""), row["pw_salt"], row["pw_hash"]):
                    time.sleep(0.6)   # a cheap brake on guessing, no lockout to be abused
                    return self.send(401, view_login("Wrong username or passphrase."))
                sid = secrets.token_urlsafe(32)
                exp = (datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)).isoformat(timespec="seconds")
                con.execute("INSERT INTO sessions (sid, user_id, expires, created) VALUES (?,?,?,?)",
                            (sid, row["id"], exp, now()))
                con.execute("UPDATE users SET last_login = ? WHERE id = ?", (now(), row["id"]))
                con.commit()
                cookie = (f"qw_sid={sid}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_DAYS*86400}"
                          + ("; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""))
                return self.redirect("/", {"Set-Cookie": cookie})
            u = current_user(self)
            if u is None:
                return self.redirect("/login")
            if not hmac.compare_digest(f.get("csrf", ""), u["csrf"]):
                return self.send(400, page("Bad request", "<h1>That form expired. Go back and try again.</h1>", u))
            if path == "/logout":
                con.execute("DELETE FROM sessions WHERE sid = ?", (u["sid"],))
                con.commit()
                return self.redirect("/login", {"Set-Cookie": "qw_sid=; Path=/; Max-Age=0"})
            # An operator looking as a client may do what the client can do on this page, because that is
            # how the client's experience gets tested with real data. Anything that changes the account
            # itself (team, client settings, the feed token) stays with the operator's own pages, and every
            # action taken this way is recorded as the operator's, never as the client's own words.
            CLIENT_ACTIONS = ("/watch/pause", "/watch/new", "/watch/keep", "/requests", "/rule", "/event/note")
            if u["view_as"] and path != "/logout" and path not in CLIENT_ACTIONS:
                return self.send(403, page("Not while looking as a client", "<h1>Not here, not as them.</h1>"
                                           "<p class=mut>Pausing a watch and raising a request work while "
                                           "looking as a client. Account changes do not: go back to all "
                                           "clients for those.</p>", u))
            if path == "/requests" and cid_of(u):
                body = (f.get("body") or "").strip()
                if len(body) < 4:
                    return self.send(400, view_requests(
                        con, u, err="Write a few more words and it will go through. Four characters is the "
                                    "bar, which only exists to stop an empty send.",
                        draft=body))
                asked_by = (f'{u["username"]} (operator, as {u["view_slug"]})' if u["view_as"]
                            else u["username"])
                con.execute("""INSERT INTO requests (client_id, asked_at, asked_by, body, visible_to_client)
                               VALUES (?,?,?,?,?)""", (cid_of(u), now(), asked_by, body[:4000],
                                                        0 if u["view_as"] else 1))
                con.commit()
                _crow = con.execute("SELECT slug FROM clients WHERE id = ?", (cid_of(u),)).fetchone()
                _notify.send(f"request from {_crow['slug'] if _crow else 'a client'}: {body[:160]}")
                return self.send(200, view_requests(con, u, "Request received. We classify it before starting."))
            if path == "/views/save":
                cid = cid_of(u)
                if not cid:
                    return self.send(403, page("Forbidden", "<h1>Not yours.</h1>", u))
                name = (f.get("name") or "").strip()[:40]
                keep = {k: (f.get(k) or "").strip()[:120] for k in ("show", "src", "q", "from", "to")}
                if len(name) < 2:
                    return self.send(400, view_events(con, u, {k: [v] for k, v in keep.items() if v},
                                                      err="Give the view a name of at least two letters."))
                if not any(keep.values()):
                    return self.send(400, view_events(con, u, {},
                                                      err="A view needs a filter to remember."))
                qs = "&".join(f"{k}={urllib.parse.quote(v)}" for k, v in keep.items() if v)
                con.execute("""INSERT INTO views (client_id, name, qs, created_by, created) VALUES (?,?,?,?,?)
                               ON CONFLICT(client_id, name) DO UPDATE SET qs = excluded.qs""",
                            (cid, name, qs, u["username"], now()))
                con.commit()
                return self.redirect("/events?" + qs)
            if path == "/views/delete":
                cid = cid_of(u)
                row = con.execute("SELECT id FROM views WHERE id = ? AND client_id = ?",
                                  ((f.get("id") or "").strip(), cid)).fetchone() if cid else None
                if not row:
                    return self.send(404, page("Not found", "<h1>No such view.</h1>", u))
                con.execute("DELETE FROM views WHERE id = ?", (row["id"],))
                con.commit()
                return self.redirect("/events")
            if path == "/rule":
                # the filter is the client's, so widening it is a client action: no support ticket, no
                # waiting for us, and the change is written into the record with their name on it
                eid = (f.get("id") or "").strip()
                which = "keep" if (f.get("rule") or "") == "keep" else "drop"
                phrase = (f.get("phrase") or "").strip()[:80]
                cid = cid_of(u)
                row = con.execute("""SELECT e.id, e.client_id, s.id AS source_id, s.sid, s.keep_rule, s.drop_rule
                                     FROM events e LEFT JOIN sources s ON s.id = e.source_id
                                     WHERE e.id = ?""", (eid,)).fetchone()
                if not row or not row["source_id"] or (cid and row["client_id"] != cid):
                    return self.send(404, page("Not found", "<h1>No such change.</h1>", u))
                if len(phrase) < 4:
                    return self.send(400, view_event(con, u, row["id"],
                                                     err="That line is too short to make a rule from."))
                old = (row["keep_rule"] if which == "keep" else row["drop_rule"]) or ""
                add = re.escape(phrase)          # a line is text, never a pattern
                new = f"{old}|{add}" if old else add
                if len(new) > 800:
                    return self.send(400, view_event(con, u, row["id"], err="That rule is long enough "
                                                     "already. Ask us to tidy it up instead."))
                try:
                    re.compile(new)
                except re.error:
                    return self.send(400, view_event(con, u, row["id"], err="The rule would not compile, "
                                                     "so nothing was changed."))
                con.execute(f"UPDATE sources SET {which}_rule = ? WHERE id = ?", (new, row["source_id"]))
                who = u["username"] + (f' (operator, as {u["view_slug"]})' if u["view_as"] else "")
                con.execute("INSERT INTO client_notes (client_id, at, body) VALUES (?,?,?)",
                            (row["client_id"], now(),
                             f'{row["sid"]}: {which} rule widened with “{phrase}” by {who}'))
                con.commit()
                verb = "sent" if which == "keep" else "held back"
                return self.send(200, view_event(con, u, row["id"],
                                                 msg=f"Saved. From the next change onward, lines like that will be "
                                                     f"{verb}. Not this one: it was judged before the rule existed."))
            if path == "/event/note":
                if not u["is_operator"]:
                    return self.send(403, page("Forbidden", "<h1>Operator notes are ours to write.</h1>", u))
                eid = (f.get("id") or "").strip()
                cid = cid_of(u)
                row = con.execute("SELECT id, client_id FROM events WHERE id = ?", (eid,)).fetchone()
                if not row or (cid and row["client_id"] != cid):
                    return self.send(404, page("Not found", "<h1>No such change.</h1>", u))
                note = (f.get("note") or "").strip()[:2000]
                con.execute("UPDATE events SET note = ?, note_by = ?, note_at = ? WHERE id = ?",
                            (note or None, u["username"] if note else None, now() if note else None, row["id"]))
                con.commit()
                return self.send(200, view_event(con, u, row["id"],
                                                 msg="Saved." if note else "The note is cleared."))
            if path == "/watch/pause":
                cid = cid_of(u)
                sid = (f.get("sid") or "").strip()
                try:
                    days = max(0, min(90, int(f.get("days") or 0)))
                except ValueError:
                    days = 0
                row = con.execute("SELECT id FROM sources WHERE client_id = ? AND sid = ?",
                                  (cid, sid)).fetchone() if cid else None
                if not row:
                    return self.send(404, page("Not found", "<h1>No such watch.</h1>", u))
                if days:
                    until = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat(timespec="seconds")
                    con.execute("UPDATE sources SET paused_until = ? WHERE id = ?", (until, row["id"]))
                else:
                    con.execute("UPDATE sources SET paused_until = NULL WHERE id = ?", (row["id"],))
                if u["view_as"]:
                    act = f"paused for {days} day(s)" if days else "resumed"
                    con.execute("INSERT INTO client_notes (client_id, at, body) VALUES (?,?,?)",
                                (cid, now(), f'{sid} {act} by {u["username"]} (operator, testing as the client)'))
                con.commit()
                return self.send(200, view_sources(con, u))
            if path == "/watch/new":
                cid = cid_of(u)
                if not cid:
                    return self.send(403, page("Forbidden", "<h1>Not yours.</h1>", u))
                url = (f.get("url") or "").strip()
                raw_name = (f.get("name") or "").strip()
                keep = (f.get("keep") or "").strip()[:200]
                try:
                    interval = int(f.get("interval_min") or 60)
                except ValueError:
                    interval = 0
                if not url.startswith(("http://", "https://")) or len(url) < 12 or "." not in url.split("//")[1][:60]:
                    return self.send(400, view_sources(con, u, err="A watch needs a full address starting "
                                                       "http:// or https://."))
                slug = re.sub(r"[^a-z0-9-]+", "-", raw_name.lower()).strip("-")
                if not slug:
                    slug = (urllib.parse.urlsplit(url).hostname or "").lower()
                    slug = re.sub(r"[^a-z0-9-]+", "-", slug).strip("-")[:40]
                if not 3 <= len(slug) <= 40:
                    return self.send(400, view_sources(con, u, err="Give the watch a name of 3 to 40 "
                                                       "letters, digits or dashes."))
                if interval < 10 or interval > 1440:
                    return self.send(400, view_sources(con, u, err="Check it every 10 minutes at the "
                                                       "most often, once a day at the least."))
                if keep:
                    try:
                        re.compile(keep)
                    except re.error as e:
                        return self.send(400, view_sources(con, u, err=f"That pattern does not compile: {e}."))
                have = con.execute("SELECT COUNT(*) c FROM sources WHERE client_id = ?", (cid,)).fetchone()["c"]
                limit = client_max_sources(con, cid)
                if have >= limit:
                    return self.send(400, view_sources(con, u, err=f"This account watches {limit} pages, "
                                                       "which is its plan limit. Send a request and we can "
                                                       "raise it."))
                if con.execute("SELECT 1 FROM sources WHERE client_id = ? AND sid = ?",
                               (cid, slug)).fetchone():
                    return self.send(400, view_sources(con, u, err=f"You already have a watch called {slug}."))
                # Read it now, once, so the person adding it sees what we see. A refusal is not a wall:
                # the box may simply be wrong about the page today, and the client can override.
                kind = guess_kind(url)
                sample, refused = None, None
                try:
                    sample, _ = probe(url, kind)
                except ProbeRefused as e:
                    refused = e
                if refused and (f.get("anyway") or "") != "1":
                    return self.send(400, view_sources(
                        con, u, err=f"We could not read that page: {refused.why}. If it opens in your own "
                                    "browser, tick \"add it anyway\" on the form and we will keep trying."))
                con.execute("""INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule,
                                                    note, active, kind, created, last_sweep, last_lines, checks)
                               VALUES (?,?,?,?,?,'','',1,?,?,?,?,?)""",
                            (cid, slug, url, interval, keep, kind, now(),
                             now() if sample else None,
                             json.dumps(sample) if sample else None,
                             1 if sample else 0))
                if u["view_as"]:
                    con.execute("INSERT INTO client_notes (client_id, at, body) VALUES (?,?,?)",
                                (cid, now(), f'{slug} added by {u["username"]} (operator, testing as the client)'))
                con.commit()
                if sample:
                    shown = "; ".join(f"“{l[:90]}”" for l in sample[:2])
                    more = f" and {len(sample) - 2} more" if len(sample) > 2 else ""
                    notice = (f"Added {slug}. We read {len(sample)} lines just now: {shown}{more}. "
                              f"The next check is in {interval} minutes.")
                    words = [] if keep else suggest_words(sample)
                    if words:
                        return self.send(200, view_sources(con, u, notice=notice,
                                                           suggest={"sid": slug, "words": words}))
                else:
                    notice = (f"Added {slug}, but we could not read it yet ({refused.why}). The sweeper "
                              "keeps trying and this page will say what happened.")
                return self.send(200, view_sources(con, u, notice=notice))
            if path == "/watch/keep":
                cid = cid_of(u)
                sid = (f.get("sid") or "").strip()
                word = (f.get("word") or "").strip()[:40]
                row = con.execute("SELECT id, keep_rule FROM sources WHERE client_id = ? AND sid = ?",
                                  (cid, sid)).fetchone() if cid else None
                if not row:
                    return self.send(404, page("Not found", "<h1>No such watch.</h1>", u))
                if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 '&-]{1,39}", word or ""):
                    return self.send(400, view_sources(con, u, err="That is not a word we can match on."))
                old = row["keep_rule"] or ""
                new = f"{old}|{re.escape(word)}" if old else re.escape(word)
                if len(new) > 800:
                    return self.send(400, view_sources(con, u, err="This watch's pattern is long enough "
                                                       "already. Ask us to tidy it up."))
                try:
                    re.compile(new)
                except re.error:
                    return self.send(400, view_sources(con, u, err="That would not compile, so nothing "
                                                       "was changed."))
                con.execute("UPDATE sources SET keep_rule = ? WHERE id = ?", (new, row["id"]))
                who = u["username"] + (f' (operator, as {u["view_slug"]})' if u["view_as"] else "")
                con.execute("INSERT INTO client_notes (client_id, at, body) VALUES (?,?,?)",
                            (cid, now(), f"{sid}: keep rule widened with “{word}” by {who}"))
                con.commit()
                return self.send(200, view_sources(con, u, notice=f"{sid} now only reports lines containing "
                                               f"“{word}”."))
            if path == "/watch/price":
                cid = cid_of(u)
                sid = (f.get("sid") or "").strip()
                rule = (f.get("rule") or "").strip()[:200]
                row = con.execute("SELECT * FROM sources WHERE client_id = ? AND sid = ?",
                                  (cid, sid)).fetchone()
                if not row:
                    return self.send(404, page("Not found", "<h1>No such watch</h1>", u))
                if rule:
                    try:
                        re.compile(rule)
                    except re.error as e:
                        return self.send(400, view_sources(con, u, err=f"that price pattern does not "
                                                                       f"compile: {e}"))
                con.execute("UPDATE sources SET price_rule = ? WHERE id = ?", (rule or None, row["id"]))
                con.commit()
                return self.send(200, view_sources(con, u, notice=(
                    f"{sid}: tracking the price" if rule else f"{sid}: price tracking off")))
            if path == "/grid/import":
                cid = cid_of(u)
                if not cid:
                    return self.send(403, page("Forbidden", "<h1>Not yours.</h1>", u))
                if u.get("role") != "owner" and not u.get("is_operator"):
                    # the catalogue is the account's, not any one team member's: a member adding or
                    # removing products changes what everyone is watching
                    return self.send(403, page("Forbidden", "<h1>Only the account owner can change the "
                                               "product list.</h1><p>Ask them, or link watches to the "
                                               "products already on it.</p>", u))
                items, bad = parse_product_csv(f.get("csv") or "")
                if bad:
                    return self.send(400, view_grid(con, u, err=bad, qs=self.qs))
                have = con.execute("SELECT COUNT(*) c FROM products WHERE client_id = ?", (cid,)).fetchone()["c"]
                have_names = {r["name"].lower() for r in
                              con.execute("SELECT name FROM products WHERE client_id = ?", (cid,))}
                room = max(0, 300 - have)
                added = skipped = 0
                for code, name in items:
                    if name.lower() in have_names:
                        skipped += 1
                        continue
                    if added >= room:
                        skipped += 1
                        continue
                    con.execute("INSERT INTO products (client_id, code, name, created) VALUES (?,?,?,?)",
                                (cid, code, name, now()))
                    have_names.add(name.lower())
                    added += 1
                con.commit()
                note = f"Added {added} product{'' if added == 1 else 's'}"
                if skipped:
                    note += f", skipped {skipped} already on the list or over the 300 cap"
                return self.send(200, view_grid(con, u, notice=note + ".", qs=self.qs))
            if path == "/grid/link":
                cid = cid_of(u)
                sid = (f.get("sid") or "").strip()
                pid = (f.get("product_id") or "").strip()
                pname_in = (f.get("product") or "").strip()
                row = con.execute("SELECT id FROM sources WHERE client_id = ? AND sid = ?",
                                  (cid, sid)).fetchone() if cid else None
                if not row:
                    return self.send(404, page("Not found", "<h1>No such watch.</h1>", u))
                if not pid and pname_in:
                    # the picker is a typed name (one datalist for the whole page, not 500 options a row)
                    hit = con.execute("SELECT id, name FROM products WHERE client_id = ? AND "
                                      "lower(name) = lower(?)", (cid, pname_in)).fetchone()
                    if not hit:
                        return self.send(400, view_grid(con, u, qs=self.qs,
                                                        err=f'No product called “{pname_in}” on your list.'))
                    pid = str(hit["id"])
                if pid:
                    prod = con.execute("SELECT id, name FROM products WHERE client_id = ? AND id = ?",
                                       (cid, pid)).fetchone()
                    if not prod:
                        return self.send(404, page("Not found", "<h1>No such product.</h1>", u))
                    size_in = (f.get("size") or "").strip()[:20] or None
                    con.execute("UPDATE sources SET product_id = ?, size = ? WHERE id = ?",
                                (prod["id"], size_in, row["id"]))
                    con.commit()
                    return self.send(200, view_grid(con, u,
                                                   notice=(f'{sid} is now “{prod["name"]}”'
                                                           + (f' in {size_in}' if size_in else "") + "."),
                                                   qs=self.qs))
                con.execute("UPDATE sources SET product_id = NULL WHERE id = ?", (row["id"],))
                con.commit()
                return self.send(200, view_grid(con, u, notice=f"{sid} is no longer linked to a product.",
                                                   qs=self.qs))
            if path == "/watch/alert":
                cid = cid_of(u)
                sid = (f.get("sid") or "").strip()
                row = con.execute("SELECT id FROM sources WHERE client_id = ? AND sid = ?",
                                  (cid, sid)).fetchone() if cid else None
                if not row:
                    return self.send(404, page("Not found", "<h1>No such watch.</h1>", u))
                vals = {}
                for key in ("below", "above"):
                    raw = (f.get(key) or "").strip().replace(",", ".")
                    if raw:
                        try:
                            v = float(raw)
                        except ValueError:
                            return self.send(400, page("Prices", "<h1>That is not a number.</h1>"
                                                       "<p>Give an amount like 19.99, or leave it empty.</p>", u))
                        if v <= 0:
                            return self.send(400, page("Prices", "<h1>That is not a price.</h1>"
                                                       "<p>An alert is a positive amount, or empty.</p>", u))
                        if not math.isfinite(v) or v > 1_000_000_000:
                            # float("NaN") and float("1e999") both parse, and an infinite alert fires on
                            # everything: not a number a person meant to type
                            return self.send(400, page("Prices", "<h1>That is not a price.</h1>"
                                                       "<p>Give an ordinary amount, like 19.99.</p>", u))
                        vals[key] = v
                    else:
                        vals[key] = None
                if vals["below"] and vals["above"] and vals["below"] > vals["above"]:
                    return self.send(400, page("Prices", "<h1>That alert can never fire.</h1>"
                                               "<p>An alert under one amount and over a smaller one cannot "
                                               "both be true. Set one, or a wider band.</p>", u))
                # the currency the client picked, from a fixed list: a free-text currency would let a
                # typo ("POUND") sit on a watch forever and quietly stop converting
                acur = (f.get("cur") or "GBP").strip().upper()
                if acur not in ("GBP", "EUR", "DKK", "USD", "SEK", "NOK", "CHF", "PLN"):
                    return self.send(400, page("Prices", "<h1>That is not a currency we convert.</h1>"
                                               "<p>Pick one of the amounts in the list.</p>", u))
                con.execute("UPDATE sources SET alert_below = ?, alert_above = ?, alert_currency = ? "
                            "WHERE id = ?", (vals["below"], vals["above"], acur, row["id"]))
                con.commit()
                return self.redirect(f"/price?sid={urllib.parse.quote(sid)}&saved=1")
            if path == "/grid/product/remove":
                cid = cid_of(u)
                if u.get("role") != "owner" and not u.get("is_operator"):
                    return self.send(403, page("Forbidden", "<h1>Only the account owner can change the "
                                               "product list.</h1><p>Ask them, or link watches to the "
                                               "products already on it.</p>", u))
                try:
                    pid = int(f.get("id") or 0)
                except ValueError:
                    pid = 0
                row = con.execute("SELECT id, name FROM products WHERE client_id = ? AND id = ?",
                                  (cid, pid)).fetchone() if cid else None
                if not row:
                    return self.send(404, page("Not found", "<h1>No such product.</h1>", u))
                con.execute("UPDATE sources SET product_id = NULL WHERE client_id = ? AND product_id = ?",
                            (cid, pid))
                con.execute("DELETE FROM products WHERE id = ?", (pid,))
                con.commit()
                return self.send(200, view_grid(con, u, notice=f'Removed “{row["name"]}” from the list.',
                                                   qs=self.qs))
            if path == "/grid/match":
                cid = cid_of(u)
                # the role check comes first, on purpose: a member pressing "It is this" gets "forbidden"
                # rather than a row-lookup miss dressed up as a bad request. Nothing leaked either way, but
                # a 400 tells the person their request was malformed when what is wrong is their role.
                if u.get("role") != "owner" and not u.get("is_operator"):
                    return self.send(403, page("Forbidden", "<h1>Only the account owner can change the "
                                               "product list.</h1><p>Ask them, or link watches to the "
                                               "products already on it.</p>", u))
                try:
                    mid = int(f.get("id") or 0)
                except ValueError:
                    mid = 0
                action = f.get("action") or ""
                m = con.execute("""SELECT m.*, p.name AS pname FROM matches m JOIN products p ON p.id = m.product_id
                                   WHERE m.client_id = ? AND m.id = ?""", (cid, mid)).fetchone() if cid else None
                if not m:
                    return self.send(404, page("Not found", "<h1>No such suggestion.</h1>", u))
                if action == "reject":
                    con.execute("UPDATE matches SET state = 'rejected' WHERE id = ?", (m["id"],))
                    con.commit()
                    return self.send(200, view_grid(con, u, notice=(
                        f'Not “{m["pname"]}” on {m["site"]}. It will not be suggested again.'), qs=self.qs))
                if action != "accept" or not m["url"]:
                    return self.send(400, view_grid(con, u, err="That suggestion cannot be accepted.", qs=self.qs))
                site_slug = re.sub(r"[^a-z0-9]+", "-", m["site"].lower()).strip("-")
                # room for "-<n>" must be left when the name and site already fill the 40 characters,
                # or the dedupe loop appends -2, truncates it away again and spins forever (John Innes
                # No.2 and No.3 slugify to the same 40 characters, which is how this was found)
                suffix = f"-{site_slug}"
                base = re.sub(r"[^a-z0-9]+", "-", m["pname"].lower()).strip("-")
                base = base[:max(8, 40 - len(suffix) - 4)].strip("-") or "product"
                slug, n = (base + suffix)[:40].strip("-"), 1
                while con.execute("SELECT 1 FROM sources WHERE client_id = ? AND sid = ?",
                                  (cid, slug)).fetchone():
                    n += 1
                    slug = (base + suffix + f"-{n}")[:40].strip("-")
                    if n > 50:      # a guard, so a bug here can never hang a request again
                        break
                con.execute("""INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule,
                                note, active, kind, created, product_id)
                               VALUES (?,?,?,?,'','','',1,?,?,?)""",
                            (cid, slug, m["url"], 360, guess_kind(m["url"]), now(), m["product_id"]))
                con.execute("UPDATE matches SET state = 'confirmed' WHERE id = ?", (m["id"],))
                con.commit()
                return self.send(200, view_grid(con, u, notice=(
                    f'Added {slug} for “{m["pname"]}” on {m["site"]}, linked to the product. '
                    f'The next sweep reads its price.'), qs=self.qs))
            if path == "/share/new":
                cid = cid_of(u)
                try:
                    days = max(1, min(60, int(f.get("days") or 14)))
                except ValueError:
                    days = 14
                base = ("http://" + (self.headers.get("Host") or "localhost")).rstrip("/")
                if (f.get("kind") or "event") == "brief":
                    # the brief half of item 4: view_share already rendered a digest day, nothing made
                    # the link. The day is looked up inside this account, so a day belonging to another
                    # client is a 404 here exactly as it is on /digest?day=
                    day = (f.get("day") or "").strip()
                    dg = (con.execute("SELECT * FROM digests WHERE client_id = ? AND day = ?",
                                      (cid, day)).fetchone() if (cid and day) else None)
                    if not dg:
                        return self.send(404, page("Not found", "<h1>No such brief</h1>", u))
                    token = secrets.token_urlsafe(20)
                    until = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat(timespec="seconds")
                    con.execute("""INSERT INTO shares (client_id, kind, ref, token, created_by, created, expires_at)
                                   VALUES (?, 'brief', ?, ?, ?, ?, ?)""",
                                (dg["client_id"], day, token, u["username"], now(), until))
                    con.commit()
                    return self.send(200, view_digest(con, u, {"day": [day]}, msg=(
                        f'Read-only link to this brief, good for {days} days: {base}/s/{token}')))
                eid = int(f.get("id") or 0)
                ev = con.execute("SELECT * FROM events WHERE id = ?", (eid,)).fetchone()
                if not ev or (cid and ev["client_id"] != cid):
                    return self.send(404, page("Not found", "<h1>No such change</h1>", u))
                token = secrets.token_urlsafe(20)
                until = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat(timespec="seconds")
                con.execute("""INSERT INTO shares (client_id, kind, ref, token, created_by, created, expires_at)
                               VALUES (?, 'event', ?, ?, ?, ?, ?)""",
                            (ev["client_id"], str(eid), token, u["username"], now(), until))
                con.commit()
                return self.send(200, view_event(con, u, eid, msg=(
                    f'Read-only link, good for {days} days: {base}/s/{token}')))
            if path == "/account/passphrase":
                row = con.execute("SELECT * FROM users WHERE id = ?", (u["id"],)).fetchone()
                cur, new, again = f.get("current", ""), f.get("new", ""), f.get("again", "")
                problem = ""
                if not row or not check_pw(cur, row["pw_salt"], row["pw_hash"]):
                    problem = "That is not the passphrase you signed in with."
                elif len(new) < 12:
                    problem = "Twelve characters or more: this is the only lock on the account."
                elif new != again:
                    problem = "The two new passphrases are not the same."
                elif new == cur:
                    problem = "That is the passphrase you already have."
                if problem:
                    return self.send(400, view_account(con, u, err=problem))
                salt, h = hash_pw(new)
                con.execute("UPDATE users SET pw_salt = ?, pw_hash = ? WHERE id = ?", (salt, h, row["id"]))
                con.execute("DELETE FROM sessions WHERE user_id = ? AND sid != ?", (row["id"], u["sid"]))
                con.commit()
                return self.send(200, view_account(con, u, msg="Passphrase changed. Any other device signed "
                                                                "in as you has been signed out."))
            if path in ("/team/add", "/team/reset", "/team/remove"):
                cid = cid_of(u)
                if not cid or not (u["is_operator"] or u.get("role") == "owner"):
                    return self.send(403, page("Forbidden", "<h1>Owners only</h1>", u))
                if path == "/team/add":
                    name = (f.get("username") or "").strip().lower()
                    role = "owner" if f.get("role") == "owner" else "member"
                    if not re.match(r"^[a-z0-9][a-z0-9._-]{2,30}$", name):
                        return self.send(400, view_team(con, u, err="Username must be lowercase letters, "
                                                           "digits, dot, dash or underscore, 3 to 31 characters."))
                    if con.execute("SELECT 1 FROM users WHERE username = ?", (name,)).fetchone():
                        return self.send(400, view_team(con, u, err=f"“{name}” is already taken."))
                    pw = passphrase()
                    salt, h = hash_pw(pw)
                    con.execute("""INSERT INTO users (client_id, username, pw_salt, pw_hash, is_operator, role,
                                   created) VALUES (?,?,?,?,0,?,?)""", (cid, name, salt, h, role, now()))
                    con.commit()
                    return self.send(200, view_team(con, u, created=(name, pw)))
                target = con.execute("SELECT * FROM users WHERE id = ? AND client_id = ?",
                                     (int(f.get("user") or 0), cid)).fetchone()
                if not target:
                    return self.send(404, page("Not found", "<h1>No such account</h1>", u))
                if path == "/team/reset":
                    pw = passphrase()
                    salt, h = hash_pw(pw)
                    con.execute("UPDATE users SET pw_salt = ?, pw_hash = ? WHERE id = ?", (salt, h, target["id"]))
                    con.execute("DELETE FROM sessions WHERE user_id = ?", (target["id"],))
                    con.commit()
                    return self.send(200, view_team(con, u, created=(target["username"], pw)))
                owners = con.execute("SELECT COUNT(*) c FROM users WHERE client_id = ? AND role = 'owner'",
                                     (cid,)).fetchone()["c"]
                if target["role"] == "owner" and owners <= 1:
                    return self.send(400, view_team(con, u, err="That is the last owner. Make someone else an "
                                                       "owner first, or the client is left with nobody who can add people."))
                con.execute("DELETE FROM sessions WHERE user_id = ?", (target["id"],))
                con.execute("DELETE FROM users WHERE id = ?", (target["id"],))
                con.commit()
                return self.send(200, view_team(con, u, msg=f'Removed {target["username"]}.'))
            if path == "/admin/client/new" and not u["is_operator"]:
                return self.send(403, page("Forbidden", "<h1>Only the operator adds clients</h1>", u))
            if path == "/admin/client/new":
                slug = (f.get("slug") or "").strip().lower()
                name = (f.get("name") or "").strip()
                user = (f.get("user") or "").strip().lower() or slug
                contact = (f.get("contact") or "").strip()
                try:
                    monthly = max(0.0, float(f.get("monthly") or 0))
                except ValueError:
                    monthly = 0.0
                problems = []
                if not re.match(r"^[a-z0-9][a-z0-9-]{1,40}$", slug):
                    problems.append("client id must be lowercase letters, digits and dashes")
                if len(name) < 2:
                    problems.append("their name is what the pages say, so it needs a word or two")
                if not re.match(r"^[a-z0-9][a-z0-9._-]{2,30}$", user):
                    problems.append("the sign-in name must be lowercase letters, digits, dot, dash or "
                                    "underscore, 3 to 31 characters")
                if con.execute("SELECT 1 FROM clients WHERE slug = ?", (slug,)).fetchone():
                    problems.append(f"“{slug}” already exists")
                if con.execute("SELECT 1 FROM users WHERE username = ?", (user,)).fetchone():
                    problems.append(f"“{user}” is already a sign-in name")
                wsid = (f.get("watch") or "").strip().lower()
                wurl = (f.get("url") or "").strip()
                wkeep, wdrop = (f.get("keep") or "").strip(), (f.get("drop") or "").strip()
                try:
                    wevery = max(10, min(1440, int(f.get("every") or 60)))
                except ValueError:
                    wevery = 60
                if wsid or wurl:
                    problems.extend(watch_problems(wsid, wurl, wkeep, wdrop))
                if problems:
                    return self.send(400, view_admin_new(con, u, form=f, err=" ".join(problems)))
                cur = con.execute("""INSERT INTO clients (slug, name, contact, status, setup_usd, monthly_usd,
                                     quiet_from, quiet_to, timezone, api_token, max_sources, max_alerts, created)
                                     VALUES (?,?,?,'pilot',0,?,'18:00','07:00','Europe/London',?,25,10,?)""",
                                  (slug, name, contact, monthly, secrets.token_urlsafe(16), now()))
                cid = cur.lastrowid
                pw = passphrase()
                salt, h = hash_pw(pw)
                con.execute("""INSERT INTO users (client_id, username, pw_salt, pw_hash, is_operator, role,
                               created) VALUES (?,?,?,?,0,'owner',?)""", (cid, user, salt, h, now()))
                if wsid and wurl:
                    con.execute("""INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule,
                                   note, active, created) VALUES (?,?,?,?,?,?,'first watch',1,?)""",
                                (cid, wsid, wurl, wevery, wkeep, wdrop, now()))
                con.commit()
                base = "http://" + (self.headers.get("Host") or "localhost")
                # #clients, item 9: a new client is a client-facing event. No passphrase, no token.
                _notify.send(f"new client: {slug} ({name}), created by {u['username']}"
                             + (f", first watch {wsid}" if (wsid and wurl) else ""))
                return self.send(200, view_admin_client(con, u, cid, created={
                    "user": user, "pw": pw, "base": base.rstrip("/"),
                    "token": con.execute("SELECT api_token FROM clients WHERE id=?",
                                         (cid,)).fetchone()["api_token"],
                    "watch": wsid if (wsid and wurl) else ""}))
            if path == "/admin/sweep" and not u["is_operator"]:
                return self.send(403, page("Forbidden", "<h1>Not yours</h1>", u))
            if path == "/admin/sweep":
                cid = int(f.get("client") or 0)
                row = con.execute("SELECT slug FROM clients WHERE id = ?", (cid,)).fetchone()
                sid = (f.get("sid") or "").strip()
                if not row or not sid:
                    return self.send(404, page("Not found", "<h1>No such watch</h1>", u))
                result = sweep_one_now(con, row["slug"], sid)
                return self.send(200, view_admin_client(con, u, cid, swept=result))
            if path in ("/admin/watch", "/admin/note") and u["is_operator"]:
                cid = int(f.get("client") or 0)
                if not con.execute("SELECT 1 FROM clients WHERE id = ?", (cid,)).fetchone():
                    return self.send(404, page("Not found", "<h1>No such client</h1>", u))
                if path == "/admin/note":
                    text = (f.get("body") or "").strip()
                    if len(text) < 4:
                        return self.send(400, view_admin_client(
                            con, u, cid, err="A note needs a few words: it is the record of why a change "
                                             "mattered, so an empty one is worse than none."))
                    con.execute("INSERT INTO client_notes (client_id, at, body) VALUES (?,?,?)",
                                (cid, now(), text[:4000]))
                    con.commit()
                    return self.redirect(f"/admin/client?id={cid}")
                # a watch: same validation the client tooling applies, because this box is the one that
                # will live with a bad rule for weeks
                sid = (f.get("sid") or "").strip()
                url = (f.get("url") or "").strip()
                try:
                    interval = max(10, int(f.get("interval") or 60))
                except ValueError:
                    interval = 60
                keep, drop = (f.get("keep") or "").strip(), (f.get("drop") or "").strip()
                problems = watch_problems(sid, url, keep, drop)
                if problems:
                    return self.send(400, page("Watch refused", "<h1>That watch was not saved.</h1>"
                                               "<ul>" + "".join(f"<li>{esc(p)}</li>" for p in problems)
                                               + "</ul>", u))
                con.execute("""INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule,
                               note, active, created) VALUES (?,?,?,?,?,?,?,1,?)
                               ON CONFLICT(client_id, sid) DO UPDATE SET url = excluded.url,
                               interval_min = excluded.interval_min, keep_rule = excluded.keep_rule,
                               drop_rule = excluded.drop_rule, note = excluded.note, active = 1""",
                            (cid, sid, url, interval, keep, drop, (f.get("note") or "").strip()[:400], now()))
                con.commit()
                return self.redirect(f"/admin/client?id={cid}")
            if path == "/admin/request" and u["is_operator"]:
                rid = int(f.get("id") or 0)
                sets, args = [], []
                if f.get("level"):
                    sets.append("level = ?"); args.append(f["level"])
                if f.get("status"):
                    sets.append("status = ?"); args.append(f["status"])
                    if f["status"] in ("shipped", "declined"):
                        sets.append("closed_at = ?"); args.append(now())
                if sets:
                    args.append(rid)
                    con.execute(f"UPDATE requests SET {', '.join(sets)} WHERE id = ?", args)
                    con.commit()
                return self.redirect("/admin")
            return self.send(404, page("Not found", "<h1>Not found</h1>", u))
        finally:
            con.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8099)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    if not os.path.exists(DB):
        print(f"no database at {DB}: run platform/seed.py first", file=sys.stderr)
        return 1
    srv = ThreadingHTTPServer((a.host, a.port), App)
    print(f"quietwatch platform on http://{a.host}:{a.port} (db {DB})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
