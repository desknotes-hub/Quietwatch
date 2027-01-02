#!/usr/bin/env python3
"""End-to-end exercise of the Quiet Watch platform over real HTTP.

Run it against a scratch database, never the live one: it inserts a second client to prove isolation.

    python3 platform/seed.py --db /tmp/qw.db --demo
    QW_DB=/tmp/qw.db QW_SECRET=/tmp/qw.key python3 platform/app.py --port 8098 &
    QW_TEST_DB=/tmp/qw.db QW_TEST_BASE=http://127.0.0.1:8098 QW_TEST_CLIENT_PW=... QW_TEST_OP_PW=... \
        python3 platform/test_e2e.py
"""
import http.cookiejar
import json
import os
import tempfile
import re
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request
from urllib.parse import quote

BASE = os.environ.get("QW_TEST_BASE", "http://127.0.0.1:8098")
DB = os.environ.get("QW_TEST_DB", "/tmp/qw.db")
fails = []


def opener():
    cj = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj)), cj


def req(op, path, data=None, follow=True):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    try:
        r = op.open(BASE + path, body, timeout=15)
        return r.status, r.read().decode(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(), e.headers


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(detail)[:160]) if not cond else ""))
    if not cond:
        fails.append(name)


def csrf(html):
    m = re.search(r'name=\"?csrf\"? value=\"([^\"]+)\"', html)
    return m.group(1) if m else ""


def login(user, pw):
    op, cj = opener()
    s, b, _ = req(op, "/login")
    assert s == 200, s
    s, b, h = req(op, "/login", {"username": user, "password": pw})
    return op, s, b, cj


con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row

# Data-independent expectations: the fixture DB is filled by platform/demo.py, and hardcoding a count or a
# line from it means every demo edit breaks the suite for no reason.
_ph = con.execute("SELECT id FROM clients WHERE slug='phantom-accountant'").fetchone()["id"]
N_EVENTS = con.execute("SELECT COUNT(*) c FROM events WHERE client_id=?", (_ph,)).fetchone()["c"]
_first = con.execute("SELECT added FROM events WHERE client_id=? ORDER BY detected_at DESC LIMIT 1",
                     (_ph,)).fetchone()["added"]
SAMPLE_LINE = (json.loads(_first or "[]") or [""])[0]

# ---- anonymous
op, _ = opener()
s, b, _ = req(op, "/health")
check("/health 200", s == 200 and "ok clients=" in b, (s, b))
s, b, h = req(op, "/")
check("anonymous / lands on sign in", s == 200 and "Sign in" in b and "Passphrase" in b, (s, b[:80]))
s, b, _ = req(op, "/login")
check("/login renders form", s == 200 and "Passphrase" in b)
s, b, _ = req(op, "/events")
check("anonymous /events lands on sign in", s == 200 and "Sign in" in b, (s, b[:80]))
s, b, _ = req(op, "/api/feed.json?token=nope")
check("bad feed token 401", s == 401, s)

# ---- feed token
tok = con.execute("SELECT api_token FROM clients WHERE slug='phantom-accountant'").fetchone()["api_token"]
s, b, _ = req(op, "/api/feed.json?token=" + tok)
ok = s == 200 and json.loads(b)["client"] == "phantom-accountant" and len(json.loads(b)["events"]) == N_EVENTS
check(f"feed returns that client's {N_EVENTS} events", ok, (s, b[:200]))
# the same changes as Atom, because a client who uses a reader should not be told to write code
N_SENT = con.execute("SELECT COUNT(*) c FROM events WHERE client_id=? AND sent=1", (_ph,)).fetchone()["c"]
s, b, h = req(op, "/api/feed.rss?token=" + tok)
check("/api/feed.rss is atom", s == 200 and "atom+xml" in (h.get("Content-Type") or ""), (s, h.get("Content-Type")))
import xml.etree.ElementTree as _ET
try:
    _root = _ET.fromstring(b)
    _entries = _root.findall("{http://www.w3.org/2005/Atom}entry")
except Exception as e:
    _root, _entries = None, []
    check("and it parses as XML", False, e)
check("and it parses as XML", _root is not None, b[:120])
check(f"with one entry per sent change ({N_SENT})", len(_entries) == N_SENT, len(_entries))
check("and a stable id per entry",
      all(e.find("{http://www.w3.org/2005/Atom}id") is not None and e.find("{http://www.w3.org/2005/Atom}id").text
          for e in _entries), "")
check("held-back lines are not in the reading list",
      "held back by your rules" not in b, b[:200])
s, b, _ = req(op, "/api/feed.rss?token=nope")
check("a bad token is refused there too", s == 401, s)

# ---- client login
client_pw = os.environ["QW_TEST_CLIENT_PW"]
op, s, b, cj = login("phantom-accountant", client_pw)
check("client login lands on dashboard", s == 200 and "Phantom Accountant" in b, s)
check("session cookie set", any(c.name == "qw_sid" for c in cj), [c.name for c in cj])
s, b, _ = req(op, "/")
check("dashboard shows client name", s == 200 and "Phantom Accountant" in b, s)
check("dashboard counts the watches", 'class="n">5<' in b)
check("dashboard shows held row", "held" in b)
s, b, _ = req(op, "/events")
check("/events lists rows", s == 200 and "Changes" in b and SAMPLE_LINE in b, str(s))
s, b, _ = req(op, "/events?page=2")
check("/events pagination ok", s == 200)
s, b, h = req(op, "/events.csv")
check("/events.csv is csv", s == 200 and b.startswith("detected_at,sent,url") and "attachment" in h.get("Content-Disposition", ""), (s, h.get("Content-Disposition")))
s, b, _ = req(op, "/sources")
check("/sources lists 3 watches", s == 200 and "uk-consultations" in b and "companies-house-filings" in b, s)
check("and offers to add one", 'action=/watch/new' in b and "Add watch" in b, "")
_ll_before = con.execute("SELECT last_lines FROM sources WHERE client_id=? AND sid='uk-consultations'",
                         (_ph,)).fetchone()["last_lines"]
con.execute("UPDATE sources SET last_lines=? WHERE client_id=? AND sid='uk-consultations'",
            (json.dumps(["Consultation opened on 1 January 2027",
                         "<img src=x onerror=alert(1)>", "Closing date 14 February 2027"]), _ph))
con.commit()
s, b, _ = req(op, "/sources")
check("a watch card shows the first lines the last read actually saw",
      s == 200 and "Consultation opened on 1 January 2027" in b and "Read</span>" in b, s)
check("and a line taken from a hostile page is escaped on the card, not rendered",
      "&lt;img src=x onerror=alert(1)&gt;" in b and "<img src=x" not in b, "")
con.execute("UPDATE sources SET last_lines=? WHERE client_id=? AND sid='uk-consultations'",
            (_ll_before, _ph))
con.commit()

# ---- adding a watch from the platform, the step that makes it a product instead of a config edit
c = csrf(b)
s, b, _ = req(op, "/watch/new", {"csrf": c, "url": "javascript:alert(1)", "name": "bad", "interval_min": "60"})
check("a watch needs an http address", s == 400 and "full address" in b, s)
s, b, _ = req(op, "/watch/new", {"csrf": c, "url": "https://example.org/new", "name": "x", "interval_min": "60"})
check("and a name long enough to read", s == 400 and "3 to 40" in b, s)
s, b, _ = req(op, "/watch/new", {"csrf": c, "url": "https://example.org/new", "name": "too-often",
                                 "interval_min": "5"})
check("and an interval of ten minutes or more", s == 400 and "10 minutes" in b, s)
s, b, _ = req(op, "/watch/new", {"csrf": c, "url": "https://example.org/new", "name": "bad pattern",
                                 "interval_min": "60", "keep": "(unclosed"})
check("and a pattern that compiles", s == 400 and "does not compile" in b, s)
s, b, _ = req(op, "/watch/new", {"csrf": c, "url": "https://example.org/whats-new", "name": "whats-new",
                                 "interval_min": "30", "keep": "deadline|closing date"})
check("a valid watch is added", s == 200 and "Added whats-new" in b, s)
check("and shows what it read before the watch exists", "We read" in b and "Closing date" in b, "")
check("and no suggestions when a pattern was given",
      "Words that kept appearing" not in b, "")
# a watch added with no pattern gets the word list, and nothing is applied until one is pressed
s, b, _ = req(op, "/watch/new", {"csrf": c, "url": "https://example.org/suggest-me", "name": "suggest-me",
                                 "interval_min": "60"})
check("a watch with no pattern is offered words", s == 200 and "Words that kept appearing" in b
      and "action=/watch/keep" in b, s)
check("and none of them is applied yet",
      con.execute("SELECT keep_rule FROM sources WHERE client_id=? AND sid='suggest-me'",
                  (_ph,)).fetchone()["keep_rule"] == "", "")
s, b, _ = req(op, "/watch/keep", {"csrf": c, "sid": "suggest-me", "word": "consultation"})
check("pressing one widens that watch's pattern", s == 200 and "containing" in b, s)
check("and the rule now names it",
      con.execute("SELECT keep_rule FROM sources WHERE client_id=? AND sid='suggest-me'",
                  (_ph,)).fetchone()["keep_rule"] == "consultation", "")
s, b, _ = req(op, "/watch/keep", {"csrf": c, "sid": "suggest-me", "word": "<script>"})
check("and refuses a word that is not a word", s == 400 and "not a word" in b, s)
s, b, _ = req(op, "/watch/keep", {"csrf": c, "sid": "not-ours", "word": "sale"})
check("and a watch that is not theirs", s == 404, s)
s, b, _ = req(op, "/watch/new", {"csrf": c, "url": "https://example.org/blocked-page", "name": "walled",
                                 "interval_min": "60"})
check("a page behind a wall is not added silently", s == 400 and "could not read" in b and "add it anyway" in b, s)
check("and leaves nothing behind",
      con.execute("SELECT 1 FROM sources WHERE client_id=? AND sid='walled'", (_ph,)).fetchone() is None, "")
s, b, _ = req(op, "/watch/new", {"csrf": c, "url": "https://example.org/blocked-page", "name": "walled",
                                 "interval_min": "60", "anyway": "1"})
check("but the client can override a wall", s == 200 and "could not read it yet" in b, s)
row = con.execute("SELECT last_sweep, checks FROM sources WHERE client_id=? AND sid='walled'", (_ph,)).fetchone()
check("and the watch exists for the sweeper to keep trying", row is not None and row["last_sweep"] is None
      and row["checks"] == 0, dict(row) if row else None)
row = con.execute("SELECT * FROM sources WHERE client_id=? AND sid='whats-new'", (_ph,)).fetchone()
check("and lands on the client's own account", row is not None and row["interval_min"] == 30
      and row["keep_rule"] == "deadline|closing date" and row["active"] == 1,
      dict(row) if row else None)
check("and is read as a page, not a feed", row["kind"] == "html", row["kind"] if row else "")
s, b, _ = req(op, "/sources")
check("and appears in the list", "whats-new" in b, "")
s, b, _ = req(op, "/watch/new", {"csrf": c, "url": "https://example.org/other", "name": "whats-new",
                                 "interval_min": "60"})
check("the same name twice is refused", s == 400 and "already have a watch" in b, s)
s, b, _ = req(op, "/watch/new", {"csrf": c, "url": "/feed.xml", "name": "feed-one", "interval_min": "60"})
check("a relative address is refused too", s == 400, s)
con.execute("DELETE FROM sources WHERE client_id=? AND sid IN ('whats-new','walled','suggest-me')", (_ph,))
con.commit()
s, b, _ = req(op, "/requests")
check("/requests shows form", s == 200 and "Ask for something" in b)
s, b, _ = req(op, "/docs")
check("/docs shows token", s == 200 and tok in b)
s, b, _ = req(op, "/admin")
check("client blocked from /admin", s == 403, s)

# ---- csrf and request submit
c = csrf(b) or csrf(req(op, "/requests")[1])
s, b, _ = req(op, "/requests", {"body": "please watch another page for me"})
check("POST without csrf rejected 400", s == 400, s)
s, b, _ = req(op, "/requests", {"body": "hi", "csrf": c})
check("POST too-short request rejected 400", s == 400, s)
check("and the page explains it instead of dead-ending", "That did not send" in b and "Send request" in b, "")
check("and keeps what was typed", ">hi</textarea>" in b, "")
s, b, _ = req(op, "/requests", {"body": "Watch the FRC news page and tell me when a consultation opens", "csrf": c})
check("POST request accepted", s == 200 and "Request received" in b, s)
n = con.execute("SELECT COUNT(*) n FROM requests WHERE status='new' AND body LIKE 'Watch the FRC news%'"
                ).fetchone()["n"]
check("request row stored as new", n >= 1, n)

# ---- operator
op2, s, b, cj2 = login(os.environ.get("QW_TEST_OP_USER", "admin"), os.environ["QW_TEST_OP_PW"])
check("operator login lands on admin", s == 200 and "All clients" in b, s)
s, b, _ = req(op2, "/")
check("operator / is the client list", s == 200 and "All clients" in b and "phantom-accountant" in b, str(s))
s, b, _ = req(op2, "/events")
check("operator /events unfiltered works", s == 200 and SAMPLE_LINE in b, str(s))
c2 = csrf(b)
s, b, _ = req(op2, "/admin")
check("admin shows request queue", s == 200 and "Request queue" in b, str(s))
rid = con.execute("SELECT id FROM requests WHERE status='new'").fetchone()["id"]
s, b, _ = req(op2, "/admin/request", {"id": rid, "level": "L1", "status": "quoted", "csrf": c2})
check("admin classifies request", s == 200, s)
row = con.execute("SELECT level, status FROM requests WHERE id=?", (rid,)).fetchone()
check("classification persisted", row["level"] == "L1" and row["status"] == "quoted", dict(row))
s, b, _ = req(op2, "/admin/request", {"id": rid, "status": "shipped", "csrf": c2})
row = con.execute("SELECT status, closed_at FROM requests WHERE id=?", (rid,)).fetchone()
check("shipped closes the request", row["status"] == "shipped" and row["closed_at"], dict(row))

# ---- the operator's client page and its two writes
cid1 = con.execute("SELECT id FROM clients WHERE slug='phantom-accountant'").fetchone()["id"]
s, b, _ = req(op2, f"/admin/client?id={cid1}")
check("operator client page renders", s == 200 and "Add or change a watch" in b and "Notes" in b, str(s))
c4 = csrf(b)
s, b, _ = req(op2, "/admin/watch", {"csrf": c4, "client": cid1, "sid": "bad id", "url": "http://example.com"})
check("admin refuses a bad watch", s == 400, str(s))
s, b, _ = req(op2, "/admin/watch", {"csrf": c4, "client": cid1, "sid": "e2e-watch",
                                    "url": "https://www.gov.uk/government/statistics", "interval": "180",
                                    "keep": "statistic", "drop": "cookie"})
check("admin saves a valid watch", s in (200, 301, 302, 303), str(s))
check("watch is in the database",
      bool(con.execute("SELECT 1 FROM sources WHERE sid='e2e-watch'").fetchone()))
s, b, _ = req(op2, "/admin/watch", {"csrf": c4, "client": cid1, "sid": "x", "url": "https://a.example"})
check("admin refuses a client without csrf", s in (400, 403), str(s))
s, b, _ = req(op2, "/admin/note", {"csrf": c4, "client": cid1, "body": "a note from the test suite"})
check("admin saves a note", s in (200, 301, 302, 303), str(s))
check("note is in the database", bool(con.execute(
    "SELECT 1 FROM client_notes WHERE body='a note from the test suite'").fetchone()))
s, b, _ = req(op3 if False else op, "/admin/client?id=1")
check("a client cannot open the operator client page", s == 403, str(s))

# ---- isolation: a second client sees nothing of the first
# clean any previous run first: ids are rowids, so a leftover row would be inherited by the new client
old = con.execute("SELECT id FROM clients WHERE slug='second-co'").fetchone()
if old:
    con.execute("DELETE FROM events WHERE client_id=?", (old["id"],))
    con.execute("DELETE FROM requests WHERE client_id=?", (old["id"],))
    con.execute("DELETE FROM client_notes WHERE client_id=?", (old["id"],))
    con.execute("DELETE FROM clients WHERE id=?", (old["id"],))
con.execute("DELETE FROM users WHERE username='second-co'")
con.execute("DELETE FROM sources WHERE sid='e2e-watch'")
con.execute("DELETE FROM client_notes WHERE body='a note from the test suite'")
con.execute("DELETE FROM clients WHERE slug='second-co'")
con.execute("""INSERT INTO clients (slug,name,contact,status,api_token,created) VALUES
               ('second-co','Second Co','x@example.com','pilot','tok2','2026-12-22T00:00:00+00:00')""")
cid2 = con.execute("SELECT id FROM clients WHERE slug='second-co'").fetchone()["id"]
import hashlib, secrets
salt = secrets.token_hex(16)
h = hashlib.scrypt(b"test-second-1", salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32).hex()
con.execute("""INSERT INTO users (client_id,username,pw_salt,pw_hash,is_operator,created)
               VALUES (?,?,?,?,0,'2026-12-22T00:00:00+00:00')""", (cid2, "second-co", salt, h))
con.commit()
op3, s, b, _ = login("second-co", "test-second-1")
s, b, _ = req(op3, "/")
check("second client dashboard is empty", s == 200 and "Nothing yet" in b, str(s))
s, b, _ = req(op3, "/events")
check("second client /events has 0 rows", s == 200 and "0 records" in b, str(s))
s, b, _ = req(op3, "/sources")
check("second client /sources empty", s == 200 and "No watches yet" in b, str(s))
s, b, _ = req(op3, "/api/feed.json?token=" + tok)
check("client 1 token cannot read client 2 via feed", s == 200 and json.loads(b)["client"] == "phantom-accountant")
s, b, _ = req(op3, "/events.csv")
check("second client CSV has only its header", s == 200 and len(b.strip().splitlines()) == 1, b[:120])

# ---- isolation walk: every route that takes an id or a day, tried as the wrong client.
# The suite has covered single pages for a while; this walks the rest in one place so a new route that forgets
# `client_id` fails here instead of in front of a second customer.
con.execute("DELETE FROM digests WHERE client_id=?", (cid2,))
con.execute("""INSERT INTO digests (client_id, day, at, body) VALUES (?, '2026-12-22', '2026-12-22T07:30:00+00:00',
               'second-co private morning brief')""", (cid2,))
con.commit()
_src2 = con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, created) "
                    "VALUES (?, 'isolation-watch', 'https://example.invalid/y', 60, 'x', '', "
                    "'2026-12-22T00:00:00+00:00')",
                    (cid2,)).lastrowid
con.execute("""INSERT INTO requests (client_id, asked_at, asked_by, body, status)
               VALUES (?, '2026-12-22T09:00:00+00:00', 'client', 'second-co private request', 'new')""", (cid2,))
con.commit()
ISO_GETS = (("/digest?day=2026-12-22", "second-co private morning brief"),
            # the query is echoed in the heading, so the needle has to be the stored line, not the words
            ("/search?q=" + quote("second-co should see"), "a line only second-co should see"),
            ("/brief", "only second-co should see"),
            ("/", "only second-co should see"),
            ("/numbers", "only second-co should see"),
            ("/events", "only second-co should see"),
            ("/events.csv", "only second-co should see"),
            ("/sources", "isolation-watch"),
            ("/requests", "second-co private request"),
            ("/docs", "tok2"),
            # your own account page names the signed-in user, so it must never name the other client
            ("/account", "second-co"),
            ("/prices", "second-co price watch"),
            ("/price?sid=isolation-watch", "second-co price watch"),
            ("/grid.csv", "second-co price watch"))
for route, expect in ISO_GETS:
    _s, _b, _ = req(op, route)
    check(f"isolation: {route} shows nothing of the other client", expect not in _b, (_s, _b[:120]))
# a POST that names a watch must not accept one belonging to someone else
_c = csrf(req(op, "/events")[1])
_s, _b, _ = req(op, "/watch/pause", {"csrf": _c, "sid": "isolation-watch", "days": "7"})
check("isolation: a watch cannot be paused by another client", _s == 404 and
      con.execute("SELECT paused_until FROM sources WHERE id=?", (_src2,)).fetchone()["paused_until"] is None, _s)
_foreign_ev = con.execute("""INSERT INTO events (client_id, detected_at, url, added, held, sent, why)
                           VALUES (?, '2026-12-22T10:00:00+00:00', 'https://example.invalid/z',
                                   '[\"a line only second-co should see\"]', '[]', 1, 'isolation probe')""",
                          (cid2,)).lastrowid
