#!/usr/bin/env python3
"""Fill the phantom client with a full set of records so every page has something real to show.

This is demo data and says so: the client it fills is the phantom internal-test account, every event carries
`why` text that reads like a working note, and timestamps are relative to the run so the pages never look
months old. Rerunning replaces the demo rows rather than piling duplicates on top.

What it exercises, deliberately, so a viewer sees the whole product at once:
  * five watches with different intervals and keep/drop rules
  * events with lines added, lines removed, and lines held back by the drop rule, some inside quiet hours
  * both sent and held records, so the "what we did not send" claim is visible rather than asserted
  * requests in every status (new, quoted, accepted, shipped, declined) across all four price levels
  * operator notes, which are the answer to "why did this change"

Usage:  python3 platform/demo.py            # fill
        python3 platform/demo.py --clear    # remove the demo rows again
"""
import argparse
import json
import os
import secrets
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("QW_DB") or os.path.join(HERE, "data", "quietwatch.db")
SLUG = "phantom-accountant"
DEMO_NAME = "Phantom Accountant LLP (demo)"
DEMO_PLAN = (199, 25)
MEMBER = "books-at-phantom"

WATCHES = [
    ("uk-consultations", "https://www.gov.uk/government/consultations", 60, "consultation|call for evidence",
     "cookie|accept|reject|show all|hide all", "any consultation that touches company reporting or audit"),
    ("companies-house-filings",
     "https://find-and-update.company-information.service.gov.uk/company/00102498/filing-history", 360,
     "accounts|confirmation|appointment|termination", "cookie|sign in",
     "a client's own filing history, watched for late accounts"),
    ("hmrc-manuals", "https://www.gov.uk/government/collections/hmrc-manuals", 240, "manual|update|capital allowances",
     "cookie|accept|reject", "the manuals move without announcements, which is the whole problem"),
    ("frc-news", "https://www.frc.org.uk/news-and-events/news", 180, "consultation|standard|amend",
     "cookie|subscribe|newsletter", "FRC is the leading indicator for the audit side"),
    ("uk-announcements", "https://www.gov.uk/government/announcements", 120, ".",
     "cookie|accept|reject", "baseline: everything, so the filter can be tuned down later"),
]

# (source sid, minutes ago, added[], removed[], held[], sent, why)
EVENTS = [
    ("uk-consultations", 95,
     ["Reforms to the Employment Tribunal",
      "Make Work Pay: duty to inform workers of right to join a union",
      "Deadline for responses: 19 February 2027"],
     [], ["Two consultations about fishing quotas", "One about rail franchising"], 1,
     "matched 'call for evidence' and named company reporting"),
    ("companies-house-filings", 260,
     ["Confirmation statement made on 2026-12-21 with no updates"],
     ["Confirmation statement made on 2025-12-19"], [], 1,
     "a filing landed: confirmation statement"),
    ("hmrc-manuals", 320,
     ["CA23010 - Capital allowances: plant and machinery: scope (updated 2026-12-21)"],
     [], ["Cookie notice reworded", "Navigation: 'Guidance' renamed"], 1,
     "manual page changed on a paragraph the rule cares about"),
    ("frc-news", 400,
     ["FRC refreshes guidance on preliminary announcements under UK Listing Rules and publishes conforming amendments to auditing standards"],
     [], ["Subscribe to our newsletter", "Cookie preferences"], 1,
     "amendment published; this is the kind of thing clients ask about a week late"),
    ("uk-announcements", 470,
     ["HMRC publishes revised guidance index for December"],
     [], ["Three items about farming subsidies", "One about MOT testing"], 1,
     "baseline watch, filter still wide on purpose"),
    ("uk-consultations", 620,
     ["Consultation outcome: audit reform - next steps published"],
     ["Consultation outcome: audit reform - initial views"], [], 1,
     "outcome replaced the earlier page: one line added, one removed"),
    ("hmrc-manuals", 700,
     [], [], ["Five 'you have 3 new messages' banners", "Cookie banner"], 0,
     "held inside quiet hours: nothing was sent between 18:00 and 07:00"),
    ("companies-house-filings", 760,
     ["Appointment of Mr Daniel Okafor as director"],
     [], ["Termination of appointment of Mrs Priya Shah as director"], 1,
     "director change: two lines, one in, one out"),
    ("frc-news", 900,
     ["FRC publishes perspectives on audit and corporate reporting developments"],
     [], ["Event: 'Audit conference 2026' banner"], 1,
     "annual review is named in the keep rule"),
    ("uk-announcements", 1080,
     ["Energy leads government’s drive to reindustrialise Britain"],
     [], ["Cookie banner", "Skip to main content"], 1,
     "baseline watch; the deadline is the sort of thing worth an early warning"),
    ("hmrc-manuals", 1250,
     ["BIM35010 - Intangible assets: introduction (updated 2026-12-20)"],
     [], [], 1, "manual paragraph changed"),
    ("uk-consultations", 1500,
     ["Consultation opened: mandatory professional body supervision"],
     [], ["'Show all' control", "Cookie banner"], 1,
     "consultation opened; matches the keep rule"),
    ("companies-house-filings", 1700,
     ["Accounts for a dormant company made up to 2026-03-31 filed"],
     [], [], 1, "accounts filed: four months after the period end"),
    ("frc-news", 1900,
     [], [], ["Newsletter signup", "Accessibility statement"], 0,
     "only noise changed: every line matched the drop rule"),
    ("uk-announcements", 2200,
     ["Fosse Green Energy development consent decision announced"],
     [], ["Two items about export licensing"], 1, "baseline watch"),
    ("hmrc-manuals", 2600,
     ["CFM21015 - Company taxation manual: loss relief (updated 2026-12-18)"],
     [], [], 1, "manual paragraph changed"),
    ("uk-consultations", 2900,
     ["Closed consultation: simplifying non-financial reporting"],
     [], ["Cookie banner"], 1, "consultation closed: the follow-up is the thing to watch next"),
    ("companies-house-filings", 3300,
     ["Confirmation statement made on 2026-12-15 with updates"],
     ["Confirmation statement made on 2025-12-12"], [], 1,
     "confirmation statement with updates, not the no-change kind"),
]

