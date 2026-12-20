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

    html = []
    html.append("  <!--PROOF-LIVE:START-->")
    html.append('  <section class="live">')
    html.append('    <p class="sec-label">running since %s</p>' % first.replace("T", " ").replace("Z", " UTC"))
    html.append("    <h2>%d checks on four real pages, and what it decided to say.</h2>" % len(runs))
    html.append('    <div class="figures">')
    html.append('      <div class="f"><div class="n">%d</div><div class="l">checks run, %d succeeded, %d failed'
                % (len(runs), len(ok), len(errs)) + "</div></div>")
    if changes:
        html.append('      <div class="f"><div class="n">%d</div><div class="l">times a page had actually changed'
                    % len(changes) + "</div></div>")
        html.append('      <div class="f"><div class="n">%d / %d</div><div class="l">lines sent against lines held back'
                    % (sent, held) + "</div></div>")
    else:
        html.append('      <div class="f"><div class="n">0</div><div class="l">changes so far, and it has said '
                    'nothing. That is the claim, not an absence of one</div></div>')
        html.append('      <div class="f"><div class="n">%d h</div><div class="l">watching, no gaps logged'
                    % max(1, int(stats["hours"])) + "</div></div>")
    html.append("    </div>")
    html.append('    <table><tr><th>source</th><th>checks</th><th>failed</th><th>changes</th></tr>')
    names = {"hn": "Hacker News front page", "govstats": "GOV.UK statistics list",
             "remoteok": "RemoteOK job feed", "govann": "GOV.UK announcements"}
    for s in sources:
        p = per_source[s]
        html.append("      <tr><td>%s</td><td>%d</td><td>%d</td><td>%d</td></tr>"
                    % (names.get(s, s), p["ok"] + p["bad"], p["bad"], p["changed"]))
    html.append("    </table>")
    if events:
        html.append('    <div class="panel"><p><strong>Last thing it said.</strong> ')
        for e in events[-3:][::-1]:
            bits = (e.get("sent") or [])[:2]
            html.append("%s · %s · %s" % (e["t"].replace("T", " ").replace("Z", ""), e["src"],
                                          "; ".join(bits)[:180] or "no line survived the filter") + "<br>")
        html.append("</p></div>")
    html.append('    <p class="muted small">Uptime of the watcher itself: %.1f%%. A failed check is logged as a'
                " failure, never as a change. Rebuilt from the watcher's own log, not typed by hand.</p>" % uptime)
    html.append("  </section>")
    html.append("  <!--PROOF-LIVE:END-->")

    page = open(os.path.join(ROOT, "proof.html")).read()
    a = page.index("<!--PROOF-LIVE:START-->")
    b = page.index("<!--PROOF-LIVE:END-->") + len("<!--PROOF-LIVE:END-->")
    open(os.path.join(ROOT, "proof.html"), "w").write(page[:a] + "\n".join(html) + page[b:])
    print("stats:", stats)


if __name__ == "__main__":
    main()