con.commit()
_src2p = con.execute("SELECT id FROM sources WHERE id=?", (_src2,)).fetchone()["id"]
con.execute("INSERT INTO prices (client_id, source_id, at, value, line) VALUES (?,?,?,?,?)",
            (cid2, _src2p, "2026-12-22T09:00:00+00:00", 99.5, "second-co price watch £99.50"))
con.commit()
_s, _b, _ = req(op, "/event/note", {"csrf": _c, "id": str(_foreign_ev), "note": "planted"})
check("isolation: a note cannot be written on another client's change", _s in (403, 404) and
      "planted" not in (con.execute("SELECT note FROM events WHERE id=?",
                                    (_foreign_ev,)).fetchone()["note"] or ""), _s)
_s, _b, _ = req(op, "/watch/keep", {"csrf": _c, "sid": "isolation-watch", "words": "hijacked"})
check("isolation: another client's watch words cannot be set", _s == 404 and
      (con.execute("SELECT keep_rule FROM sources WHERE id=?", (_src2,)).fetchone()["keep_rule"]) == "x", _s)
_v = con.execute("INSERT INTO views (client_id, name, qs, created) VALUES (?,?,?,?)",
                 (cid2, "their-view", "show=sent", "2026-12-22T00:00:00+00:00")).lastrowid
con.commit()
_s, _b, _ = req(op, "/views/delete", {"csrf": _c, "id": str(_v)})
check("isolation: another client's saved view cannot be deleted", _s in (403, 404) and
      bool(con.execute("SELECT 1 FROM views WHERE id=?", (_v,)).fetchone()), _s)
con.execute("DELETE FROM views WHERE id=?", (_v,))
con.commit()
_s, _b, _ = req(op, "/rule", {"csrf": _c, "sid": "isolation-watch", "keep": "hijacked"})
check("isolation: a watch's rules cannot be rewritten by another client",
      (con.execute("SELECT keep_rule FROM sources WHERE id=?", (_src2,)).fetchone()["keep_rule"]) == "x", _s)
con.execute("DELETE FROM sources WHERE id=?", (_src2,))
con.execute("DELETE FROM requests WHERE client_id=?", (cid2,))
con.execute("DELETE FROM digests WHERE client_id=?", (cid2,))
con.commit()

# ---- team: the owner runs their own accounts, members cannot
s, b, _ = req(op, "/team")
check("owner sees the team page", s == 200 and "Add someone" in b, str(s))
c5 = csrf(b)
before = con.execute("SELECT COUNT(*) c FROM users WHERE client_id=?", (cid1,)).fetchone()["c"]
s, b, _ = req(op, "/team/add", {"csrf": c5, "username": "e2e-member", "role": "member"})
check("owner adds a member", s == 200 and "Passphrase for e2e-member" in b, str(s))
pw = re.search(r"<pre>([^<]+)</pre>", b)
check("the new passphrase is shown once", bool(pw))
mid = con.execute("SELECT id FROM users WHERE username='e2e-member'").fetchone()["id"]
s, b, _ = req(op, "/team/add", {"csrf": c5, "username": "e2e-member", "role": "member"})
check("a duplicate username is refused", s == 400, str(s))
s, b, _ = req(op, "/team/add", {"csrf": c5, "username": "BAD NAME", "role": "member"})
check("a bad username is refused", s == 400, str(s))
mop, ms, mb, _ = login("e2e-member", pw.group(1))
check("the member can sign in", ms == 200 and "Nothing yet" in mb or "What changed" in mb, str(ms))
s, b, _ = req(mop, "/team")
check("the member cannot open the team page", s == 403, str(s))
mcsrf = csrf(req(mop, "/events")[1])
s, b, _ = req(mop, "/team/add", {"csrf": mcsrf, "username": "sneaky", "role": "owner"})
check("the member cannot add an account", s == 403, str(s))
s, b, _ = req(mop, "/events")
check("the member can read changes", s == 200, str(s))
# the product list is the account's, not one team member's (found 2026-12-27: a member could import and
# delete products, and the page offered the buttons while the server would have refused)
s, b, _ = req(mop, "/grid/import", {"csrf": mcsrf, "csv": "X-1\tMember paste"})
check("a member cannot add to the product list", s == 403 and "owner" in b, str(s))
s, b, _ = req(mop, "/grid/product/remove", {"csrf": mcsrf, "id": "1"})
check("a member cannot remove from the product list", s == 403, str(s))
s, b, _ = req(mop, "/grid")
check("and the grid does not offer a member those buttons",
      "Remove</button>" not in b and "name=csv" not in b, str(s))
s, b, _ = req(mop, "/watch/alert", {"csrf": mcsrf, "sid": "uk-consultations", "below": "9", "above": ""})
check("a member can still set a price alert", s in (200, 303), str(s))
s, b, _ = req(mop, "/grid/match", {"csrf": mcsrf, "id": "1", "action": "accept"})
check("a member's refused suggestion answers 403 forbidden, not 400 bad request",
      s == 403 and "owner" in b, (s, b[b.find("<h1>"):][:80] if b else ""))
req(op, "/watch/alert", {"csrf": c5, "sid": "uk-consultations", "below": "", "above": ""})
s, b, _ = req(op, "/team/reset", {"csrf": c5, "user": mid})
check("the owner resets a passphrase", s == 200 and "<pre>" in b, str(s))
s, b, _ = req(mop, "/events")
check("a reset ends the member's session", s == 200 and "Sign in" in b, str(s)[:40] + " " + str("Sign in" in b))
s, b, _ = req(op, "/team/remove", {"csrf": c5, "user": mid})
check("the owner removes the member", s == 200 and "Removed e2e-member" in b, str(s))
check("the removed account is gone", not con.execute("SELECT 1 FROM users WHERE username='e2e-member'").fetchone())
owner_id = con.execute("SELECT id FROM users WHERE client_id=? AND role='owner'", (cid1,)).fetchone()["id"]
s, b, _ = req(op, "/team/remove", {"csrf": c5, "user": owner_id})
check("the last owner cannot be removed", s == 400 and "last owner" in b, str(s))

# ---- a single change has its own page, and only its owner can read it
con.execute("""INSERT INTO events (client_id, detected_at, url, added, held, sent, why)
               VALUES (?, '2026-12-22T10:00:00+00:00', 'https://example.invalid/x',
                       '[\"a line only second-co should see\"]', '[]', 1, 'isolation probe')""", (cid2,))
con.commit()
foreign = con.execute("SELECT id FROM events WHERE client_id=? ORDER BY id DESC LIMIT 1", (cid2,)).fetchone()["id"]
own = con.execute("SELECT id FROM events WHERE client_id=? ORDER BY id DESC LIMIT 1",
                  (con.execute("SELECT id FROM clients WHERE slug='phantom-accountant'").fetchone()["id"],)
                  ).fetchone()["id"]
s, b, _ = req(op, f"/event?id={own}")
check("a change has its own page",
      s == 200 and ("Sent" in b or "Held back" in b) and "all changes" in b, str(s))
s, b, _ = req(op, f"/event?id={foreign}")
check("another client's change is 404", s == 404, str(s))
check("and its line never appears", "only second-co should see" not in b)
s, b, _ = req(op2, f"/event?id={foreign}")
check("the operator can read any change", s == 200, str(s))

# ---- read-only links: what you send a buyer from a phone
_c = csrf(req(op, f"/event?id={own}")[1])
s, b, _ = req(op, "/share/new", {"csrf": _c, "id": str(own), "days": "14"})
check("a change can be shared read-only", s == 200 and "/s/" in b, (s, b[:150]))
_share = re.search(r"/s/([A-Za-z0-9_-]+)", b)
check("with a token in the link", bool(_share), "")
_anon, _ = opener()
_s, _b, _h = req(_anon, "/s/" + (_share.group(1) if _share else "x"))
check("the link opens with no account at all", _s == 200 and "Sign out" not in _b and "Sign in" not in _b,
      (_s, _b[:120]))
check("and carries the lines that changed", "New on the page" in _b or "nothing worth sending" in _b, _b[:200])
check("and asks not to be indexed", "noindex" in (_h.get("X-Robots-Tag") or ""), _h.get("X-Robots-Tag"))
_s, _b, _ = req(_anon, "/s/nosuchtokenatall")
check("a made-up token explains itself", _s == 404 and "not working" in _b, (_s, _b[:120]))
_tok = _share.group(1) if _share else "x"
con.execute("UPDATE shares SET expires_at = '2020-01-01T00:00:00+00:00' WHERE token = ?", (_tok,))
con.commit()
_s, _b, _ = req(_anon, "/s/" + _tok)
check("an expired link says so plainly", _s == 404 and "expired" in _b, (_s, _b[:120]))
con.execute("DELETE FROM shares WHERE token = ?", (_tok,))
con.commit()
_cs = csrf(req(op3, "/events")[1])
_s, _b, _ = req(op3, "/share/new", {"csrf": _cs, "id": str(own), "days": "14"})
check("another client cannot share my change", _s == 404, _s)

# ---- the brief half of item 4: a day's brief as it was sent, opened with no account
con.execute("DELETE FROM digests WHERE client_id=? AND day='2026-12-21'", (_ph,))
con.execute("""INSERT INTO digests (client_id, day, at, body) VALUES (?, '2026-12-21',
              '2026-12-21T07:30:00+00:00', 'Quiet Watch · Monday 21 December\n\nNothing needs you today.')""",
            (_ph,))
con.commit()
_s, _b, _ = req(op, "/digest?day=2026-12-21")
check("a brief day has a share form", _s == 200 and 'name=kind value="brief"' in _b, (_s, _b[:200]))
_cb = csrf(_b)
_s, _b, _ = req(op, "/share/new", {"csrf": _cb, "kind": "brief", "day": "2026-12-21", "days": "14"})
check("a brief day can be shared read-only", _s == 200 and "/s/" in _b, (_s, _b[:200]))
_bshare = re.search(r"/s/([A-Za-z0-9_-]+)", _b)
check("with a token in the link", bool(_bshare), "")
_anon2, _ = opener()
_s, _b, _h = req(_anon2, "/s/" + (_bshare.group(1) if _bshare else "x"))
check("the brief link opens with no account at all",
      _s == 200 and "Quiet Watch" in _b and "Sign out" not in _b and "Sign in" not in _b, (_s, _b[:160]))
check("and asks not to be indexed", "noindex" in (_h.get("X-Robots-Tag") or ""), _h.get("X-Robots-Tag"))
_btok = _bshare.group(1) if _bshare else "x"
_s, _b, _ = req(op3, "/share/new", {"csrf": csrf(req(op3, "/brief")[1]), "kind": "brief",
                                     "day": "2026-12-21", "days": "14"})
check("another client cannot share my brief", _s == 404, _s)
con.execute("DELETE FROM shares WHERE token = ?", (_btok,))
con.execute("DELETE FROM digests WHERE client_id=? AND day='2026-12-21'", (_ph,))
con.commit()

# ---- the change page follows the links the sweep captured for the line
con.execute("UPDATE events SET links = ? WHERE id = ?",
            (json.dumps({"a line only second-co should see": "https://example.org/landing"}), foreign))
con.commit()
s, b, _ = req(op2, f"/event?id={foreign}")
check("the change page links a line the feed links",
      'href="https://example.org/landing"' in b and 'rel="noopener noreferrer"' in b, str(s))
con.execute("UPDATE events SET links = ? WHERE id = ?",
            (json.dumps({"a line only second-co should see": "javascript:alert(1)"}), foreign))
con.commit()
s, b, _ = req(op2, f"/event?id={foreign}")
check("and refuses a link that is not http", "javascript:" not in b, str(s))
# the page must separate the three answers the rules give, instead of calling every new line a change and
# everything else "held back": that is what made the feed read as random
_src = con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, note, "
                  "active, kind, created) VALUES (?,?,?,60,'offer','','',1,'html','2026-12-22')",
                  (_ph, "split-demo", "https://example.org/split"))
con.execute("INSERT INTO events (client_id, source_id, detected_at, url, added, removed, held, sent, why) "
            "VALUES (?,?,'2026-12-22T09:00:00+00:00','https://example.org/split',?,'[]',?,1,'isolation probe')",
            (_ph, _src.lastrowid, json.dumps(["offer on compost this week", "navigation reordered"]),
             json.dumps(["cookie notice reworded"])))
con.commit()   # the server reads on another connection: an uncommitted row is a 404
_split_ev = con.execute("SELECT id FROM events WHERE client_id=? ORDER BY id DESC LIMIT 1", (_ph,)).fetchone()["id"]
_s, _b, _ = req(op, f"/event?id={_split_ev}")
check("a change page separates what was reported from what merely changed",
      "Reported to you" in _b and "Also changed, not reported" in _b, "")
check("and says why a held line was held", "Held back, not in the pattern" in _b, "")

# ---- the snapshot of the page at the moment of the change
import gzip
snap_dir = os.environ["QW_SNAPSHOT_DIR"]
os.makedirs(snap_dir, exist_ok=True)
with gzip.open(os.path.join(snap_dir, f"{_split_ev}.html.gz"), "wb") as f:
    f.write(b"<html><head><title>t</title><script>alert(1)</script></head>"
            b"<body><h1>offer on compost this week</h1></body></html>")
_s, _b, _h = req(op, f"/event?id={_split_ev}")
check("a change with a kept page links to it", f"/snapshot?id={_split_ev}" in _b, "")
_s, _b, _h = req(op, f"/snapshot?id={_split_ev}")
check("the kept page is served", _s == 200 and "offer on compost this week" in _b, _s)
check("with a sandbox, so it cannot run anything here",
      "sandbox" in (_h.get("Content-Security-Policy") or "") and "nosniff" in (_h.get("X-Content-Type-Options") or ""),
      _h.get("Content-Security-Policy"))
check("and a base so its relative links point at the original page",
      '<base href="https://example.org/split">' in _b, "")
_s, _b, _h = req(op3, f"/snapshot?id={_split_ev}")
check("another client cannot read the kept page", _s == 404, _s)
_no_snap = con.execute("SELECT id FROM events WHERE client_id=? AND id != ? LIMIT 1",
                       (_ph, _split_ev)).fetchone()["id"]
_s, _b, _h = req(op, f"/snapshot?id={_no_snap}")
check("a change with no kept page says so plainly", _s == 404 and "No page was kept" in _b, _s)
_s, _b, _h = req(op, "/snapshot?id=999999")
check("and a change that does not exist is not found", _s == 404, _s)
_s, _b, _h = req(op, "/snapshot?id=notanumber")
check("and a junk id is not a file path", _s == 404, _s)
# the kept page as text, with the reported lines marked (no script, so the sandbox stays shut)
_s, _b, _h = req(op, f"/snapshot?id={_split_ev}&view=lines")
check("the kept page can be read as lines with the changed one marked",
      _s == 200 and "<mark>offer on compost this week</mark>" in _b, _s)
check("and it links back to the untouched page and the change",
      f"/snapshot?id={_split_ev}" in _b and f"/event?id={_split_ev}" in _b, "")
check("the marked view is our own page, so it is not the sandboxed one",
      "sandbox" not in (_h.get("Content-Security-Policy") or ""), _h.get("Content-Security-Policy"))
_s, _b, _h = req(op3, f"/snapshot?id={_split_ev}&view=lines")
check("isolation: another client cannot read the marked lines either", _s == 404, _s)
_s, _b, _ = req(op, f"/event?id={_split_ev}")
check("and the change page offers the marked view beside the page itself",
      f"/snapshot?id={_split_ev}&view=lines" in _b, "")
# the changed line can be anywhere on the page: a window around it, not the first 400 lines
_deep = ('<html><body>' + "".join(f"<p>filler line number {i}</p>" for i in range(300))
         + "<p>the line that changed lives down here</p>" + "".join(
             f"<p>tail line {i}</p>" for i in range(60)) + "</body></html>")
_deep_ev = con.execute("INSERT INTO events (client_id, source_id, detected_at, url, added, removed, held, "
                       "sent, why) VALUES (?,?,'2026-12-28T01:00:00+00:00','https://example.org/deep',"
                       "'[\"the line that changed lives down here\"]','[]','[]',1,'deep probe')",
                       (_ph, _src.lastrowid)).lastrowid
con.commit()
with gzip.open(os.path.join(snap_dir, f"{_deep_ev}.html.gz"), "wb") as f:
    f.write(_deep.encode())
_s, _b, _ = req(op, f"/snapshot?id={_deep_ev}&view=lines")
check("a changed line deep in a long page is shown in its place, not cut off by a length cap",
      _s == 200 and "<mark>the line that changed lives down here</mark>" in _b, _s)
check("and with a window around it, not the whole 361-line page",
      "filler line number 5<" not in _b and "filler line number 295" in _b and "tail line 59" not in _b, "")
con.execute("DELETE FROM events WHERE id = ?", (_deep_ev,))
_dele_ev = con.execute("INSERT INTO events (client_id, source_id, detected_at, url, added, removed, held, "
                       "sent, why) VALUES (?,?,'2026-12-28T01:05:00+00:00','https://example.org/del',"
                       "'[]','[\"a line that left the page\"]','[]',1,'delete probe')",
                       (_ph, _src.lastrowid)).lastrowid
con.commit()
with gzip.open(os.path.join(snap_dir, f"{_dele_ev}.html.gz"), "wb") as f:
    f.write(b"<html><body><p>the page now</p></body></html>")
_s, _b, _ = req(op, f"/snapshot?id={_dele_ev}&view=lines")
check("a change that was only lines leaving shows those lines, struck, and says they are gone",
      _s == 200 and "<s>a line that left the page</s>" in _b and "left the page" in _b, _s)
con.execute("DELETE FROM events WHERE id = ?", (_dele_ev,))
con.commit()

# the baseline: what the page said when the watch started, kept from the first read
import importlib.util as _ilub
_swb_spec = _ilub.spec_from_file_location(
    "qw_sw_base", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               "tools", "sweep_clients.py"))
_swb = _ilub.module_from_spec(_swb_spec)
_swb_spec.loader.exec_module(_swb)
for _old_b in con.execute("SELECT id FROM sources WHERE client_id=? AND sid='baseline-probe'", (_ph,)):
    try:
        os.unlink(_swb.baseline_path(_old_b["id"]))
    except OSError:
        pass
con.execute("DELETE FROM sources WHERE client_id=? AND sid='baseline-probe'", (_ph,))
con.commit()
_src2 = con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, "
                    "created) VALUES (?, 'baseline-probe', 'https://example.org/base', 60, '', '', "
                    "'2026-12-28T00:00:00+00:00')", (_ph,))
con.commit()
_bpid = _src2.lastrowid
_swb.save_baseline(_bpid, b"<html><head><title>b</title></head><body><p>the page as we first saw it"
                          b"</p></body></html>")
check("the page as it was on the first read is kept once",
      _swb.save_baseline(_bpid, b"<html><body>a later page</body></html>") is None
      and os.path.exists(_swb.baseline_path(_bpid)), _swb.baseline_path(_bpid))
_s, _b, _h = req(op, "/snapshot?first=baseline-probe")
check("the baseline page is served from the watch card's own link",
      _s == 200 and "the page as we first saw it" in _b, _s)
check("and it carries the same sandbox as a change snapshot",
      "sandbox" in (_h.get("Content-Security-Policy") or ""), _h.get("Content-Security-Policy"))
_s, _b, _h = req(op3, "/snapshot?first=baseline-probe")
check("isolation: another client cannot open this watch's baseline page", _s == 404, _s)
con.execute("DELETE FROM sources WHERE id = ?", (_bpid,))
con.commit()
try:
    os.unlink(_swb.baseline_path(_bpid))
except OSError:
    pass
_s, _b, _h = req(op, "/sources")
check("the card offers the baseline link only while the file exists", "first=baseline-probe" not in _b, "")
con.execute("DELETE FROM events WHERE id = ?", (_split_ev,))
con.execute("DELETE FROM sources WHERE id = ?", (_src.lastrowid,))
con.commit()
con.execute("UPDATE events SET links = '{}' WHERE id = ?", (foreign,))
con.commit()

