#!/usr/bin/env python3
"""Turn the watcher's own log into the numbers on proof.html.

Reads proof/runs.jsonl and proof/events.jsonl, writes proof/stats.json, and rewrites the block between
<!--PROOF-LIVE:START--> and <!--PROOF-LIVE:END--> in proof.html. Run it whenever the page is rebuilt;
the numbers are whatever the log actually says, including the boring ones.
"""
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
PROOF = os.path.join(ROOT, "proof")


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


def main():
    runs = rows(os.path.join(PROOF, "runs.jsonl"))
    events = rows(os.path.join(PROOF, "events.jsonl"))
    found = [r for r in runs if r.get("result") == "baseline"]
    ok = [r for r in runs if r.get("result") in ("baseline", "no change", "changed")]
    errs = [r for r in runs if r.get("result") == "error"]
    changes = [r for r in runs if r.get("result") == "changed"]
    sent = sum(r.get("sent", 0) for r in changes)
    held = sum(r.get("held", 0) for r in changes)
    sources = sorted({r["src"] for r in runs})
    first = min((r["t"] for r in runs), default=None)
    last = max((r["t"] for r in runs), default=None)

    stats = {
        "runs": len(runs),
        "sweeps": len({r["t"] for r in runs}),
        "sources": len(sources),
        "checks_ok": len(ok),
        "errors": len(errs),
        "changes": len(changes),
        "lines_sent": sent,
        "lines_held": held,
        "since": first,
        "until": last,
        "hours": round((time.time() - time.mktime(time.strptime(first, "%Y-%m-%dT%H:%M:%SZ"))
                        + time.timezone) / 3600, 1) if first else 0,
    }
    json.dump(stats, open(os.path.join(PROOF, "stats.json"), "w"), indent=1)

    if not first:
        print("no runs yet")
        return

    uptime = 100.0 * len(ok) / len(runs) if runs else 0.0
    per_source = {}
    for r in runs:
        per_source.setdefault(r["src"], {"ok": 0, "bad": 0, "changed": 0})
        if r.get("result") == "error":
            per_source[r["src"]]["bad"] += 1
        else:
            per_source[r["src"]]["ok"] += 1
        if r.get("result") == "changed":
            per_source[r["src"]]["changed"] += 1

    # ---- the strip: one mark per sweep, so quiet is a shape you can see ----
    sweeps = []
    seen = set()
    for r in runs:
        if r["t"] in seen:
            continue
        seen.add(r["t"])
        group = [x for x in runs if x["t"] == r["t"]]
        sweeps.append(group)
    ticks = []
    for g in sweeps[-72:]:
        sent = sum(x.get("sent", 0) for x in g)
        held = sum(x.get("held", 0) for x in g)
        bad = sum(1 for x in g if x.get("result") == "error")
        cls = "sent" if sent else ("held" if held else ("bad" if bad else "quiet"))
        h = 100 if sent else (72 if held else (56 if bad else 16))
        ticks.append('<i class="%s" style="height:%d%%"></i>' % (cls, h))

    html = []
    html.append("  <!--PROOF-LIVE:START-->")
    html.append('  <section class="live">')
    _h = max(1, int(stats["hours"] + 0.99))
    html.append('    <p class="sec-label">running since %s · %d hour%s logged · last check %s</p>'
                % (first.replace("T", " ").replace("Z", " UTC"), _h, "" if _h == 1 else "s",
                   last.replace("T", " ").replace("Z", " UTC")))
    html.append('    <div class="hero">')
    html.append('      <div class="hero-n">%d<span> / %d</span></div>' % (sent, sent + held))
    html.append('      <p class="hero-l">lines passed the filter against lines held back, across '
                '%d checks of four real pages.</p>' % len(runs))
    html.append("    </div>")
    html.append('    <div class="strip-log" aria-hidden="true">' + "".join(ticks) + "</div>")
    html.append('    <p class="strip-key">one mark per sweep · quiet · held · <em>sent</em> · '
                'failed</p>')

    # ---- the mails themselves, which is what a client actually receives ----
    if events:
        html.append('    <div class="mails">')
        for e in events[-3:][::-1]:
            bits = (e.get("sent") or [])[:3]
            body = ("".join("<p>%s</p>" % b for b in bits) if bits
                    else '<p class="none">No line survived the filter. Nothing was sent.</p>')
            html.append('      <article class="mailcard">')
            html.append('        <div class="mh"><b>%s</b><span>%s</span></div>'
                        % (e["src"], e["t"].replace("T", " ").replace("Z", "")))
            html.append("        <div class=\"mb\">%s</div>" % body)
            html.append('        <div class="mm">%d lines added · %d removed · %d held back</div>'
                        % (e.get("added", 0), e.get("removed", 0), len(e.get("held") or [])))
            html.append("      </article>")
        html.append("    </div>")

    html.append('    <table><tr><th>source</th><th>checks</th><th>failed</th><th>changes</th></tr>')
    names = {"hn": "Hacker News front page", "govstats": "GOV.UK statistics list",
             "remoteok": "RemoteOK job feed", "govann": "GOV.UK announcements"}
    for s2 in sources:
        p2 = per_source[s2]
        html.append("      <tr><td>%s</td><td>%d</td><td>%d</td><td>%d</td></tr>"
                    % (names.get(s2, s2), p2["ok"] + p2["bad"], p2["bad"], p2["changed"]))
    html.append("    </table>")
    html.append('    <p class="muted small">Uptime of the watcher itself: %.1f%%. A failed check is logged '
                'as a failure, never as a change. Rebuilt hourly from the watcher\'s own log.</p>' % uptime)
    html.append("  </section>")
    html.append("  <!--PROOF-LIVE:END-->")

    page = open(os.path.join(ROOT, "proof.html")).read()
    a = page.index("<!--PROOF-LIVE:START-->")
    a = page.rfind("\n", 0, a) + 1   # cut at the start of the line, or the indent grows by two spaces a run
    b = page.index("<!--PROOF-LIVE:END-->") + len("<!--PROOF-LIVE:END-->")
    open(os.path.join(ROOT, "proof.html"), "w").write(page[:a] + "\n".join(html) + page[b:])
    print("stats:", stats)


if __name__ == "__main__":
    main()
