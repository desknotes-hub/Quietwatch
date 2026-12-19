#!/usr/bin/env python3
"""Second sitting: three bigger watchers, drawn for 900px.

What changed from the first five:
  - the crop is at the chest, not the waist, so there is torso to read: the box is 460x620.
  - the hood is oversized and spills onto the shoulders as its own mass, which is what makes a hood
    look like cloth rather than a helmet.
  - folds are fills, never bright strokes. A lit line inside a silhouette reads as a scratch.
  - a woven texture, as a vector pattern, sits over every cloth mass at low opacity. No bitmap.
  - three eye treatments, since that is the one detail that carries the whole idea.

Run: python3 tools/rogue_models.py   -> assets/lab/m6.svg, m7.svg, m8.svg and lab2.html
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
LAB = os.path.join(ROOT, "assets", "lab")
W, H = 460, 620

COLD = "#b9d5e9"
WARM = "#d9614c"

DEFS = f'''<defs>
    <linearGradient id="cloak" x1=".1" y1="0" x2=".9" y2="1">
      <stop offset="0" stop-color="#0b141d"/><stop offset=".42" stop-color="#070f16"/>
      <stop offset="1" stop-color="#02060a"/>
    </linearGradient>
    <linearGradient id="hood" x1=".15" y1="0" x2=".85" y2="1">
      <stop offset="0" stop-color="#0e1a24"/><stop offset=".5" stop-color="#081019"/>
      <stop offset="1" stop-color="#03080d"/>
    </linearGradient>
    <linearGradient id="foldA" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#101c26" stop-opacity=".95"/>
      <stop offset="1" stop-color="#0a131b" stop-opacity=".2"/>
    </linearGradient>
    <linearGradient id="foldB" x1="1" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#030810" stop-opacity=".9"/>
      <stop offset="1" stop-color="#030810" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="bloom" cx="50%" cy="50%" r="50%">
      <stop offset="0" stop-color="#fff6ec" stop-opacity=".95"/>
      <stop offset=".14" stop-color="#ffcba4" stop-opacity=".68"/>
      <stop offset=".38" stop-color="#dd6244" stop-opacity=".24"/>
      <stop offset="1" stop-color="#a63425" stop-opacity="0"/>
    </radialGradient>
    <!-- the weave. two crossing hairlines, eleven units apart, at a strength you feel and cannot see -->
    <pattern id="weave" width="6" height="6" patternUnits="userSpaceOnUse">
      <path d="M0 6 L6 0" stroke="#8aa4ba" stroke-width=".5" opacity=".05"/>
      <path d="M0 0 L6 6" stroke="#000000" stroke-width=".5" opacity=".08"/>
    </pattern>
  </defs>'''


def cloth(d, fill="url(#cloak)", tex=.55):
    """A cloth mass: the fill, then the weave over it, then nothing else. Keeps every mass consistent."""
    return (f'<path d="{d}" fill="{fill}"/>'
            f'<path d="{d}" fill="url(#weave)" opacity="{tex}"/>')


def rim(paths, color=COLD, w=2.2, op=.55):
    out = []
    for p, ww, oo in paths:
        out.append(f'<path d="{p}" fill="none" stroke="{color}" stroke-width="{ww}" '
                   f'stroke-linecap="round" opacity="{oo}"/>')
    return "<g>" + "".join(out) + "</g>"


# ------------------------------------------------------------------ eyes
def eyes_slit(lx, ly, rx, ry):
    """Narrow, angled. Reads as a hunter, not a ghost."""
    return f'''
  <g>
    <ellipse cx="{lx}" cy="{ly}" rx="26" ry="13" fill="url(#bloom)" opacity=".85"/>
    <ellipse cx="{rx}" cy="{ry}" rx="24" ry="12" fill="url(#bloom)" opacity=".75"/>
    <rect x="{lx-11}" y="{ly-3.4}" width="22" height="6.8" rx="3.4" fill="#fff3e2"
          transform="rotate(-8 {lx} {ly})"/>
    <rect x="{rx-10}" y="{ry-3.2}" width="20" height="6.4" rx="3.2" fill="#fff3e2"
          transform="rotate(8 {rx} {ry})"/>
  </g>'''


def eyes_band(x0, x1, y, h=9):
    """One unbroken line of light under the brow. The most unnerving of the three, and the cheapest."""
    return f'''
  <g>
    <rect x="{x0}" y="{y-26}" width="{x1-x0}" height="60" fill="url(#bloom)" opacity=".32"/>
    <rect x="{x0}" y="{y}" width="{x1-x0}" height="{h}" rx="{h/2}" fill="#ffd6b4" opacity=".28"/>
    <rect x="{x0+8}" y="{y+h*0.22}" width="26" height="{h*0.56}" rx="{h*0.28}" fill="#fff5e8"/>
    <rect x="{x1-34}" y="{y+h*0.22}" width="26" height="{h*0.56}" rx="{h*0.28}" fill="#fff5e8"/>
  </g>'''


def eyes_pool(lx, ly, rx, ry):
    """Round, with a faint downward smudge: suggests there is a face plane catching light below."""
    return f'''
  <g>
    <circle cx="{lx}" cy="{ly}" r="27" fill="url(#bloom)" opacity=".9"/>
    <circle cx="{rx}" cy="{ry}" r="25" fill="url(#bloom)" opacity=".8"/>
    <circle cx="{lx}" cy="{ly}" r="7.2" fill="#fff5e7"/>
    <circle cx="{rx}" cy="{ry}" r="6.6" fill="#fff5e7"/>
    <circle cx="{lx}" cy="{ly}" r="3" fill="#b03d2c" opacity=".55"/>
    <circle cx="{rx}" cy="{ry}" r="2.6" fill="#b03d2c" opacity=".5"/>
  </g>'''


# ------------------------------------------------------------------ 6. the big cowl, slit eyes
def m6():
    """Head 170 wide against shoulders of 356, a bit under half. The chest gets a real coat structure:
    one shoulder higher than the other, two lapels crossing at a diagonal, sleeves hanging with an
    elbow hint. Without that structure a cloak is a cape and a cape is a pawn."""
    hood = ("M230 80 C184 80 156 114 150 166 C144 216 150 272 164 312 "
            "C170 330 172 344 168 358 L292 358 C288 344 290 330 296 312 "
            "C310 272 316 216 310 166 C304 114 276 80 230 80 Z")
    opening = ("M230 126 C205 126 191 154 189 189 C187 225 197 259 209 285 "
               "L251 285 C263 259 273 225 271 189 C269 154 255 126 230 126 Z")
    torso = ("M50 620 C54 526 92 450 164 418 C186 406 200 396 218 396 "
             "L244 400 C270 406 290 420 310 436 C362 474 398 530 410 620 Z")
    return f'''
  {cloth(torso)}
  <!-- sleeves, so the mass has arms in it rather than being a tent -->
  <path d="M56 470 C64 522 70 572 72 620 L124 620 C116 566 110 514 108 466 Z" fill="#070e15"/>
  <path d="M404 470 C396 522 390 572 388 620 L336 620 C344 566 350 514 352 466 Z" fill="#070e15"/>
  <!-- the coat closes across the chest, one lapel over the other -->
  <path d="M218 396 L246 400 L300 474 L232 492 Z" fill="#050b11"/>
  <path d="M246 400 L310 436 L302 506 L232 492 Z" fill="#060d14" opacity=".95"/>
  <path d="M218 396 L232 492 L246 620 L214 620 Z" fill="#050c12" opacity=".85"/>
  <path d="M232 492 L246 620" stroke="#1b2a36" stroke-width="1.2" opacity=".5"/>
  <path d="M218 396 L246 400 L300 474 L232 492 Z" stroke="#24384a" stroke-width="1" fill="none" opacity=".35"/>
  <!-- shoulder seam, and a fold falling off it -->
  <path d="M120 430 C158 408 196 396 230 396 C268 398 306 414 344 442"
        stroke="#20313f" stroke-width="1.5" fill="none" opacity=".5"/>
  <path d="M120 430 C130 480 138 530 140 580 C136 540 126 490 108 452 Z" fill="url(#foldB)" opacity=".55"/>
  {cloth(hood, "url(#hood)", .5)}
  <path d="{opening}" fill="#010407"/>
  <path d="M196 250 C210 266 250 266 264 250 C258 276 246 288 230 288
           C214 288 202 276 196 250 Z" fill="#060c12" opacity=".7"/>
  {eyes_slit(212, 186, 248, 183)}
  {rim([(("M310 166 C316 216 310 272 296 312 C290 330 288 344 292 358"), 2.4, .58),
        (("M230 80 C276 80 304 114 310 166"), 1.4, .4),
        (("M292 358 C296 372 304 386 312 400"), 1.3, .24)])}
  {rim([(("M150 166 C144 216 150 272 164 312"), 1.5, .18),
        (("M164 418 C120 448 84 500 68 580"), 1.5, .13)], WARM)}'''


# ------------------------------------------------------------------ 7. pulled low, band of light
def m7():
    """Hood dragged forward past the brow. The opening is a horizontal slot, the eyes one line."""
    hood = ("M230 96 C182 96 152 132 146 186 C140 240 148 300 162 342 "
            "C168 362 170 376 166 390 L294 390 C290 376 292 362 298 342 "
            "C312 300 320 240 314 186 C308 132 278 96 230 96 Z")
    slot = ("M186 240 C210 230 250 230 274 240 C278 258 278 274 274 290 "
            "C250 300 210 300 186 290 C182 274 182 258 186 240 Z")
    torso = ("M46 620 C52 524 92 456 166 420 C196 404 214 396 230 394 "
             "C246 396 264 404 294 420 C368 456 408 524 414 620 Z")
    mantle = ("M86 384 C134 428 326 428 374 384 C390 428 394 478 388 520 "
              "C322 552 138 552 72 520 C66 478 70 428 86 384 Z")
    return f'''
  {cloth(torso)}
  {cloth(mantle, "url(#hood)", .5)}
  <path d="M86 384 C134 428 326 428 374 384" stroke="#223543" stroke-width="1.6" fill="none" opacity=".5"/>
  <path d="M74 522 C150 552 310 552 386 522" stroke="#16222c" stroke-width="3" fill="none" opacity=".7"/>
  {cloth(hood, "url(#hood)", .5)}
  <path d="{slot}" fill="#010407"/>
  {eyes_band(196, 264, 254, 10)}
  <path d="M186 292 C212 308 248 308 274 292" stroke="#0a1017" stroke-width="5" fill="none" opacity=".6"/>
  {rim([(("M314 186 C320 240 312 300 298 342 C292 362 290 376 294 390"), 2.4, .56),
        (("M230 96 C278 96 308 132 314 186"), 1.4, .4),
        (("M294 390 C298 404 304 416 310 428"), 1.6, .28),
        (("M374 384 C396 424 404 474 402 518"), 1.7, .24)])}
  {rim([(("M146 186 C140 240 148 300 162 342"), 1.5, .16),
        (("M72 440 C54 486 40 542 34 594"), 1.5, .12)], WARM)}'''


# ------------------------------------------------------------------ 8. the peaked cowl, bead eyes
def m8():
    """A peak folded forward and a narrow opening. The eyes are round beads with no smudge under
    them: a lit plane below the eyes reads as a snout, which is what the first pass did."""
    peak = ("M230 74 C260 66 288 84 302 118 C282 104 256 98 234 102 "
            "C214 90 192 96 176 120 C182 92 204 80 230 74 Z")
    hood = ("M230 80 C184 80 154 114 148 166 C142 216 150 274 164 314 "
            "C170 332 172 346 168 360 L292 360 C288 346 290 332 296 314 "
            "C310 274 318 216 312 166 C306 114 276 80 230 80 Z")
    opening = ("M230 120 C210 120 198 150 196 186 C194 226 202 262 212 290 "
               "L248 290 C258 262 266 226 264 186 C262 150 250 120 230 120 Z")
    torso = ("M56 620 C62 528 100 462 170 426 C200 410 216 402 230 400 "
             "C244 402 260 410 290 426 C360 462 398 528 404 620 Z")
    collar = ("M148 396 C176 366 284 366 312 396 C324 420 320 448 302 458 "
              "C266 476 194 476 158 458 C140 448 136 420 148 396 Z")
    strap = ("M290 410 L150 620 L188 620 L310 418 Z")
    return f'''
  {cloth(torso)}
  {cloth(collar, "url(#hood)", .5)}
  {cloth(strap, "#050c12", .5)}
  <path d="{strap}" stroke="#26394a" stroke-width="1.1" fill="none" opacity=".38"/>
  {cloth(hood, "url(#hood)", .5)}
  {cloth(peak, "url(#hood)", .5)}
  <path d="{opening}" fill="#010407"/>
  <path d="M198 200 L208 278 C216 284 222 288 230 288 C238 288 244 284 252 278
           L262 200 Z" fill="#03060a" opacity=".55"/>
  {eyes_pool(214, 196, 250, 193)}
  {rim([(("M312 166 C318 216 310 274 296 314 C290 332 288 346 292 360"), 2.4, .58),
        (("M234 102 C282 104 306 114 312 166"), 1.5, .4),
        (("M292 360 C296 374 302 386 310 398"), 1.6, .28),
        (("M310 418 C350 456 380 512 392 580"), 1.6, .24)])}
  {rim([(("M148 166 C142 216 150 274 164 314"), 1.5, .18),
        (("M148 396 C128 444 110 512 102 594"), 1.5, .13)], WARM)}'''


MODELS = [
    ("m6", "The big cowl", "Hood a bit under half the shoulder width, falling onto the shoulders as its own mass.",
     "Slit eyes. Narrow, angled, and they keep the cursor trick readable: a bright bead is easy to "
     "track at 300px. The most 'watcher' and the least 'monk' of the three."),
    ("m7", "Pulled low", "Hood dragged forward past the brow, one continuous line of light underneath.",
     "Band eyes. The most unnerving and the cheapest to draw, but it stops being a face, so the eyes "
     "can no longer follow the pointer individually."),
    ("m8", "The peaked cowl", "Tall point folded forward, a diamond opening, a strap across the body.",
     "Bead eyes: a hot core, a bloom, and a dark centre so they read as eyes and not as lamps. "
     "The most fantasy of the three, and the most readable at 300px."),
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
        <figcaption>at 900px, full detail</figcaption></figure>
      <figure><div class="stage small">{svg_for(body)}</div>
        <figcaption>at 300px, the size on the site</figcaption></figure>
    </div>
    <p class="note">{note}</p>
  </section>""")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Quiet Watch — watcher, second sitting</title>