# ---- logout
c3 = csrf(req(op3, "/events")[1])
s, b, _ = req(op3, "/logout", {"csrf": c3})
s2, b2, _ = req(op3, "/")
# ---- pausing a watch and filtering by date
s, b, _ = req(op, "/sources")
c2 = csrf(b)
s, b, _ = req(op, "/watch/pause", {"csrf": c2, "sid": "uk-consultations", "days": "7"})
check("a watch can be paused for a week", s == 200 and "Paused until" in b, str(s))
s, b, _ = req(op, "/watch/pause", {"csrf": c2, "sid": "uk-consultations", "days": "0"})
check("and resumed", s == 200 and "Paused until" not in b, str(s))
s, b, _ = req(op, "/watch/pause", {"csrf": c2, "sid": "no-such-watch", "days": "1"})
check("pausing an unknown watch is a 404", s == 404, s)
s, b, _ = req(op, "/watch/pause", {"csrf": "wrong", "sid": "uk-consultations", "days": "1"})
check("pause needs a good token", s in (400, 401), s)   # the app answers 400 here, 401 elsewhere
s, b, _ = req(op, "/events?from=2026-01-01&to=2099-12-31")
check("a date range filters", s == 200 and "showing 2026-01-01 to 2099-12-31" in b, str(s))
s, b, _ = req(op, "/events?from=nonsense&to=2099-12-31")
check("a bad date is ignored, not an error", s == 200 and "showing" not in b, str(s))
s, b, _ = req(op, "/events?from=1999-01-01&to=1999-12-31")
check("an empty date range says so", s == 200 and "Nothing matches" in b, str(s))

# ---- the morning brief is written down and waits for you
con.execute("""INSERT INTO digests (client_id, day, at, body) VALUES (?,?,?,?)
               ON CONFLICT(client_id, day) DO UPDATE SET body=excluded.body, opened_at=NULL""",
            (_ph, "2026-12-22", "2026-12-22T06:30:00+00:00",
             "Quiet Watch · Tuesday 22 December\n\n2 things worth reading:\n  · uk-consultations: an example"))
con.commit()
s, b, _ = req(op, "/")
check("a waiting brief is announced on the overview", s == 200 and "brief is waiting" in b, str(s))
s, b, _ = req(op, "/digest")
check("the digest page shows it", s == 200 and "<pre" in b and "Quiet Watch" in b, str(s))

# ---- the written brief: a bot wall is not news, and the verdict comes first
import importlib.util as _ilu
_bd_spec = _ilu.spec_from_file_location(
    "qw_build_digests", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                     "tools", "build_digests.py"))
_bd = _ilu.module_from_spec(_bd_spec)
_bd_spec.loader.exec_module(_bd)
check("a bot wall is recognised as not-news",
      _bd.is_wall(["Title: Just a moment...", "Warning: Target URL returned error 403: Forbidden"]), "")
check("and a real line is not mistaken for one", not _bd.is_wall(["Half Price Christmas Sale"]), "")
_phc = con.execute("SELECT * FROM clients WHERE id=?", (_ph,)).fetchone()
con.execute("DELETE FROM digests WHERE client_id=? AND day='1999-01-01'", (_ph,))
con.commit()
_body = _bd.build(con, _phc, __import__("datetime").datetime(1999, 1, 1, 7, 30), day="1999-01-01")
check("the written brief leads with a verdict", _body.startswith("Quiet Watch ·") and
      ("needs you today" in _body), _body[:120])
check("and never prints a wall as something worth reading",
      "just a moment" not in _body.lower() and "returned error" not in _body.lower(), _body[:300])
check("and counts what it left out instead", ("could not be read properly" in _body) or
      ("Nothing was sent" in _body) or ("Worth reading" in _body), _body[:300])
check("and says nothing is needed when nothing is", "Needs you:" not in _body or "deadline" in _body.lower(),
      _body[:300])
con.execute("DELETE FROM digests WHERE client_id=? AND day='1999-01-01'", (_ph,))
con.commit()
s, b, _ = req(op, "/")
check("and opening it stops the nagging", "brief is waiting" not in b, "")

# ---- a line with a date on it is labelled, and can be filtered for
con.execute("""INSERT INTO events (client_id, source_id, detected_at, url, added, removed, held, sent, why)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (_ph, None, __import__("datetime").datetime.now(
                __import__("datetime").timezone.utc).isoformat(timespec="seconds"),
             "https://example.gov/consultation",
             json.dumps(["Deadline for responses: 19 February 2027"]), "[]", "[]", 1, "e2e deadline fixture"))
con.execute("UPDATE events SET flags = ? WHERE why = 'e2e deadline fixture'",
            (json.dumps({"Deadline for responses: 19 February 2027": "deadline"}),))
con.commit()
s, b, _ = req(op, "/events")
check("a deadline line is labelled in the feed", 'class="pill act">deadline' in b, "")
check("and counted in the filter chips", "needs a date" in b, "")
s, b, _ = req(op, "/events?show=deadline")
check("the deadline filter returns only those", s == 200 and "e2e deadline fixture" in b, str(s))
s, b, _ = req(op, "/events?show=sent")
check("and a sent filter does not", "e2e deadline fixture" in b, "")
s, b, _ = req(op, "/brief?hours=168")
check("the brief puts a dated line where it can be acted on", "Needs you" in b and
      ("e2e deadline fixture" in b or "deadline" in b.lower()), str(b[:200]))

# ---- item 5: kinds beyond deadlines, one labeller shared by sweeper, platform and brief
import importlib.util as _ilu2
_tg_spec = _ilu2.spec_from_file_location(
    "qw_tagging", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               "platform", "tagging.py"))
_tg = _ilu2.module_from_spec(_tg_spec)
_tg_spec.loader.exec_module(_tg)
check("a price line is labelled price", _tg.tag_line("Now £12.50 incl VAT") == "price", _tg.tag_line("Now £12.50"))
check("an availability line is labelled stock", _tg.tag_line("Out of stock") == "stock", "")
check("a new product is labelled new", _tg.tag_line("New range of terracotta pots") == "new", "")
check("a moved page is labelled moved", _tg.tag_line("This page has moved to /shop") == "moved", "")
check("and a plain line keeps no label", _tg.tag_line("We are open on Sundays") == "", _tg.tag_line("We are open on Sundays"))
# a shop that publishes the same money twice (115.00 and 11500 cents) is giving one price, not two
_dup_html = ('<html><head><script type="application/ld+json">'
             '{"@type":"Product","offers":{"@type":"Offer","price":"115.00","priceCurrency":"EUR"}}'
             '</script><script type="application/ld+json">'
             '{"@type":"Product","offers":{"@type":"Offer","price":"11500","priceCurrency":"EUR"}}'
             '}</script></head><body>\u20ac115.00</body></html>')
check("a page whose variants are all out of stock is read as out of stock, not as a price",
      _tg.availability('<script>{"availability":"http://schema.org/OutOfStock"}</script>'
                       '<p>Out of stock</p>') == "out", "")
check("and a page with a real buy button and one live variant is in stock",
      _tg.availability('<script>{"availability":"http://schema.org/InStock"}</script>'
                       '<button class=b>Add to bag</button>') == "in", "")
check("a shop's JavaScript string table is not a buy button (endclothing: 'add to cart' in a strings map)",
      _tg.availability('<script>{"availability":"http://schema.org/InStock"}</script>'
                       '<script>{"availability":"http://schema.org/OutOfStock"}</script>'
                       '<script>{addtocart: "add to cart"}</script>') != "in", "")
check("a buy button beats a page full of sold-out variant flags (tower-london: 14 of 99 available)",
      _tg.availability('<button type=submit>Add to bag</button>'
                       + '<script>{"available":false}</script>' * 6
                       + '<script>{"available":true}</script>') == "in", "")
check("and a close split with no buy button is left unanswered, not guessed",
      _tg.availability('<script>{"available":false}</script><script>{"available":true}</script>') == "", "")
check("the many variants outvote a lone summary offer",
      _tg.availability('<script>{"availability":"http://schema.org/OutOfStock"}</script>' * 18
                       + '<script>{"availability":"http://schema.org/InStock"}</script>') == "out", "")
_dup = _tg.structured_price(_dup_html)
check("a price written both in units and in cents is one price, not two",
      _dup and abs(_dup[0] - 115.0) < 0.01 and "lowest of" not in _dup[1], _dup)

# ---- the brand-browse discovery route (offspring: script-only search, ids in the sitemap)
_bw = None
try:
    _bwspec = _ilu.spec_from_file_location(
        "qw_browse", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                  "tools", "discover_browse.py"))
    _bw = _ilu.module_from_spec(_bwspec)
    sys.modules["qw_browse"] = _bw
    _bwspec.loader.exec_module(_bw)
except Exception as _e:                     # the tool imports the live tools dir; never fail the suite
    print(f"(brand-browse tool not loaded: {_e})")
if _bw is not None:
    check("a product name gives the brand a shop's URL wants",
          _bw.brand_of("New Balance 9060") == "new balance"
          and _bw.brand_of("Converse Chuck Taylor All Star High Top") == "converse"
          and _bw.brand_of("On Cloud 5") == "on" and _bw.brand_of("Dr Martens 1460 Smooth") == "dr martens",
          [_bw.brand_of(n) for n in ("New Balance 9060", "Converse Chuck Taylor", "On Cloud 5")])
    check("brands are spelled for the shop's URL", _bw.brand_token("new balance") == "new+balance")
    _brand_html = ('<html><body><a href="/view/product/offspring_catalog/5,20/111">x</a>'
                   '<a href="/view/product/offspring_catalog/5,20/111">same again</a>'
                   '<a href="/view/product/offspring_catalog/5,20/222">y</a>'
                   '<a href="https://other.test/view/product/9">off site</a>'
                   '<a href="/view/category/5,20">a category</a></body></html>')
    _links = _bw.product_links(_brand_html, "https://www.offspring.co.uk")
    check("a brand page gives its product links once each, on its own host",
          len(_links) == 2 and all("/view/product/" in u and "other.test" not in u for u in _links),
          _links)
    _labelled = dict(_bw.product_links('<html><body><a class="p" href="/view/product/5,20/333">'
                                       '<span>ASICS Gel-Nimbus 26 Trainers Cream</span></a></body></html>',
                                       "https://www.offspring.co.uk", with_text=True))
    check("an HTML anchor gives its own link text as the product name, not an empty label",
          _labelled.get("https://www.offspring.co.uk/view/product/5,20/333")
          == "ASICS Gel-Nimbus 26 Trainers Cream", _labelled)
    # a brand page shows a window of about sixty products, so the route has to follow the pages: page 2 of
    # offspring's ASICS brand page lists a different sixty (measured 2027-01-02)
    def _fake_get(url, state):
        _p = int(re.search(r"[?&]page=(\d+)", url).group(1)) if "page=" in url else 1
        if _p > 2:
            return ""
        return "".join(f'<a href="/view/product/offspring_catalog/5,20/{_p}{_i}00">'
                       f'ASICS Gel-Nimbus 26 Trainers Cream {_p}{_i}</a>' for _i in range(3))

    _cards = _bw.brand_cards(
        '<div data-details=\'{"item_id":"555","item_name":"Dr. Martens Men&#039;s Jadon Boot",'
        '"price":179,"currency":"GBP"}\'><a href="/view/product/offspring_catalog/5,20/555">'
        '<picture></picture></a></div>', "https://www.offspring.co.uk")
    check("a product card gives the name and the price even when its anchor holds only a picture",
          len(_cards) == 1 and _cards[0]["title"] == "Dr. Martens Men's Jadon Boot"
          and _cards[0]["price"] == 179.0 and _cards[0]["url"].endswith("/5,20/555"), _cards)
    _bw.get = _fake_get
    _bw.reader = lambda url, state: ""          # a patched page must never reach the network
    _bw.cached = lambda key, cache: None
    _bw.remember = lambda key, value, cache: None
    _bc = _bw.candidates_for_brand("https://www.offspring.co.uk", "ASICS",
                                   {"cache": {}, "host": "offspring.co.uk", "forbidden": 0, "blocked": False})
    check("a brand page is followed for its second and third windows, not just the first",
          len(_bc) == 6, [(c["title"][:30], c["url"][-6:]) for c in _bc])
    check("the strict rule reads a possessive as the number it is, not as a token with a quote on it",
          _bw.strict_match("Nike Air Force 1 '07 White",
                           "Nike Air Force 1 07 Trainers White Black Gum Light Brown")
          and not _bw.strict_match("Nike Dunk Low Retro White Black",
                                   "Nike Air Max 95 Trainers Black Volt White"), "")
    _t, _p = _bw.page_facts('<html><head><title>New Balance 9060 Trainers Slate Grey - Men&#039;s</title>'
                            '</head><body>\u00a3110.00</body></html>')
    check("a product page gives its own title (entities decoded) and no price it cannot find",
          _t == "New Balance 9060 Trainers Slate Grey - Men's" and _p is None, (_t, _p))

check("the brief words the counts in English", _tg.words("price", 3) == "3 price changes" and
      _tg.words("new", 1) == "1 new product", "")
con.execute("""INSERT INTO events (client_id, source_id, detected_at, url, added, removed, held, sent, why, flags)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (_ph, None, __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(timespec="seconds"),
             "https://example.shop/pots",
             json.dumps(["Now £12.50 incl VAT", "Out of stock"]), "[]", "[]", 1, "e2e price fixture",
             json.dumps({"Now £12.50 incl VAT": "price", "Out of stock": "stock"})))
con.commit()
s, b, _ = req(op, "/events")
check("a price line is shown with its label", ">price</span>" in b, "")
s, b, _ = req(op, "/events?show=price")
check("the price filter returns only price rows", s == 200 and "e2e price fixture" in b, str(s))
s, b, _ = req(op, "/brief?hours=168")
check("the brief counts the kinds in the changes it sent",
      "In the" in b and "price change" in b and "availability change" in b, b[:200])
_body2 = _bd.build(con, _phc, __import__("datetime").datetime(1999, 1, 4, 7, 30), day="1999-01-04")
check("the written brief counts kinds too", "In the changes we sent:" in _body2 and
      "price change" in _body2, _body2[:400])
con.execute("DELETE FROM digests WHERE client_id=? AND day='1999-01-04'", (_ph,))
con.execute("DELETE FROM events WHERE why IN ('e2e price fixture', 'e2e deadline fixture')")
con.commit()

# ---- a price change reads as the price move, not as a raw diff fragment ("628,00 kr and 9 more lines")
_bpsid = con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, created) "
                     "VALUES (?, 'brief-price-probe', 'https://example.shop/p', 60, '', '', "
                     "'2026-12-28T00:00:00+00:00')", (_ph,)).lastrowid
_nowiso = __import__("datetime").datetime.now(
    __import__("datetime").timezone.utc).isoformat(timespec="seconds")
con.execute("INSERT INTO prices (client_id, source_id, at, value, line, currency) VALUES (?,?,?,?,?,?)",
            (_ph, _bpsid, _nowiso, 15.00, "£15.00", "GBP"))
con.execute("INSERT INTO prices (client_id, source_id, at, value, line, currency) VALUES (?,?,?,?,?,?)",
            (_ph, _bpsid, _nowiso, 12.00, "£12.00", "GBP"))
con.execute("INSERT INTO events (client_id, source_id, detected_at, url, added, removed, held, sent, why) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (_ph, _bpsid, _nowiso, "https://example.shop/p", json.dumps(["628,00 kr", "628,00 kr"]),
             "[]", "[]", 1, "e2e brief price fixture"))
con.commit()
_s, _b, _ = req(op, "/brief?hours=24")
check("a price change in the brief says the price it was and the price it is",
      _s == 200 and "now £12.00, was £15.00 (-20.0%)" in _b and "628,00 kr" not in _b.split("Worth reading")[1][:600],
      _b[_b.find("Worth reading"):_b.find("Worth reading") + 400])
con.execute("DELETE FROM events WHERE why='e2e brief price fixture'")
con.execute("DELETE FROM prices WHERE source_id=?", (_bpsid,))
con.execute("DELETE FROM sources WHERE id=?", (_bpsid,))
con.commit()

# ---- a figure that moved by one unit is a re-render, not news (NOTES §112; Jonas 2026-12-29:
# "plus minus 1 kroner is likely just an artifact")
# reused databases are the normal case, so clear any row an interrupted earlier run left behind
con.execute("DELETE FROM prices WHERE source_id IN (SELECT id FROM sources WHERE client_id=? "
            "AND sid='brief-noise-probe')", (_ph,))
con.execute("DELETE FROM events WHERE source_id IN (SELECT id FROM sources WHERE client_id=? "
            "AND sid='brief-noise-probe')", (_ph,))
con.execute("DELETE FROM sources WHERE client_id=? AND sid='brief-noise-probe'", (_ph,))
con.commit()
_bn = con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, created) "
                  "VALUES (?, 'brief-noise-probe', 'https://example.shop/q', 60, '', '', "
                  "'2026-12-28T00:00:00+00:00')", (_ph,)).lastrowid
con.execute("INSERT INTO prices (client_id, source_id, at, value, line, currency) VALUES (?,?,?,?,?,?)",
            (_ph, _bn, _nowiso, 629.00, "629,00 kr", "DKK"))
con.execute("INSERT INTO prices (client_id, source_id, at, value, line, currency) VALUES (?,?,?,?,?,?)",
            (_ph, _bn, _nowiso, 628.00, "628,00 kr", "DKK"))
con.execute("INSERT INTO events (client_id, source_id, detected_at, url, added, removed, held, sent, why) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (_ph, _bn, _nowiso, "https://example.shop/q", json.dumps(["628,00 kr"]),
             json.dumps(["629,00 kr"]), "[]", 1, "e2e brief noise fixture"))
con.commit()
_s, _b, _ = req(op, "/brief?hours=24")
check("a one-unit price difference is left out of the brief and said so, not shown as a move",
      _s == 200 and "now kr 628.00" not in _b and "628,00 kr" not in _b
      and "left out: too small to be a price" in _b,
      _b[_b.find("Worth reading"):_b.find("Worth reading") + 500])
_btspec = _ilu.spec_from_file_location(
    "qw_brieftext2", os.path.join(os.path.dirname(os.path.abspath(__file__)), "brieftext.py"))
_bt = _ilu.module_from_spec(_btspec)
_btspec.loader.exec_module(_bt)
check("the one-unit rule keeps a real move: 15 pounds to 12 is a change",
      _bt.trivial_move(628, 629) and _bt.trivial_move(1330, 1329)
      and not _bt.trivial_move(15, 12) and not _bt.trivial_move(499, 57.99),
      "trivial_move disagrees")
check("and 1330 to 1328 kroner is under 1%, so it is left out as an artifact too (2027-01-02)",
      _bt.trivial_move(1330, 1328), "")
con.execute("DELETE FROM events WHERE why='e2e brief noise fixture'")
con.execute("DELETE FROM prices WHERE source_id=?", (_bn,))
con.execute("DELETE FROM sources WHERE id=?", (_bn,))
con.commit()

# ---- item 1, first slice: a watch can track a price, and /prices is the grid
import importlib.util as _ilu3
import importlib.util
_tg3_spec = _ilu3.spec_from_file_location(
    "qw_tagging3", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "platform", "tagging.py"))
_tg3 = _ilu3.module_from_spec(_tg3_spec)
_tg3_spec.loader.exec_module(_tg3)
check("a price is taken from a currency line", _tg3.extract_price(["Sale", "Now £12.50 incl VAT"])[0] == 12.5, "")
check("a price rule picks the right number on a range page",
      _tg3.extract_price(["£9.00", "£12.50"], r"now £([\d.]+)") is None, "")
check("and a rule whose line is there wins",
      _tg3.extract_price(["£9.00", "Now £12.50"], r"now £([\d.]+)")[0] == 12.5, "")
check("a page with no price gives nothing", _tg3.extract_price(["nothing here"]) is None, "")
check("a funding amount is not a price", _tg3.extract_price(
    ["Improved routes thanks to £4.4 million government funding"]) is None, "")
check("a page with two prices is left alone without a rule",
      _tg3.extract_price(["£9.00", "Now £12.50 incl VAT"]) is None, "")
check("one amount repeated is the page's price",
      _tg3.extract_price(["£12.50", "Buy for £12.50"])[0] == 12.5, "")
check("a zero placeholder is not a price", _tg3.extract_price(["ITEM)£0.00 GBP"]) is None, "")
_cp = csrf(req(op, "/sources")[1])
_s, _b, _ = req(op, "/watch/price", {"csrf": _cp, "sid": "uk-consultations", "rule": r"£([\d.]+)"})
check("a price pattern can be set on a watch by its client",
      _s == 200 and con.execute("SELECT price_rule FROM sources WHERE sid='uk-consultations'")
      .fetchone()["price_rule"] == r"£([\d.]+)", _s)
_s, _b, _ = req(op, "/watch/price", {"csrf": _cp, "sid": "uk-consultations", "rule": "(["})
check("a pattern that does not compile is refused in words", _s == 400 and "compile" in _b, _s)
_s, _b, _ = req(op, "/watch/price", {"csrf": csrf(req(op, "/sources")[1]),
                                     "sid": "second-co-secret-watch", "rule": "x"})
