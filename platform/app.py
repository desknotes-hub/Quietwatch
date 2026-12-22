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
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import sqlite3
import sys
import time
import traceback
import urllib.parse
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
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
    if "role" not in cols:
        con.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'member'")
        con.execute("UPDATE users SET role = 'owner' WHERE is_operator = 0")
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

NAV = [("/", "Overview"), ("/events", "Changes"), ("/sources", "Watches"),
       ("/requests", "Requests"), ("/team", "Team"), ("/docs", "Your data")]


def asset_version(name):
    """A hash of the file, so the stylesheet URL changes when the stylesheet does. Learned the hard way:
    a cached copy of an old theme.css makes a page look broken and there is no way to see why from here."""
    try:
        st = os.stat(os.path.join(HERE, name))
        key = f"{name}:{st.st_mtime_ns}:{st.st_size}"
    except OSError:
        return "0"
    return hashlib.sha256(key.encode()).hexdigest()[:10]


def page(title, body, user=None, nav=True, here=None):
    """`here` decides which nav item is lit. Guessed from the page title when a view does not say."""
    if here is None:
        guess = {"Changes": "/events", "Watches": "/sources", "Requests": "/requests",
                 "Your data": "/docs", "All clients": "/admin", "Not found": None}
        here = guess.get(title, "/")
    links = ""
    if user:
        def link(href, text):
            return f'<a href="{href}"{" aria-current=page" if here == href else ""}>{text}</a>'
        nav = [x for x in NAV if x[0] != "/team" or user.get("role") == "owner" or user["is_operator"]]
        links = "".join(link(h, t) for h, t in nav)
        if user["is_operator"]:
            links += link("/admin", "All clients")
    right = ""
    if user:
        right = (f'<span class="who">{html.escape(user["username"])}</span>'
                 f'<form method="post" action="/logout" class="inline">'
                 f'<input type="hidden" name="csrf" value="{user["csrf"]}">'
                 f'<button class="quiet">Sign out</button></form>')
    bar = (f'<header class="bar"><b>Quiet <i>Watch</i></b>{links}'
           f'<span style="flex:1"></span>{right}</header>') if nav else ""
    if user and user.get("view_as"):
        bar += (f'<div class="viewas">Viewing as <b>{esc(user["view_slug"])}</b>, as an operator. '
                f'Read only, and writes are refused. <a href="/admin/view?clear=1">Back to all clients</a></div>')
    return (f"<!doctype html><html lang=en><head><meta charset=utf-8>"
            f"<meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)} · Quiet Watch</title>"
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
    row = con.execute("""SELECT u.id, u.username, u.is_operator, u.client_id, u.role, s.sid, s.expires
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


def human_when(iso):
    """22 Dec · 17:42, in the reader's own sense of time (stored UTC, displayed as-is but unambiguous)."""
    try:
        d = datetime.fromisoformat(iso)
    except Exception:
        return esc(iso or "")
    return f'{d.strftime("%d %b")} · {d.strftime("%H:%M")}'


def lines_html(lines, r, cls=""):
    """Render changed lines, following any link we captured for them. Untrusted hrefs are escaped and only
    http(s) is honoured: a page must never be able to put a javascript: URL on this screen."""
    links = {}
    try:
        links = json.loads(r["links"] or "{}") if "links" in r.keys() else {}
    except Exception:
        links = {}
    out = []
    for line in lines:
        href = links.get(line, "")
        if href.startswith(("http://", "https://")):
            out.append(f'<li><a href="{esc(href)}" target="_blank" rel="noopener noreferrer">{esc(line)}</a></li>')
        else:
            out.append(f"<li>{esc(line)}</li>")
    return f'<ul class="lines {cls}">' + "".join(out) + "</ul>"


def feed_item(r):
    """One change, rendered the way the demo reads: what was added, what we held back, and why."""
    added = json.loads(r["added"] or "[]")
    removed = json.loads(r["removed"] or "[]")
    held = json.loads(r["held"] or "[]")
    badge = ('<span class="pill sent">sent</span>' if r["sent"]
             else '<span class="pill held">held</span>')
    name = esc(r["source_sid"] or r["url"] or "watch")
    bits = [f'<div class="feedhead"><b>{name}</b>{badge}</div>']
    if added:
        bits.append(lines_html(added[:6], r))
    if removed:
        bits.append(lines_html(removed[:3], r, "gone"))
    if held:
        more = f" (+{len(held) - 2} more)" if len(held) > 2 else ""
        bits.append(f'<p class="heldline">held back: {esc("; ".join(held[:2]))}{more}</p>')
    if r["why"]:
        bits.append(f'<p class="why">{esc(r["why"])}</p>')
    when = human_when(r["detected_at"])
    return (f'<li><div class="gutter"><span class="when">{when}</span></div>'
            f'<div class="feedbody">{"".join(bits)}'
            f'<p class="open"><a href="/event?id={r["id"]}">open this change →</a></p></div></li>')


def view_event(con, u, eid):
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
<div class="badges"><span class="pill {'sent' if r["sent"] else 'held'}">{'sent' if r["sent"] else 'held'}</span></div>
</section>"""
    body += f'<p class="kv"><span>Page</span><code>{esc(r["source_url"] or r["url"] or "")}</code></p>'
    body += block("New on the page", added, "")
    body += block("Gone from the page", removed, "gone")
    body += block("Held back", held, "", "Lines the rules kept out of your alerts. They are here because the "
                                          "filter is yours to judge, not ours to hide.")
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
    open_req = con.execute("SELECT COUNT(*) c FROM requests WHERE client_id = ? AND status IN ('new','quoted','accepted')",
                           (cid,)).fetchone()["c"]
    last = max((s["last_sweep"] or "" for s in srcs), default="")
    fastest = min((s["interval_min"] or 60 for s in srcs), default=60)

    body = f"""<section class="hero">
<div>
  <p class="eyebrow">client since {esc((c["created"] or "")[:10])}</p>
  <h1>{esc(c["name"])}</h1>
  <p class="sub">{len(srcs)} watches, checked as often as every {fastest} minutes.
  Quiet hours {esc(c["quiet_from"])} to {esc(c["quiet_to"])}, {esc(c["timezone"])}.</p>
</div>
<div class="badges"><span class="tag live">watching</span><span class="pill">{esc(c["status"])}</span></div>
</section>"""

    body += f"""<div class="row">
<div class="card stat"><div class="k">Watches</div><div class="n">{len(srcs)}</div></div>
<div class="card stat"><div class="k">Changes sent</div><div class="n">{n_sent}</div></div>
<div class="card stat"><div class="k">Held back</div><div class="n">{n_held}</div></div>
<div class="card stat"><div class="k">Open requests</div><div class="n">{open_req}</div></div>
</div>"""

    body += '<div class="split"><div class="col-main">'
    body += (f'<div class="sect"><h2>What changed lately</h2><span class="tag">newest six of {n_ev}</span></div>')
    body += '<ul class="feed">' + "".join(feed_item(r) for r in ev) + "</ul>" if ev else (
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


def view_events(con, u, qs):
    cid = cid_of(u)
    show = (qs.get("show", ["all"])[0] or "all").lower()
    src = (qs.get("src", [""])[0] or "").strip()
    q = (qs.get("q", [""])[0] or "").strip()[:120]
    try:
        page_no = max(1, int(qs.get("page", ["1"])[0]))
    except Exception:
        page_no = 1
    lim, off = 25, (page_no - 1) * 25

    base, args = ("e.client_id = ?", [cid]) if cid else ("1=1", [])
    counts = {}
    for key, extra in (("all", ""), ("sent", " AND e.sent = 1"), ("held", " AND e.sent = 0")):
        counts[key] = con.execute(f"SELECT COUNT(*) c FROM events e WHERE {base}{extra}", args).fetchone()["c"]

    where, wargs = base, list(args)
    if src:
        where += " AND s.sid = ?"
        wargs.append(src)
    if q:
        where += (" AND (e.url LIKE ? OR e.added LIKE ? OR e.removed LIKE ? OR e.held LIKE ? OR e.why LIKE ?"
                  " OR s.sid LIKE ?)")
        wargs += [f"%{q}%"] * 6
    if show == "sent":
        where += " AND e.sent = 1"
    elif show == "held":
        where += " AND e.sent = 0"

    total = con.execute(f"""SELECT COUNT(*) c FROM events e LEFT JOIN sources s ON s.id = e.source_id
                            WHERE {where}""", wargs).fetchone()["c"]
    rows = con.execute(f"""SELECT e.*, s.sid AS source_sid FROM events e
                           LEFT JOIN sources s ON s.id = e.source_id WHERE {where}
                           ORDER BY e.detected_at DESC LIMIT ? OFFSET ?""", wargs + [lim, off]).fetchall()
    watches = con.execute("SELECT sid FROM sources WHERE client_id = ? ORDER BY sid", (cid,)).fetchall() \
        if cid else []

    def url_for(**over):
        keep = {"show": show, "src": src, "q": q, "page": ""}
        keep.update(over)
        parts = [f"{k}={urllib.parse.quote(str(v))}" for k, v in keep.items() if v]
        return "/events" + ("?" + "&".join(parts) if parts else "")

    body = f"""<section class="hero"><div><p class="eyebrow">changes</p>
<h1>What changed</h1>
<p class="sub">{total} record{'s' if total != 1 else ''}{f" matching “{esc(q)}”" if q else ""}{f" in {esc(src)}" if src else ""}
 · {counts['sent']} sent, {counts['held']} held back.</p></div>
<div class="badges"><span class="pill">{'filtered' if (q or src or show != 'all') else 'everything'}</span></div></section>"""

    body += '<div class="split"><div class="col-main">'
    body += f"""<form method=get action=/events class="filters">
<input type="hidden" name="show" value="{esc(show)}">
<div class="searchwrap"><input name=q value="{esc(q)}" placeholder="search the lines, the page, or the reason"
 autocomplete=off><button>Search</button></div>
{'<a class="clear" href="' + url_for(q='') + '">clear</a>' if q else ''}
</form>"""

    chips = [f'<a class="chip" href="{url_for(show="all", page="")}"{" aria-current=true" if show == "all" else ""}>'
             f'everything<b>{counts["all"]}</b></a>',
             f'<a class="chip" href="{url_for(show="sent", page="")}"{" aria-current=true" if show == "sent" else ""}>'
             f'sent<b>{counts["sent"]}</b></a>',
             f'<a class="chip" href="{url_for(show="held", page="")}"{" aria-current=true" if show == "held" else ""}>'
             f'held back<b>{counts["held"]}</b></a>']
    body += '<div class="chips">' + "".join(chips)
    if len(watches) > 1:
        body += '<span class="chipgap"></span>'
        body += f'<a class="chip"{"" if src else " aria-current=true"} href="{url_for(src="", page="")}">all watches</a>'
        for w in watches:
            on = ' aria-current=true' if src == w["sid"] else ""
            body += f'<a class="chip"{on} href="{url_for(src=w["sid"], page="")}">{esc(w["sid"])}</a>'
    body += "</div>"

    if not rows:
        body += ('<p class="empty">Nothing matches that. Try a shorter word, or clear the filter.</p>'
                 if (q or src or show != "all") else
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
            body += feed_item(r)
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
            '<p class="hintline"><a href="/docs">Feed token for your tooling</a></p></div>'
    body += "</aside></div>"
    return page("Changes", body, u)


def watch_state(r):
    """ok | stale | never, from the same rule the audit uses: three intervals or 45 minutes."""
    if not r["last_sweep"]:
        return "never"
    try:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(r["last_sweep"])).total_seconds() / 60
    except Exception:
        return "never"
    return "stale" if age > max(45, 3 * int(r["interval_min"] or 60)) else "ok"


def view_sources(con, u):
    cid = cid_of(u)
    rows = con.execute("SELECT * FROM sources WHERE client_id = ? ORDER BY sid", (cid,)).fetchall()
    states = {r["id"]: watch_state(r) for r in rows}
    bad = [r for r in rows if states[r["id"]] != "ok"]
    good = [r for r in rows if states[r["id"]] == "ok"]

    body = f"""<section class="hero"><div><p class="eyebrow">watches</p><h1>What we look at</h1>
<p class="sub">{len(rows)} pages, each with its own rules and its own clock. Changing one is a config edit,
not a rebuild.</p></div><div class="badges">
{'<span class="pill held">' + str(len(bad)) + ' need attention</span>' if bad else '<span class="tag live">all current</span>'}
</div></section>"""

    if rows:
        summary = ""
        for r in rows:
            st = states[r["id"]]
            mark = ('<span class="pill held">' + st + '</span>' if st != "ok" else '<span class="pill sent">ok</span>')
            summary += (f'<tr><td><a href="#w-{esc(r["sid"])}"><b>{esc(r["sid"])}</b></a></td>'
                        f'<td>{r["interval_min"]}m</td>'
                        f'<td>{esc((r["last_sweep"] or "never").replace("T", " ")[:16])}</td>'
                        f'<td>{mark}</td></tr>')
        body += ('<table class="summary"><thead><tr><th>Watch</th><th>Every</th><th>Last swept</th>'
                 '<th>State</th></tr></thead><tbody>' + summary + "</tbody></table>")

    def cards(items):
        out = ""
        for r in items:
            st = states[r["id"]]
            out += f"""<div class="card watch" id="w-{esc(r["sid"])}">
<header><h2>{esc(r["sid"])}</h2><span class="tag">{st if st != "ok" else "live"}</span>
<span class="tag">{r["interval_min"]} min</span></header>
<p class="url"><a href="{esc(r["url"])}" rel="noopener">{esc(r["url"])}</a></p>
<p class="kv"><span>Keep</span><code>{esc(r["keep_rule"] or ".")}</code></p>
<p class="kv"><span>Drop</span><code>{esc(r["drop_rule"] or "—")}</code></p>
{f'<p class="why">{esc(r["note"])}</p>' if r["note"] else ""}
<p class="kv"><span>Last checked</span><b>{esc((r["last_sweep"] or "never").replace("T", " ")[:16])}</b></p>
</div>"""
        return out

    if bad:
        body += '<div class="sect"><h2>Needs attention</h2><span class="tag">not swept on schedule</span></div>'
        body += '<div class="cards2">' + cards(bad) + "</div>"
    if good:
        body += '<div class="sect"><h2>Watching</h2><span class="tag">on schedule</span></div>'
        body += '<div class="cards2">' + cards(good) + "</div>"
    if not rows:
        body += '<p class="empty">No watches yet. Send a request and we add the first one.</p>'
    return page("Watches", body, u)


def view_requests(con, u, msg=""):
    cid = cid_of(u)
    rows = con.execute("SELECT * FROM requests WHERE client_id = ? ORDER BY asked_at DESC", (cid,)).fetchall()
    open_statuses = ("new", "quoted", "accepted")
    open_rows = [r for r in rows if r["status"] in open_statuses]
    done_rows = [r for r in rows if r["status"] not in open_statuses]
    body = f"""<section class="hero"><div><p class="eyebrow">requests</p><h1>Ask for something</h1>
<p class="sub">{len(open_rows)} open, {len(done_rows)} done. Every special request is classified and quoted
before any work starts.</p></div></section>"""
    if msg:
        body += f'<p class="ok">{esc(msg)}</p>'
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
<textarea name=body rows=4 required placeholder="Watch this page and tell me when the deadline changes"></textarea>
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
<p class=mut>Returns the newest 200 events as JSON, including the lines we held back.</p>"""
    return page("Your data", body, u)


def view_admin_client(con, u, cid, msg=""):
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
<p class="sub">{esc(c["contact"])} · ${c["monthly_usd"]:.0f}/mo · quiet {esc(c["quiet_from"])}–{esc(c["quiet_to"])}</p>
</div><div class="badges"><span class="pill">{esc(c["status"])}</span>
<a class="chip" href="/admin/view?client={cid}">see their page</a></div></section>"""
    if msg:
        body += f'<p class="ok">{esc(msg)}</p>'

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
                 f'<td><a href="{esc(r["url"])}" rel="noopener">{esc(r["url"][:52])}</a></td>'
                 f'<td>{r["interval_min"]}m</td>'
                 f'<td><code>{esc((r["keep_rule"] or ".")[:28])}</code></td>'
                 f'<td><code>{esc((r["drop_rule"] or "—")[:24])}</code></td>'
                 f'<td>{esc(last or "never")} {stale}</td></tr>')
    body += ('<table><thead><tr><th>Watch</th><th>Page</th><th>Every</th><th>Keep</th><th>Drop</th>'
             '<th>Last swept</th></tr></thead><tbody>' + rows + "</tbody></table>") if rows else (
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
    body += '<ul class="feed">' + "".join(feed_item(r) for r in ev) + "</ul>" if ev else '<p class="empty">Nothing yet.</p>'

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
    body += f"<h2>Request queue ({len(reqs)})</h2>"
    body += rows_to_html(reqs, [
        ("when", "Asked", lambda r: esc(r["asked_at"][:10])),
        ("who", "Client", lambda r: esc(r["slug"])),
        ("body", "Request", lambda r: esc(r["body"][:90])),
        ("level", "Level", lambda r: esc(r["level"] or "—")),
        ("status", "Status", lambda r: esc(r["status"])),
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
        if path == "/theme.css" or path.startswith("/assets/") or path.startswith("/fonts/"):
            return self.static(path)
        con = db()
        try:
            if path == "/health":
                return self.send(200, view_health(con), "text/plain; charset=utf-8")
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
            u = current_user(self)
            if path == "/login":
                return self.send(200, view_login())
            if u is None:
                return self.redirect("/login")
            if path == "/":
                return self.send(200, view_dashboard(con, u))
            if path == "/events":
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
            if path == "/admin":
                if not u["is_operator"]:
                    return self.send(403, page("Forbidden", "<h1>Not yours</h1>", u))
                return self.send(200, view_admin(con, u))
            return self.send(404, page("Not found", "<h1>Not found</h1>", u))
        finally:
            con.close()

    def _post(self):
        path = urllib.parse.urlsplit(self.path).path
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
            if u["view_as"] and path != "/logout":
                return self.send(403, page("Read only", "<h1>You are looking as a client.</h1>"
                                           "<p class=mut>Go back to all clients to make changes.</p>", u))
            if path == "/requests" and u["client_id"]:
                body = (f.get("body") or "").strip()
                if len(body) < 10:
                    return self.send(400, page("Request too short", "<h1>Tell us a bit more.</h1>", u))
                con.execute("""INSERT INTO requests (client_id, asked_at, asked_by, body)
                               VALUES (?,?,?,?)""", (u["client_id"], now(), u["username"], body[:4000]))
                con.commit()
                return self.send(200, view_requests(con, u, "Request received. We classify it before starting."))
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
            if path in ("/admin/watch", "/admin/note") and u["is_operator"]:
                cid = int(f.get("client") or 0)
                if not con.execute("SELECT 1 FROM clients WHERE id = ?", (cid,)).fetchone():
                    return self.send(404, page("Not found", "<h1>No such client</h1>", u))
                if path == "/admin/note":
                    text = (f.get("body") or "").strip()
                    if len(text) < 4:
                        return self.send(400, page("Too short", "<h1>Say a little more.</h1>", u))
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
                problems = []
                if not re.match(r"^[a-z0-9][a-z0-9-]{1,40}$", sid):
                    problems.append("id must be lowercase letters, digits and dashes")
                if not url.startswith("https://") and not url.startswith("http://127.0.0.1"):
                    problems.append("page must be an https URL")
                for label, rule in (("keep", keep), ("drop", drop)):
                    if rule:
                        try:
                            re.compile(rule)
                        except re.error as e:
                            problems.append(f"{label} rule is not a valid regex: {e}")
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
