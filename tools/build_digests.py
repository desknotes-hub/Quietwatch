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
_PLATFORM = os.path.join(os.path.dirname(HERE), "platform")
sys.path.insert(0, _PLATFORM)
import brieftext  # noqa: E402  the same one-sentence-per-change the live Brief page prints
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


# A page that answered with a bot wall is not a change, and it is not news either. These lines were being
# printed as "2 things worth reading: Title: Just a moment..." on the morning the client was told to read it.
WALL_LINES = ("just a moment", "performing security verification", "target url returned error",
              "checking your browser", "enable javascript and cookies", "verify you are not a bot",
              "attention required", "access denied")


def is_wall(added):
    return any(any(m in (line or "").lower() for m in WALL_LINES) for line in (added or [])[:6])


def build(con, client, now_local, day=None):
    """Write the morning brief.

    Same shape as the live Brief page, on purpose: the verdict first, then the only two things that need a
    person (a watch that cannot be read, a line with a date on it), then one line per sent change, then the
    numbers. The old version listed change cards as prose and led with whatever the newest page happened to say,
    which on this database meant "Title: Just a moment..." twice.
    """
    day = day or now_local.strftime("%Y-%m-%d")
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="seconds")
    rows = con.execute("""SELECT e.*, s.sid AS sid, s.product_id, p.name AS product_name FROM events e
                          LEFT JOIN sources s ON s.id = e.source_id
                          LEFT JOIN products p ON p.id = s.product_id
                          WHERE e.client_id = ? AND e.detected_at >= ?
                          ORDER BY e.sent DESC, e.detected_at DESC""",
                       (client["id"], cutoff)).fetchall()
    sent = [r for r in rows if r["sent"]]
    held = [r for r in rows if not r["sent"]]
    sources = con.execute("SELECT * FROM sources WHERE client_id = ? AND active = 1",
                          (client["id"],)).fetchall()
    unreadable = [s for s in sources if "error_kind" in s.keys() and s["error_kind"]]
    walls = [r for r in sent if is_wall(json.loads(r["added"] or "[]"))]
    readable = [r for r in sent if r not in walls]
    dated = [(r, line) for r in rows
             for line, tag in (json.loads(r["flags"] or "{}") or {}).items() if tag == "deadline"]

    needs = len(unreadable) + len(dated)
    if needs:
        verdict = f"{needs} thing{'s' if needs != 1 else ''} need{'s' if needs == 1 else ''} you today"
    else:
        verdict = "Nothing needs you today"
    newest = (max((r["detected_at"] for r in rows), default="") or "").replace("T", " ")[:16]
    lines = [f"Quiet Watch · {now_local.strftime('%A %-d %B')}", "", verdict + ".", ""]
    lines.append(f"{len(sources)} watch{'es' if len(sources) != 1 else ''}, newest change "
                 f"{newest or 'none'}. {len(sent)} sent, {len(held)} held back.")

    if needs:
        lines.append("")
        lines.append("Needs you:")
        for s in unreadable:
            lines.append(f"  · {s['sid']} cannot be read ({s['error_kind']}): you are blind on that page "
                         f"until it clears or someone looks")
        for r, line in dated[:8]:
            lines.append(f"  · {line[:120]}  [{r['sid'] or 'watch'}]")

    # one counted line before the list: "3 price changes, 1 new product" instead of a flat run of lines
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "platform"))
    from tagging import count_kinds, words
    kinds = count_kinds([json.loads(r["added"] or "[]") for r in readable])
    if sum(kinds.values()) >= 2:
        lines.append("")
        lines.append("In the changes we sent: " + ", ".join(
            words(k, n) for k, n in sorted(kinds.items(), key=lambda p: (-p[1], p[0]))[:5]) + ".")

    if readable:
        lines.append("")
        lines.append("Worth reading:")
        for r in readable[:12]:
            # the product and the thing that happened to it, not the first raw diff line: the old line
            # printed "black" and "628,00 kr" as the change worth reading (2026-12-29)
            kind, what = brieftext.what_changed(
                con, r, r["product_name"] if "product_name" in r.keys() else None)
            if kind in ("noise", "furniture"):   # a one-unit rounding, or the shop's own buttons (NOTES §112, §119)
                continue
            nm = ((r["product_name"] if "product_name" in r.keys() else "")
                  or (r["sid"] or "watch").replace("-", " "))
            stamp = (r["detected_at"] or "").replace("T", " ")[5:16]
            lines.append(f"  · {nm}: {what[:130]}")
            lines.append(f"    {r['sid'] or 'watch'} · {stamp}")
    elif not needs:
        lines.append("")
        lines.append("Nothing was sent, and nothing is waiting. Every watch was checked and found quiet.")

    if walls:
        lines.append("")
        lines.append(f"{len(walls)} change{'s' if len(walls) != 1 else ''} could not be read properly and "
                     f"{'were' if len(walls) != 1 else 'was'} left out of this brief rather than passed on as "
                     f"news. They are still in Changes, marked as they came.")
    # Held is two different things and the old sentence blurred them: a change held only by quiet hours
    # goes out by itself at the end of them, while one that matched nothing you asked to keep never
    # goes out at all. Same split as the live /brief page (view_brief), which had it right first.
    if held:
        quiet = [r for r in held if "quiet" in (r["why"] or "").lower()]
        rest = [r for r in held if r not in quiet]
        lines.append("")
        if quiet:
            n = len(quiet)
            lines.append(f"{n} change{'s' if n != 1 else ''} matched your filters and landed inside quiet "
                         f"hours. {'They go' if n != 1 else 'It goes'} out on {'their' if n != 1 else 'its'} "
                         f"own at the end of them: nothing to do.")
        if rest:
            n = len(rest)
            if quiet:
                lines.append("")
            lines.append(f"{n} other change{'s' if n != 1 else ''} matched nothing you asked to keep, so "
                         f"nothing was sent. {'They are' if n != 1 else 'It is'} under Changes, held.")
    body = "\n".join(lines)
    if needs:
        try:
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                            "platform"))
            import notify
            notify.send(f"morning brief for {client['slug']}: {verdict} — read it in Quiet Watch")
        except Exception:
            pass
    con.execute("""INSERT INTO digests (client_id, day, at, body) VALUES (?,?,?,?)
                   ON CONFLICT(client_id, day) DO UPDATE SET body = excluded.body, at = excluded.at""",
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
    if os.environ.get("QW_DIGEST_DAY"):
        want = os.environ["QW_DIGEST_DAY"]
        for client in con.execute("SELECT * FROM clients WHERE status != 'closed'").fetchall():
            build(con, client, local_now(client["timezone"]), day=want)
            made += 1
            log(f"{client['slug']}: rebuilt the brief for {want}")
        log(f"rebuilt {made} digest(s) for {want}")
        return 0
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