# (minutes ago, asked_by, body, level, quote, status, resolution)
REQUESTS = [
    (2880, "phantom-accountant",
     "Can you also tell me when the filing history shows a change of accounting reference date? "
     "Right now I only see the confirmation statement.", "L1", 0, "shipped",
     "keep rule widened to 'accounting reference|confirmation' on 2026-12-20; no extra charge"),
    (1400, "phantom-accountant",
     "I would like the alerts to reach our practice management system. We use Karbon, which can take a "
     "webhook. Can you push there instead of me reading the page?", "L3", 120, "accepted",
     "quoted as one adapter, quarterly billing; agreed 2026-12-21, build starts after the pilot"),
    (420, "phantom-accountant",
     "The HMRC manual watch is too noisy: I get page furniture changes. Only tell me when a paragraph "
     "under capital allowances changes.", "L1", 0, "quoted",
     "drop rule extended and the keep rule narrowed; it is a ten minute edit, no charge, waiting on their yes"),
    (120, "phantom-accountant",
     "Could the daily page show a short 'what to do about it' line for each change? Written by you, not a "
     "template.", "L4", 900, "new",
     "needs editorial judgement on every event, priced as a monthly retainer rather than a one-off"),
]

NOTES = [
    (2800, "Pilot started. Five watches, quiet hours 18:00-07:00 Copenhagen, alerts to Jonas only until the "
                "client confirms the filter is right."),
    (600, "Client said the quiet hours held exactly the right things and asked to keep them. Do not widen "
               "the window without asking."),
    (200, "Karbon webhook accepted at L3. Keep it behind the same token path so a change of system is a "
               "config edit, not a rebuild."),
]


def add_member(con, cid, username=None):
    """A second pair of eyes in the demo: clients ask for this on day one, and an empty Team page shows
    nothing. The passphrase is printed once, like a real one."""
    import sys as _sys
    _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from seed import passphrase, hash_pw
    username = username or MEMBER
    row = con.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if row:
        return None
    pw = passphrase()
    salt, h = hash_pw(pw)
    con.execute("""INSERT INTO users (client_id, username, pw_salt, pw_hash, is_operator, role, created)
                   VALUES (?,?,?,?,0,'member',?)""",
                (cid, username, salt, h,
                 datetime.now(timezone.utc).isoformat(timespec="seconds")))
    con.commit()
    return pw


def ensure_demo_columns(con):
    """A script that writes a column must be able to create it: this is the third time in this session that
    a fresh database broke a writer because the column was added somewhere else."""
    for table in ("events", "requests", "client_notes"):
        cols = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        if "demo" not in cols:
            con.execute(f"ALTER TABLE {table} ADD COLUMN demo INTEGER NOT NULL DEFAULT 0")
    con.commit()


