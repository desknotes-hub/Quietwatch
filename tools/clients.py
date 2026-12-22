#!/usr/bin/env python3
"""Client registry for Quiet Watch: validate configs, scaffold a client, and price the fetch budget.

The point of this file is that a client is data. If a request cannot be answered by editing
clients/<slug>/config.json, `check` says so instead of someone patching the shared loop.

Usage:
  python3 tools/clients.py check     validate every client, print the registry, exit 1 on any error
  python3 tools/clients.py plan      what the whole fleet costs in requests, per host and in total
  python3 tools/clients.py new SLUG  scaffold clients/SLUG from _template and fill in slug and date

Rules enforced, all from PLAN-clients.md:
  * every client has the platform page (accounts live in platform/) and at least one source
  * source intervals never go below 10 minutes, and no client exceeds its own max_sources
  * keep and drop must compile as regex: a broken filter is a silent product failure
  * one request every 5 seconds per host, counted across all clients, because politeness is per host
"""
import json
import os
import re
import shutil
import sys
from collections import defaultdict
from datetime import date
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CLIENTS = os.path.join(ROOT, "clients")
TEMPLATE = os.path.join(CLIENTS, "_template")
STATUSES = {"phantom", "pilot", "active", "paused", "closed"}
MODES = {"on_change", "daily_digest", "both"}
MIN_INTERVAL = 10
HOST_SPACING_S = 5


def load_clients():
    out = []
    if not os.path.isdir(CLIENTS):
        return out
    for name in sorted(os.listdir(CLIENTS)):
        if name.startswith("_"):
            continue
        path = os.path.join(CLIENTS, name, "config.json")
        if not os.path.isfile(path):
            out.append({"slug": name, "name": name, "error": f"no config.json in clients/{name}", "watch": []})
            continue
        try:
            cfg = json.load(open(path))
        except Exception as e:
            out.append({"slug": name, "name": name, "error": f"config.json does not parse: {e}", "watch": []})
            continue
        cfg["_dir"] = name
        out.append(cfg)
    return out


def validate(cfg):
    errs, warns = [], []
    slug = cfg.get("slug")
    if not slug:
        errs.append("no slug")
    elif cfg.get("_dir") and slug != cfg["_dir"]:
        errs.append(f"slug {slug!r} does not match directory {cfg['_dir']!r}")
    if not cfg.get("name"):
        errs.append("no name")
    contact = cfg.get("contact") or ""
    if "@" not in contact:
        errs.append("contact is not an email address")
    status = (cfg.get("plan") or {}).get("status")
    if status not in STATUSES:
        errs.append(f"plan.status {status!r} is not one of {sorted(STATUSES)}")

    delivery = cfg.get("delivery") or {}
    email = delivery.get("email") or {}
    feed = delivery.get("json_feed") or {}
    hook = delivery.get("webhook") or {}
    # the platform page is the channel every client has by construction: accounts live in platform/, and
    # email is only ever a notification on top of it, never the place the data lives
    channels = ["platform"]
    if email.get("to"):
        channels.append("email")
        if email.get("mode") not in MODES:
            errs.append(f"delivery.email.mode {email.get('mode')!r} is not one of {sorted(MODES)}")
        if not re.match(r"^\d{2}:\d{2}$", str(email.get("digest_at") or "")):
            warns.append("email.digest_at is not HH:MM")
    if feed.get("enabled"):
        channels.append("json_feed")
        token = str(feed.get("token") or "")
        if token and len(token) < 20:
            errs.append("json_feed token is too short (needs at least 20 characters)")
        elif not token:
            # a token is a credential: the platform mints it and keeps it in the database, not in git
            warns.append("json_feed enabled: the platform issues the token, so none is stored here")
    if hook.get("url"):
        channels.append("webhook")
        if not str(hook["url"]).startswith("https://"):
            errs.append("webhook url must be https")
    if email.get("to") and not feed.get("enabled"):
        warns.append("email only: the client can still log in to the platform, but has no feed of their own")

    watch = cfg.get("watch") or []
    cap = (cfg.get("limits") or {}).get("max_sources", 25)
    if not watch:
        errs.append("no sources in watch[]")
    if len(watch) > cap:
        errs.append(f"{len(watch)} sources exceeds limits.max_sources {cap}")
    ids = set()
    for i, w in enumerate(watch):
        wid = w.get("id") or f"#{i}"
        if not w.get("id"):
            errs.append(f"source {i} has no id")
        elif wid in ids:
            errs.append(f"duplicate source id {wid!r}")
        ids.add(wid)
        kind = (w.get("kind") or "html").lower()
        if kind not in ("html", "feed", "reader", "render"):
            errs.append(f"source {wid}: kind {kind!r} is not html, feed, reader or render")
        url = w.get("url") or ""
        if not url.startswith(("http://", "https://")):
            errs.append(f"source {wid}: url is not http(s)")
        try:
            iv = int(w.get("interval_min"))
            if iv < MIN_INTERVAL:
                errs.append(f"source {wid}: interval {iv}m is below the {MIN_INTERVAL}m floor")
        except Exception:
            errs.append(f"source {wid}: interval_min missing or not an integer")
        for k in ("keep", "drop"):
            if w.get(k):
                try:
                    re.compile(w[k])
                except re.error as e:
                    errs.append(f"source {wid}: {k} is not a valid regex ({e})")
        if not w.get("keep"):
            warns.append(f"source {wid}: no keep rule, so every change is a candidate")
    return errs, warns, channels