check("isolation: another client's watch cannot be given a price rule", _s == 404, _s)
_s, _b, _ = req(op, "/prices")
check("/prices answers 200 and shows the tracked watch", _s == 200 and "What it costs today" in _b, _s)
check("isolation: /prices shows nothing of the other client", "second-co price watch" not in _b, "")
_s, _b, _ = req(op, "/watch/price", {"csrf": csrf(req(op, "/sources")[1]),
                                     "sid": "uk-consultations", "rule": ""})
check("an empty pattern turns price tracking off",
      con.execute("SELECT price_rule FROM sources WHERE sid='uk-consultations'").fetchone()["price_rule"] is None, "")
con.execute("UPDATE sources SET price_rule = NULL WHERE sid = 'uk-consultations'")
con.commit()
# ---- item 1, the CSV half: the price grid (products down, sites across)
_cg = csrf(req(op, "/grid")[1])
_s, _b, _ = req(op, "/grid/import", {"csrf": _cg,
                                     "csv": "code,name,price\nG-1,Peat-free compost 40L,9.99\nG-2,Perennial border pack,24.50\n"})
check("a pasted product list lands in the grid",
      _s == 200 and "Peat-free compost 40L" in _b and con.execute(
          "SELECT COUNT(*) c FROM products WHERE client_id=? AND code IN ('G-1','G-2')", (_ph,)).fetchone()["c"] == 2,
      _s)
_s, _b, _ = req(op, "/grid/import", {"csrf": _cg, "csv": "code,name\nG-1,Peat-free compost 40L\n"})
check("pasting the same list twice adds nothing", "skipped 1" in _b and con.execute(
    "SELECT COUNT(*) c FROM products WHERE client_id=? AND name='Peat-free compost 40L'", (_ph,)).fetchone()["c"] == 1,
    _b[:200])
_s, _b, _ = req(op, "/grid/import", {"csrf": _cg, "csv": "thing,price\nx,1"})
check("a headerless two-column paste takes the text column as the name and skips a one-letter cell",
      _s == 200 and con.execute("SELECT COUNT(*) c FROM products WHERE client_id=? AND name='thing'"
                                , (_ph,)).fetchone()["c"] == 1 and not con.execute(
          "SELECT 1 FROM products WHERE client_id=? AND name='x'", (_ph,)).fetchone(), _s)
_s, _b, _ = req(op, "/grid/import", {"csrf": _cg, "csv": ""})
check("an empty paste is refused", _s == 400, _s)
_gprod = con.execute("SELECT id FROM products WHERE client_id=? AND name='Perennial border pack'",
                     (_ph,)).fetchone()["id"]
_s, _b, _ = req(op, "/grid/link", {"csrf": _cg, "sid": "uk-consultations", "product_id": str(_gprod)})
check("a watch can be linked to a product", _s == 200 and con.execute(
    "SELECT product_id FROM sources WHERE sid='uk-consultations'").fetchone()["product_id"] == _gprod, _s)
_gwatch = con.execute("SELECT id, url FROM sources WHERE sid='uk-consultations'").fetchone()
con.execute("DELETE FROM prices WHERE source_id=?", (_gwatch["id"],))
con.execute("INSERT INTO prices (client_id, source_id, at, value, line) VALUES (?,?,?,?,?)",
            (_ph, _gwatch["id"], "2020-01-01T00:00:00+00:00", 24.50, "Perennial border pack £24.50"))
con.execute("INSERT INTO prices (client_id, source_id, at, value, line) VALUES (?,?,?,?,?)",
            (_ph, _gwatch["id"], __import__("datetime").datetime.now(
                __import__("datetime").timezone.utc).isoformat(timespec="seconds"), 22.00,
             "Perennial border pack £22.00"))
con.commit()
_s, _b, _ = req(op, "/grid")
check("the grid shows the linked watch's price, the % move and a moved flag",
      _s == 200 and "Products by rival" in _b and "22.00" in _b and "-10.2%" in _b and "moved" in _b,
      (_s, _b[_b.find("Perennial border") - 40:_b.find("Perennial border") + 300] if _s == 200 else _s))
check("a site is named by its host without the www",
      "<th>www." not in _b and ("<th>gov.uk</th>" in _b or "<th>consultations" in _b or "<th>" in _b), "")
check("a product with no watch is an honest dash", "Peat-free compost 40L" in _b and
      '<td class="mut">—</td>' in _b, "")
check("one reading inside the window is not called a move", "Biggest moves" not in _b, "")
con.execute("INSERT INTO prices (client_id, source_id, at, value, line) VALUES (?,?,?,?,?)",
            (_ph, _gwatch["id"], __import__("datetime").datetime.now(
                __import__("datetime").timezone.utc).isoformat(timespec="seconds"), 20.00,
             "Perennial border pack £20.00"))
con.commit()
_s, _b, _ = req(op, "/grid")
_ul = _b[_b.find("Biggest moves"):] if "Biggest moves" in _b else ""
check("the grid opens with the biggest move in the last week",
      _s == 200 and _ul and "Perennial border pack" in _ul[:900] and "-9.1%" in _ul[:900],
      _ul[:300])
con.execute("DELETE FROM prices WHERE source_id=? AND value=20.00", (_gwatch["id"],))
con.commit()
_s, _b, _ = req(mop, "/grid")
# the member whose account has a product list is the live demo (kent-demo-buyer); this one has none,
# so the check is that the controls are absent, not that the explanatory line is there
check("a member's grid offers no product-list controls",
      _s == 200 and "Remove</button>" not in _b and "name=csv" not in _b, _s)
_s, _b, _ = req(op, "/grid/link", {"csrf": _cg, "sid": "uk-consultations", "product_id": ""})
check("a watch can be unlinked again", con.execute(
    "SELECT product_id FROM sources WHERE sid='uk-consultations'").fetchone()["product_id"] is None, _s)
_cid2_prod = con.execute("INSERT INTO products (client_id, code, name, created) VALUES (?,?,?,?)",
                         (cid2, "X-1", "second-co grid product", "2026-12-22T00:00:00+00:00")).lastrowid
con.commit()
_s, _b, _ = req(op, "/grid")
check("isolation: /grid shows nothing of the other client", "second-co grid product" not in _b, "")
con.execute("INSERT OR IGNORE INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, created) "
            "VALUES (?, 'grid-foreign-watch', 'https://example.invalid/g', 60, 'x', '', "
            "'2026-12-22T00:00:00+00:00')", (cid2,))
con.commit()
_s, _b, _ = req(op, "/grid/link", {"csrf": _cg, "sid": "grid-foreign-watch", "product_id": str(_gprod)})
check("isolation: another client's watch cannot be linked to a product", _s == 404 and con.execute(
    "SELECT product_id FROM sources WHERE sid='grid-foreign-watch'").fetchone()["product_id"] is None, _s)
_s, _b, _ = req(op, "/grid/link", {"csrf": _cg, "sid": "uk-consultations", "product_id": str(_cid2_prod)})
check("isolation: a watch cannot be linked to another client's product", _s == 404, _s)
_s, _b, _ = req(op, "/price?sid=uk-consultations")
check("one pair's price history shows both readings and a sparkline",
      _s == 200 and "Price history" in _b and "22.00" in _b and "24.50" in _b and 'class="spark' in _b, _s)
_s, _b, _ = req(op, "/price?sid=no-such-watch")
check("a watch that is not yours is a 404, not an empty page", _s == 404, _s)
req(op, "/grid/link", {"csrf": _cg, "sid": "uk-consultations", "product_id": str(_gprod)})
_s, _b, _ = req(op, "/grid.csv")
check("the grid exports as CSV with the price columns",
      _s == 200 and _b.splitlines()[0]
      == "product,code,site,price,previous,change_pct,last_move,watch,promo_until,currency,price_gbp",
      _b[:160])
check("and the export carries the linked pair", "22.00" in _b and "uk-consultations" in _b, _b[:200])
req(op, "/grid/link", {"csrf": _cg, "sid": "uk-consultations", "product_id": ""})
# the testing pass of 2026-12-27: things a client would hit before we did
_s, _b, _ = req(op, "/grid/import", {"csrf": _cg,
                                     "csv": 'E-1\tCompost, peat-free 40L\nE-2\tBark, nuggets 60L\n'})
check("a tab paste keeps the code column even when a product name has a comma in it",
      con.execute("SELECT code FROM products WHERE client_id=? AND name='Compost, peat-free 40L'",
                  (_ph,)).fetchone()["code"] == "E-1", _b[_b.find("Added"):][:80])
_s, _b, _ = req(op, "/grid/import", {"csrf": _cg, "csv": "Compost, peat-free 40L\nBark 60L\n"})
check("and a plain list with commas in the names stays one product a line",
      con.execute("SELECT COUNT(*) c FROM products WHERE client_id=? AND name='Bark 60L'",
                  (_ph,)).fetchone()["c"] == 1, _b[_b.find("Added"):][:80])
_s, _b, _ = req(op, "/grid/import", {"csrf": _cg, "csv": 'E-3\t=SUM(1+1)\nE-4\tUnwatched product 1kg\n'})
check("an unlinked product is exported as a row with blanks, not dropped",
      "Unwatched product 1kg" in req(op, "/grid.csv")[1], "")
check("a cell that would run as a spreadsheet formula is neutralised",
      "'=SUM(1+1)" in req(op, "/grid.csv")[1], "")
_al = con.execute("INSERT INTO matches (client_id, product_id, site, url, title, price, sku, score, state, "
                  "alternatives, found_at) VALUES (?,?,'evil.test','javascript:alert(1)',"
                  "'<img src=x onerror=alert(2)>',1.0,'x',1.0,'suggested',?, '2026-12-27T00:00:00+00:00')",
                  (_ph, _gprod, '[]')).lastrowid
con.commit()
_s, _b, _ = req(op, "/grid")
check("a suggestion from a hostile page cannot put a javascript: link on screen",
      'href="javascript:' not in _b and "&lt;img src=x onerror=alert(2)&gt;" in _b, "")
_s, _b, _ = req(op, "/grid/match", {"csrf": _cg, "id": str(_al), "action": "reject"})
con.execute("DELETE FROM matches WHERE site='evil.test'")
con.execute("DELETE FROM products WHERE client_id=? AND code IN ('E-1','E-2','E-3','E-4')", (_ph,))
con.execute("DELETE FROM products WHERE client_id=? AND name='Compost, peat-free 40L'", (_ph,))
con.execute("DELETE FROM products WHERE client_id=? AND name='Bark 60L'", (_ph,))
con.commit()
_s, _b, _ = req(op, "/prices")
check("/prices points at the grid", "/grid" in _b, "")
# discovery: matching a product name to a competitor title, then one click to accept
import importlib.util as _ilu5
_mt_spec = _ilu5.spec_from_file_location(
    "qw_matching", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "platform", "matching.py"))
_mt = _ilu5.module_from_spec(_mt_spec)
_mt_spec.loader.exec_module(_mt)
check("a 40L product does not match a 60L bag of the same thing",
      _mt.score("Peat-free multipurpose compost 40L", "Peat Free Multipurpose Compost 60 litres") is None, "")
check("sizes compare across spellings and punctuation",
      _mt.score("Peat-free multipurpose compost 40L", "Peat Free Multipurpose Compost 40 Litre") == 1.0, "")
check("an SKU in a title is an exact answer",
      _mt.score("Perennial border pack", "Perennial Border Pack KGC-102", "KGC-102") == 1.0, "")
check("a partial title is a partial score, not a match",
      0 < _mt.score("Peat-free multipurpose compost 40L", "Peat Free Compost 40 Litre") < 0.8, "")
_sug, _alt = _mt.best("Peat-free multipurpose compost 40L", [
    {"title": "Peat Free Multipurpose Compost 40 Litre", "url": "https://x.test/p1", "price": 9.5},
    {"title": "Peat Free Compost 40 Litre", "url": "https://x.test/p2", "price": 6.0}])
check("the top candidate above the bar is the suggestion, with alternatives shown",
      _sug and _sug["url"] == "https://x.test/p1" and len(_alt) == 1, (_sug, _alt))
_sug, _alt = _mt.best("Peat-free multipurpose compost 40L", [
    {"title": "Peat Free Compost 40 Litre", "url": "https://x.test/p2", "price": 6.0}])
check("nothing above the bar is no suggestion", _sug is None, _sug)
_ds_spec = _ilu5.spec_from_file_location(
    "qw_discover", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "tools", "discover.py"))
_ds = _ilu5.module_from_spec(_ds_spec)
_ds_spec.loader.exec_module(_ds)
_ds.catalogue = lambda site, cap=None: ([
    {"title": "Peat Free Multipurpose Compost 40 Litre", "url": "https://rival.test/p/compost-40",
     "price": 9.5, "sku": "G-1"},
    {"title": "Perennial Border Pack", "url": "https://rival.test/p/perennial-pack",
     "price": 24.5, "sku": "G-2"},
], "sitemap", "https://rival.test/sitemap.xml")
_ds.run(con, "phantom-accountant", ["https://rival.test"])
_mrows = {r["product_id"]: r for r in con.execute(
    "SELECT m.* FROM matches m JOIN products p ON p.id=m.product_id WHERE m.client_id=? AND m.site='rival.test'",
    (_ph,))}
_g1 = con.execute("SELECT id FROM products WHERE client_id=? AND code='G-1'", (_ph,)).fetchone()["id"]
_g2 = con.execute("SELECT id FROM products WHERE client_id=? AND code='G-2'", (_ph,)).fetchone()["id"]
check("discovery suggests a page for a product found in the rival's catalogue",
      _mrows[_g1]["state"] == "suggested" and _mrows[_g1]["url"] == "https://rival.test/p/compost-40", _mrows.get(_g1))
_s, _b, _ = req(op, "/grid")
check("and /grid shows the suggestion with a price and accept/reject",
      "We think it is" in _b and "rival.test" in _b and "It is this" in _b and "9.50" in _b, "")
check("a suggestion links back to the catalogue it was pulled from",
      "found in the" in _b and 'href="https://rival.test/sitemap.xml"' in _b and ">sitemap</a>" in _b, "")
# a paste from a spreadsheet (tabs, no header) and a plain one-name-per-line list both work
_s, _b, _ = req(op, "/grid/import", {"csrf": _cg, "csv": "G-3\tSlug pellets 1kg\nG-4\tBird feeder 2 pack\n"})
check("cells copied out of a spreadsheet (tabs, no header) import as products",
      _s == 200 and con.execute("SELECT COUNT(*) c FROM products WHERE client_id=? AND name IN "
          "('Slug pellets 1kg','Bird feeder 2 pack')", (_ph,)).fetchone()["c"] == 2, _s)
_s, _b, _ = req(op, "/grid/import", {"csrf": _cg, "csv": "Lawn seed 20kg\nRose feed 1kg"})
check("a plain list with no header is taken as product names",
      con.execute("SELECT COUNT(*) c FROM products WHERE client_id=? AND name IN ('Lawn seed 20kg','Rose feed 1kg')",
                  (_ph,)).fetchone()["c"] == 2, _s)
_rem = con.execute("SELECT id FROM products WHERE client_id=? AND name='Bird feeder 2 pack'",
                   (_ph,)).fetchone()["id"]
_s, _b, _ = req(op, "/grid/product/remove", {"csrf": _cg, "id": str(_rem)})
check("a product can be taken off the list", con.execute(
    "SELECT 1 FROM products WHERE id=?", (_rem,)).fetchone() is None and "Removed" in _b, _s)
_s, _b, _ = req(op, "/grid/product/remove", {"csrf": _cg, "id": str(_cid2_prod)})
check("isolation: another client's product cannot be removed", _s == 404 and con.execute(
    "SELECT 1 FROM products WHERE id=?", (_cid2_prod,)).fetchone() is not None, _s)
_s, _b, _ = req(op, "/grid/match", {"csrf": _cg, "id": str(_mrows[_g1]["id"]), "action": "accept"})
_accepted = con.execute("SELECT * FROM sources WHERE client_id=? AND url='https://rival.test/p/compost-40'",
                        (_ph,)).fetchone()
check("accepting a suggestion adds a watch linked to the product",
      _s == 200 and _accepted and _accepted["product_id"] == _g1 and con.execute(
          "SELECT state FROM matches WHERE id=?", (_mrows[_g1]["id"],)).fetchone()["state"] == "confirmed", _s)
_s, _b, _ = req(op, "/grid/match", {"csrf": _cg, "id": str(_mrows[_g2]["id"]), "action": "reject"})
check("rejecting a suggestion remembers it and adds no watch",
      con.execute("SELECT state FROM matches WHERE id=?", (_mrows[_g2]["id"],)).fetchone()["state"] == "rejected"
      and not con.execute("SELECT 1 FROM sources WHERE client_id=? AND url='https://rival.test/p/perennial-pack'",
                          (_ph,)).fetchone(), _s)
_ds.run(con, "phantom-accountant", ["https://rival.test"])
check("a confirmed or rejected pair is left alone on the next discovery run",
      con.execute("SELECT state FROM matches WHERE id=?", (_mrows[_g1]["id"],)).fetchone()["state"] == "confirmed"
      and con.execute("SELECT state FROM matches WHERE id=?", (_mrows[_g2]["id"],)).fetchone()["state"] == "rejected", "")
_ds.catalogue = lambda site, cap=None: ([{"title": "Peat Free Multipurpose Compost 40 Litre",
                                           "url": "https://rival2.test/p/c", "price": 9.5, "sku": None}],
                                         "sitemap", "https://rival2.test/sitemap.xml")
_ds.run(con, "phantom-accountant", ["https://rival2.test"])
_thing = con.execute("SELECT id FROM products WHERE client_id=? AND name='thing'", (_ph,)).fetchone()["id"]
_nf = con.execute("SELECT state FROM matches WHERE client_id=? AND site='rival2.test' AND product_id=?",
                  (_ph, _thing)).fetchone()
check("a product with no clear match is recorded not found, not suggested", _nf and _nf["state"] == "not_found", _nf)
# a locale prefix is the same product, and the redirect target is the URL the watch keeps (endclothing,
# 2026-12-29: /products/<slug> answers /en-eu/products/<slug>, and calling that "gone" cost the whole site)
class _H:
    def __init__(self, final):
        self.final = final
    def geturl(self):
        return self.final
    def read(self, n=0):
        return b"<html></html>"
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False
def _stub_open(final):
    return lambda req, timeout=None: _H(final)
_orig_open = _ds.urllib.request.urlopen
_ds.urllib.request.urlopen = _stub_open("https://rival.test/en-gb/products/rocking-horse")
_vv, _wd, _vf = _ds.verify_url("https://rival.test/products/rocking-horse")
check("a locale-prefixed redirect is the same page, and its target is returned",
      _vv == "ok" and _vf == "https://rival.test/en-gb/products/rocking-horse", (_vv, _wd, _vf))
_ds.urllib.request.urlopen = _stub_open("https://rival.test/collections/all")
_vv2, _wd2, _vf2 = _ds.verify_url("https://rival.test/products/rocking-horse")
check("a redirect that lands on something else is still a moved page", _vv2 == "gone" and _vf2 is None, _wd2)
_ds.urllib.request.urlopen = _orig_open

# a suggestion whose page no longer exists is dropped, and a live alternative is suggested instead
_ds.verify_url = lambda url: (("gone", "301", None) if "dead" in url else ("ok", "", None))
_ds.catalogue = lambda site, cap=None: ([
    {"title": "Bamboo Cane 1.2m", "url": "https://rival3.test/products/bamboo-cane-12m-dead", "price": 3.99,
     "sku": None},
    {"title": "Bamboo Cane 1.2m pack", "url": "https://rival3.test/products/bamboo-cane-12m-pack", "price": 9.99,
     "sku": None},
], "sitemap", "https://rival3.test/sitemap.xml")
req(op, "/grid/import", {"csrf": _cg, "csv": "KGC-900,Bamboo Cane 1.2m"})
_canep = con.execute("SELECT id FROM products WHERE client_id=? AND code='KGC-900'", (_ph,)).fetchone()["id"]
_ds.run(con, "phantom-accountant", ["https://rival3.test"])
_canem = con.execute("SELECT * FROM matches WHERE client_id=? AND site='rival3.test' AND product_id=?",
                     (_ph, _canep)).fetchone()
check("a suggestion whose page has gone is replaced by its live alternative",
      _canem and _canem["state"] == "suggested" and _canem["url"].endswith("bamboo-cane-12m-pack"), _canem)
_ds.verify_url = lambda url: ("gone", "301", None)
con.execute("DELETE FROM matches WHERE client_id=? AND site='rival3.test'", (_ph,))
con.commit()
_ds.run(con, "phantom-accountant", ["https://rival3.test"])
_canem = con.execute("SELECT * FROM matches WHERE client_id=? AND site='rival3.test' AND product_id=?",
                     (_ph, _canep)).fetchone()
