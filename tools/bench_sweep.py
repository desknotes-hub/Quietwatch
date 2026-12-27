#!/usr/bin/env python3
"""How much of a sweep was spent asleep: one read at a time, against four, with spacing still per host.

Politeness is a per-host rule (HOST_SPACING_S between two reads of the same shop). The old loop applied it
by sleeping between every pair of watches, so a sweep across thirty hosts waited on the one it had just
read while twenty-nine others sat idle. This measures that, with the network replaced by a fixed delay so
the number is the scheduler's and not a shop's.

    python3 tools/bench_sweep.py                       # 24 hosts x 4 watches, 150 ms a page
    python3 tools/bench_sweep.py --hosts 6 --per-host 2 --spacing 5
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sweep_clients as sw  # noqa: E402


def rows_for(hosts, per_host):
    out = []
    for h in range(hosts):
        for i in range(per_host):
            out.append({"sid": f"w{h}-{i}", "url": f"https://shop{h}.test/p/{i}", "client_slug": "bench"})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hosts", type=int, default=24)
    ap.add_argument("--per-host", type=int, default=4)
    ap.add_argument("--work", type=float, default=0.15, help="seconds a page read 'takes'")
    ap.add_argument("--spacing", type=float, default=0.5,
                    help="seconds between two reads of the same host (production is 5)")
    a = ap.parse_args()
    rows = rows_for(a.hosts, a.per_host)

    def fake_sweep_one(con, r, dry=False):
        time.sleep(a.work)
        return "no change"

    sw.sweep_one = fake_sweep_one
    opener = lambda: None  # noqa: E731  (the stub writes nothing)

    out = {}
    for workers in (1, 4):
        t0 = time.time()
        counts = sw.sweep_rows(rows, workers=workers, dry=True, opener=opener, spacing=a.spacing)
        out[workers] = (time.time() - t0, counts)

    per_host_floor = (a.per_host - 1) * a.spacing
    print(f"{len(rows)} watches on {a.hosts} hosts, {a.work:.2f} s a read, {a.spacing:g} s between two "
          f"reads of one host")
    for workers, (secs, counts) in out.items():
        print(f"  {workers} worker{'s' if workers > 1 else ' '}: {secs:6.2f} s  ({counts['no change']} reads)")
    s1, s4 = out[1][0], out[4][0]
    print(f"  {s1 / s4:.1f}x faster at 4 workers; floor from spacing alone is {per_host_floor:.1f} s per host")
    if s4 > per_host_floor:
        print("  the 4-worker run did not beat the per-host floor, which is the polite case working")


if __name__ == "__main__":
    main()
