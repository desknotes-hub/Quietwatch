#!/usr/bin/env python3
"""A real watcher, small enough to read, run against real public pages.

Why this exists: the site sells a watcher and has no clients, so the only honest proof is a watcher
that actually ran and a log of what it said. This does the smallest version of the job the product does:
fetch a page, normalise it, hash it, and when the hash moves, record the lines that moved.

Every N seconds per source, forever, until stopped. State in proof/state.json, events appended to
proof/events.jsonl, one line per run to proof/runs.jsonl.
"""
import hashlib
import json
import os
import re
import ssl
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "proof")
os.makedirs(OUT, exist_ok=True)

INTERVAL = int(os.environ.get("INTERVAL", "600"))
UA = "QuietWatchProof/0.1 (+small watcher; contact techyyy000@gmail.com)"

# The pages, and what the filter says is noise. `keep` is the include rule, `drop` the exclude rule,
# so the log can show a held-back change and a sent one from the same hour.
SOURCES = [
    {"id": "hn", "name": "Hacker News front page",
     "url": "https://news.ycombinator.com/",
     "drop": r"^(Ask HN|Poll):|^\d+ (points|comments)",
     "keep": r"hiring|Who is hiring|Show HN"},
    {"id": "govstats", "name": "GOV.UK statistics list",
     "url": "https://www.gov.uk/search/research-and-statistics",
     "drop": r"cookie|accept|reject",
     "keep": r"."},
    {"id": "remoteok", "name": "RemoteOK job feed",
     "url": "https://remoteok.com/api",
     "drop": r"legal|epoch|slug",
     "keep": r"engineer|developer|python"},
    {"id": "govann", "name": "GOV.UK announcements",
     "url": "https://www.gov.uk/government/announcements",
     "drop": r"cookie|accept|reject",
     "keep": r"."},
    # the two the pitch names and the log did not have: a rules list and a filing list. Both are plain
    # server-rendered HTML, which is the only kind of page this watcher can honestly claim to read.
    {"id": "consult", "name": "GOV.UK consultations",
     "url": "https://www.gov.uk/government/consultations",
     "drop": r"cookie|accept|reject|show all|hide all",
     "keep": r"open|closed|consultation"},
    {"id": "filings", "name": "Companies House filings",
     "url": "https://find-and-update.company-information.service.gov.uk/company/00102498/filing-history",
     "drop": r"cookie|accept|reject|sign in|cookie settings",
     "keep": r"filed|accounts|confirmation|appointment|termination|resolution"},
]


def fetch(url):
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
        raw = r.read()
        ctype = r.headers.get("Content-Type", "")
    if "json" in ctype or url.endswith("/api"):
        text = json.dumps(json.loads(raw.decode("utf-8", "replace")), indent=0)
    else:
        text = raw.decode("utf-8", "replace")
        text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text)
        text = re.sub(r"(?s)<[^>]+>", "\n", text)
        text = re.sub(r"&[a-z]+;", " ", text)
    lines = [re.sub(r"\s+", " ", l).strip() for l in text.split("\n")]
    return [l for l in lines if len(l) > 2]


def digest(lines):
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()[:16]


def changed(old, new):
    oldset, newset = set(old), set(new)
    added = [l for l in new if l not in oldset]
    removed = [l for l in old if l not in newset]
    return added, removed


def classified(changes, src):
    """What a watcher with filters would have said about this change."""
    keep = re.compile(src["keep"], re.I)
    drop = re.compile(src["drop"], re.I)
    sent, held = [], []
    for line in changes:
        if drop.search(line):
            held.append(line)
        elif keep.search(line):
            sent.append(line)
        else:
            held.append(line)
    return sent, held


def load():
    p = os.path.join(OUT, "state.json")
    if os.path.exists(p):
        return json.load(open(p))
    return {}


def save(state):
    json.dump(state, open(os.path.join(OUT, "state.json"), "w"), indent=1)


def sweep(state):
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    runs = 0
    for src in SOURCES:
        sid = src["id"]
        prev = state.get(sid, {})
        rec = {"t": now, "src": sid, "result": "error", "changed": 0, "sent": 0, "held": 0, "s": 0.0}
        t0 = time.time()
        try:
            lines = fetch(src["url"])
        except Exception as e:  # a failure is not a change, and it is logged as a failure
            rec["error"] = type(e).__name__ + ": " + str(e)[:120]
            with open(os.path.join(OUT, "runs.jsonl"), "a") as f:
                f.write(json.dumps(rec) + "\n")
            state[sid] = prev
            continue
        h = digest(lines)
        rec["s"] = round(time.time() - t0, 2)
        if not prev:
            rec["result"] = "baseline"
            state[sid] = {"hash": h, "lines": lines[:4000], "first": now}
        elif prev["hash"] != h:
            added, removed = changed(prev.get("lines", []), lines)
            sent, held = classified(added + removed, src)
            rec.update({"result": "changed", "changed": len(added) + len(removed),
                        "sent": len(sent), "held": len(held)})
            with open(os.path.join(OUT, "events.jsonl"), "a") as f:
                f.write(json.dumps({"t": now, "src": src["name"], "sent": sent[:6],
                                    "held": held[:6], "added": len(added), "removed": len(removed)}) + "\n")
            state[sid] = {"hash": h, "lines": lines[:4000], "first": prev.get("first", now)}
        else:
            rec["result"] = "no change"
        with open(os.path.join(OUT, "runs.jsonl"), "a") as f:
            f.write(json.dumps(rec) + "\n")
        runs += 1
    return runs


if __name__ == "__main__":
    once = "--once" in sys.argv
    state = load()
    while True:
        n = sweep(state)
        save(state)
        print(time.strftime("%H:%M:%S"), "swept", n, "sources", flush=True)
        if once:
            break
        time.sleep(INTERVAL)
