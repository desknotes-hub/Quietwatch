#!/usr/bin/env python3
"""How long matching a client's list against one site's catalogue takes, before and after the prefilter.

Discovery pulls a whole catalogue (Thompson-Morgan is 10,862 titles) and scores every title against every
product. This measures that work at the size NOTES §86 predicted would bite (500 products), and it is the
number the claims about a token prefilter rest on. Synthetic titles on purpose: the cost is the scan, and a
bench that needs the network is a bench that stops being run.

    python3 tools/bench_match.py                 # 500 products x 10,862 titles, both ways
    python3 tools/bench_match.py --products 50 --titles 2000
"""
import argparse
import os
import random
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "platform"))
import matching  # noqa: E402

WORDS = ("Westland Melcourt Levington John Innes bark nuggets compost peat free multi purpose lawn seed "
         "top soil soil improver farmyard manure growmore tomato feed plant food rose ericaceous "
         "ornamental lawn turf weedol pathclear slug killer cat repellent bird food fat balls").split()
UNITS = ("40L", "60L", "50L", "100L", "10kg", "25kg", "1kg", "2kg", "5L", "20kg", "75cm", "3pk")


def catalogue(n, seed=7):
    rnd = random.Random(seed)
    out, seen = [], set()
    while len(out) < n:
        title = " ".join(rnd.sample(WORDS, rnd.randint(2, 5))).title()
        if rnd.random() < 0.7:
            title += " " + rnd.choice(UNITS)
        if rnd.random() < 0.5:
            title += f" {rnd.randint(1, 400)}"
        if title in seen:
            continue
        seen.add(title)
        out.append({"title": title, "url": f"https://rival.test/p/{len(out)}", "price": 9.99, "sku": None})
    return out


def products(n, cands, seed=11):
    rnd = random.Random(seed)
    return [rnd.choice(cands)["title"] for _ in range(n)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--products", type=int, default=500)
    ap.add_argument("--titles", type=int, default=10862)
    a = ap.parse_args()
    cands = catalogue(a.titles)
    names = products(a.products, cands)

    t0 = time.time()
    found = sum(1 for n in names if matching.best(n, cands)[0])
    after = time.time() - t0

    # the same work the way it used to be done: no cache, no prefilter, a score for every title
    found_before = 0
    t0 = time.time()
    for n in names:
        ptok = matching._tok(n)
        hit = False
        for cand in cands:
            matching._tok.cache_clear()
            s = matching.score(n, cand["title"])
            if s and s >= 0.4:
                hit = True
        found_before = found_before + 1 if hit else found_before
    before = time.time() - t0

    print(f"products {a.products}, catalogue {a.titles}")
    print(f"  after  (cached tokens + shared-word prefilter): {after:7.2f} s, {found} products placed")
    print(f"  before (a score and a tokenisation per pair):  {before:7.2f} s, {found_before} products placed")
    if after:
        print(f"  {before / after:.0f}x faster, {before / max(a.products * a.titles, 1) * 1e6:.2f} us per pair "
              f"before, {after / max(a.products * a.titles, 1) * 1e6:.2f} us after")


if __name__ == "__main__":
    main()
