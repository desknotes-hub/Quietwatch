#!/usr/bin/env python3
"""Load a page in a real headless Chromium and print the HTML after JavaScript has run.

Run with the Playwright venv's python (the one the site audit uses), not the system python:

  /home/agent/.venv-render/bin/python tools/render_page.py <url> [timeout-seconds]

The sweeper calls this as its local `render` backend (sweep_clients.render_with_browser) when the paid
render service is not configured. Exit 0 and HTML on stdout on success; exit 1 with the reason on stderr
when the page stays on a bot wall or cannot be loaded.

Why a browser: a Cloudflare managed challenge ("Just a moment...") runs JavaScript and checks a real
browser. A plain fetch and a reader are refused; headless Chromium with a normal UA passes the managed
check on sites like dobbies.com. It does not pass an interactive verification, and says so.
"""
import sys
import time
from playwright.sync_api import sync_playwright

WALL_MARKERS = ("just a moment", "performing security verification", "verifying you are human",
                "checking your browser", "enable javascript and cookies", "attention required")
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 "
      "Safari/537.36")


def main():
    if len(sys.argv) < 2:
        print("usage: render_page.py <url> [timeout]", file=sys.stderr)
        return 2
    url = sys.argv[1]
    timeout = float(sys.argv[2]) if len(sys.argv) > 2 else 40.0
    started = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
        ctx = browser.new_context(user_agent=UA, locale="en-GB", viewport={"width": 1366, "height": 900})
        page = ctx.new_page()
        try:
            resp = page.goto(url, timeout=timeout * 1000, wait_until="domcontentloaded")
        except Exception as e:
            print(f"navigation failed: {str(e)[:200]}", file=sys.stderr)
            browser.close()
            return 1
        status = resp.status if resp else 0
        # a managed challenge clears in a few seconds; poll until it does or the time is up
        html = ""
        while True:
            time.sleep(2)
            try:
                page.wait_for_load_state("networkidle", timeout=3000)
            except Exception:
                pass
            html = page.content()
            low = html[:3000].lower()
            walled = any(m in low for m in WALL_MARKERS) or page.title().strip().lower() == "just a moment..."
            if not walled:
                break
            if time.time() - started > timeout:
                break
        browser.close()
    if walled:
        print("the page stayed on a bot wall after %.0fs" % (time.time() - started), file=sys.stderr)
        return 1
    if status >= 400:
        print(f"HTTP {status}", file=sys.stderr)
        return 1
    sys.stdout.write(html)
    return 0


if __name__ == "__main__":
    sys.exit(main())
