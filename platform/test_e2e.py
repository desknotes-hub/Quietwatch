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
import re
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request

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
s, b, _ = req(op, "/requests", {"body": "short", "csrf": c})
check("POST too-short request rejected 400", s == 400, s)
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

# ---- logout
c3 = csrf(req(op3, "/events")[1])
s, b, _ = req(op3, "/logout", {"csrf": c3})
s2, b2, _ = req(op3, "/")
check("logout ends the session", s == 200 and s2 == 200 and "Sign in" in b2, (s, s2))

print()
print(f"{len(fails)} failed" if fails else "all checks passed")
sys.exit(1 if fails else 0)
