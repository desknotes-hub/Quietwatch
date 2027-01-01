#!/usr/bin/env bash
# Run the end-to-end suite the way it is meant to be run: against a scratch database and its own server.
#
#   ./tools/selftest.sh
#
# Why a script: the suite refuses to run without four environment variables, a scratch database, a
# running app on a spare port and the passphrases that seed.py prints exactly once. Doing that by hand
# every session is where the checks silently stop being run, and a suite nobody runs is a suite that
# does not pass. Nothing here touches the live database or the live service.
set -uo pipefail
cd "$(dirname "$0")/.."

DB=$(mktemp -u /tmp/qw-selftest-XXXXXX.db)
SNAP=$(mktemp -d /tmp/qw-selftest-snap-XXXXXX)
KEY=$(mktemp -u /tmp/qw-selftest-XXXXXX.key)
FX=$(mktemp /tmp/qw-selftest-fx-XXXXXX.json)
PORT=${QW_TEST_PORT:-8098}
LOG=$(mktemp /tmp/qw-selftest-log-XXXXXX)
trap 'kill "${SRV:-0}" 2>/dev/null; rm -f "$DB" "$KEY" "$FX"; rm -rf "$SNAP"' EXIT

# a pinned rate table, so the suite does not fail because the real one moved overnight (the checks
# quote 1,328 kroner = 148.74 pounds, which is only true at 8.9285)
python3 - "$FX" <<'PY'
import datetime, json, sys
json.dump({"base": "GBP", "as_of": "2026-12-24",
           "fetched": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "source": "pinned by tools/selftest.sh",
           "rates": {"GBP": 1.0, "DKK": 8.9285, "EUR": 1.1945, "USD": 1.2775}},
          open(sys.argv[1], "w"))
PY

seed=$(python3 platform/seed.py --db "$DB" --demo 2>&1) || { echo "$seed"; exit 1; }
client_user=${QW_TEST_CLIENT_USER:-phantom-accountant}
op_pw=$(printf '%s\n' "$seed" | awk '$2 == "operator" {print $3; exit}')
# the password has to be the one for the client the suite logs in as, and there is more than one client
cl_pw=$(printf '%s\n' "$seed" | awk -v u="$client_user" '$1 == u {print $3; exit}')
if [ -z "$op_pw" ] || [ -z "$cl_pw" ]; then
  printf '%s\n' "$seed"; echo "selftest: could not read the seeded credentials"; exit 1
fi

# QW_PROBE_FAKE keeps the suite off the network: adding a watch normally fetches the page once
QW_DB="$DB" QW_SECRET="$KEY" QW_PROBE_FAKE=1 QW_NOTIFY_JSON=/nonexistent/notify.json \
  QW_SNAPSHOT_DIR="$SNAP" QW_FX_FILE="$FX" QW_FX_OFFLINE=1 QW_HOST_SLOW_FILE="$SNAP/host_slow.json" \
  python3 platform/app.py --port "$PORT" >"$LOG" 2>&1 &
SRV=$!
for _ in $(seq 1 40); do
  code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/health" 2>/dev/null)
  [ "$code" = "200" ] && break
  sleep 0.25
done
if [ "${code:-000}" != "200" ]; then
  echo "selftest: the scratch server never answered on port $PORT"; cat "$LOG"; exit 1
fi

# twice on the same database on purpose: the second run is the only thing that proves the suite cleans up
# after itself (passphrases put back, test clients deleted, rules restored). A suite that only passes on a
# fresh database has hidden state, and hidden state is how the live checks start failing on a Tuesday.
rc=0
for run in 1 2; do
  QW_TEST_DB="$DB" QW_TEST_BASE="http://127.0.0.1:$PORT" QW_TEST_CLIENT_USER="$client_user" \
  QW_PROBE_FAKE=1 QW_NOTIFY_JSON=/nonexistent/notify.json \
  QW_SNAPSHOT_DIR="$SNAP" QW_FX_FILE="$FX" QW_FX_OFFLINE=1 QW_HOST_SLOW_FILE="$SNAP/host_slow.json" \
  QW_TEST_CLIENT_PW="$cl_pw" QW_TEST_OP_PW="$op_pw" \
    python3 platform/test_e2e.py > "/tmp/qw-suite-$run.log" 2>&1
  this=$?
  echo "selftest: run $run exit $this"
  [ "$this" -ne 0 ] && { rc=$this; grep -E "^FAIL|Traceback" -A3 "/tmp/qw-suite-$run.log" | head -20; }
done
echo "selftest: suite exit $rc on a scratch database (live service untouched)"
exit $rc