def stale_watches():
    """Watches the sweeper has not touched lately, and watches it cannot read.

    A watch that stops being swept is the failure nobody reports: the page looks fine and simply stops
    changing. A watch that is blocked is a different event, and it has already announced itself, so it is
    returned separately instead of being counted as rot. Returns (stale, blocked)."""
    import sqlite3
    from datetime import datetime, timezone
    db = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "platform", "data", "quietwatch.db")
    if not os.path.exists(db):
        return [], []
    con = sqlite3.connect(db, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute("""SELECT c.slug, s.sid, s.last_sweep, s.interval_min, s.error_kind, s.last_error,
                                     s.last_attempt, s.paused_until FROM sources s
                              JOIN clients c ON c.id = s.client_id
                              WHERE s.active = 1 AND c.status != 'closed'""").fetchall()
    except sqlite3.Error:
        return [], []
    finally:
        con.close()
    out, blocked = [], []
    now = datetime.now(timezone.utc)
    for r in rows:
        if r["error_kind"]:
            # a wall wins the argument: a backoff pause is what a wall leaves behind, and reporting
            # "paused" for it would hide the one thing a human has to decide about
            blocked.append((r["slug"], r["sid"], r["error_kind"], (r["last_error"] or "")[:70]))
            continue
        if r["paused_until"]:
            try:
                if datetime.fromisoformat(r["paused_until"]) > now:
                    continue                     # paused on purpose: not rot
            except ValueError:
                pass
        if not r["last_sweep"]:
            out.append((r["slug"], r["sid"], "never", r["interval_min"]))
            continue
        try:
            last = datetime.fromisoformat(r["last_sweep"])
        except ValueError:
            out.append((r["slug"], r["sid"], r["last_sweep"], r["interval_min"]))
            continue
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        age_min = (now - last).total_seconds() / 60
        if age_min > max(45, 3 * (r["interval_min"] or 60)):
            out.append((r["slug"], r["sid"], f"{age_min/60:.1f}h old", r["interval_min"]))
    return out, blocked


def cmd_check():
    clients = load_clients()
    if not clients:
        print("no clients yet: clients/_template is the shape, clients/<slug> is a client")
        return 0
    bad = 0
    stale, blocked = stale_watches()
    print(f"{'slug':<22} {'status':<8} {'srcs':>4} {'fastest':>8}  channels")
    for cfg in clients:
        if cfg.get("error"):
            print(f"{cfg['slug']:<22} {'ERROR':<8}    -        -  {cfg['error']}")
            bad += 1
            continue
        errs, warns, channels = validate(cfg)
        watch = cfg.get("watch") or []
        fastest = min((int(w.get("interval_min", 0)) for w in watch if str(w.get("interval_min", "")).isdigit()),
                      default=0)
        status = (cfg.get("plan") or {}).get("status", "?")
        print(f"{cfg['slug']:<22} {status:<8} {len(watch):>4} {str(fastest) + 'm':>8}  {', '.join(channels) or 'none'}")
        for e in errs:
            print(f"    ERROR {e}")
        for w in warns:
            print(f"    warn  {w}")
        for slug, sid, kind, detail in blocked:
            if slug == cfg["slug"]:
                print(f"    warn  {sid}: cannot be read ({kind}: {detail})")
        bad += len(errs)
    if stale:
        print()
        print("watches the sweeper has not touched lately:")
        for slug, sid, age, interval in stale:
            print(f"    stale {slug}/{sid}: last swept {age}, every {interval}m")
    print()
    print(f"{len(clients)} client(s), {bad} error(s), {len(stale)} stale watch(es), "
          f"{len(blocked)} unreadable")
    # stale is a failure, not a warning: a watch that stopped being swept looks healthy and misses changes
    return 1 if (bad or stale) else 0


def cmd_plan():
    clients = [c for c in load_clients() if not c.get("error")]
    by_url, by_host, per_client = {}, defaultdict(float), {}
    for cfg in clients:
        if (cfg.get("plan") or {}).get("status") == "closed":
            continue
        n = 0.0
        for w in cfg.get("watch") or []:
            try:
                iv = int(w.get("interval_min"))
            except Exception:
                continue
            url = w.get("url", "")
            by_url.setdefault(url, set()).add(cfg.get("slug"))
            by_host[urlparse(url).netloc] += 60.0 / iv
            n += 60.0 / iv
        per_client[cfg.get("slug")] = n
    total = sum(per_client.values())
    unique_host = defaultdict(float)
    for url, owners in by_url.items():
        unique_host[urlparse(url).netloc] += 60.0 / int(
            min(int(w.get("interval_min", 60)) for c in clients if c.get("slug") in owners
                for w in (c.get("watch") or []) if w.get("url") == url))
    print("per client, requests per hour:")
    for slug, n in sorted(per_client.items(), key=lambda kv: -kv[1]):
        print(f"  {slug:<24} {n:7.1f}")
    print(f"\nfleet: {total:.1f} requests/hour as configured, "
          f"{unique_host and sum(unique_host.values()):.1f} if identical URLs are fetched once")
    print("per host, before dedupe:")
    for host, n in sorted(by_host.items(), key=lambda kv: -kv[1]):
        spacing = 3600.0 / n if n else 0
        flag = "  OVER POLITENESS LIMIT" if spacing < HOST_SPACING_S else ""
        print(f"  {host:<45} {n:6.1f}/h  one every {spacing:5.1f}s{flag}")
    dupes = {u: o for u, o in by_url.items() if len(o) > 1}
    print(f"\nshared URLs: {len(dupes)} of {len(by_url)} are watched by more than one client")
    return 0


def cmd_new(slug):
    if not re.match(r"^[a-z0-9][a-z0-9-]{1,40}$", slug or ""):
        print("usage: clients.py new <slug>  (lowercase, digits, dashes)", file=sys.stderr)
        return 2
    dst = os.path.join(CLIENTS, slug)
    if os.path.exists(dst):
        print(f"clients/{slug} already exists", file=sys.stderr)
        return 1
    shutil.copytree(TEMPLATE, dst)
    path = os.path.join(dst, "config.json")
    cfg = json.load(open(path))
    cfg["slug"] = slug
    cfg["created"] = date.today().isoformat()
    json.dump(cfg, open(path, "w"), indent=2)
    for f in ("requests.md", "CHANGES.md"):
        open(os.path.join(dst, f), "w").write(
            f"# {slug}: {f[:-3]}\n\nWritten newest first. See PLAN-clients.md section 3 for the format.\n")
    print(f"created clients/{slug}: edit config.json, then run tools/clients.py check")
    return 0


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "check":
        return cmd_check()
    if cmd == "plan":
        return cmd_plan()
    if cmd == "new":
        return cmd_new(sys.argv[2] if len(sys.argv) > 2 else "")
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