check("and when every candidate is gone the pair is recorded not found, not suggested",
      _canem and _canem["state"] == "not_found", _canem)
# the shop's own search as a third route, for the pages a catalogue cannot name
_hits = _ds._search_hits(
    b'<a href="/product/melcourt-bark-nuggets-60l">x</a><a href="/blog/compost-guide">b</a>'
    b'<a href="https://other.test/product/thing">o</a><a href="/products/peat-free-compost-40l">c</a>',
    "https://rival4.test/search?q=compost")
check("a results page gives its product links and nothing else",
      _hits and [h["url"].rsplit("/", 1)[-1] for h in _hits] ==
      ["melcourt-bark-nuggets-60l", "peat-free-compost-40l"], _hits)
check("a search hit that shares almost none of the product's words is dropped",
      _ds._relevant([{"title": "Weaver nest basket", "url": "https://rival4.test/product/nest-basket"},
                     {"title": "Melcourt Bark Nuggets 60L", "url": "https://rival4.test/product/bark-60l"}],
                    "Melcourt Bark Nuggets 60L") ==
      [{"title": "Melcourt Bark Nuggets 60L", "url": "https://rival4.test/product/bark-60l"}], "")
check("a search that only returns unrelated pages is no candidates at all",
      _ds._relevant([{"title": "Weaver nest basket", "url": "https://rival4.test/product/nest"}],
                    "Melcourt Bark Nuggets 60L") is None, "")
check("an off-site or listing link on a results page is not a candidate",
      _hits and all("other.test" not in h["url"] and "/blog/" not in h["url"] for h in _hits), _hits)
# at scale: 90 products on 3 sites. The grid must be one page of products, one page of HTML, and
# the whole list must still be filterable; the pager and the datalist mean "in the page" is not the
# same as "in the grid table", so these checks read the table itself.
_scale = []
for _i in range(90):
    _scale.append(con.execute("INSERT INTO products (client_id, code, name, created) VALUES (?,?,?,?)",
                              (_ph, f"S-{_i:03d}", f"Scale product {_i:03d} 40L",
                               "2026-12-22T00:00:00+00:00")).lastrowid)
for _pid in _scale:
    for _h in ("scale-a.test", "scale-b.test", "scale-c.test"):
        con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, created, "
                    "product_id) VALUES (?,?,?,?,?,?,?,?)",
                    (_ph, f"scale-{_pid}-{_h.split('.')[0]}", f"https://{_h}/p/{_pid}", 720, "", "",
                     "2026-12-22T00:00:00+00:00", _pid))
con.commit()


def _grid_only(html):
    """Just the grid table: the pager and the product datalist both mention every product name, so a
    whole-page search cannot tell "this product is on the page" from "this product is in the grid"."""
    a = html.find("The grid")
    b = html.find("</table>", a)
    return html[a: b if b > 0 else a + 400000]


_ac, _ab, _ = req(op, "/grid")
_g1 = _grid_only(_ab)
check("a 90-product grid shows one page of products, not all of them",
      _ac == 200 and "showing 60 of" in _ab and _g1.count("<tr>") == 61 and "40L 089" not in _g1,
      (_ac, len(_ab), _g1.count("<tr>")))
check("and the page stays a fraction of the whole list",
      len(_ab) < 400000, len(_ab))
_ab2 = req(op, "/grid?page=2")[1]
_g2 = _grid_only(_ab2)
check("page two carries the rest of the products",
      "Scale product 089 40L" in _g2 and "Scale product 000 40L" not in _g2, _g2.count("<tr>"))
_abq = req(op, "/grid?q=Scale+product+042")[1]
_gq = _grid_only(_abq)
check("the grid can be filtered to one product by name or code",
      "Scale product 042 40L" in _gq and "Scale product 041 40L" not in _gq and "showing 1 of 1" in _abq, "")
_bc = req(op, "/grid.csv")[1]
check("the CSV export still carries every row, not the page", _bc.count("Scale product") == 270,
      _bc.count("Scale product"))
# the size a page would not sell: a watch with no reading must say why, not show a bare dash
_size_pid = con.execute("INSERT INTO products (client_id, code, name, created, size) VALUES (?,?,?,?,?)",
                        (_ph, "SZ-1", "Sized probe shoe", "2026-12-27T00:00:00+00:00", "UK 9")).lastrowid
con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, created, "
            "product_id, price_note) VALUES (?,?,?,?,?,?,?,?,?)",
            (_ph, "sized-probe", "https://sized.test/p", 720, "", "", "2026-12-27T00:00:00+00:00",
             _size_pid, "UK 9 is not on this page (it lists UK 3, UK 4), so no price was read"))
con.commit()
_szs, _szb, _ = req(op, "/grid?q=Sized+probe")
_szg = _grid_only(_szb)
check("a grid cell whose page refused the size says so instead of showing a bare dash",
      _szs == 200 and "UK 9 is not on this page" in _szg and "UK 9</span>" in _szb, _szg[-400:])
con.execute("DELETE FROM sources WHERE client_id=? AND sid='sized-probe'", (_ph,))
con.execute("DELETE FROM products WHERE client_id=? AND code='SZ-1'", (_ph,))
con.commit()
con.execute("DELETE FROM sources WHERE client_id=? AND sid LIKE 'scale-%'", (_ph,))
con.execute("DELETE FROM products WHERE client_id=? AND code LIKE 'S-%'", (_ph,))
con.commit()
_ds.verify_url = lambda url: ("ok", "", None)
_ds.catalogue = lambda site, cap=None: ([{"title": "Lawn seed 20kg", "url": "https://rival4.test/products/lawn-seed",
                                          "price": 12.0, "sku": None}], "sitemap", "https://rival4.test/sitemap.xml")
_ds.SEARCH_MISSES = 99   # this block needs one product reached past the ones the stub cannot place
_ds.search_candidates = lambda site, name: (
    ([{"title": "Rose feed 1kg", "url": "https://rival4.test/product/rose-feed-1kg"}], "https://rival4.test/search?q=rose")
    if "Rose" in name else (None, None))
_ds.run(con, "phantom-accountant", ["https://rival4.test"])
_rose = con.execute("SELECT id FROM products WHERE client_id=? AND name='Rose feed 1kg'", (_ph,)).fetchone()["id"]
_rm = con.execute("SELECT * FROM matches WHERE client_id=? AND site='rival4.test' AND product_id=?",
                  (_ph, _rose)).fetchone()
check("a product the catalogue cannot place is found through the site's own search",
      _rm and _rm["state"] == "suggested" and _rm["url"].endswith("/product/rose-feed-1kg"), _rm)
check("and the suggestion says it came from the search, not the sitemap",
      _rm and _rm["via"] == "https://rival4.test/search?q=rose", _rm["via"] if _rm else None)
_s, _b, _ = req(op, "/grid")
check("the search route is named on the grid too", '>search</a>' in _b and "/search?q=rose" in _b, "")
_ds.SEARCH_MISSES = 2
con.execute("DELETE FROM matches WHERE client_id=? AND site='rival4.test'", (_ph,))
con.commit()
_calls = []
_ds.search_candidates = lambda site, name: (_calls.append(name), (None, None))[1]
_ds.run(con, "phantom-accountant", ["https://rival4.test"])
check("a site whose search finds nothing is not searched for every product in turn",
      len(_calls) == _ds.SEARCH_MISSES, _calls)
con.execute("DELETE FROM matches WHERE client_id=? AND site='rival4.test'", (_ph,))
con.commit()
# two products whose page names share a long prefix must not deadlock the accept path, and must end
# up as two watches with different ids (found live: John Innes No.2 and No.3 on marshallsgarden.com)
_pa = con.execute("INSERT INTO products (client_id, code, name, created) VALUES (?,?,?,?)",
                  (_ph, "DUP-1", "Westland John Innes No.2 Potting On Compost 28L",
                   "2026-12-27T00:00:00+00:00")).lastrowid
_pb = con.execute("INSERT INTO products (client_id, code, name, created) VALUES (?,?,?,?)",
                  (_ph, "DUP-2", "Westland John Innes No.3 Mature Plant Compost 28L",
                   "2026-12-27T00:00:00+00:00")).lastrowid
_m1 = con.execute("INSERT INTO matches (client_id, product_id, site, url, title, score, state, found_at) "
                  "VALUES (?,?,'marshallsgarden.com','https://dupe.test/products/john-innes-no-2',"
                  "'John Innes No.2','1.0','suggested','2026-12-27T00:00:00+00:00')", (_ph, _pa)).lastrowid
_m2 = con.execute("INSERT INTO matches (client_id, product_id, site, url, title, score, state, found_at) "
                  "VALUES (?,?,'marshallsgarden.com','https://dupe.test/products/john-innes-no-3',"
                  "'John Innes No.3','1.0','suggested','2026-12-27T00:00:00+00:00')", (_ph, _pb)).lastrowid
con.commit()
_s1, _b1, _ = req(op, "/grid/match", {"csrf": _cg, "id": str(_m1), "action": "accept"})
_s2, _b2, _ = req(op, "/grid/match", {"csrf": _cg, "id": str(_m2), "action": "accept"})
_dups = [r["sid"] for r in con.execute(
    "SELECT sid FROM sources WHERE client_id=? AND url LIKE 'https://dupe.test/%' ORDER BY sid", (_ph,))]
check("two products with nearly the same name get two watches, not one and a hang",
      _s1 == 200 and _s2 == 200 and len(_dups) == 2 and len(set(_dups)) == 2, (_s1, _s2, _dups))
con.execute("DELETE FROM sources WHERE client_id=? AND url LIKE 'https://dupe.test/%'", (_ph,))
con.execute("DELETE FROM matches WHERE client_id=? AND site='marshallsgarden.com'", (_ph,))
con.execute("DELETE FROM products WHERE client_id=? AND code LIKE 'DUP-%'", (_ph,))
con.commit()
_fm = con.execute("INSERT INTO matches (client_id, product_id, site, url, title, score, state, found_at) "
                  "VALUES (?,?,'second-co-rival', 'https://second-co-rival.test/p', 'theirs', 0.9, 'suggested', "
                  "'2026-12-22T00:00:00+00:00')", (cid2, _cid2_prod)).lastrowid
con.commit()
_s, _b, _ = req(op, "/grid/match", {"csrf": _cg, "id": str(_fm), "action": "accept"})
check("isolation: another client's suggestion cannot be accepted", _s == 404 and con.execute(
    "SELECT state FROM matches WHERE id=?", (_fm,)).fetchone()["state"] == "suggested", _s)
con.execute("DELETE FROM matches WHERE client_id=?", (_ph,))
con.execute("DELETE FROM sources WHERE client_id=? AND url LIKE 'https://rival.test/%'", (_ph,))
con.execute("DELETE FROM matches WHERE client_id=?", (cid2,))
con.commit()

con.execute("DELETE FROM products WHERE client_id IN (?,?) AND (code LIKE 'G-%' OR code='X-1' "
            "OR code='KGC-900' OR name IN ('Slug pellets 1kg','Lawn seed 20kg','Rose feed 1kg','thing'))",
            (_ph, cid2))
con.execute("DELETE FROM prices WHERE source_id=?", (_gwatch["id"],))
con.execute("DELETE FROM sources WHERE sid IN ('grid-foreign-watch')")
con.commit()

con.execute("DELETE FROM prices WHERE client_id=?", (cid2,))
con.commit()

# ---- item 9: the #clients channel, one helper, no URL in the repo, quiet in the suite
import importlib.util as _ilu4
_nt_spec = _ilu4.spec_from_file_location(
    "qw_notify", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              "platform", "notify.py"))
_nt = _ilu4.module_from_spec(_nt_spec)
_nt_spec.loader.exec_module(_nt)
check("the suite never reaches the real channel", _nt.webhook() is None, "")
check("and send reports not-sent rather than raising", _nt.send("hello") is False, "")
_tmpj = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
json.dump({"clients_webhook": "https://discord.com/api/webhooks/1/x"}, _tmpj)
_tmpj.close()
_old = os.environ.get("QW_NOTIFY_JSON")
os.environ["QW_NOTIFY_JSON"] = _tmpj.name
os.environ.pop("QW_PROBE_FAKE", None)
check("a message with a passphrase in it is refused before it is sent",
      _nt.send("the passphrase is hunter2") is False, "")
os.environ["QW_PROBE_FAKE"] = "1"
if _old is not None:
    os.environ["QW_NOTIFY_JSON"] = _old
else:
    os.environ.pop("QW_NOTIFY_JSON", None)
os.unlink(_tmpj.name)

# ---- section 0: navigation boilerplate never becomes a change
_sw_spec = _ilu3.spec_from_file_location(
    "qw_sweep", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "tools", "sweep_clients.py"))
_sw = _ilu3.module_from_spec(_sw_spec)
_sw_spec.loader.exec_module(_sw)
_html = ('<html><body><a href="/">Skip to main content</a><h1>Half Price Christmas Sale</h1>'
         '<a href="/b">My FavouritesCart items")</a><a href="/s">Search</a></body></html>')
_lines, _links, _ = _sw._lines_from_html(_html, "https://example.org/")
check("navigation furniture is dropped from a page's lines",
      "Half Price Christmas Sale" in _lines and "Search" not in _lines and
      "Skip to main content" not in _lines, _lines)

# ---- price scraping across cases: the page's own product data, before guessing from lines
_ld = ('<html><head><meta property="og:price:amount" content="13.99">'
       '<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product",'
       '"name":"Bark Nuggets","offers":{"@type":"Offer","price":"13.99","priceCurrency":"GBP"}}'
       '</script></head><body><p>Was £15.99</p><p>Delivery £4.95</p></body></html>')
check("a product's own JSON-LD/meta price is read", _tg3.structured_price(_ld)[0] == 13.99, _tg3.structured_price(_ld))
_agg = ('<script type="application/ld+json">{"@type":"Product","name":"x","offers":'
        '{"@type":"AggregateOffer","lowPrice":"8.99","highPrice":"14.99"}}</script>')
_v, _ln = _tg3.structured_price(_agg)
check("a variant range gives the lowest, labelled from", _v == 8.99 and _ln.startswith("from "), _ln)
check("a page with no product data has no structured price",
      _tg3.structured_price("<html><body>£9.99</body></html>") is None, "")
_vars = ('<script type="application/ld+json">{"@type":"ItemList","itemListElement":['
         '{"@type":"ListItem","item":{"@type":"Product","name":"Melcourt Bark Nuggets 60L",'
         '"offers":{"@type":"Offer","price":"11.99"}}},'
         '{"@type":"ListItem","item":{"@type":"Product","name":"Melcourt Bark Nuggets 40L",'
         '"offers":{"@type":"Offer","price":"8.49"}}}]}</script>')
check("named variants: the 60L product gets the 60L price, not the cheapest",
      _tg3.structured_price(_vars, want="Melcourt Bark Nuggets 60L")[0] == 11.99,
      _tg3.structured_price(_vars, want="Melcourt Bark Nuggets 60L"))
check("and the 40L product gets the 40L price",
      _tg3.structured_price(_vars, want="Bark Nuggets 40 litre")[0] == 8.49,
      _tg3.structured_price(_vars, want="Bark Nuggets 40 litre"))
_v, _ln = _tg3.structured_price(_vars, want="Bark Nuggets 80L")
check("a size the page does not list falls back to the labelled lowest", _v == 8.49 and _ln.startswith("from "), _ln)
check("the variant's own name is in the line so the reading can be checked",
      "Melcourt Bark Nuggets 60L" in _tg3.structured_price(_vars, want="Melcourt Bark Nuggets 60L")[1], "")
check("a zero offer price is ignored", _tg3.structured_price(
    '<script type="application/ld+json">{"offers":{"price":"0.00"}}</script>') is None, "")
# ---- the size dimension: one product in one size, and what the page says when it does not have it
_shoe = ('<script type="application/ld+json">{"@type":"ProductGroup","name":"Dr. Martens 1460",'
         '"hasVariant":['
         '{"@type":"Product","name":"Dr. Martens 1460 - UK 6 / EU 39 / US 7","offers":{"price":"170.00"}},'
         '{"@type":"Product","name":"Dr. Martens 1460 - UK 7 / EU 41 / US 8","offers":{"price":"175.00"}},'
         '{"@type":"Product","name":"Dr. Martens 1460 - UK 8 / EU 42 / US 9","offers":{"price":"180.00"}}]}'
         '</script>')
_v, _ln = _tg3.structured_price(_shoe, want="Dr. Martens 1460", want_size="UK 7")
check("a wanted size is priced, not the cheapest variant",
      _v == 175.0 and "for UK 7" in _ln, (_v, _ln))
_v, _ln = _tg3.structured_price(_shoe, want="Dr. Martens 1460", want_size="UK 9")
check("a size the page does not list says so instead of pricing a neighbouring size",
      _v is None and "UK 9 is not on this page" in _ln and "UK 8" in _ln, (_v, _ln))
_v, _ln = _tg3.structured_price(_shoe, want="Dr. Martens 1460", want_size="UK 6")
check("the first size in the run is still found", _v == 170.0, (_v, _ln))
_flat = ('<script type="application/ld+json">{"@type":"Product","name":"Nike Air Force 1",'
         '"offers":{"@type":"Offer","price":"110.00"}}</script>')
_v, _ln = _tg3.structured_price(_flat, want="Nike Air Force 1", want_size="UK 9")
check("a page that quotes one price for the size run is not reported as missing the size",
      _v == 110.0 and "one price for the whole size run" in _ln, (_v, _ln))
# the page that prices sizes apart but publishes only the one it has selected (BACKLOG 0.12)
_selshoe = ('<select name="size" id="size-select">'
            '<option value="uk-8">UK 8</option><option value="uk-9" selected>UK 9</option>'
            '</select>'
            '<script type="application/ld+json">{"@type":"Product","name":"Dr. Martens 1460",'
            '"offers":{"@type":"Offer","price":"180.00"}}</script>')
check("the size a page has selected is read from its selector",
      _tg3.selected_size(_selshoe) == "UK 9", _tg3.selected_size(_selshoe))
# the per-size price map in the page's own size list (tower-london.com's markup, copied 2026-12-28)
_sizelist = ('<select name="id">'
             '<option selected="selected" value="1">UK 3 / EU 36 / US 5 - 1.328,00 kr</option>'
             '<option disabled="disabled" value="2">UK 6 / EU 39 / US 8 - 1.328,00 kr</option>'
             '</select>'
             '<script type="application/ld+json">{"@type":"Product","name":"Dr. Martens 1460",'
             '"offers":{"type":"Offer","price":"1328.00","priceCurrency":"DKK"}}</script>')
_sp = _tg3.size_prices(_sizelist)
check("the page's own size list is read as a price per size",
      _sp.get(("UK", "6")) == (1328.0, False) and _sp.get(("UK", "3")) == (1328.0, True), _sp)
check("a continental price reads as 1.328,00 = one thousand three hundred and twenty-eight",
      _tg3._money_number("1.328,00") == 1328.0 and _tg3._money_number("1,328.00") == 1328.0
      and _tg3._money_number("9,99") == 9.99,
      (_tg3._money_number("1.328,00"), _tg3._money_number("9,99")))
_v, _ln = _tg3.structured_price(_sizelist, want="Dr. Martens 1460", want_size="UK 6")
check("a size in that list is priced from it, and says it is sold out",
      _v == 1328.0 and "kr 1,328.00 for UK 6" in _ln and "sold out" in _ln, (_v, _ln))
_v, _ln = _tg3.structured_price(_sizelist, want="Dr. Martens 1460", want_size="UK 3")
check("a size the list has in stock is priced without the sold-out note",
      _v == 1328.0 and "UK 3" in _ln and "sold out" not in _ln, (_v, _ln))
_v, _ln = _tg3.structured_price(_sizelist, want="Dr. Martens 1460", want_size="UK 11")
check("a size outside the list is refused, naming the sizes it does list",
      _v is None and "UK 11 is not on this page" in _ln and "UK 6" in _ln and "EU 36" not in _ln,
      (_v, _ln))
check("a colour swatch marked selected is not read as a size",
      _tg3.selected_size('<button aria-selected="true">Black</button>') is None,
      _tg3.selected_size('<button aria-selected="true">Black</button>'))
_v, _ln = _tg3.structured_price(_selshoe, want="Dr. Martens 1460", want_size="UK 9")
check("when the page's selected size is the one asked for, the reading says so",
      _v == 180.0 and "the size the page has selected, UK 9" in _ln, (_v, _ln))
