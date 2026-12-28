#!/usr/bin/env python3
"""Check the six marketing pages before claiming they are fine.

The platform has a suite that fails; the marketing site had a habit of being checked by looking at it.
This is the pass that replaces the looking, and it exists because the same three faults have each cost
real time on this repo: a page pointing at an asset URL that no longer carries the current hash (so a
returning browser keeps yesterday's rules), a link that goes nowhere once the file moves, and a phone
layout that overflows its window in a way no amount of `curl` reveals.

  ./tools/site_check.py             static checks only, exits 0 clean / 1 findings
  ./tools/site_check.py --browser   also render each page at nine widths and measure the overflow

The browser half needs the Playwright venv, the one the desk site's audit uses:

  /home/agent/.venv-render/bin/python tools/site_check.py --browser

Static checks, per page: every local href/src resolves on disk, the stylesheet and script URLs carry the
hash of the file they name, exactly one <h1>, a <title>, a lang, a description, every <img> has an alt,
every link has text or an aria-label, no leftover placeholder text. Nothing here judges whether a claim
is true: that is COMPLIANCE.md, and it is read by a person.
"""
import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = ("index.html", "watch.html", "uses.html", "proof.html", "demo.html", "privacy.html")
WIDTHS = (360, 390, 600, 768, 900, 1024, 1280, 1440, 1920)
TAGS = re.compile(r"(?is)<(a|img|link|script)\b([^>]*)>")
ATTR = re.compile(r"""(?is)\b(href|src)\s*=\s*["']([^"']+)["']""")
PLACEHOLDERS = ("lorem ipsum", "TODO", "FIXME", "example.com/your", "xxxx")

# The rate card is decided in NOTES §4 (2026-12-21: Britain, in pounds) and nothing on the site may quote
# another one. The old dollar card kept a ghost for a week: the homepage's meta description still said
# "Setup 199, then 25 a month" while the page body said £149 / £19, and the meta description is the copy a
# search result shows (found 2026-12-28 by this check's first run).
RATE_CARD = ("149", "19", "79", "6")
STALE_PRICES = ("Setup 199", "25 a month", "$199", "$25", "$14", "$15")


def stamp(name):
    path = os.path.join(HERE, name)
    if not os.path.exists(path):
        return None
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:8]


def html(name):
    return open(os.path.join(HERE, name), encoding="utf-8", errors="replace").read()


def local_targets(page):
    """(tag, attr, url) for every href/src a real tag carries. JS template strings are not links."""
    out = []
    for tag, attrs in TAGS.findall(page):
        for attr, url in ATTR.findall(attrs):
            if url.startswith(("http://", "https://", "mailto:", "tel:", "data:", "#")):
                continue
            out.append((tag.lower(), attr.lower(), url))
    return out


def check_static():
    findings = []
    css_hash, js_hash = stamp("assets/site.css"), stamp("assets/site.js")
    for name in PAGES:
        if not os.path.exists(os.path.join(HERE, name)):
            findings.append(f"{name}: missing")
            continue
        page = html(name)
        head = page[:page.lower().find("</head>")] if "</head>" in page.lower() else page

        for tag, attr, url in local_targets(page):
            path = url.split("#")[0].split("?")[0]
            if not path:
                continue
            if not os.path.exists(os.path.join(HERE, path)):
                findings.append(f"{name}: <{tag} {attr}> points at {url}, which is not there")

        # the cache-busting must name the file that is actually on disk
        for url in re.findall(r"""assets/site\.(?:css|js)\?v=([0-9a-f]+)""", page):
            want = css_hash if "css" in page[page.find(url) - 30:page.find(url)] else js_hash
            if want and url != want:
                findings.append(f"{name}: an asset URL carries {url}, but the file hashes to {want}; "
                                f"run ./bump.py")
        if css_hash and f"assets/site.css?v={css_hash}" not in page:
            findings.append(f"{name}: no stylesheet URL carries the current css hash {css_hash}")
        if js_hash and f"assets/site.js?v={js_hash}" not in page:
            findings.append(f"{name}: no script URL carries the current js hash {js_hash}")

        h1 = len(re.findall(r"(?i)<h1\b", page))
        if h1 != 1:
            findings.append(f"{name}: {h1} <h1> tags, want exactly 1")
        if not re.search(r"(?i)<html[^>]+lang=", page):
            findings.append(f"{name}: <html> has no lang")
        title = re.search(r"(?is)<title>(.*?)</title>", head)
        if not title or not title.group(1).strip():
            findings.append(f"{name}: no <title>")
        desc = re.search(r"""(?is)<meta\s+name=["']description["']\s+content=["']([^"']*)""", page)
        if not desc or len(desc.group(1).strip()) < 40:
            findings.append(f"{name}: no usable meta description")

        for attrs in re.findall(r"(?is)<img\b([^>]*)>", page):
            if not re.search(r"(?i)\balt\s*=", attrs):
                findings.append(f"{name}: an <img> has no alt ({attrs.strip()[:60]})")
        for attrs, inner in re.findall(r"(?is)<a\b([^>]*)>(.*?)</a>", page):
            text = re.sub(r"(?is)<[^>]+>", " ", inner)
            if not text.strip() and not re.search(r"(?i)aria-label", attrs):
                findings.append(f"{name}: a link has no text and no aria-label ({attrs.strip()[:60]})")
        low = page.lower()
        for word in PLACEHOLDERS:
            if word.lower() in low:
                findings.append(f"{name}: placeholder text left in the page ({word})")
        for stale in STALE_PRICES:
            if stale.lower() in low:
                findings.append(f"{name}: quotes a price the decided rate card replaced ({stale}); "
                                f"the card is £149 setup, £19 a month, £79 audit, £6 a page (NOTES §4)")
        for old_num, word in (("199", "setup"), ("25", "a month")):
            if re.search(r"(?i)\b%s\b[^<]{0,12}%s" % (old_num, word), page):
                findings.append(f"{name}: still says {old_num} {word}")
    return findings


def check_browser():
    """Document width against window width at nine widths: the fault a screenshot shows and curl cannot."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("site_check: no Playwright here; run this with /home/agent/.venv-render/bin/python",
              file=sys.stderr)
        return ["browser checks skipped: no Playwright in this interpreter"]
    findings = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        for name in PAGES:
            for w in WIDTHS:
                pg = b.new_page(viewport={"width": w, "height": 900})
                pg.goto("file://" + os.path.join(HERE, name))
                pg.wait_for_timeout(80)
                wide, inner = pg.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
                if wide > inner:
                    findings.append(f"{name} at {w}px: page is {wide}px wide, window {inner}px")
                pg.close()
        b.close()
    return findings


def main():
    findings = check_static()
    if "--browser" in sys.argv:
        findings += check_browser()
    for f in findings:
        print("FAIL", f)
    print(f"site_check: {len(PAGES)} pages, "
          f"{'clean' if not findings else str(len(findings)) + ' finding(s)'}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
