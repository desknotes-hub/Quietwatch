#!/usr/bin/env python3
"""Draw the night: the backdrop for Quiet Watch. Run it to regenerate assets/night.svg.

Hand-built SVG rather than a stock photo, so the licence is ours and the thing scales. Layers, front to
back: two skylines, a fog band, a roof with a crouched hooded figure, a moon, and stars with a few that
actually twinkle. The eyes carry the only warm colour on the whole page.
"""
import math
import os
import random

random.seed(7)
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "assets", "night.svg")

W, H = 1440, 760


def stars(n=150):
    out = []
    for _ in range(n):
        x = random.uniform(0, W)
        y = random.uniform(0, H * 0.62)
        r = random.choice([0.7, 0.9, 1.1, 1.4, 1.8])
        o = random.uniform(0.15, 0.75) * (1 - y / (H * 0.8))
        tw = f'<circle class="tw" style="animation-delay:{random.uniform(0, 6):.2f}s" ' if random.random() < 0.18 else "<circle "
        out.append(f'{tw}cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="#cfe0f0" opacity="{o:.2f}"/>')
    return "\n    ".join(out)


def skyline(y_base, h_min, h_max, step, fill, opacity, seed):
    rnd = random.Random(seed)
    pts = [(0, H)]
    x = -20
    while x < W + 40:
        w = rnd.uniform(step * 0.55, step * 1.5)
        h = rnd.uniform(h_min, h_max)
        pts += [(x, y_base - h), (x + w, y_base - h)]
        # occasional chimney or antenna
        if rnd.random() < 0.16:
            ax = x + w * rnd.uniform(.25, .7)
            pts += [(ax, y_base - h), (ax, y_base - h - rnd.uniform(8, 26)), (ax + 4, y_base - h - rnd.uniform(8, 26)), (ax + 4, y_base - h)]
        x += w
    pts.append((W, H))
    d = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
    return f'<polygon points="{d}" fill="{fill}" opacity="{opacity}"/>'


def windows(y_base, h_max, n, fill="#e8b96a"):
    """A few lit windows. Sparse on purpose: a city asleep, not a casino."""
    rnd = random.Random(11)
    out = []
    for _ in range(n):
        x = rnd.uniform(40, W - 40)
        y = rnd.uniform(y_base - h_max * 0.75, y_base - 20)
        out.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="3" height="4" fill="{fill}" opacity="{rnd.uniform(.25, .6):.2f}"/>')
    return "\n    ".join(out)


