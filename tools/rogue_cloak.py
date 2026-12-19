#!/usr/bin/env python3
"""Third sitting: the cloak is one piece and the face is not drawn at all.

The two earlier attempts drew a head and then put a hood on it. That is why they read as four shapes
with eyes: an oval, a hole, a collar, a cape. Here the hood is not an object on top of a body, it is
the top of the same garment: one path runs from the left shoulder, up over the crown, and down the
right shoulder to the hem. Folds start at the shoulder seam and run up into it.

The face is where the cloth stops. There is no opening shape at all: a radial black wash is painted
over the area the opening would occupy, so anything drawn there falls into shadow. The only thing
that says "face in here" is a fold catching a little light along the hood's front edge, and the eyes.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
LAB = os.path.join(ROOT, "assets", "lab")
W, H = 460, 620

COLD = "#b9d5e9"
WARM = "#d9614c"

DEFS = f'''<defs>
    <linearGradient id="c3a" x1=".1" y1="0" x2=".9" y2="1">
      <stop offset="0" stop-color="#0c1620"/><stop offset=".45" stop-color="#070e15"/>
      <stop offset="1" stop-color="#02050a"/>
    </linearGradient>
    <linearGradient id="c3b" x1=".9" y1="0" x2=".1" y2="1">
      <stop offset="0" stop-color="#0a141d"/><stop offset="1" stop-color="#03070c"/>
    </linearGradient>
    <radialGradient id="shadow3" cx="50%" cy="50%" r="50%">
      <stop offset="0" stop-color="#000000" stop-opacity="1"/>
      <stop offset=".45" stop-color="#000205" stop-opacity=".97"/>
      <stop offset=".72" stop-color="#010407" stop-opacity=".8"/>
      <stop offset="1" stop-color="#03080d" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="bloom3" cx="50%" cy="50%" r="50%">
      <stop offset="0" stop-color="#fff6ec" stop-opacity=".95"/>
      <stop offset=".14" stop-color="#ffc9a2" stop-opacity=".62"/>
      <stop offset=".4" stop-color="#d9563c" stop-opacity=".2"/>
      <stop offset="1" stop-color="#a63425" stop-opacity="0"/>
    </radialGradient>
    <pattern id="weave3" width="6" height="6" patternUnits="userSpaceOnUse">
      <path d="M0 6 L6 0" stroke="#8aa4ba" stroke-width=".5" opacity=".045"/>
      <path d="M0 0 L6 6" stroke="#000000" stroke-width=".5" opacity=".07"/>
    </pattern>
  </defs>'''


def eyes_slit(lx, ly, rx, ry, s=1.0):
    return f'''
    <ellipse cx="{lx}" cy="{ly}" rx="{24*s}" ry="{12*s}" fill="url(#bloom3)" opacity=".8"/>
    <ellipse cx="{rx}" cy="{ry}" rx="{22*s}" ry="{11*s}" fill="url(#bloom3)" opacity=".7"/>
    <rect x="{lx-10*s}" y="{ly-3.2*s}" width="{20*s}" height="{6.4*s}" rx="{3.2*s}" fill="#fff3e2"
          transform="rotate(-7 {lx} {ly})"/>
    <rect x="{rx-9*s}" y="{ry-3*s}" width="{18*s}" height="{6*s}" rx="{3*s}" fill="#fff3e2"
          transform="rotate(7 {rx} {ry})"/>'''


def eyes_bead(lx, ly, rx, ry, s=1.0):
    return f'''
    <circle cx="{lx}" cy="{ly}" r="{22*s}" fill="url(#bloom3)" opacity=".8"/>
    <circle cx="{rx}" cy="{ry}" r="{20*s}" fill="url(#bloom3)" opacity=".72"/>
    <circle cx="{lx}" cy="{ly}" r="{6*s}" fill="#fff4e6"/>
    <circle cx="{rx}" cy="{ry}" r="{5.4*s}" fill="#fff4e6"/>
    <circle cx="{lx}" cy="{ly}" r="{2.2*s}" fill="#8c2c1f" opacity=".55"/>
    <circle cx="{rx}" cy="{ry}" r="{2*s}" fill="#8c2c1f" opacity=".5"/>'''


# ------------------------------------------------------------------ 9. one garment, face in shadow
def m9():
    body = ("M26 620 C30 518 76 450 152 422 C142 390 138 346 142 298 "
            "C148 200 178 112 230 104 C282 112 312 200 318 298 C322 346 318 390 308 422 "
            "C384 450 430 518 434 620 Z")
    # folds start at the shoulder seam and run up into the hood, which is what makes cloth
    folds = [
        "M152 422 C170 380 182 338 186 296 C190 252 198 206 212 164 C186 214 174 268 170 320 "
        "C168 358 162 392 152 422 Z",
        "M308 422 C290 380 278 338 274 296 C270 252 262 206 248 164 C274 214 286 268 290 320 "
        "C292 358 298 392 308 422 Z",
        "M206 470 C198 512 194 562 192 620 L208 620 C210 562 214 512 222 470 Z",
        "M318 468 C336 510 348 560 352 620 L336 620 C330 560 320 510 306 468 Z",
        "M138 476 C120 520 110 568 106 620 L122 620 C126 568 136 520 150 476 Z",
        "M256 470 C264 512 268 562 270 620 L286 620 C282 562 278 512 272 470 Z",
    ]
    return f'''
  <path d="{body}" fill="url(#c3a)"/>
  <path d="{body}" fill="url(#weave3)"/>
  <!-- the cloak's own weight: a slightly cooler mass on the side away from the moon -->
  <path d="M58 620 C62 516 104 444 170 416 C158 378 154 330 158 282 C160 232 168 178 182 138
           C160 200 146 262 142 320 C138 386 132 470 120 620 Z" fill="url(#c3b)" opacity=".7"/>
  <g fill="none" stroke="#16262f" stroke-linecap="round">
    {"".join(f'<path d="{d}" stroke-width="1" opacity=".38"/>' for d in folds)}
  </g>
  <g fill="none" stroke="#8fb0c8" stroke-linecap="round">
    <path d="M152 422 C170 380 182 338 186 296" stroke-width="1" opacity=".12"/>
    <path d="M308 422 C290 380 278 338 274 296" stroke-width="1" opacity=".16"/>
  </g>
  <!-- shoulder seam: the hood stops and the shoulders begin -->
  <path d="M152 422 C188 400 272 400 308 422" stroke="#22394a" stroke-width="1.6" fill="none" opacity=".5"/>
  <!-- the face is not drawn. this is where the cloth stops and the dark starts. -->
  <ellipse cx="230" cy="258" rx="132" ry="158" fill="url(#shadow3)"/>
  {eyes_slit(210, 250, 250, 246)}
  <!-- one fold catching light along the hood's front edge, at his left -->
  <g fill="none" stroke="{COLD}" stroke-linecap="round">
    <path d="M146 316 C150 262 164 196 186 150" stroke-width="2" opacity=".3"/>
    <path d="M142 308 C147 256 162 192 184 148" stroke-width="7" opacity=".045"/>
  </g>
  <g fill="none" stroke="{COLD}" stroke-linecap="round">
    <path d="M318 298 C322 346 318 390 308 422" stroke-width="2.4" opacity=".5"/>
    <path d="M230 104 C268 116 296 162 306 220" stroke-width="1.4" opacity=".28"/>
    <path d="M308 422 C334 436 358 462 372 496" stroke-width="1.5" opacity=".2"/>
  </g>
  <g fill="none" stroke="{WARM}" stroke-linecap="round">
    <path d="M142 298 C138 346 142 390 152 422" stroke-width="1.4" opacity=".15"/>
    <path d="M110 470 C92 512 78 566 72 612" stroke-width="1.3" opacity=".1"/>
  </g>'''


# ------------------------------------------------------------------ 10. the same garment, hood thrown back
def m10():
    body = ("M54 620 C58 512 100 440 168 412 C156 372 152 322 156 274 "
            "C162 178 188 94 228 84 C268 94 296 178 302 274 C306 322 302 372 290 412 "
            "C358 440 400 512 404 620 Z")
    # a thrown-back edge: the hood's rim rolls over and becomes the collar
    roll = ("M156 274 C178 250 202 236 228 234 C254 236 278 250 302 274 "
            "C296 296 280 306 258 300 C240 296 216 296 198 300 C176 306 160 296 156 274 Z")
    folds = [
        "M168 412 C180 372 188 330 190 288 C178 330 170 372 168 412 Z",
        "M290 412 C278 372 270 330 268 288 C280 330 288 372 290 412 Z",
        "M206 470 C198 512 194 562 192 620 L206 620 C208 562 212 512 220 470 Z",
        "M296 468 C312 510 322 560 326 620 L312 620 C306 560 298 510 288 468 Z",
        "M146 478 C130 520 122 568 120 620 L134 620 C138 568 146 520 158 478 Z",
        "M240 470 C246 512 250 562 252 620 L266 620 C262 562 258 512 252 470 Z",
    ]
    return f'''
  <path d="{body}" fill="url(#c3a)"/>
  <path d="{body}" fill="url(#weave3)"/>
  <path d="M54 620 C58 512 100 440 168 412 C156 372 152 322 156 274 C158 224 166 172 180 132
           C156 196 142 258 138 318 C134 386 128 470 116 620 Z" fill="url(#c3b)" opacity=".65"/>
  <!-- the hood's rolled rim, thrown back behind the head -->
  <path d="{roll}" fill="#0a141d"/>
  <path d="{roll}" fill="url(#weave3)"/>
  <g fill="none" stroke="#1c2e3c" stroke-linecap="round">
    {"".join(f'<path d="{d}" stroke-width="1.1" opacity=".5"/>' for d in folds)}
  </g>
  <path d="M168 412 C196 392 262 392 290 412" stroke="#22394a" stroke-width="1.6" fill="none" opacity=".5"/>
  <ellipse cx="228" cy="252" rx="118" ry="146" fill="url(#shadow3)"/>
  {eyes_bead(206, 246, 250, 242)}
  <g fill="none" stroke="{COLD}" stroke-linecap="round">
    <path d="M156 274 C178 250 202 236 228 234" stroke-width="1.8" opacity=".28"/>
    <path d="M302 274 C306 322 302 372 290 412" stroke-width="2.4" opacity=".5"/>
    <path d="M228 84 C262 96 286 146 296 206" stroke-width="1.4" opacity=".3"/>
    <path d="M290 412 C312 428 334 452 348 486" stroke-width="1.6" opacity=".22"/>
  </g>
  <g fill="none" stroke="{WARM}" stroke-linecap="round">
    <path d="M156 274 C152 322 156 372 168 412" stroke-width="1.4" opacity=".15"/>
    <path d="M116 470 C98 512 82 566 76 612" stroke-width="1.3" opacity=".1"/>
  </g>'''


MODELS = [
    ("m9", "One garment",
     "Hood, shoulders and chest drawn as a single path, with folds starting at the shoulder seam and "
     "running up into it. The face is a radial wash of black, not a shape.",
     "Slit eyes. The dark does the hiding, so there is no oval to read as a hole. Most cloak of anything "
     "so far, and the smallest number of shapes on the page."),
    ("m10", "Hood thrown back",
     "Same garment, the hood's rim rolled back to sit as a collar behind the head, more folds in the chest.",
     "Bead eyes with a dark centre. Slightly more human, slightly less ghost. The rolled rim is the "
     "detail doing the work here."),
]


def svg_for(body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}">{DEFS}{body}</svg>'


def build():
    os.makedirs(LAB, exist_ok=True)
    cards = []
    for slug, name, what, note in MODELS:
        body = globals()[slug]()
        open(os.path.join(LAB, slug + ".svg"), "w").write(svg_for(body))
        cards.append(f"""
  <section class="card">
    <header><h2>{name}</h2><p class="what">{what}</p></header>
    <div class="row">
      <figure><div class="stage large">{svg_for(body)}</div>
        <figcaption>at 900px</figcaption></figure>
      <figure><div class="stage small">{svg_for(body)}</div>
        <figcaption>at 300px</figcaption></figure>
    </div>
    <p class="note">{note}</p>
  </section>""")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Quiet Watch — the cloak, third sitting</title>
<link rel="stylesheet" href="assets/site.css">
<style>
  .lab{{position:relative;z-index:5;max-width:1180px;margin:0 auto;padding:96px 40px 120px}}
  .lab h1{{font-size:clamp(30px,4vw,46px);max-width:20ch}}
  .lab .lede{{max-width:58ch;font-size:19px;line-height:1.62;color:var(--ink-2)}}
  .card{{border-top:1px solid var(--hair);padding:34px 0 6px;margin-top:36px}}
  .card h2{{margin:0 0 4px;font-size:clamp(25px,2.8vw,34px)}}
  .card .what{{font-style:italic;color:var(--ink-2);margin:0 0 20px;max-width:62ch}}
  .card .row{{display:flex;gap:36px;align-items:flex-end;flex-wrap:wrap}}
  .card figure{{margin:0}}
  .card figcaption{{font-family:var(--mono);font-size:9.5px;letter-spacing:.14em;text-transform:uppercase;
    color:var(--muted);margin-top:10px}}
  .stage{{background:radial-gradient(ellipse at 34% 76%,#0b151e,#03060a 76%);
    border:1px solid var(--hair);overflow:hidden;line-height:0}}
  .stage.large svg{{width:min(560px,100%);height:auto;display:block}}
  .stage.small{{width:250px;height:337px;display:flex;align-items:flex-end;justify-content:center}}
  .stage.small svg{{width:230px;height:auto}}
  .note{{font-size:16px;color:var(--ink-2);margin:20px 0 0;max-width:66ch;line-height:1.6}}
  .foot{{margin-top:60px;border-top:1px solid var(--hair);padding-top:18px;
    font-family:var(--mono);font-size:10px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}}
</style>
</head>
<body>
<div class="city" aria-hidden="true" style="--pan:44%"></div>
<div class="grain" aria-hidden="true"></div>
<div class="moon" aria-hidden="true"></div>
<div class="vignette" aria-hidden="true"></div>

<nav class="rail">
  <a class="mark" href="index.html"><span class="dot"></span>Quiet Watch</a>
  <span class="spacer"></span>
  <a href="lab.html">first</a><a href="lab2.html">second</a><a href="index.html">the street</a>
</nav>

<main class="lab">
  <p class="eyebrow">third sitting</p>
  <h1>No head. Just the cloak, and the dark.</h1>
  <p class="lede">Both earlier attempts drew a head and then hung a hood on it, which is exactly why they
  read as four shapes with eyes in them. Here the hood is the top of the garment: one path from the left
  shoulder, over the crown, down the right shoulder to the hem, with folds starting at the seam and
  running up. Nothing draws the face. A radial wash of black sits where the opening would be, so the
  folds cross into shadow and stop. Only one edge catches light.</p>
  {''.join(cards)}
  <p class="foot">Say which and what is wrong with it. These two also work as one figure with different
  eyes.</p>
</main>
</body>
</html>
"""
    open(os.path.join(ROOT, "lab3.html"), "w").write(html)
    print("wrote lab3.html and", len(MODELS), "models")


if __name__ == "__main__":
    build()