<link rel="stylesheet" href="assets/site.css">
<style>
  .lab{{position:relative;z-index:5;max-width:1200px;margin:0 auto;padding:96px 40px 120px}}
  .lab h1{{font-size:clamp(30px,4vw,46px);max-width:22ch}}
  .lab .lede{{max-width:58ch;font-size:19px;line-height:1.62;color:var(--ink-2)}}
  .card{{border-top:1px solid var(--hair);padding:34px 0 6px;margin-top:36px}}
  .card h2{{margin:0 0 4px;font-size:clamp(25px,2.8vw,34px)}}
  .card .what{{font-style:italic;color:var(--ink-2);margin:0 0 20px;max-width:62ch}}
  .card .row{{display:flex;gap:36px;align-items:flex-end;flex-wrap:wrap}}
  .card figure{{margin:0}}
  .card figcaption{{font-family:var(--mono);font-size:9.5px;letter-spacing:.14em;text-transform:uppercase;
    color:var(--muted);margin-top:10px}}
  .stage{{background:radial-gradient(ellipse at 34% 78%,#0c161f,#04070b 74%);
    border:1px solid var(--hair);overflow:hidden;line-height:0}}
  .stage.large svg{{width:min(560px,100%);height:auto;display:block}}
  .stage.small{{width:260px;height:350px;display:flex;align-items:flex-end;justify-content:center}}
  .stage.small svg{{width:240px;height:auto}}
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
  <a href="lab.html">first sitting</a>
  <a href="index.html">the street</a>
</nav>

<main class="lab">
  <p class="eyebrow">the watcher, second sitting</p>
  <h1>Bigger hood, more of him.</h1>
  <p class="lede">Drawn for 900px this time. The crop sits at the chest so there is torso to read, the
  hood is oversized and falls onto the shoulders as its own mass, and every cloth surface carries a
  woven texture at low strength. Same light as before: moon at his right, city at his left.</p>
  <p class="lede">The three differ mainly in the eyes, since that is the detail that decides whether he
  is a person in a hood or a shape with lights in it.</p>
  {''.join(cards)}
  <p class="foot">Pick a number, and say what to change. Anything here can be combined:
  the hood of one, the eyes of another.</p>
</main>
</body>
</html>
"""
    open(os.path.join(ROOT, "lab2.html"), "w").write(html)
    print("wrote lab2.html and", len(MODELS), "models")


if __name__ == "__main__":
    build()