roof_y = 618
svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMax slice" role="img" aria-label="A hooded watcher crouched on a rooftop under a night sky">
  <defs>
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#05070b"/>
      <stop offset="0.45" stop-color="#0a1119"/>
      <stop offset="0.78" stop-color="#101b26"/>
      <stop offset="1" stop-color="#16232e"/>
    </linearGradient>
    <radialGradient id="moonGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0" stop-color="#dfe9f2" stop-opacity="0.55"/>
      <stop offset="0.45" stop-color="#a9c4d8" stop-opacity="0.14"/>
      <stop offset="1" stop-color="#a9c4d8" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="eye" cx="50%" cy="50%" r="50%">
      <stop offset="0" stop-color="#ffe9d6"/>
      <stop offset="0.35" stop-color="#f0876a"/>
      <stop offset="1" stop-color="#c2493c" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="fog" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#22323f" stop-opacity="0"/>
      <stop offset="1" stop-color="#22323f" stop-opacity="0.55"/>
    </linearGradient>
    <linearGradient id="fig" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#0a0e13"/>
      <stop offset="1" stop-color="#05070a"/>
    </linearGradient>
    <filter id="soft" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="14"/>
    </filter>
    <filter id="glow" x="-120%" y="-120%" width="340%" height="340%">
      <feGaussianBlur stdDeviation="7"/>
    </filter>
  </defs>

  <rect width="{W}" height="{H}" fill="url(#sky)"/>
  <g>
    {stars()}
  </g>

  <circle cx="1120" cy="150" r="150" fill="url(#moonGlow)"/>
  <circle cx="1120" cy="150" r="34" fill="#e9f0f6" opacity="0.92"/>
  <circle cx="1108" cy="142" r="6" fill="#cdd9e3" opacity="0.5"/>
  <circle cx="1131" cy="163" r="4" fill="#cdd9e3" opacity="0.4"/>

  {skyline(640, 70, 190, 62, "#0b131b", 1, 3)}
  {windows(640, 190, 26)}
  {skyline(672, 40, 120, 48, "#070c12", 1, 9)}

  <rect x="0" y="{roof_y - 90}" width="{W}" height="120" fill="url(#fog)" opacity="0.5" filter="url(#soft)"/>

  <!-- roof the watcher sits on -->
  <rect x="0" y="{roof_y}" width="{W}" height="{H - roof_y}" fill="#04070a"/>
  <rect x="0" y="{roof_y}" width="{W}" height="3" fill="#1b2a36"/>

  <!-- the watcher: crouched, hooded, facing left out over the roofs -->
  <g transform="translate(872,621) scale(2.05)">
    <ellipse cx="30" cy="4" rx="58" ry="5" fill="#000" opacity="0.6" filter="url(#soft)"/>
    <!-- cloak, falling back off the ledge -->
    <path d="M-6 2 C-16 -14 -14 -34 -2 -46 C8 -56 26 -60 38 -54
             C50 -48 56 -34 54 -20 C52 -6 42 4 28 4 Z" fill="url(#fig)"/>
    <!-- knee up, the pose of someone watching rather than resting -->
    <path d="M-14 2 C-20 -10 -18 -22 -8 -28 C-2 -32 6 -31 11 -25 C-2 -20 -8 -10 -10 2 Z" fill="#080c11"/>
    <!-- shoulder line and the arm resting on the knee -->
    <path d="M-10 -22 C-2 -34 12 -40 26 -37 C34 -35 40 -28 41 -20 C30 -26 16 -27 4 -22 Z" fill="#0d141b"/>
    <!-- hood, with a moonlit rim so the silhouette reads against the sky -->
    <path d="M-2 -44 C4 -56 18 -62 30 -58 C40 -55 46 -46 45 -36
             C38 -46 26 -50 16 -48 C10 -47 6 -44 4 -38 Z" fill="#151f28"/>
    <path d="M-2 -44 C4 -56 18 -62 30 -58" fill="none" stroke="#3d5262" stroke-width="1.1" opacity="0.75"/>
    <path d="M30 -58 C40 -55 46 -46 45 -36" fill="none" stroke="#31434f" stroke-width="0.9" opacity="0.6"/>
    <!-- the two eyes, the only warm marks in the frame -->
    <circle cx="17" cy="-36" r="11" fill="url(#eye)" filter="url(#glow)" class="blink"/>
    <circle cx="31" cy="-38" r="10.2" fill="url(#eye)" filter="url(#glow)" class="blink"/>
    <ellipse cx="17" cy="-36" rx="2.2" ry="1.35" fill="#ffe6d3"/>
    <ellipse cx="31" cy="-38" rx="2.2" ry="1.35" fill="#ffe6d3"/>
  </g>

  <!-- a thin ember line where roof meets sky, the only other warm mark on the page -->
  <path d="M0 {roof_y} L{W} {roof_y}" stroke="#c2493c" stroke-opacity="0.25" stroke-width="1"/>

  <style>
    .tw {{ animation: tw 7s ease-in-out infinite; }}
    @keyframes tw {{ 0%,100% {{ opacity: .18 }} 50% {{ opacity: .75 }} }}
    .blink {{ animation: blink 9s ease-in-out infinite; }}
    @keyframes blink {{ 0%,92%,100% {{ opacity: .95 }} 95% {{ opacity: .18 }} }}
    @media (prefers-reduced-motion: reduce) {{ .tw,.blink {{ animation: none }} }}
  </style>
</svg>
'''

os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "w").write(svg)
print(f"wrote {OUT} ({len(svg) // 1024} KB)")
