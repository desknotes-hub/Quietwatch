#!/usr/bin/env python3
"""Rewrite the hub's live panel and status line from the watcher's own log.

The hub used to say "watching 6 pages" while the watcher ran four, which is the kind of number a
reader cannot check and a seller should not print. This derives both the count and the per-source
state from proof/runs.jsonl, so the page cannot drift from the thing it is describing.

Writes between <!--WATCH-LIVE:START--> and <!--WATCH-LIVE:END--> in index.html, and between
<!--WATCH-RAIL:START--> and <!--WATCH-RAIL:END--> in the same file. Absolute clock times only: an
"3 min ago" written at build time is a lie by the next sweep. Cron runs it right after each sweep.
"""
import html
import json
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
PROOF = os.path.join(ROOT, "proof")
PAGE = os.path.join(ROOT, "index.html")

NAMES = {
    "hn": "Hacker News",
    "govstats": "GOV.UK statistics",
    "remoteok": "RemoteOK feed",
    "govann": "GOV.UK announcements",
    "consult": "GOV.UK consultations",
    "filings": "Companies House filings",
}
ORDER = ["hn", "govstats", "remoteok", "govann", "consult", "filings"]


def rows(path):
    if not os.path.exists(path):
        return []
    out = []
    for line in open(path):
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def local(stamp):
    """The log is UTC; the page is read in the shop's own timezone."""
    try:
        return time.strftime("%H:%M", time.localtime(
            time.mktime(time.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")) - time.timezone))
    except ValueError:
        return "--:--"


def state_of(run):
    if run is None:
        return ("new", "no look yet")
    if run.get("result") == "error":
        return ("err", "fetch failed")
    if run.get("result") == "changed":
        held = run.get("held", 0)
        sent = run.get("sent", 0)
        if sent and held:
            return ("hot", f"{sent} sent, {held} held")
        if sent:
            return ("hot", f"{sent} sent")
        return ("hot", f"{held} held back")
    if run.get("result") == "baseline":
        return ("new", "baselined")
    return ("ok", "quiet")


def block(runs):
    latest = {}
    for r in runs:
        sid = r.get("src")
        if sid and (sid not in latest or r.get("t", "") >= latest[sid].get("t", "")):
            latest[sid] = r
    seen = [s for s in ORDER if s in latest] + [s for s in latest if s not in ORDER]
    out = []
    for sid in seen:
        run = latest.get(sid)
        cls, text = state_of(run)
        out.append(
            '    <li class="%s"><b>%s</b><i>%s</i><span>%s</span></li>'
            % (cls, html.escape(NAMES.get(sid, sid)), local(run.get("t", "")) if run else "--:--",
               html.escape(text)))
    if not out:
        out.append('    <li class="new"><b>waiting</b><i>--:--</i><span>no sweep logged yet</span></li>')
    data = [{"id": sid, "name": NAMES.get(sid, sid),
             "at": local(latest[sid].get("t", "")) if latest.get(sid) else "--:--",
             "text": state_of(latest.get(sid))[1], "state": state_of(latest.get(sid))[0]}
            for sid in seen]
    return "\n".join(out), len(seen), latest, data


# a line that is a piece of the page's data structure rather than a sentence: a JSON field, an escaped
# codepoint, a tag. The RemoteOK watch is a JSON feed, so its kept line is `"description": "<div>..."`,
# which was printed on the front page as the thing the watcher caught (found 2026-12-28 in a screenshot).
_STRUCTURED = re.compile(r'"[A-Za-z_]+"\s*:|\\u[0-9a-fA-F]{4}|</?[a-z][a-z0-9]*\b|\{\s*"|\[\s*"')
QUOTE_MAX = 150


def _readable(line):
    """True when a kept line would read as a sentence to a stranger."""
    s = (line or "").strip()
    if len(s) < 12:
        return False
    if _STRUCTURED.search(s):
        return False
    words = re.findall(r"[A-Za-z]{2,}", s)
    return len(words) >= 3


def _shorten(line, limit=QUOTE_MAX):
    """Cut at a word boundary, with an ellipsis, so a long headline cannot push the page about."""
    s = " ".join((line or "").split())
    if len(s) <= limit:
        return s
    cut = s[:limit].rsplit(" ", 1)[0]
    return cut + "…"


def caught():
    """The last thing the watch actually caught, as the mail would have said it.

    The hub used to describe this in a paragraph. One real line, with the source and the hour on it,
    says the same thing and cannot be flattered. Falls back to a held line when nothing has passed the
    filter yet, and says which of the two it is.

    It walks back through the events for a line that reads as a sentence: the newest event is not
    automatically usable, because a JSON feed's newest kept line is a field of its payload. Picking the
    newest *readable* one still cannot be flattered, and it stops the site advertising our own escaping."""
    ev = rows(os.path.join(PROOF, "events.jsonl"))
    if not ev:
        return None
    passed = [e for e in ev if e.get("sent")]
    chosen = None
    for e in reversed(passed or ev):
        sent_ = bool(e.get("sent"))
        line_ = ((e["sent"][0] if sent_ else (e.get("held") or [""])[0]) or "")
        if _readable(line_):
            chosen = (e, sent_, line_)
            break
    if not chosen:
        return None
    e, sent, line = chosen
    added, removed = int(e.get("added") or 0), int(e.get("removed") or 0)
    if sent:
        note = "%d lines came and went that hour. one matched the filter." % (added + removed)
    elif added or removed:
        note = "%d lines came and went that hour. the filter let none of them through." % (added + removed)
    else:
        note = "nothing arrived that hour."
    return {"src": e.get("src", ""), "at": local(e.get("t", "")),
            "line": _shorten(line), "sent": sent, "note": note}


def main():
    runs = rows(os.path.join(PROOF, "runs.jsonl"))
    live, n_src, latest, data = block(runs)
    last = max((r.get("t", "") for r in runs), default="")
    sweeps = len({r.get("t") for r in runs})
    changed = len([r for r in runs if r.get("result") == "changed"])

    page = open(PAGE).read()
    start, end = "<!--WATCH-LIVE:START-->", "<!--WATCH-LIVE:END-->"
    if start not in page or end not in page:
        raise SystemExit("hub_live: markers missing in index.html")
    head, rest = page.split(start, 1)
    _, tail = rest.split(end, 1)

    foot = ('    <li class="sum"><b>%d looks</b><i>%s</i><span>%d changes seen</span></li>'
            % (sweeps, local(last), changed))
    page = head + start + "\n" + live + "\n" + foot + "\n  " + end + tail

    a0, a1 = "<!--WATCH-AGE:START-->", "<!--WATCH-AGE:END-->"
    if a0 in page and a1 in page:
        pre, rest = page.split(a0, 1)
        _, post = rest.split(a1, 1)
        page = pre + a0 + "as of %s, the sweep before this build" % local(last) + a1 + post

    # the post on the inside pages: same numbers, so a reader cannot see "6 pages armed" in one place
    # and four in another. Baked here because the post has to say something with javascript off.
    checks = len(runs)
    sent = sum(int(r.get("sent") or 0) for r in runs)
    sent_ts = [r.get("t", "") for r in runs if int(r.get("sent") or 0) > 0]
    last_sent = local(max(sent_ts)) if sent_ts else ""
    armed = "nothing sent yet" if not last_sent else "nothing sent since " + last_sent
    post = {
        "POST-ARMED": "%d pages armed" % (n_src or 0),
        "POST-SAY": armed,
        "POST-NOW": '<span>checks logged<b data-f="checks">%d</b></span>\n'
                    '      <span>lines kept<b data-f="sent">%d</b></span>' % (checks, sent),
    }
    for name in ("watch.html", "uses.html", "proof.html"):
        page_path = os.path.join(ROOT, name)
        if not os.path.exists(page_path):
            continue
        body = open(page_path).read()
        for key, value in post.items():
            m0, m1 = "<!--%s:START-->" % key, "<!--%s:END-->" % key
            if m0 in body and m1 in body:
                head, rest = body.split(m0, 1)
                _, tail = rest.split(m1, 1)
                body = head + m0 + value + m1 + tail
        open(page_path, "w").write(body)

    c = caught()
    if c:
        word = "sent" if c["sent"] else "held back"
        html_block = (
            '  <p class="ct"><span class="cdot"></span>%s %s &middot; %s</p>\n'
            '  <p class="cq">%s</p>\n'
            '  <p class="cf">%s</p>\n'
            % (word, c["at"], html.escape(c["src"]), html.escape(c["line"]), html.escape(c["note"])))
        b0, b1 = "<!--CATCH:START-->", "<!--CATCH:END-->"
        if b0 in page and b1 in page:
            head, rest = page.split(b0, 1)
            _, tail = rest.split(b1, 1)
            page = head + b0 + "\n" + html_block + "  " + b1 + tail

    r0, r1 = "<!--WATCH-RAIL:START-->", "<!--WATCH-RAIL:END-->"
    if r0 in page and r1 in page:
        pre, rest = page.split(r0, 1)
        _, post = rest.split(r1, 1)
        rail = ('watching <b>%d</b> pages &middot; last look <b>%s</b>'
                % (n_src or 0, local(last)))
        page = pre + r0 + rail + r1 + post

    open(PAGE, "w").write(page)
    feed = {"generated": last, "sweeps": sweeps, "changes": changed,
            "pages": n_src, "last": local(last), "rows": data,
            "checks": checks, "sent": sent, "armed": armed, "catch": c}
    with open(os.path.join(PROOF, "live.json"), "w") as f:
        json.dump(feed, f, indent=1)
    print("hub_live: %d sources, %d sweeps, last %s" % (n_src, sweeps, local(last)))


if __name__ == "__main__":
    main()