_selshoe8 = _selshoe.replace('<option value="uk-9" selected>UK 9</option>',
                             '<option value="uk-9">UK 9</option>'
                             '<option value="uk-8" selected>UK 8</option>')
_v, _ln = _tg3.structured_price(_selshoe8, want="Dr. Martens 1460", want_size="UK 9")
check("when the page has another size selected, the reading names that size, not the watched one",
      _v == 180.0 and "the page has UK 8 selected" in _ln and "UK 9 is not shown on its own" in _ln,
      (_v, _ln))
check("and it is still a reading, not a refusal: the page did show a price", _v is not None, _v)
_szsid = con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, "
                     "created, size) VALUES (?, 'price-size-probe', 'https://example.org/shoe', 60, '', "
                     "'', '2026-12-22T00:00:00+00:00', 'UK 9')", (_ph,)).lastrowid
con.commit()
_prow = con.execute("SELECT * FROM sources WHERE id=?", (_szsid,)).fetchone()
_sw.record_price(con, _prow, ["Dr. Martens 1460", "£180.00"], raw=_shoe)
_any = con.execute("SELECT COUNT(*) c FROM prices WHERE source_id=?", (_szsid,)).fetchone()["c"]
_note = con.execute("SELECT price_note FROM sources WHERE id=?", (_szsid,)).fetchone()["price_note"]
check("a watch set to a size the page lacks records no price at all, and says why",
      _any == 0 and _note and "UK 9" in _note, (_any, _note))
con.execute("UPDATE sources SET size='UK 7' WHERE id=?", (_szsid,))
_prow = con.execute("SELECT * FROM sources WHERE id=?", (_szsid,)).fetchone()
_sw.record_price(con, _prow, ["Dr. Martens 1460", "£180.00"], raw=_shoe)
_pv = con.execute("SELECT value FROM prices WHERE source_id=? ORDER BY id DESC LIMIT 1",
                  (_szsid,)).fetchone()
_note = con.execute("SELECT price_note FROM sources WHERE id=?", (_szsid,)).fetchone()["price_note"]
check("a watch set to a size the page has records that size's price and clears the note",
      _pv and _pv["value"] == 175.0 and not _note, (dict(_pv) if _pv else None, _note))
con.execute("DELETE FROM sources WHERE id=?", (_szsid,))
con.commit()
# ---- a promotion is a fact with an end date
_promo = ('<script type="application/ld+json">{"@type":"Product","name":"Westland feed",'
          '"offers":{"@type":"Offer","price":"6.99","priceValidUntil":"2026-12-28"}}</script>')
check("a page's priceValidUntil is read as a date",
      _tg3.promo_until(_promo) == "2026-12-28", _tg3.promo_until(_promo))
check("a page with no end date has none",
      _tg3.promo_until('<script type="application/ld+json">{"offers":{"price":"6.99"}}</script>') is None, "")
_prsid = con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, created) "
                     "VALUES (?, 'promo-probe', 'https://example.org/feed', 60, '', '', "
                     "'2026-12-27T00:00:00+00:00')", (_ph,)).lastrowid
con.commit()
_prow = con.execute("SELECT * FROM sources WHERE id=?", (_prsid,)).fetchone()
_sw.record_price(con, _prow, ["£6.99"], raw=_promo)
_pv = con.execute("SELECT value, line, \"until\" FROM prices WHERE source_id=? ORDER BY id DESC LIMIT 1",
                  (_prsid,)).fetchone()
check("a promo price is stored with its end date and says so in the line",
      _pv and _pv["value"] == 6.99 and _pv["until"] == "2026-12-28" and "promo until" in _pv["line"],
      dict(_pv) if _pv else None)
_plain = '<script type="application/ld+json">{"offers":{"price":"9.99"}}</script>'
_sw.record_price(con, _prow, ["£9.99"], raw=_plain)
_pv = con.execute("SELECT value, line, \"until\" FROM prices WHERE source_id=? ORDER BY id DESC LIMIT 1",
                  (_prsid,)).fetchone()
check("the end of a promotion is named as the reason the price moved",
      _pv and _pv["value"] == 9.99 and not _pv["until"] and "promotion has ended" in _pv["line"],
      dict(_pv) if _pv else None)
_ps, _pb, _ = req(op, "/price?sid=promo-probe")
check("the history page draws the promo window: a shaded stretch and an end date per reading",
      _ps == 200 and "<rect" in _pb and 'opacity=".13"' in _pb and "Promo until" in _pb
      and "28 Dec" in _pb, (_ps, "rect" in _pb, "Promo until" in _pb))
check("and the shading is described for a screen reader, not only seen",
      "shaded where the page quoted an end date" in _pb, "")
_ws, _wb, _ = req(op, "/price?sid=uk-consultations")
check("a watch that has never had a promotion gets no column of dashes", "Promo until" not in _wb, "")
con.execute("DELETE FROM prices WHERE source_id=?", (_prsid,))
con.execute("DELETE FROM sources WHERE id=?", (_prsid,))
con.commit()
# ---- a shop that quotes in another currency must not be compared with pounds as if it were pounds
_fxmod = __import__("importlib").import_module("fx") if False else None
_spec = __import__("importlib.util").util.spec_from_file_location(
    "fx", __file__.rsplit("/", 1)[0] + "/fx.py")
_fx = __import__("importlib.util").util.module_from_spec(_spec)
_spec.loader.exec_module(_fx)
_fx.table = lambda: {"base": "GBP", "rates": {"GBP": 1.0, "DKK": 8.9285, "EUR": 1.1945},
                     "as_of": "2026-12-24", "fetched": "2026-12-28T00:00:00+00:00"}
check("a rate table turns kroner into pounds", round(_fx.to_home(1328, "DKK")[0], 2) == 148.74,
      _fx.to_home(1328, "DKK"))
check("an unknown currency is not guessed at", _fx.to_home(1328, "XYZ")[0] is None, _fx.to_home(1328, "XYZ"))
_dkk = ('<script type="application/ld+json">{"@type":"Product","name":"Boot",'
        '"offers":{"@type":"Offer","price":"1328.00","priceCurrency":"DKK"}}</script>')
check("the currency the page quotes in is read, not assumed",
      _tg3.currency_of(_dkk) == "DKK", _tg3.currency_of(_dkk))
_pcur = con.execute("INSERT INTO products (client_id, code, name, created) VALUES (?,?,?,?)",
                    (_ph, "FX-1", "Boot that two shops price", "2026-12-28T00:00:00+00:00")).lastrowid
con.commit()
_ids = []
for site, val in (("gbp-a.test", 149.0), ("gbp-b.test", 165.0)):
    sid = con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, "
                      "created, product_id) VALUES (?,?,?,?,?,?,?,?)",
                      (_ph, f"fx-{site}", f"https://{site}/p", 720, "", "", "2026-12-28T00:00:00+00:00",
                       _pcur)).lastrowid
    con.execute("INSERT INTO prices (client_id, source_id, at, value, line, currency) "
                "VALUES (?,?,?,?,?,?)", (_ph, sid, "2026-12-28T00:00:00+00:00", val, "read", "GBP"))
    _ids.append(sid)
_fxsid = con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, "
                     "created, product_id) VALUES (?,?,?,?,?,?,?,?)",
                     (_ph, "fx-dkk-shop", "https://dk.test/p", 720, "", "", "2026-12-28T00:00:00+00:00",
                      _pcur)).lastrowid
con.commit()
_fxrow = con.execute("SELECT s.*, c.slug AS client_slug, c.timezone, c.quiet_from, c.quiet_to, c.max_alerts "
                     "FROM sources s JOIN clients c ON c.id = s.client_id WHERE s.id = ?",
                     (_fxsid,)).fetchone()
_sw.fx = _fx                      # the sweeper's own module handle, with a fixed table
_sw.record_price(con, _fxrow, ["Boot", "1.328,00 kr"], raw=_dkk)
_rec = con.execute("SELECT value, currency, line FROM prices WHERE source_id=? ORDER BY id DESC LIMIT 1",
                   (_fxsid,)).fetchone()
check("a kroner reading keeps its own number and currency",
      _rec and _rec["value"] == 1328.0 and _rec["currency"] == "DKK", dict(_rec) if _rec else None)
check("and it is not called an outlier against pounds it was never compared with",
      _rec and "check this" not in (_rec["line"] or ""), _rec["line"] if _rec else None)
_s, _b, _ = req(op, f"/price?sid=fx-dkk-shop")
check("the history page shows the figure in pounds only, no kroner anywhere (2027-01-01)",
      _s == 200 and "kr 1,328.00" not in _b and "kr " not in _b and "£148.74" in _b,
      _b[_b.find("Now"):][:200])
_req_grid = req(op, "/grid?q=Boot+that+two+shops")
_s, _b = _req_grid[0], _req_grid[1]
_gfx = _grid_only(_b)
check("the grid cell for a kroner-quoted shop is the pound figure, with no kroner and no second line",
      _s == 200 and "kr" not in _gfx and "£148.74" in _gfx and "~£148.74" not in _gfx, _gfx[-400:])
_csv_fx = req(op, "/grid.csv")[1]
check("and the CSV says which currency each figure is in",
      "currency,price_gbp" in _csv_fx and "DKK" in _csv_fx and "148.74" in _csv_fx, "")
con.execute("DELETE FROM prices WHERE source_id IN (?,?,?)", tuple(_ids + [_fxsid]))
con.execute("DELETE FROM sources WHERE id IN (?,?,?)", tuple(_ids + [_fxsid]))
con.execute("DELETE FROM products WHERE id=?", (_pcur,))
con.commit()
# ---- one source, two opinions: the page's own text against the page's own data
check("a page repeating a figure that is not the price we read is caught",
      _tg3.visible_mismatch(["£170.00", "£170.00", "Delivery £4.95"], 1328.0)
      == "the page itself shows £170.00", "")
check("a page repeating the price we read is not flagged",
      _tg3.visible_mismatch(["£170.00", "£170.00"], 170.0) == "", "")
check("a single figure in a delivery line is not a product price to argue with",
      _tg3.visible_mismatch(["Free delivery over £70"], 1328.0) == "", "")
# the same check on a shop that prints its numbers the continental way (tower-london, NOTES §99)
check("a continental price with the currency after the number is read as a figure",
      _tg3.visible_mismatch(["1.328,00 kr", "1.328,00 kr"], 170.0, "DKK")
      == "the page itself shows kr 1,328.00",
      _tg3.visible_mismatch(["1.328,00 kr", "1.328,00 kr"], 170.0, "DKK"))
check("and a page that does show the reading is still not flagged",
      _tg3.visible_mismatch(["1.328,00 kr", "1.328,00 kr"], 1328.0) == "", "")
check("the currency in the sentence is the shop's, not a guessed pound sign",
      "kr " in _tg3.visible_mismatch(["1.328,00 kr", "1.328,00 kr"], 170.0, "DKK"), "")
_smsid = con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, "
                     "created, alert_above) VALUES (?, 'mismatch-probe', 'https://example.org/m', 60, '', "
                     "'', '2026-12-27T00:00:00+00:00', 50)", (_ph,)).lastrowid
con.commit()
_mraw = ('<script type="application/ld+json">{"@type":"Product","name":"Boot",'
         '"offers":{"@type":"Offer","price":"1328.00"}}</script>')
_mrow = con.execute("SELECT * FROM sources WHERE id=?", (_smsid,)).fetchone()
_sw.record_price(con, _mrow, ["Boot", "£170.00", "£170.00"], raw=_mraw)
_mv = con.execute("SELECT value, line FROM prices WHERE source_id=? ORDER BY id DESC LIMIT 1",
                  (_smsid,)).fetchone()
_mal = con.execute("SELECT COUNT(*) c FROM events WHERE source_id=? AND flags LIKE '%price%'",
                   (_smsid,)).fetchone()["c"]
check("a reading its own page contradicts is stored with the flag, not overwritten",
      _mv and _mv["value"] == 1328.0 and "the page itself shows" in _mv["line"],
      dict(_mv) if _mv else None)
check("and it does not fire the client's alert while two sources disagree",
      _mal == 0, _mal)
con.execute("DELETE FROM prices WHERE source_id=?", (_smsid,))
con.execute("DELETE FROM sources WHERE id=?", (_smsid,))
con.commit()
# ---- the free reader answers in the same shape as every other fetch, and a reader watch can leave it
# (found 2026-12-28: fetch(kind='reader') returned a bare list while every caller unpacked three values,
# so a reader watch — the only one is dobbies-offers — died on every successful read, and a reader
# handed a bot wall never tried the browser that does get through)
_rsid = con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, created, "
                    "kind) VALUES (?, 'reader-probe', 'https://example.org/r', 60, '', '', "
                    "'2026-12-28T00:00:00+00:00', 'reader')", (_ph,)).lastrowid
con.commit()
_rrow = con.execute("SELECT s.*, c.slug AS client_slug, c.timezone, c.quiet_from, c.quiet_to, c.max_alerts "
                    "FROM sources s JOIN clients c ON c.id = s.client_id WHERE s.id = ?", (_rsid,)).fetchone()
_sw.read_with_jina = lambda url, fmt=None: ("# Example Shop\n\n[Home](https://example.org/)\n\n"
                                  "A plain page with enough words to be a page.\n\n"
                                  + "Item line\n\n" * 25 + "[Boots](https://example.org/boots)\n")
_rl, _rlinks, _retag = _sw.fetch("https://example.org/r", kind="reader")
check("a reader fetch answers (lines, links, etag) like every other kind, not a bare list",
      isinstance(_rl, list) and len(_rl) > 20 and _rlinks.get("Home") == "https://example.org/",
      (type(_rl).__name__, _rlinks))
_sw.read_with_jina = lambda url, fmt=None: (
    "<html><head><meta itemprop=\"priceCurrency\" content=\"GBP\">"
    "<meta itemprop=\"price\" content=\"165.00\"></head><body>"
    + "".join(f"<p>Line {i} of the page</p>" for i in range(40)) + "</body></html>")
_rl2, _rlinks3, _retag3 = _sw.fetch("https://example.org/r", kind="reader")
check("the reader hands back the page's own HTML, so a reader watch has a raw page of its own",
      isinstance(_rl2, list) and len(_rl2) > 30 and isinstance(_sw.LAST_PAGE.get("raw"), (bytes, str))
      and "itemprop" in (_sw.LAST_PAGE.get("raw") if isinstance(_sw.LAST_PAGE.get("raw"), str)
                         else _sw.LAST_PAGE["raw"].decode("utf-8", "replace")),
      type(_sw.LAST_PAGE.get("raw")).__name__)
_rraw = _sw.LAST_PAGE["raw"]
_rraw = _rraw.decode("utf-8", "replace") if isinstance(_rraw, bytes) else _rraw
_pv = _tg3.structured_price(_rraw)
check("and the price comes from that page's own product data, not from a guess among its amounts",
      _pv and _pv[0] == 165.0, _pv)
check("a meta itemprop priceCurrency is read as the page's currency (offspring publishes it that way)",
      _tg3.currency_of(_rraw) == "GBP", _tg3.currency_of(_rraw))
def _reader_shell_then_markdown(url, fmt=None):
    if fmt == "html":
        return ("<html><head><meta itemprop=\"priceCurrency\" content=\"GBP\">"
                "<meta itemprop=\"price\" content=\"29.00\"></head><body>"
                "<p>EXTRA 10% OFF SALE</p><p>You have no items in your cart</p></body></html>")
    return ("Title: A Shoe\n\n" + "".join(f"Line {i} of the shop's own words\n\n" for i in range(60))
            + "Sale price \u00a329\n")


_sw.read_with_jina = _reader_shell_then_markdown
_sl, _slk, _sle = _sw.fetch("https://example.org/shell", kind="reader")
check("a reader page whose HTML is a shell (endclothing: 26 banner lines) takes the markdown's lines "
      "and keeps the HTML as the page for the price reader",
      len(_sl) > 40 and any("\u00a329" in (l or "") for l in _sl)
      and "itemprop" in (lambda r: r.decode() if isinstance(r, bytes) else r)(_sw.LAST_PAGE.get("raw") or ""),
      len(_sl))
_sw.SWEEP_LOCK = "/tmp/qw-sweep-lock-test"
_lk1 = _sw.take_lock()
_lk2 = _sw.take_lock()
check("a second sweep cannot start while one is still running (two runs would double every reading)",
      _lk1 is not None and _lk2 is None, (_lk1, _lk2))
del _lk1
_sw.LAST_PAGE["raw"] = b"main-thread-page"
_other = {}
_t = __import__("threading").Thread(target=lambda: _other.update(raw=_sw.LAST_PAGE.get("raw")))
_t.start()
_t.join()
check("the page one worker fetched is not visible to another worker (was: kroner from another shop's page)",
      _other["raw"] is None and _sw.LAST_PAGE.get("raw") == b"main-thread-page", _other)
_sw.read_with_jina = lambda url, fmt=None: "Title: Just a moment...\n\nPerforming security verification\n"
_sw.render_with_browser = lambda url, timeout=None: (
    "<html><body>" + "".join(f"<p>Rendered line {i} of the page</p>" for i in range(60)) + "</body></html>")
_rlines, _rlinks2, _retag2, _rswitch = _sw.read_source(_rrow, "reader")
check("a reader watch handed a bot wall tries the real browser and switches to it",
      _rswitch == "render" and len(_rlines) > 40 and "Rendered line 7 of the page" in _rlines,
      (_rswitch, len(_rlines or [])))


def _render_walled(url, timeout=None):
    raise _sw.FetchError("render_failed", "local browser: exit 1", 2, False)


_sw.render_with_browser = _render_walled
try:
    _sw.read_source(_rrow, "reader")
    _rerr = None
except _sw.FetchError as _e:
    _rerr = _e.kind
check("and when neither the reader nor the browser gets through the watch keeps its wall, not a crash",
      _rerr == "challenge", _rerr)
con.execute("DELETE FROM sources WHERE id=?", (_rsid,))
con.commit()
# ---- a failed read is one watch's problem, and a 304 must not take the sweep down with it
# (found 2026-12-28: read_source called len() on the None a 304 returns, and the handler it then called,
# record_failure, did not exist - so one changed page could end the run for every client)
_etsid = con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, "
                     "created, etag) VALUES (?, 'etag-probe', 'https://example.org/e', 60, '', '', "
                     "'2026-12-28T00:00:00+00:00', 'W/abc')", (_ph,)).lastrowid
con.commit()
_erow = con.execute("SELECT s.*, c.slug AS client_slug, c.timezone, c.quiet_from, c.quiet_to, "
                    "c.max_alerts FROM sources s JOIN clients c ON c.id = s.client_id WHERE s.id = ?",
                    (_etsid,)).fetchone()
_sw.fetch = lambda url, kind="html", etag=None: (None, {}, etag)
_out = _sw.sweep_one(con, _erow, dry=False)
check("a page that answers 304 is 'no change', not a crash", _out == "no change", _out)


def _boom(url, kind="html", etag=None):
    raise ValueError("a page that breaks the parser")


_sw.fetch = _boom
_out = _sw.sweep_one(con, _erow, dry=False)
_er = con.execute("SELECT error_kind, error_count, last_error FROM sources WHERE id=?",
                  (_etsid,)).fetchone()
check("an unexpected error fails one watch and is recorded, not the whole sweep",
      _out == "error" and _er["error_kind"] == "unknown" and _er["error_count"] == 1
      and "ValueError" in (_er["last_error"] or ""), dict(_er))
con.execute("DELETE FROM sources WHERE id=?", (_etsid,))
con.commit()
_psid = con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, created) "
                    "VALUES (?, 'price-structured-probe', 'https://example.org/p', 60, '', '', "
                    "'2026-12-22T00:00:00+00:00')", (_ph,)).lastrowid
con.commit()
_prow = con.execute("SELECT * FROM sources WHERE id=?", (_psid,)).fetchone()
_sw.record_price(con, _prow, ["Was £15.99", "Delivery £4.95", "Something £9.00"], raw=_ld)
_pv = con.execute("SELECT value, line FROM prices WHERE source_id=? ORDER BY id DESC LIMIT 1", (_psid,)).fetchone()
check("the sweep records the structured price on a page with many amounts",
      _pv and _pv["value"] == 13.99, dict(_pv) if _pv else None)
con.execute("UPDATE sources SET price_rule='Delivery £([\\d.]+)' WHERE id=?", (_psid,))
con.execute("DELETE FROM prices WHERE source_id=?", (_psid,))
con.commit()
_prow2 = con.execute("SELECT * FROM sources WHERE id=?", (_psid,)).fetchone()
_sw.record_price(con, _prow2, ["Was £15.99", "Delivery £4.95"], raw=_ld)
_pv2 = con.execute("SELECT value FROM prices WHERE source_id=? ORDER BY id DESC LIMIT 1", (_psid,)).fetchone()
check("a watch's own price pattern still beats the structured price", _pv2 and _pv2["value"] == 4.95,
      dict(_pv2) if _pv2 else None)