def connect():
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def clear(con, cid, everything=False):
    """Remove only the rows this script wrote.

    Learned the hard way: clearing the whole client wiped a request an operator had raised while testing
    view-as, and a pause note, because the demo owned the account rather than its own rows. A demo that
    destroys real activity is worse than no demo.
    """
    for table in ("events", "requests", "client_notes"):
        con.execute(f"DELETE FROM {table} WHERE client_id = ?" + ("" if everything else " AND demo = 1"), (cid,))
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='products'").fetchone():
        con.execute("DELETE FROM products WHERE client_id = ?" + ("" if everything else " AND demo = 1"),
                    (cid,))
        con.execute("UPDATE sources SET product_id = NULL WHERE client_id = ?", (cid,))
    con.commit()


def fill(con):
    row = con.execute("SELECT * FROM clients WHERE slug = ?", (SLUG,)).fetchone()
    if not row:
        print(f"no client {SLUG}: run platform/seed.py first", file=sys.stderr)
        return 1
    cid = row["id"]
    ensure_demo_columns(con)
    con.execute("""UPDATE clients SET name = ?, status = 'pilot', setup_usd = 199, monthly_usd = 25,
                   quiet_from = '18:00', quiet_to = '07:00', max_sources = 25, max_alerts = 10
                   WHERE id = ?""", (DEMO_NAME, cid))
    if not row["api_token"]:
        con.execute("UPDATE clients SET api_token = ? WHERE id = ?", (secrets.token_urlsafe(24), cid))
    clear(con, cid)

    base = datetime.now(timezone.utc)
    def when(mins):
        return (base - timedelta(minutes=mins)).isoformat(timespec="seconds")

    ids = {}
    for sid, url, interval, keep, drop, note in WATCHES:
        con.execute("""INSERT INTO sources (client_id, sid, url, interval_min, keep_rule, drop_rule, note,
                       active, created) VALUES (?,?,?,?,?,?,?,1,?)
                       ON CONFLICT(client_id, sid) DO UPDATE SET url = excluded.url,
                       interval_min = excluded.interval_min, keep_rule = excluded.keep_rule,
                       drop_rule = excluded.drop_rule, note = excluded.note""",
                    (cid, sid, url, interval, keep, drop, note, when(4300)))
        ids[sid] = con.execute("SELECT id FROM sources WHERE client_id = ? AND sid = ?",
                               (cid, sid)).fetchone()["id"]

    for ev in EVENTS:
        # seven fields historically; an eighth, optional one carries the label -> URL map so the demo's
        # lines are clickable on the change page the same way a swept page's lines are
        sid, mins, added, removed, held, sent, why = ev[:7]
        links = ev[7] if len(ev) > 7 else {}
        url = con.execute("SELECT url FROM sources WHERE id = ?", (ids[sid],)).fetchone()["url"]
        con.execute("""INSERT INTO events (client_id, source_id, detected_at, url, added, removed, held,
                       sent, why, links, demo) VALUES (?,?,?,?,?,?,?,?,?,?,1)""",
                    (cid, ids[sid], when(mins), url, json.dumps(added), json.dumps(removed),
                     json.dumps(held), sent, why, json.dumps(links)))

    for mins, who, body, level, quote, status, resolution in REQUESTS:
        closed = when(mins - 60) if status in ("shipped", "declined") else None
        con.execute("""INSERT INTO requests (client_id, asked_at, asked_by, body, level, quote_usd,
                       status, resolution, closed_at, demo) VALUES (?,?,?,?,?,?,?,?,?,1)""",
                    (cid, when(mins), who, body, level, quote, status, resolution, closed))

    for mins, body in NOTES:
        con.execute("INSERT INTO client_notes (client_id, at, body, demo) VALUES (?,?,?,1)",
                    (cid, when(mins), body))

    pw = add_member(con, cid)
    con.commit()
    n = lambda t: con.execute(f"SELECT COUNT(*) c FROM {t} WHERE client_id = ?", (cid,)).fetchone()["c"]
    print(f"demo filled for {SLUG}: {n('sources')} watches, {n('events')} events "
          f"({con.execute('SELECT COUNT(*) c FROM events WHERE client_id=? AND sent=0', (cid,)).fetchone()['c']} held), "
          f"{n('requests')} requests, {n('client_notes')} notes")
    if pw:
        print(f"  member account signed in as {MEMBER}: {pw}   (role: member, cannot manage the team)")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clear", action="store_true", help="remove the demo rows instead of filling")
    ap.add_argument("--db", default=None)
    a = ap.parse_args()
    global DB
    DB = a.db or DB
    if not os.path.exists(DB):
        print(f"no database at {DB}: run platform/seed.py first", file=sys.stderr)
        return 1
    con = connect()
    row = con.execute("SELECT id FROM clients WHERE slug = ?", (SLUG,)).fetchone()
    if a.clear:
        if row:
            clear(con, row["id"])
            print(f"cleared demo rows for {SLUG}")
        return 0
    return fill(con)


if __name__ == "__main__":
    sys.exit(main())
