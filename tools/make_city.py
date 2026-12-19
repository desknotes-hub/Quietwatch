#!/usr/bin/env python3
"""Draw the city. Run to regenerate assets/city.svg.

A wide night panorama, 2800x1000, in three depth bands so a page can pan across it and land in a
different street: the hub looks at the middle, proof looks far west. The watcher is not in here. He is
his own file (assets/rogue.svg) so his eyes can follow the pointer and a page can put a rooftop in
front of his legs.

Colours are deliberately almost the same near-black, with only the windows and the moonlit roof edges
carrying light. If the buildings read as lighter than the sky, it looks like a chart. They must not.
"""
import os
import random

rnd = random.Random(23)
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "assets", "city.svg")
W, H = 2800, 1000


def building(x, y, w, h, fill, wins, seed, edge=0.5):
    r = random.Random(seed)
    p = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>']
    # a moonlit roof edge: the single detail that stops the blocks reading as bars
    p.append(f'<rect x="{x}" y="{y}" width="{w}" height="1.4" fill="#3b566b" opacity="{edge}"/>')
    if r.random() < 0.34:  # water tower or lift housing
        tw = r.uniform(9, 20)
        th = r.uniform(14, 30)
        tx = x + w * r.uniform(0.18, 0.68)
        p.append(f'<rect x="{tx:.0f}" y="{y - th:.0f}" width="{tw:.0f}" height="{th:.0f}" fill="{fill}"/>')
        p.append(f'<rect x="{tx:.0f}" y="{y - th:.0f}" width="{tw:.0f}" height="1.2" fill="#3b566b" opacity=".4"/>')
    if r.random() < 0.2:  # aerial
        ax = x + w * r.uniform(0.25, 0.8)
        ah = r.uniform(26, 78)
        p.append(f'<rect x="{ax:.0f}" y="{y - ah:.0f}" width="1.5" height="{ah:.0f}" fill="#22333f"/>')
        p.append(f'<circle cx="{ax:.0f}" cy="{y - ah:.0f}" r="1.8" fill="#d9614c" opacity=".7"/>')
    for _ in range(wins):
        wx = x + r.uniform(5, max(6, w - 9))
        wy = y + r.uniform(7, max(8, h - 12))
        op = r.choice([0.1, 0.16, 0.26, 0.42, 0.62])
        col = "#e8b96a" if r.random() < 0.72 else "#a8cadf"
        p.append(f'<rect x="{wx:.0f}" y="{wy:.0f}" width="{r.choice([2,2,3,3,4])}" '
                 f'height="{r.choice([3,3,4,5])}" fill="{col}" opacity="{op:.2f}"/>')
    return "".join(p)


def band(y_base, hmin, hmax, fill, n, seed, wins_scale=1.0, wmin=46, wmax=132):
    r = random.Random(seed)
    out, x = [], -70
    while x < W + 70:
        w = r.uniform(wmin, wmax)
        h = r.uniform(hmin, hmax)
        out.append(building(round(x), round(y_base - h), round(w), round(h), fill,
                            max(0, int(w * h / 820 * wins_scale)), seed + int(x)))
        x += w * r.uniform(0.86, 1.03)
    return "".join(out)


def crane(x, y, h, s=1.0):
    """One crane off in the distance. Cities under construction look alive; perfect ones look rendered."""
    return (f'<g stroke="#233845" stroke-width="{1.3*s:.1f}" fill="none" opacity=".8">'
            f'<rect x="{x}" y="{y-h}" width="{3*s:.0f}" height="{h}"/>'
            f'<path d="M{x-90*s:.0f} {y-h+10*s:.0f} L{x+110*s:.0f} {y-h+10*s:.0f}"/>'
            f'<path d="M{x-90*s:.0f} {y-h+10*s:.0f} L{x} {y-h+34*s:.0f} L{x+110*s:.0f} {y-h+10*s:.0f}"/>'
            f'<circle cx="{x+110*s:.0f}" cy="{y-h+10*s:.0f}" r="{1.8*s:.1f}" fill="#d9614c" stroke="none"/>'
            f'</g>')


defs = f'''<defs>
  <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#03060a"/><stop offset=".42" stop-color="#061019"/>
    <stop offset=".74" stop-color="#0a1822"/><stop offset="1" stop-color="#102431"/>
  </linearGradient>
  <radialGradient id="halo" cx="50%" cy="50%" r="50%">
    <stop offset="0" stop-color="#d3e4f1" stop-opacity=".55"/>
    <stop offset=".34" stop-color="#9fbdd4" stop-opacity=".14"/>
    <stop offset="1" stop-color="#9fbdd4" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="haze" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#24404f" stop-opacity="0"/>
    <stop offset="1" stop-color="#24404f" stop-opacity=".55"/>
  </linearGradient>
  <linearGradient id="glow" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#d9a05a" stop-opacity=".16"/>
    <stop offset="1" stop-color="#d9a05a" stop-opacity="0"/>
  </linearGradient>
  <filter id="soft"><feGaussianBlur stdDeviation="16"/></filter>
  <filter id="soft5"><feGaussianBlur stdDeviation="5"/></filter>
</defs>'''

stars = "".join(
    f'<circle cx="{rnd.uniform(0,W):.0f}" cy="{rnd.uniform(0,H*.5):.0f}" r="{rnd.choice([.5,.7,.9,1.2])}" '
    f'fill="#cfe2f2" opacity="{rnd.uniform(.08,.42):.2f}"/>' for _ in range(300))

svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}"
  preserveAspectRatio="xMidYMax slice" role="img" aria-label="A city at night seen from a rooftop">
{defs}
<rect width="{W}" height="{H}" fill="url(#sky)"/>
{stars}
<circle cx="2140" cy="176" r="230" fill="url(#halo)"/>
<circle cx="2140" cy="176" r="30" fill="#eaf2f8" opacity=".92"/>
<circle cx="2140" cy="176" r="30" fill="none" stroke="#ffffff" stroke-opacity=".35" stroke-width="1"/>
{crane(420, 720, 240, 1.0)}
{crane(2380, 700, 190, .8)}
{band(810, 130, 330, "#0a141d", 5, 1.15, wmin=42, wmax=118)}
<rect x="0" y="470" width="{W}" height="230" fill="url(#haze)" filter="url(#soft)" opacity=".5"/>
{band(850, 100, 250, "#060e15", 17, .8)}
<rect x="0" y="640" width="{W}" height="150" fill="url(#glow)" filter="url(#soft)" opacity=".5"/>
{band(915, 190, 430, "#03080d", 31, .5, wmin=60, wmax=170)}
<rect x="0" y="915" width="{W}" height="85" fill="#02050a"/>
<rect x="0" y="915" width="{W}" height="1.6" fill="#2c4356" opacity=".6"/>
</svg>
'''
open(OUT, "w").write(svg)
print(f"wrote {OUT} ({len(svg)//1024} KB)")
