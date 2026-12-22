#!/usr/bin/env python3
"""Build each client's morning brief once a day, in their own timezone.

Email is not the delivery model, so this does not send anything: it writes the brief down at the client's
07:30 and leaves it waiting for them. That turns "you have to remember to look" into "there is something
waiting", and it gives the archive a dated copy of what we said on a given morning, which is the thing a
client asks about when they disagree.

Run every 15 minutes from cron. It is idempotent: one digest per client per local day, ever.
"""
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("QW_DB") or os.path.join(os.path.dirname(HERE), "platform", "data", "quietwatch.db")
SEND_HOUR = 7          # local hour the brief is built for
WINDOW_MIN = 90        # how late the job may still build it


def log(msg):
    print(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')}Z {msg}", flush=True)


def local_now(tzname):
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo(tzname or "Europe/Copenhagen"))
    except Exception:
        return datetime.now(timezone.utc)


def build(con, client, now_local):
    day = now_local.strftime("%Y-%m-%d")
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="seconds")
    rows = con.execute("""SELECT e.*, s.sid AS sid FROM events e LEFT JOIN sources s ON s.id = e.source_id
                          WHERE e.client_id = ? AND e.detected_at >= ?
                          ORDER BY e.sent DESC, e.detected_at DESC""",
                       (client["id"], cutoff)).fetchall()
    sent = [r for r in rows if r["sent"]]
    held = [r for r in rows if not r["sent"]]
    sources = con.execute("SELECT * FROM sources WHERE client_id = ? AND active = 1",
                          (client["id"],)).fetchall()
    lines = [f"Quiet Watch · {now_local.strftime('%A %-d %B')}", ""]
    if sent:
        lines.append(f"{len(sent)} thing{'s' if len(sent) != 1 else ''} worth reading:")
        for r in sent[:12]:
            added = json.loads(r["added"] or "[]")
            body = added[0] if added else (r["why"] or "the page changed")
            lines.append(f"  · {r['sid'] or 'watch'}: {body[:140]}")
            if len(added) > 1:
                lines.append(f"    and {len(added) - 1} more line(s) on that page")
    else:
        lines.append("Nothing was sent. Every watch was checked and found unchanged.")
    lines.append("")
    lines.append(f"{len(sources)} watches, {len(rows)} change(s), {len(held)} held back by your rules.")
    dated = [l for r in rows for l, t in (json.loads(r["flags"] or "{}") or {}).items() if t == "deadline"]
    if dated:
        lines.append("")
        lines.append("With a date on it:")
        for d in dated[:6]:
            lines.append(f"  · {d[:140]}")
    body = "\n".join(lines)
    con.execute("""INSERT INTO digests (client_id, day, at, body) VALUES (?,?,?,?)
                   ON CONFLICT(client_id, day) DO NOTHING""",
                (client["id"], day, datetime.now(timezone.utc).isoformat(timespec="seconds"), body))
    con.commit()
    return body


def main():
    if not os.path.exists(DB):
        print(f"no database at {DB}", file=sys.stderr)
        return 1
    con = sqlite3.connect(DB, timeout=20)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS digests (id INTEGER PRIMARY KEY,
                   client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                   day TEXT NOT NULL, at TEXT NOT NULL, body TEXT NOT NULL, opened_at TEXT,
                   UNIQUE (client_id, day))""")
    con.commit()
    made = 0
    for client in con.execute("SELECT * FROM clients WHERE status != 'closed'").fetchall():
        now_local = local_now(client["timezone"])
        due = now_local.replace(hour=SEND_HOUR, minute=30, second=0, microsecond=0)
        if not (due <= now_local <= due + timedelta(minutes=WINDOW_MIN)):
            if os.environ.get("QW_DIGEST_FORCE") not in ("1", "true"):
                continue        # outside the morning window, and nobody asked for it now
        day = now_local.strftime("%Y-%m-%d")
        if con.execute("SELECT 1 FROM digests WHERE client_id = ? AND day = ?",
                       (client["id"], day)).fetchone():
            continue
        build(con, client, now_local)
        made += 1
        log(f"{client['slug']}: built the {now_local:%H:%M} brief")
    log(f"built {made} digest(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
