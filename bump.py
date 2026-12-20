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
js = open("assets/site.js", "rb").read()
jh = hashlib.sha256(js).hexdigest()[:8]
PAGES = ("index.html", "watch.html", "uses.html", "proof.html", "demo.html", "privacy.html")
for page in PAGES:
    s = open(page).read()
    s = re.sub(r"assets/site\.css(\?v=[0-9a-f]+)?", "assets/site.css?v=" + h, s)
    s = re.sub(r"assets/site\.js(\?v=[0-9a-f]+)?", "assets/site.js?v=" + jh, s)
    open(page, "w").write(s)
print(f"css hash {h}, js hash {jh} stamped into {len(PAGES)} pages")
