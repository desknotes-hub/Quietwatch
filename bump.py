#!/usr/bin/env python3
"""Stamp the stylesheet URL with a hash of the css, so a browser cannot serve yesterday's styles.

The desk site learned this the hard way: same URL, new rules, and the page looked broken and unchanged
at the same time. Run this after any edit to assets/site.css.
"""
import hashlib
import re
import sys

css = open("assets/site.css", "rb").read()
h = hashlib.sha256(css).hexdigest()[:8]
for page in ("index.html", "uses.html", "proof.html"):
    s = open(page).read()
    s = re.sub(r"assets/site\.css(\?v=[0-9a-f]+)?", "assets/site.css?v=" + h, s)
    open(page, "w").write(s)
print(f"css hash {h} stamped into {len(sys.argv) - 1 or 3} pages")
