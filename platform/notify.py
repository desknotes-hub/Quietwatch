#!/usr/bin/env python3
"""The #clients channel: client-facing events, sent to one Discord webhook.

Item 9. Same mechanism the paper desk uses: the URL lives in ~/.config/goose/notify.json under
`clients_webhook`, never in the repo or the database, and one helper resolves the channel name so no
call site ever holds a URL. Override the file with QW_NOTIFY_JSON (the suite points it at a path that
does not exist, so a test run can never post to the real channel).

Sending is best-effort by design: a notification that fails must never fail the thing it reports on.
"""
import json
import os
import urllib.request

DEFAULT_JSON = os.path.expanduser("~/.config/goose/notify.json")
# channel name -> key in notify.json. One place, so a mistyped key is one edit and not five.
CHANNELS = {"clients": "clients_webhook"}
# what is never allowed in a channel message: credentials, tokens, passphrases
FORBIDDEN = ("passphrase", "token=", "qw_sid", "password")


def webhook(channel="clients"):
    if os.environ.get("QW_PROBE_FAKE") == "1":
        return None                       # the suite (and anything hermetic) never posts
    path = os.environ.get("QW_NOTIFY_JSON") or DEFAULT_JSON
    try:
        d = json.load(open(path))
    except Exception:
        return None
    url = d.get(CHANNELS.get(channel, channel)) or ""
    return url if url.startswith("https://discord.com/api/webhooks/") else None


def send(text, channel="clients"):
    """Post one line to the channel. Returns True if it went, False if it was skipped or failed."""
    url = webhook(channel)
    low = (text or "").lower()
    if not url or any(w in low for w in FORBIDDEN):
        return False
    try:
        req = urllib.request.Request(url, data=json.dumps({
            "content": text[:1900], "allowed_mentions": {"parse": []}}).encode(),
            headers={"Content-Type": "application/json", "User-Agent": "quietwatch-platform"})
        with urllib.request.urlopen(req, timeout=8) as r:
            return 200 <= r.status < 300
    except Exception:
        return False


if __name__ == "__main__":
    import sys
    msg = " ".join(sys.argv[1:]) or "notify: test message"
    print("sent" if send(msg) else "not sent (no webhook configured, or the request failed)")
