#!/bin/bash
# The publisher. Every hour: bake the live numbers into the pages, then ship them.
#
# Why this exists: the watcher writes proof/runs.jsonl every ten minutes and hub_live.py bakes the
# totals into the pages, but GitHub Pages only updates when someone pushes. Without this, the site
# said "this page ships when we push" and the numbers went stale between manual deploys.
#
# Order matters. hub_live.py rewrites the markers in index/watch/uses/proof from the logs, so it has
# to run before bump.py (which only hashes css/js) and before anything is committed.
#
# Silent when nothing changed: no commit, no push, one log line.

set -u
cd "$(dirname "$0")/.." || exit 1

exec 9>/tmp/quietwatch-publish.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) skip: another publish is running"; exit 0; }

log() { echo "$(date -u +%FT%TZ) $*"; }

log "publish start"

# 1. rebake the pages from the proof logs
python3 tools/hub_live.py   >> proof/publish.log 2>&1 || log "hub_live failed, publishing what is there"
python3 tools/proofstats.py >> proof/publish.log 2>&1 || log "proofstats failed, publishing what is there"

# 2. cache-busting hashes, so a css/js edit is never served from an old cache
python3 bump.py >> proof/publish.log 2>&1

# 3. anything to say?
git add -A
if git diff --cached --quiet; then
  log "nothing changed"
  exit 0
fi

# 4. one commit, with the numbers that are now baked in
msg=$(python3 - <<'PY'
import json
try:
    d = json.load(open("proof/live.json"))
    print("watch: %s pages, %s checks, %s kept (auto)" % (d.get("pages", "?"), d.get("checks", "?"), d.get("sent", "?")))
except Exception:
    print("watch: live numbers (auto)")
PY
)
git -c user.name="quiet watch" -c user.email="techyyy000@gmail.com" commit -q -m "$msg" || { log "commit failed"; exit 1; }
log "committed: $msg"

# 5. push, but never force and never fight a manual push
if git pull --rebase --autostash -q origin main >> proof/publish.log 2>&1; then
  if git push -q origin main >> proof/publish.log 2>&1; then
    log "pushed $(git rev-parse --short HEAD)"
  else
    log "push failed, commit is local"
  fi
else
  log "pull --rebase failed, commit is local"
fi