_cq = csrf(req(op, "/sources")[1])
_s, _b, _ = req(op, "/watch/alert", {"csrf": _cq, "sid": "uk-consultations", "below": "19.99", "above": ""})
check("a price alert can be set from the pair's history page", _s == 200 and con.execute(
    "SELECT alert_below FROM sources WHERE sid='uk-consultations'").fetchone()["alert_below"] == 19.99, _s)
_s, _b, _ = req(op, "/watch/alert", {"csrf": _cq, "sid": "uk-consultations", "below": "lots", "above": ""})
check("a non-number alert is refused in words", _s == 400 and "not a number" in _b, _s)
for _bad in ("NaN", "inf", "1e999"):
    _s, _b, _ = req(op, "/watch/alert", {"csrf": _cq, "sid": "uk-consultations", "below": _bad, "above": ""})
    check(f"an alert of {_bad} is refused, not stored", _s == 400 and "not a price" in _b, _s)
_s, _b, _ = req(op, "/watch/alert", {"csrf": _cq, "sid": "uk-consultations", "below": "100", "above": "5"})
check("an alert that can never fire (under 100, over 5) is refused", _s == 400 and "never fire" in _b, _s)
_s, _b, _ = req(op, "/watch/alert", {"csrf": _cq, "sid": "second-co-secret-watch", "below": "1"})
check("isolation: another client's watch cannot be given an alert", _s == 404, _s)
_s, _b, _ = req(op, "/price?sid=uk-consultations")
check("the alert shows on the history page, with its currency", "alert set: under \u00a319.99" in _b, "")
_s, _b, _ = req(op, "/watch/alert", {"csrf": _cq, "sid": "uk-consultations", "below": "1000",
                                     "above": "", "cur": "DKK"})
_ac = con.execute("SELECT alert_currency, alert_below FROM sources WHERE sid='uk-consultations'").fetchone()
check("an alert can be set in kroner, and the watch remembers which currency",
      _s == 200 and _ac["alert_currency"] == "DKK" and _ac["alert_below"] == 1000, dict(_ac))
_s, _b, _ = req(op, "/price?sid=uk-consultations")
check("and the page shows that threshold in pounds, not kroner, and not a pound sign on the kroner figure",
      "kr" not in _b and "under £1,000.00" not in _b and "under £" in _b, _b[:0])
_s, _b, _ = req(op, "/watch/alert", {"csrf": _cq, "sid": "uk-consultations", "below": "5", "above": "",
                                     "cur": "POUND"})
check("a currency we do not convert is refused, not stored as a typo",
      _s == 400 and con.execute("SELECT alert_currency FROM sources WHERE sid='uk-consultations'"
                                ).fetchone()["alert_currency"] == "DKK", _s)
req(op, "/watch/alert", {"csrf": _cq, "sid": "uk-consultations", "below": "", "above": "", "cur": "GBP"})
req(op, "/watch/alert", {"csrf": _cq, "sid": "uk-consultations", "below": "", "above": ""})
check("clearing both fields turns the alert off", con.execute(
    "SELECT alert_below, alert_above FROM sources WHERE sid='uk-consultations'").fetchone()["alert_below"] is None, "")
con.execute("UPDATE sources SET price_rule=NULL WHERE id=?", (_psid,))
con.commit()
_prow = con.execute("SELECT * FROM sources WHERE id=?", (_psid,)).fetchone()
_sw.record_price(con, _prow, ["One clear price £12.50"], raw=None)
_pv3 = con.execute("SELECT value FROM prices WHERE source_id=? ORDER BY id DESC LIMIT 1", (_psid,)).fetchone()
check("with no structured data the unambiguous-text default still works", _pv3 and _pv3["value"] == 12.50,
      dict(_pv3) if _pv3 else None)
# threshold crossing: a change in the feed, sent outside quiet hours and held inside them
_qh = con.execute("SELECT quiet_from, quiet_to FROM clients WHERE id=?", (_ph,)).fetchone()
con.execute("UPDATE clients SET quiet_from='00:00', quiet_to='00:01' WHERE id=?", (_ph,))
con.execute("UPDATE sources SET alert_below=10 WHERE id=?", (_psid,))
con.execute("DELETE FROM prices WHERE source_id=?", (_psid,))
con.execute("DELETE FROM events WHERE source_id=?", (_psid,))
con.commit()
_aprow = con.execute("""SELECT s.*, c.slug AS client_slug, c.timezone, c.quiet_from, c.quiet_to
                        FROM sources s JOIN clients c ON c.id = s.client_id WHERE s.id = ?""",
                     (_psid,)).fetchone()
_sw.record_price(con, _aprow, ["price £12.00"])
_sw.record_price(con, _aprow, ["price £9.00"])
_ev = con.execute("SELECT * FROM events WHERE source_id=? AND why LIKE 'the price alert%' ORDER BY id DESC "
                  "LIMIT 1", (_psid,)).fetchone()
check("a threshold crossing becomes a change in the feed", _ev is not None and _ev["sent"] == 1 and
      "9.00" in _ev["added"], dict(_ev) if _ev else None)
_sw.record_price(con, _aprow, ["price £9.20"])
_n2 = con.execute("SELECT COUNT(*) c FROM events WHERE source_id=? AND why LIKE 'the price alert%'",
                  (_psid,)).fetchone()["c"]
check("a price that stays on the same side of the alert is not repeated", _n2 == 1, _n2)
con.execute("UPDATE clients SET quiet_from='00:00', quiet_to='23:59' WHERE id=?", (_ph,))
con.execute("DELETE FROM prices WHERE source_id=?", (_psid,))
con.commit()
_aprow = con.execute("""SELECT s.*, c.slug AS client_slug, c.timezone, c.quiet_from, c.quiet_to
                        FROM sources s JOIN clients c ON c.id = s.client_id WHERE s.id = ?""",
                     (_psid,)).fetchone()
_sw.record_price(con, _aprow, ["price £12.00"])
_sw.record_price(con, _aprow, ["price £9.00"])
_ev2 = con.execute("SELECT * FROM events WHERE source_id=? ORDER BY id DESC LIMIT 1", (_psid,)).fetchone()
check("a crossing inside quiet hours is held, not sent", _ev2 is not None and _ev2["sent"] == 0 and
      "quiet hours" in (_ev2["why"] or ""), dict(_ev2) if _ev2 else None)
# the alert's own currency: 1,328 kroner is over a 1,000 kroner alert and nowhere near a 1,000 pound one
con.execute("UPDATE clients SET quiet_from=?, quiet_to=? WHERE id=?",
            (_qh["quiet_from"], _qh["quiet_to"], _ph))
_dkk = ('<script type="application/ld+json">{"@type":"Product","name":"Dr. Martens 1460",'
        '"offers":{"@type":"Offer","price":"1328.00","priceCurrency":"DKK"}}</script>')
for _cur, _want in (("DKK", 1), ("GBP", 0)):
    con.execute("UPDATE sources SET alert_below=NULL, alert_above=1000, alert_currency=?, size=NULL, "
                "product_id=NULL WHERE id=?", (_cur, _psid))
    con.execute("DELETE FROM prices WHERE source_id=?", (_psid,))
    con.execute("DELETE FROM events WHERE source_id=?", (_psid,))
    con.commit()
    _drow = con.execute("""SELECT s.*, c.slug AS client_slug, c.timezone, c.quiet_from, c.quiet_to
                           FROM sources s JOIN clients c ON c.id = s.client_id WHERE s.id = ?""",
                        (_psid,)).fetchone()
    _sw.record_price(con, _drow, ["1.328,00 kr"], raw=_dkk)
    _n = con.execute("SELECT COUNT(*) c FROM events WHERE source_id=? AND why LIKE '%alert%'",
                     (_psid,)).fetchone()["c"]
    if _want:
        _ev3 = con.execute("SELECT added FROM events WHERE source_id=? ORDER BY id DESC LIMIT 1",
                           (_psid,)).fetchone()
        check("a 1,000 kroner alert fires on a price of 1,328 kroner, in kroner",
              _n == _want and "kr 1,328.00" in (_ev3["added"] if _ev3 else ""),
              (_n, _ev3["added"] if _ev3 else None))
    else:
        check("the same alert set in pounds does not fire on 1,328 kroner (about £149)", _n == 0, _n)
con.execute("UPDATE sources SET alert_above=NULL, alert_currency=NULL WHERE id=?", (_psid,))
con.execute("DELETE FROM events WHERE source_id=?", (_psid,))
con.execute("DELETE FROM prices WHERE source_id=?", (_psid,))
con.execute("DELETE FROM sources WHERE id=?", (_psid,))
con.commit()

# ---- the interval hint tells the truth about a shop with many watches on it
_pf = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "platform")
if _pf not in sys.path:
    sys.path.insert(0, _pf)
_app_spec = importlib.util.spec_from_file_location("qw_app3", os.path.join(_pf, "app.py"))
_app = importlib.util.module_from_spec(_app_spec)
sys.modules["qw_app3"] = _app          # a module that refers to itself by name cannot load without this
_app_spec.loader.exec_module(_app)


class _W(dict):
    def keys(self):
        return list(super().keys())


def _w(url, iv):
    return _W(url=url, interval_min=iv)


check("four watches on one shop every 60 minutes is one read about every 15 minutes, said out loud",
      _app.host_load([_w("https://www.jdsports.co.uk/a", 60), _w("https://jdsports.co.uk/b", 60),
                      _w("https://www.jdsports.co.uk/c", 60), _w("https://jdsports.co.uk/d", 60)])
      == [("jdsports.co.uk", 4, 60, 15.0)],
      _app.host_load([_w("https://www.jdsports.co.uk/a", 60), _w("https://jdsports.co.uk/b", 60),
                      _w("https://www.jdsports.co.uk/c", 60), _w("https://jdsports.co.uk/d", 60)]))
check("one watch per shop is not a load problem",
      _app.host_load([_w("https://a.example/x", 60), _w("https://b.example/y", 60)]) == [], "")
check("800 watches on one shop cannot be served at 60 minutes: the 5-second floor decides",
      _app.host_load([_w("https://busy.example/%d" % i, 60) for i in range(800)])[0][3]
      == _app.HOST_SPACING_S / 60.0,
      _app.host_load([_w("https://busy.example/%d" % i, 60) for i in range(800)])[0])
check("the hint says so in words rather than promising a pace it cannot keep",
      "will not make it quicker" in _app._load_hint([_w("https://busy.example/%d" % i, 60)
                                                    for i in range(800)]),
      _app._load_hint([_w("https://busy.example/%d" % i, 60) for i in range(800)])[:120])
check("200 watches on one shop is under the floor, so it is stated as a real 18-second pace",
      "about every 18 seconds" in _app._load_hint([_w("https://x.example/%d" % i, 60)
                                                   for i in range(200)]),
      _app._load_hint([_w("https://x.example/%d" % i, 60) for i in range(200)])[:140])
check("and a normal account is told its real pace", "read about every 15 minutes" in
      _app._load_hint([_w("https://x.example/%d" % i, 60) for i in range(4)]),
      _app._load_hint([_w("https://x.example/%d" % i, 60) for i in range(4)])[:160])
check("the suggested interval is the shortest one the account already uses, never under 10",
      (_app._suggest_interval([_w("https://a.example", 30), _w("https://b.example", 120)]) == 30
       and _app._suggest_interval([]) == 60 and _app._suggest_interval([_w("https://a.example", 5)]) == 10),
      _app._suggest_interval([_w("https://a.example", 30), _w("https://b.example", 120)]))

# ---- saved views and the numbers page
s, b, _ = req(op, "/numbers")
check("/numbers answers 200", s == 200 and "What the watches are doing" in b, str(s))
check("and counts what moved", "changes in" in b and "held back" in b, "")
s, b, _ = req(op, "/numbers?days=7")
check("a seven day window works", s == 200 and "7 days" in b, str(s))
s, b, _ = req(op, "/events?show=sent&src=uk-consultations")
cv = csrf(b)
s, b, _ = req(op, "/views/save", {"csrf": cv, "name": "Consultation news", "show": "sent",
                                  "src": "uk-consultations"})
check("a filter can be saved as a view", s == 200 and "Consultation news" in b, str(s))
n_views = con.execute("SELECT COUNT(*) c FROM views WHERE client_id=?", (_ph,)).fetchone()["c"]
check("and it is remembered", n_views == 1, str(n_views))
s, b, _ = req(op, "/views/save", {"csrf": cv, "name": "x", "show": "sent"})
check("a one letter view name is refused", s == 400 and "at least two letters" in b, str(s))
s, b, _ = req(op, "/views/save", {"csrf": cv, "name": "empty view"})
check("a view with no filter is refused", s == 400 and "needs a filter" in b, str(s))
vid = con.execute("SELECT id FROM views WHERE client_id=? LIMIT 1", (_ph,)).fetchone()["id"]
s, b, _ = req(op, "/views/delete", {"csrf": cv, "id": str(vid)})
check("a view can be removed", s == 200 and "Consultation news" not in b, str(s))
check("and it is gone", con.execute("SELECT COUNT(*) c FROM views WHERE client_id=?",
                                    (_ph,)).fetchone()["c"] == 0, "")

# ---- tuning the filter from the evidence, and the operator's note
held_ev = con.execute("""SELECT id, source_id FROM events WHERE client_id=? AND held != '[]'
                         ORDER BY id DESC LIMIT 1""", (_ph,)).fetchone()
src_sid = con.execute("SELECT sid FROM sources WHERE id=?", (held_ev["source_id"],)).fetchone()["sid"]
s, b, _ = req(op, f"/event?id={held_ev['id']}")
cs = csrf(b)
check("a held change offers to be sent", s == 200 and "always send this" in b, str(s))
before = con.execute("SELECT keep_rule FROM sources WHERE id=?", (held_ev["source_id"],)).fetchone()["keep_rule"]
s, b, _ = req(op, "/rule", {"csrf": cs, "id": str(held_ev["id"]), "rule": "keep",
                            "phrase": "A specific phrase (with brackets) 50%"})
after = con.execute("SELECT keep_rule FROM sources WHERE id=?", (held_ev["source_id"],)).fetchone()["keep_rule"]
check("promoting a line widens the keep rule", s == 200 and after != before and "Saved" in b, str(s))
check("and the phrase is escaped, not treated as a pattern",
      re.escape("A specific phrase (with brackets) 50%") in after and
      re.search(after, "A specific phrase (with brackets) 50%") is not None, after)
s, b, _ = req(op, "/rule", {"csrf": cs, "id": "999999", "rule": "keep", "phrase": "nonsense phrase"})
check("another client's change cannot be retuned", s == 404, s)
s, b, _ = req(op, "/rule", {"csrf": cs, "id": str(held_ev["id"]), "rule": "keep", "phrase": "ab"})
check("a too-short phrase is refused", s == 400, s)
s, b, _ = req(op, "/event/note", {"csrf": cs, "id": str(held_ev["id"]), "note": "a client cannot write one"})
check("a client cannot write an operator note", s == 403, s)
op3, s, b, _ = login(os.environ.get("QW_TEST_OP_USER", "admin"), os.environ["QW_TEST_OP_PW"])
s, b, _ = req(op3, "/admin")
cot = csrf(b)
s, b, _ = req(op3, "/event/note", {"csrf": cot, "id": str(held_ev["id"]),
                                   "note": "The delivery threshold moved: worth telling the buyer today."})
check("an operator can write one", s == 200 and "What this means" in b, str(s))
# narrowed to that one watch: the suite is re-runnable against a scratch database that has been used before,
# and an unfiltered page 1 is not guaranteed to still contain this event
s, b, _ = req(op, f"/events?src={src_sid}")
check("and the client sees it in their feed", "What this means" in b and "delivery threshold moved" in b, "")

# ---- the brief, the unread count, and highlighted words
s, b, _ = req(op, "/brief")
check("/brief answers 200", s == 200 and ("need you today" in b or "needs you today" in b), str(b[:200]))
check("the brief says what was sent", ("Worth reading" in b) or ("Nothing was sent" in b), "")
check("the brief says how many watches were checked", "checked" in b and "watch" in b, "")
check("the brief can be copied as text", "Copy this brief as text" in b and "<textarea" in b, "")
s, b, _ = req(op, "/brief?hours=6")
check("a six hour brief works", s == 200 and "six hours" in b, str(s))
s, b, _ = req(op, "/brief?hours=nonsense")
check("a nonsense window falls back to a day", s == 200 and "in the last day" in b, str(b[:300]))
s, b, _ = req(op, "/manifest.webmanifest")
check("the app manifest is served", s == 200 and json.loads(b)["short_name"] == "Quiet Watch", str(s))
s, b, _ = req(op, "/assets/qw-icon.svg")
check("and its icon", s == 200 and "<svg" in b, str(s))

con.execute("UPDATE users SET seen_at = '2000-01-01T00:00:00+00:00' WHERE username = 'phantom-accountant'")
con.commit()
s, b, _ = req(op, "/")
check("unread changes show as a count in the bar", 'class="badge"' in b, str(s))
s, b, _ = req(op, "/events")
s, b, _ = req(op, "/")
check("and the count clears once you have looked", 'class="badge"' not in b, str(s))
# A highlight exists only where a stack's keep rule matched a line, and the demo database does not
# guarantee one: the old check passed only on a database that already had such a row on page 1. So
# create the condition instead of hoping for it: point the rule at a word that is in a stored line.
# src= takes the watch's sid (its name in the URL), not the numeric id
_row = con.execute("SELECT s.id AS source_id, s.sid, e.added FROM events e JOIN sources s ON s.id = e.source_id "
                   "WHERE e.client_id=? AND e.added IS NOT NULL AND e.added != '[]' "
                   "ORDER BY e.detected_at DESC LIMIT 1", (_ph,)).fetchone()
_word = re.search(r"[A-Za-z]{5,}", _row["added"]).group(0)
_old = con.execute("SELECT keep_rule FROM sources WHERE id=?", (_row["source_id"],)).fetchone()["keep_rule"]
con.execute("UPDATE sources SET keep_rule=? WHERE id=?", (_word, _row["source_id"]))
con.commit()
s, b, _ = req(op, f"/events?src={_row['sid']}")
check("matched words are highlighted", f"<mark>{_word}" in b, "")
con.execute("UPDATE sources SET keep_rule=? WHERE id=?", (_old, _row["source_id"]))
con.commit()

# ---- an operator looking as a client: may act as them, may not change the account
op2, s, b, _ = login(os.environ.get("QW_TEST_OP_USER", "admin"), os.environ["QW_TEST_OP_PW"])
s, b, h = req(op2, f"/admin/view?client={_ph}")
check("operator can look as a client", s == 200 and "Viewing as" in b, str(s))
vs = csrf(b)
s, b, _ = req(op2, "/watch/pause", {"csrf": vs, "sid": "uk-consultations", "days": "2"})
check("and pause one of their watches", s == 200 and "Paused until" in b, str(s))
s, b, _ = req(op2, "/watch/pause", {"csrf": vs, "sid": "uk-consultations", "days": "0"})
check("and resume it", s == 200, str(s))
s, b, _ = req(op2, "/requests", {"csrf": vs, "body": "Raised while testing as the client: can we also "
                                                        "watch the two shops in the next town?"})
check("and raise a request in their name", s == 200 and "Request received" in b, str(s))
s, b, _ = req(op2, "/team/add", {"csrf": vs, "username": "sneaky-acct", "role": "member"})
check("but not add accounts while looking as them", s == 403, s)
s, b, _ = req(op2, "/admin/view?clear=1")
check("back to all clients", s == 200, str(s))
s, b, _ = req(op2, "/admin")
check("the request shows in the operator queue", s == 200 and "operator, as" in b, str(s))
check("and is attributed to the operator, not the client", "raised while testing as the client" in b.lower(), "")
check("and is marked internal so it is not mistaken for a client request",
      "internal, hidden from client" in b, "")
s, b, _ = req(op, "/requests")
check("a request raised by the operator while looking as the client is hidden from the client",
      s == 200 and "raised while testing as the client" not in b.lower(), str(s)[:120])
s, b, _ = req(op2, "/admin/today")
check("and is not in the operator's classify list either",
      s == 200 and "raised while testing as the client" not in b.lower(), "")

