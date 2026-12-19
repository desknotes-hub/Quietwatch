#!/usr/bin/env python3
"""Paste assets/rogue.svg into every page, between the <!--rogue--> markers.

An <object> was tried first and painted a white box behind the figure in some browsers.
Inlining is duller and always works; there is only one copy of the drawing, this script
is how it stays one copy. Run after editing assets/rogue.svg.
"""
import glob
import re

svg = open("assets/rogue.svg").read()
svg = re.sub(r"<\?xml[^>]*\?>\s*", "", svg).strip()
svg = svg.replace(' viewBox="0 0 320 830"', ' viewBox="0 0 320 830"', 1)
# ids are unique to this file, so they survive being inlined on every page

n = 0
for page in sorted(glob.glob("*.html")):
    s = open(page).read()
    new, k = re.subn(r"<!--rogue-->.*?<!--/rogue-->",
                     lambda m: "<!--rogue-->" + svg + "<!--/rogue-->", s, flags=re.S)
    if k:
        open(page, "w").write(new)
        n += 1
print(f"pasted the watcher into {n} pages")