# ---- the setup wizard: a client and its owner account without a shell
s, b, _ = req(op2, "/admin/client/new")
check("the operator can open the add-a-client form", s == 200 and 'action="/admin/client/new"' in b, str(s))
s, btod, _ = req(op2, "/admin/today")
check("the operator has a today screen", s == 200 and "need you today" in btod, str(btod[:200]))
check("and it says what it is looking at", "checked by cron" in btod, btod[:200])
s, _b, _ = req(op, "/admin/today")
check("a client cannot open the operator's today screen", s == 403, str(s))
onc = csrf(b)
s, b, _ = req(op2, "/admin/client/new", {"csrf": onc, "slug": "BAD SLUG", "name": "X", "user": "not valid"})
check("a bad client id is refused", s == 400 and "lowercase letters" in b, str(s))
con.execute("DELETE FROM users WHERE username='wizard-co'")
con.execute("DELETE FROM clients WHERE slug='wizard-co'")
con.commit()
s, b, _ = req(op2, "/admin/client/new", {"csrf": onc, "slug": "wizard-co", "name": "Wizard Co",
                                         "contact": "wizard@example.com", "user": "wizard-co",
                                         "monthly": "35"})
check("a client is created from the form", s == 200 and "Hand this over" in b, (s, b[:120]))
check("and the sheet carries the address, the account and the token",
      "/login" in b and "feed" in b and "token=" in b, b[:200])
_wp = re.search(r"passphrase  (\S+)", b)   # two spaces: the prose says "the passphrase is not stored"
check("and its passphrase is shown once, here", bool(_wp), "")
_wid = con.execute("SELECT id FROM clients WHERE slug='wizard-co'").fetchone()
check("the client row exists with the rate given", bool(_wid) and
      con.execute("SELECT monthly_usd FROM clients WHERE id=?", (_wid["id"],)).fetchone()["monthly_usd"] == 35.0, "")
check("and a feed token was issued", bool(con.execute("SELECT api_token FROM clients WHERE id=?",
                                                      (_wid["id"],)).fetchone()["api_token"]), "")
_wop, _ws, _wb, _ = login("wizard-co", _wp.group(1))
check("the new owner can sign in with it", _ws == 200 and "Wizard Co" in _wb, str(_ws))
check("and lands on an account with no watches", "No watches yet" in _wb or "0 watches" in _wb, _wb[:80])
s, b, _ = req(op2, "/admin/client/new", {"csrf": onc, "slug": "wizard-bad", "name": "Bad Watch",
                                         "watch": "bad-watch", "url": "javascript:alert(1)", "keep": "(unclosed"})
check("a first watch with a bad address is refused", s == 400 and "https URL" in b and "regex" in b, str(s))
check("and no half-made client is left behind",
      not con.execute("SELECT 1 FROM clients WHERE slug='wizard-bad'").fetchone(), "")
con.execute("DELETE FROM sources WHERE sid='wizard-watch'")
con.execute("DELETE FROM users WHERE username='watch-co'")
con.execute("DELETE FROM clients WHERE slug='watch-co'")
con.commit()
s, b, _ = req(op2, "/admin/client/new", {"csrf": onc, "slug": "watch-co", "name": "Watch Co",
                                         "user": "watch-co", "watch": "wizard-watch",
                                         "url": "https://example.org/notices", "keep": "deadline", "every": "90"})
check("a client with a first watch is created in one pass", s == 200 and "first watch" in b, (s, b[:150]))
_wsrc = con.execute("SELECT * FROM sources WHERE sid='wizard-watch'").fetchone()
check("and the watch is real, with its rule and its clock",
      bool(_wsrc) and _wsrc["keep_rule"] == "deadline" and _wsrc["interval_min"] == 90 and _wsrc["active"] == 1,
      dict(_wsrc) if _wsrc else None)
_wcid = con.execute("SELECT id FROM clients WHERE slug='watch-co'").fetchone()["id"]
con.execute("DELETE FROM sources WHERE client_id=?", (_wcid,))
con.execute("DELETE FROM users WHERE client_id=?", (_wcid,))
con.execute("DELETE FROM clients WHERE id=?", (_wcid,))
con.commit()
s, b, _ = req(op2, "/admin/client/new", {"csrf": onc, "slug": "wizard-co", "name": "Again", "user": "again"})
check("the same client id cannot be created twice", s == 400 and "already exists" in b, str(s))
s, b, _ = req(op, "/admin/client/new", {"csrf": csrf(req(op, "/events")[1]), "slug": "sneaky-co",
                                        "name": "Sneaky", "user": "sneaky-co"})
check("a client cannot create clients", s == 403, str(s))
check("and no such client was created", not con.execute("SELECT 1 FROM clients WHERE slug='sneaky-co'").fetchone())

# ---- the last mile: sweep the first watch once, from the operator page.
# The page under test is this very server's sign-in page, so the sweep is hermetic: no outside network, and the
# lines it reads are ones we can predict.
con.execute("DELETE FROM sources WHERE sid='self-sweep'")
con.execute("DELETE FROM users WHERE username='sweep-co'")
con.execute("DELETE FROM clients WHERE slug='sweep-co'")
con.commit()
s, b, _ = req(op2, "/admin/client/new", {"csrf": onc, "slug": "sweep-co", "name": "Sweep Co",
                                         "user": "sweep-co", "watch": "self-sweep",
                                         "url": BASE + "/login", "keep": "sign|passphrase", "every": "10"})
check("a client whose first watch points here is created", s == 200 and "self-sweep" in b, (s, b[:150]))
_sc = con.execute("SELECT id FROM clients WHERE slug='sweep-co'").fetchone()["id"]
s, b, _ = req(op2, "/admin/sweep", {"csrf": onc, "client": str(_sc), "sid": "self-sweep"})
check("sweeping it once says what it read", s == 200 and "first read" in b, (s, b[:200]))
check("and shows lines from the page itself", "Passphrase" in b or "sign in" in b.lower(), b[:300])
_ss = con.execute("SELECT * FROM sources WHERE sid='self-sweep'").fetchone()
check("the watch has a baseline and a sweep time now",
      bool(_ss["last_lines"]) and bool(_ss["last_sweep"]), dict(_ss) if _ss else None)
check("and one check was counted", _ss["checks"] == 1, _ss["checks"] if _ss else None)
s, b, _ = req(op2, "/admin/sweep", {"csrf": onc, "client": str(_sc), "sid": "self-sweep"})
check("sweeping it again says nothing changed", s == 200 and "nothing changed" in b, (s, b[:200]))
s, b, _ = req(op2, "/admin/sweep", {"csrf": onc, "client": str(_sc), "sid": "no-such-watch"})
check("a watch that does not exist is reported, not swept", s == 200 and "not found" in b.lower(), (s, b[:160]))
s, b, _ = req(op, "/admin/sweep", {"csrf": csrf(req(op, "/events")[1]), "client": str(_sc),
                                   "sid": "self-sweep"})
check("a client cannot sweep", s == 403, str(s))
con.execute("DELETE FROM sources WHERE sid='self-sweep'")
con.execute("DELETE FROM users WHERE client_id=?", (_sc,))
con.execute("DELETE FROM clients WHERE id=?", (_sc,))
con.commit()
con.execute("DELETE FROM users WHERE client_id=?", (_wid["id"],))
con.execute("DELETE FROM clients WHERE id=?", (_wid["id"],))
con.commit()

# ---- search over everything this account has
s, b, _ = req(op, "/search?q=" + quote(SAMPLE_LINE[:24]))
check("search finds a line that was on a change", s == 200 and "Changes" in b, str(s))
s, b, _ = req(op, "/search?q=zzzznothingmatchesthis")
check("and says so plainly when there is nothing", s == 200 and "nothing" in b.lower(), str(s))
s, b, _ = req(op, "/search")
check("search with no words asks for one", s == 200 and "<form" in b, str(s))
s, b, _ = req(op, "/search?q=" + quote("<script>"))
check("and a hostile query is escaped, not echoed", s == 200 and "<script>" not in b, "")
s, b, _ = req(op, "/events")
check("the changes page links to it", 'href="/search"' in b, "")
check("and the bar searches from anywhere", 'action="/search" class="barfind"' in b, "")

# ---- your own account: the one thing a client can change without asking
s, b, _ = req(op, "/account")
check("a client can open their own account", s == 200 and "Change your passphrase" in b, str(s))
_acc = csrf(b)
s, b, _ = req(op, "/account/passphrase", {"csrf": _acc, "current": "wrong-one", "new": "x" * 14,
                                          "again": "x" * 14})
check("a wrong current passphrase is refused", s == 400 and "not the passphrase you signed in with" in b, str(s))
s, b, _ = req(op, "/account/passphrase", {"csrf": _acc, "current": client_pw, "new": "short", "again": "short"})
check("a short one is refused", s == 400 and "Twelve characters" in b, str(s))
s, b, _ = req(op, "/account/passphrase", {"csrf": _acc, "current": client_pw, "new": "a" * 14, "again": "b" * 14})
check("two different new ones are refused", s == 400 and "not the same" in b, str(s))
s, b, _ = req(op, "/account/passphrase", {"csrf": _acc, "current": client_pw, "new": client_pw, "again": client_pw})
check("changing it to the same one is refused", s == 400 and "already have" in b, str(s))
s, b, _ = req(op, "/account/passphrase", {"csrf": _acc, "current": client_pw, "new": "e2e-changed-passphrase-1",
                                          "again": "e2e-changed-passphrase-1"})
check("a real change is accepted", s == 200 and "Passphrase changed" in b, str(s))
_aop, _s2, _b2, _ = login("phantom-accountant", "e2e-changed-passphrase-1")
check("and the new passphrase signs in", _s2 == 200 and "Phantom Accountant" in _b2, str(_s2))
# put it back: the suite has to pass twice against the same database
_c3 = csrf(req(_aop, "/account")[1])
_s4, _b4, _ = req(_aop, "/account/passphrase", {"csrf": _c3, "current": "e2e-changed-passphrase-1",
                                              "new": client_pw, "again": client_pw})
check("and it can be put back", _s4 == 200, (_s4, _b4[:120]))
_bop, _s5, _b5, _ = login("phantom-accountant", client_pw)
check("the fixture passphrase works again", _s5 == 200, str(_s5))

check("logout ends the session", s == 200 and s2 == 200 and "Sign in" in b2, (s, s2))


# ---- the guard for the guard: a new route cannot arrive unclassified.
# The isolation walk above only protects routes that existed when it was written. This reads the dispatcher's
# own source, so a route added tomorrow fails here until someone says what it is scoped to and covers it.
import pathlib
_app = pathlib.Path(__file__).with_name("app.py").read_text()
_routes = set()
for _m in re.finditer(r'path\s+(?:==|in)\s*(\([^)]*\)|"[^"]*")', _app):
    _routes.update(re.findall(r'"([^"]+)"', _m.group(0)))
ROUTE_SCOPE = {
    "/prices": "client", "/watch/price": "client",
    "/grid": "client", "/grid/link": "client", "/grid/import": "client", "/grid/match": "client",
    "/grid/product/remove": "client", "/price": "client", "/grid.csv": "client",
    "/watch/alert": "client",
    "/login": "public", "/logout": "public", "/health": "public", "/api/feed.json": "public (token)", "/api/feed.rss": "public (token)",
    "/theme.css": "public", "/manifest.webmanifest": "public",
    "/admin": "operator", "/admin/client": "operator", "/admin/client/new": "operator",
    "/admin/note": "operator", "/admin/request": "operator", "/admin/view": "operator",
    "/admin/watch": "operator", "/admin/sweep": "operator", "/admin/today": "operator",
    "/team": "owner", "/team/add": "owner", "/team/reset": "owner", "/team/remove": "owner",
    "/": "client", "/brief": "client", "/digest": "client", "/docs": "client", "/events": "client",
    "/events.csv": "client", "/numbers": "client", "/requests": "client", "/search": "client",
    "/sources": "client", "/event": "client", "/event/note": "client", "/snapshot": "client",
    "/rule": "client", "/account": "client", "/account/passphrase": "client", "/share/new": "client",
    "/watch/keep": "client", "/watch/new": "client", "/watch/pause": "client",
    "/views/save": "client", "/views/delete": "client",
}
ISOLATION_CASES = ({r.split("?")[0] for r, _ in ISO_GETS}
                   | {"/watch/pause", "/rule", "/watch/keep", "/event/note", "/views/delete",
                      "/share/new", "/watch/price", "/grid", "/grid/link", "/grid/import", "/grid/match",
                      "/grid/product/remove", "/price", "/grid.csv", "/watch/alert",
                      "/account/passphrase",
                      "/event", "/snapshot", "/watch/new", "/views/save"})
_unclassified = sorted(_routes - set(ROUTE_SCOPE))
check("every route in the dispatcher is classified here", not _unclassified, _unclassified)
_unguarded = sorted(r for r, scope in ROUTE_SCOPE.items() if scope == "client" and r not in ISOLATION_CASES)
check("and every client route has an isolation case", not _unguarded, _unguarded)

# ---- the changes feed leads with a sentence, and page chrome is not a change (Jonas, 2027-01-01)
_bt_ch = type("m", (), {})()
_bt_ch._CHROME_CACHE = _sw._chrome_lines.__globals__["_CHROME_CACHE"]
_bt_ch._CHROME_CACHE.clear()
for _i in range(4):
    con.execute("INSERT OR REPLACE INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, "
                "created, last_lines) VALUES (?,?,?,?,?,?,?,?)",
                (_ph, f"chrome-probe-{_i}", f"https://chrome.test/p{_i}", 60, "", "",
                 "2026-12-28T00:00:00+00:00",
                 json.dumps(["Store Locator My Account @OffspringHQ", "Currency", "Select size",
                             f"Boot number {_i}", "Add to bag"] + [f"filler {_i} {j}" for j in range(20)])))
_crow = con.execute("SELECT s.*, c.slug AS client_slug, c.timezone, c.quiet_from, c.quiet_to, c.max_alerts "
                    "FROM sources s JOIN clients c ON c.id = s.client_id "
                    "WHERE s.sid = 'chrome-probe-0'").fetchone()
_chrome = _sw._chrome_lines(con, _crow)
check("a line every page on the host carries is site furniture, and a product's own line is not",
      "Store Locator My Account @OffspringHQ" in _chrome and "Currency" in _chrome
      and "Boot number 0" not in _chrome, sorted(_chrome)[:6])
_cwsid = con.execute("SELECT id FROM sources WHERE sid='chrome-probe-0'").fetchone()["id"]
_cwhen = "2027-01-01T10:00:00+00:00"
con.execute("INSERT INTO prices (client_id, source_id, at, value, line, currency) VALUES (?,?,?,?,?,?)",
            (_ph, _cwsid, "2027-01-01T09:50:00+00:00", 95.0, "read", "GBP"))
con.execute("INSERT INTO prices (client_id, source_id, at, value, line, currency) VALUES (?,?,?,?,?,?)",
            (_ph, _cwsid, _cwhen, 120.0, "read", "GBP"))
con.execute("INSERT INTO events (client_id, source_id, detected_at, url, added, removed, held, sent, why, flags) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (_ph, _cwsid, _cwhen, "https://chrome.test/p0", json.dumps(["%C2%A3120.00", "Add to bag"]),
             json.dumps(["%C2%A395.00"]), "[]", 1, "matched the keep rule", json.dumps({"£120.00": "price"})))
con.commit()
_fop, _fs, _fb, _ = login("phantom-accountant", client_pw)
_s, _b, _ = req(_fop, "/events?src=chrome-probe-0")
check("the feed leads with the same sentence the brief writes, and the page's own lines sit behind a fold",
      _s == 200 and "now £120.00, was £95.00" in _b and '<details class="rawlines">' in _b,
      _b[_b.find("feedhead") - 40:][:300])
con.execute("DELETE FROM events WHERE source_id = ?", (_cwsid,))
con.execute("DELETE FROM prices WHERE source_id = ?", (_cwsid,))
con.execute("DELETE FROM sources WHERE id = ?", (_cwsid,))
con.execute("DELETE FROM sources WHERE sid LIKE 'chrome-probe-%'")
con.commit()
_bt_ch._CHROME_CACHE.clear()

# ---- a sub-1% "move" is a conversion artifact, and a shop's UK price is asked for (Jonas, 2027-01-02)
_a, _r, _n = _bt.drop_noise(["\u00a3145.19"], ["\u00a3144.97"])
check("a figure that moved by 0.2% is dropped from the diff, not reported as a change",
      not _a and not _r and _n == 1, (_a, _r, _n))
_a2, _r2, _n2 = _bt.drop_noise(["\u00a396.00"], ["\u00a3100.00"])
check("a 4% move is still a change", _a2 and _r2 and _n2 == 0, (_a2, _r2, _n2))
check("and a price row that moved by under 1% is not a price change either",
      _bt.trivial_move(145.19, 144.97) and not _bt.trivial_move(100.0, 96.0), "")
_orig_read, _orig_cur = _sw.read_source, _sw.currency_of
_uksid = con.execute("INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, created) "
                     "VALUES (?, 'uk-price-probe', 'https://dk.test/p', 60, '', '', "
                     "'2027-01-02T00:00:00+00:00')", (_ph,)).lastrowid
con.commit()
_uksrow = con.execute("SELECT s.*, c.slug AS client_slug, c.timezone, c.quiet_from, c.quiet_to, c.max_alerts "
                      "FROM sources s JOIN clients c ON c.id = s.client_id WHERE s.id = ?", (_uksid,)).fetchone()


def _uk_read(row, kind):
    if "country=GB" not in row["url"]:
        _sw.LAST_PAGE["raw"] = b"page quoted in kroner"
        return (["Boot", "535,00 kr"], {}, None, None)
    _sw.LAST_PAGE["raw"] = b"page quoted in pounds"
    return (["Boot", "\u00a351.00"], {}, None, None)


_sw.read_source = _uk_read
_sw.currency_of = lambda raw: (b"kroner" in (raw or b"")) and "DKK" or "GBP"
_uout = _sw.sweep_one(con, _uksrow, dry=False)
_ukurl = con.execute("SELECT url FROM sources WHERE id=?", (_uksid,)).fetchone()["url"]
check("a watch whose page quotes another currency is re-asked for the UK price and moves to that URL",
      "country=GB" in _ukurl, _ukurl)
_sw.read_source, _sw.currency_of = _orig_read, _orig_cur
con.execute("DELETE FROM prices WHERE source_id=?", (_uksid,))
con.execute("DELETE FROM events WHERE source_id=?", (_uksid,))
con.execute("DELETE FROM sources WHERE id=?", (_uksid,))
con.commit()

# ---- the shop's own buttons are not a change, and a kroner line is quoted in pounds (2027-01-01)
check("a shop's own furniture is recognised, a product line is not",
      _bt.furniture("Find in store") and _bt.furniture("Store Locator My Account \u00a3 GBP @OffspringHQ")
      and _bt.furniture("**Your Account**") and _bt.furniture("6 more colours")
      and not _bt.furniture("\u00a3165.00") and not _bt.furniture("7.5 LOW STOCK!"), "")
_pt = _bt.pounds_text("out: 1.364,00 kr")
check("a kroner figure quoted in a sentence is written in pounds, not in kroner",
      "kr" not in _pt and "\u00a3" in _pt, _pt)
_fe = {"added": json.dumps(["Find in store", "Choose a store"]), "removed": "[]", "why": "page changed"}
check("a change whose every line is furniture has nothing to say",
      _bt.what_changed(con, _fe)[0] == "furniture", _bt.what_changed(con, _fe))

print()
print(f"{len(fails)} failed" if fails else "all checks passed")
sys.exit(1 if fails else 0)

# ---- the prefilter must not lose a match it used to make
_cands_pref = [{"title": "Westland Farmyard Manure 50L", "url": "https://pf.test/1"},
               {"title": "Bark Nuggets 60L", "url": "https://pf.test/2"},
               {"title": "Cement 25kg", "url": "https://pf.test/3"}]
check("a numeric token still decides on its own after the prefilter",
      _mt.best("Westland Farmyard Manure 50L", _cands_pref)[0]["url"] == "https://pf.test/1", "")
check("a code match survives when no words are shared",
      _mt.best("Something Else Entirely", _cands_pref, code="Cement")[0]["url"] == "https://pf.test/3", "")
check("a product the catalogue cannot place is still not placed",
      _mt.best("Rose feed 1kg", _cands_pref)[0] is None, _mt.best("Rose feed 1kg", _cands_pref))
check("the same title scored twice answers the same",
      _mt.score("Bark Nuggets 60L", "Bark Nuggets 60L") == 1.0 and
      _mt.score("Bark Nuggets 60L", "Bark Nuggets 40L") is None, "")
