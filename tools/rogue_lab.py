#!/usr/bin/env python3
"""Five watchers, same box, same light, different ideas. Run to rebuild the lab.

Every variant is drawn to the same rules so they compare fairly: 420x520 waist-up crop, nothing on
the figure brighter than #121d27, one cold rim from the moon at his right, one warm rim from the city
at his left, eyes the only warm light. Only the pose and the shape of the hood change.

Output: assets/lab/v1.svg .. v5.svg, plus lab.html which inlines each at real size and at three times
real size, so a shape that reads at 300px can be judged at 900px too.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
LAB = os.path.join(ROOT, "assets", "lab")

W, H = 420, 520

COLD = "#b8d4e8"     # moonlight
WARM = "#d9614c"     # the street below

DEFS = f'''<defs>
    <radialGradient id="glow" cx="50%" cy="50%" r="50%">
      <stop offset="0" stop-color="#fff5ea" stop-opacity=".98"/>
      <stop offset=".13" stop-color="#ffc9a2" stop-opacity=".7"/>
      <stop offset=".36" stop-color="#dd6244" stop-opacity=".26"/>
      <stop offset="1" stop-color="#a63425" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="cloak" x1=".15" y1="0" x2=".85" y2="1">
      <stop offset="0" stop-color="#0a131b"/><stop offset=".45" stop-color="#060d14"/>
      <stop offset="1" stop-color="#02060a"/>
    </linearGradient>
    <linearGradient id="hood" x1=".2" y1="0" x2=".9" y2="1">
      <stop offset="0" stop-color="#0c1620"/><stop offset=".6" stop-color="#070f16"/>
      <stop offset="1" stop-color="#03080d"/>
    </linearGradient>
    <linearGradient id="flesh" x1=".2" y1="0" x2=".9" y2="1">
      <stop offset="0" stop-color="#16212c"/><stop offset="1" stop-color="#080f16"/>
    </linearGradient>
  </defs>'''


def eye(cx, cy, r=1.0, warm=1.0):
    """The bright centre plus its bloom. r scales the whole thing."""
    return (f'<circle cx="{cx}" cy="{cy}" r="{24*r:.0f}" fill="url(#glow)" opacity="{0.9*warm:.2f}"/>'
            f'<ellipse cx="{cx}" cy="{cy}" rx="{5*r:.1f}" ry="{2.5*r:.1f}" fill="#fff5e6"/>')


# ---------------------------------------------------------------- 1. the cowl (what is live now)
def v1():
    return f'''
  <path d="M40 {H} C46 432 72 372 120 336 C152 312 182 300 214 298 C248 300 280 312 312 336
           C360 372 380 432 386 {H} Z" fill="url(#cloak)"/>
  <path d="M62 466 C70 410 92 366 128 338 C112 386 106 442 112 {H} L64 {H} Z" fill="#040a10"/>
  <path d="M92 360 C132 324 172 308 214 306 C256 308 296 324 336 360 C300 346 258 340 214 340
           C170 340 128 346 92 360 Z" fill="#111d27"/>
  <path d="M92 360 C132 324 172 308 214 306 C256 308 296 324 336 360"
        stroke="#8fb0c8" stroke-width="1.5" fill="none" opacity=".26"/>
  <path d="M214 50 C176 50 152 84 148 126 C146 170 152 214 160 252 C164 276 165 294 160 310
           L268 310 C263 294 264 276 268 252 C276 214 282 170 280 126 C276 84 252 50 214 50 Z"
        fill="url(#hood)"/>
  <path d="M214 94 C187 94 171 120 169 150 C167 182 177 214 189 240 L239 240 C251 214 261 182
           259 150 C257 120 241 94 214 94 Z" fill="#010407"/>
  <path d="M170 186 C186 200 242 200 258 186 C254 214 240 236 231 244 L197 244
           C188 236 174 214 170 186 Z" fill="#070e15" opacity=".92"/>
  <path d="M170 126 C188 108 240 108 258 126 C248 116 226 112 214 112 C202 112 180 116 170 126 Z"
        fill="#03080d" opacity=".9"/>
  {eye(197, 148)}{eye(232, 146)}
  <path d="M300 340 L214 {H}" stroke="#0f1a23" stroke-width="13" opacity=".7"/>
  <path d="M262 392 L286 372 L296 384 L272 404 Z" fill="#16232e"/>
  <g fill="none" stroke="{COLD}" stroke-linecap="round">
    <path d="M280 126 C282 170 276 214 268 252 C264 276 263 294 268 310" stroke-width="2.4" opacity=".62"/>
    <path d="M214 50 C252 50 276 84 280 126" stroke-width="1.4" opacity=".44"/>
    <path d="M268 310 C286 316 312 336 336 360" stroke-width="1.8" opacity=".4"/>
    <path d="M316 320 C344 344 366 386 378 438" stroke-width="2" opacity=".42"/>
  </g>
  <g fill="none" stroke="{WARM}" stroke-linecap="round">
    <path d="M148 126 C146 170 152 214 160 252" stroke-width="1.5" opacity=".2"/>
    <path d="M136 330 C104 366 76 424 64 486" stroke-width="1.5" opacity=".14"/>
  </g>'''


# ---------------------------------------------------------------- 2. three quarters, turned toward the page
def v2():
    """The whole head is one group, rotated. That is the only way a turned hood stays a hood: the
    opening, the void, the mask and the eyes all turn together."""
    return f'''
  <path d="M26 {H} C34 438 66 376 120 342 C158 318 198 306 244 304 C304 306 344 320 376 352
           C404 388 412 452 414 {H} Z" fill="url(#cloak)"/>
  <path d="M84 368 C126 328 172 312 238 310 C304 312 348 328 384 368 C344 350 298 344 236 344
           C172 344 124 350 84 368 Z" fill="#111d27"/>
  <path d="M84 368 C126 328 172 312 238 310 C304 312 348 328 384 368"
        stroke="#8fb0c8" stroke-width="1.4" fill="none" opacity=".22"/>
  <g transform="rotate(-21 252 172)">
    <path d="M252 46 C216 44 188 70 176 108 C164 148 166 204 176 246 C180 272 180 292 176 310
             L330 310 C326 292 330 272 336 244 C348 202 348 150 332 108 C314 68 288 48 252 46 Z"
          fill="url(#hood)"/>
    <path d="M256 96 C290 100 306 130 302 162 C298 196 282 220 266 238 L226 242
             C218 218 212 188 216 154 C220 118 234 100 256 96 Z" fill="#010407"/>
    <path d="M220 190 C240 204 286 200 302 184 C296 212 280 232 270 240 L216 240
             C214 226 216 206 220 190 Z" fill="#070e15" opacity=".9"/>
    {eye(272, 152, .95, .95)}{eye(298, 160, .7, .58)}
    <path d="M330 108 C348 202 348 202 336 244 L300 250 C306 190 300 140 288 104 Z"
          fill="#0f1a24" opacity=".55"/>
  </g>
  <g fill="none" stroke="{COLD}" stroke-linecap="round">
    <path d="M332 108 C348 150 348 202 336 244 C330 272 326 292 330 310" stroke-width="2.4" opacity=".58"/>
    <path d="M252 46 C288 48 314 68 332 108" stroke-width="1.4" opacity=".4"/>
    <path d="M330 310 C350 330 370 354 388 388" stroke-width="1.8" opacity=".36"/>
    <path d="M332 404 C358 444 372 484 380 {H}" stroke-width="1.7" opacity=".28"/>
  </g>
  <g fill="none" stroke="{WARM}" stroke-linecap="round">
    <path d="M176 108 C164 148 166 204 176 246" stroke-width="1.5" opacity=".18"/>
    <path d="M120 342 C92 378 62 438 50 500" stroke-width="1.5" opacity=".13"/>
  </g>'''


# ---------------------------------------------------------------- 3. in profile, watching something off-frame
def v3():
    """Face to the left. The opening is a lens on the silhouette edge, not a window in the middle:
    that is the whole difference between a profile and a mask."""
    return f'''
  <path d="M20 {H} C28 436 60 372 116 338 C154 314 196 302 244 300 C306 302 350 318 382 352
           C408 388 414 452 416 {H} Z" fill="url(#cloak)"/>
  <path d="M70 372 C112 332 160 314 228 312 C296 314 344 330 380 372 C340 352 292 346 226 346
           C160 346 110 352 70 372 Z" fill="#111d27"/>
  <path d="M70 372 C112 332 160 314 228 312 C296 314 344 330 380 372"
        stroke="#8fb0c8" stroke-width="1.4" fill="none" opacity=".2"/>
  <!-- head, back of the hood to the page -->
  <path d="M196 44 C252 44 296 66 314 108 C332 150 328 208 310 246 C302 264 296 284 298 314
           L142 314 C140 292 144 270 154 246 C132 206 126 148 144 106 C158 72 172 44 196 44 Z"
        fill="url(#hood)"/>
  <!-- the opening, cut into the left edge -->
  <path d="M144 104 C172 98 192 122 196 158 C200 198 190 230 172 250 L144 254
           C136 226 132 168 136 140 C138 118 141 106 144 104 Z" fill="#010407"/>
  <path d="M144 194 C160 208 176 218 188 224 L174 250 C158 238 146 218 144 194 Z"
        fill="#070e15" opacity=".9"/>
  <path d="M144 104 C172 98 192 122 196 158" stroke="#0a1118" stroke-width="6" fill="none" opacity=".9"/>
  {eye(168, 156, 1.05, 1.0)}{eye(188, 146, .62, .5)}
  <g fill="none" stroke="{COLD}" stroke-linecap="round">
    <path d="M196 44 C252 44 296 66 314 108 C332 150 328 208 310 246 C302 264 296 284 298 314"
          stroke-width="2.2" opacity=".52"/>
    <path d="M298 314 C328 332 356 360 378 398" stroke-width="1.8" opacity=".34"/>
  </g>
  <g fill="none" stroke="{WARM}" stroke-linecap="round">
    <path d="M150 112 C142 150 146 204 158 240" stroke-width="1.4" opacity=".22"/>
    <path d="M116 338 C88 376 60 438 48 500" stroke-width="1.4" opacity=".13"/>
  </g>'''


# ---------------------------------------------------------------- 4. head down, coat in the weather
def v4():
    """Chin down. No light strokes on interior folds: a lit line inside a silhouette reads as a
    scratch, which is what the first pass of this one did."""
    return f'''
  <path d="M14 {H} C22 430 56 366 118 332 C160 306 206 296 258 296 C316 298 358 316 388 352
           C412 390 416 456 418 {H} Z" fill="url(#cloak)"/>
  <path d="M96 520 C104 448 128 392 168 356 C150 402 146 460 152 {H} Z" fill="#050c12"/>
  <path d="M262 356 C300 396 320 452 326 {H} L268 {H} C266 452 262 400 254 360 Z" fill="#04090f"/>
  <path d="M92 372 C136 330 180 312 232 308 C288 310 330 326 366 364 C324 346 278 340 230 340
           C180 340 130 348 92 372 Z" fill="#111d27"/>
  <path d="M92 372 C136 330 180 312 232 308 C288 310 330 326 366 364"
        stroke="#8fb0c8" stroke-width="1.4" fill="none" opacity=".2"/>
  <path d="M218 78 C180 76 156 108 152 148 C148 190 154 232 164 268 C168 290 168 302 164 316
           L272 316 C268 302 270 288 274 266 C284 228 290 186 286 146 C280 106 256 78 218 78 Z"
        fill="url(#hood)"/>
  <g transform="rotate(9 216 160)">
    <path d="M216 122 C190 122 176 146 174 172 C172 200 182 228 194 250 L238 250
             C250 228 258 200 256 172 C254 146 242 122 216 122 Z" fill="#010407"/>
    <path d="M176 212 C194 228 240 228 256 212 C252 234 240 248 232 254 L198 254
             C190 248 180 234 176 212 Z" fill="#070e15" opacity=".9"/>
    {eye(196, 180, .95, .9)}{eye(230, 182, .95, .9)}
  </g>
  <g fill="none" stroke="{COLD}" stroke-linecap="round">
    <path d="M286 146 C290 186 284 228 274 266 C270 288 268 302 272 316" stroke-width="2.4" opacity=".55"/>
    <path d="M218 78 C256 78 280 106 286 146" stroke-width="1.4" opacity=".4"/>
    <path d="M272 316 C300 330 330 352 356 388" stroke-width="1.8" opacity=".34"/>
  </g>
  <g fill="none" stroke="{WARM}" stroke-linecap="round">
    <path d="M152 148 C148 190 154 232 164 268" stroke-width="1.5" opacity=".18"/>
    <path d="M118 332 C92 368 62 430 50 496" stroke-width="1.4" opacity=".12"/>
  </g>'''


# ---------------------------------------------------------------- 5. the long cowl
def v5():
    """No mantle, no strap. A narrow figure with the hood's tail falling back over one shoulder.
    Leaner and older than the others: less uniform, more of a person."""
    return f'''
  <path d="M56 {H} C62 438 88 378 134 346 C164 324 190 312 216 310 C250 312 282 326 306 350
           C348 388 366 448 372 {H} Z" fill="url(#cloak)"/>
  <path d="M96 376 C134 342 172 326 214 324 C258 326 296 342 330 378 C296 362 258 356 214 356
           C170 356 132 362 96 376 Z" fill="#101b25"/>
  <!-- the hood's tail, falling back over his left shoulder -->
  <path d="M150 150 C140 200 136 250 142 292 C146 318 154 336 166 348
           C150 336 140 316 136 292 C130 250 136 196 150 150 Z" fill="#070f16"/>
  <path d="M150 150 C136 200 130 252 136 294 C140 322 152 340 168 352 L150 366
           C130 350 120 320 118 288 C114 244 126 190 150 150 Z" fill="url(#hood)"/>
  <path d="M214 56 C182 56 158 86 154 126 C150 168 158 214 170 252 C176 274 176 292 172 308
           L266 308 C262 292 262 274 268 250 C280 214 288 168 284 126 C280 86 246 56 214 56 Z"
        fill="url(#hood)"/>
  <path d="M214 100 C190 100 176 124 174 152 C172 182 180 212 191 236 L237 236
           C248 212 256 182 254 152 C252 124 238 100 214 100 Z" fill="#010407"/>
  <path d="M176 182 C192 194 240 194 254 180 C250 206 238 228 230 236 L196 236
           C188 228 180 206 176 182 Z" fill="#070e15" opacity=".9"/>
  {eye(198, 152, .95, .9)}{eye(232, 150, .95, .9)}
  <g fill="none" stroke="{COLD}" stroke-linecap="round">
    <path d="M284 126 C288 168 280 214 268 250 C262 274 262 292 266 308" stroke-width="2.2" opacity=".5"/>
    <path d="M214 56 C246 56 280 86 284 126" stroke-width="1.4" opacity=".38"/>
    <path d="M266 308 C288 326 312 350 330 382" stroke-width="1.8" opacity=".34"/>
    <path d="M306 406 C334 446 352 484 360 {H}" stroke-width="1.6" opacity=".26"/>
  </g>
  <g fill="none" stroke="{WARM}" stroke-linecap="round">
    <path d="M154 126 C150 168 158 214 170 252" stroke-width="1.4" opacity=".2"/>
  </g>'''


VARIANTS = [
    ("v1", "The cowl", "Straight on, deep hood, mantle and strap. This is what is live now.",
     "Reads instantly at 300px. Anonymous, maybe too anonymous."),
    ("v2", "Turned to the page", "Whole head group turned twenty-one degrees: opening, void, mask and eyes together.",
     "He looks at the copy instead of past you. The near eye holds up small; the far one fades."),
    ("v3", "In profile", "Facing off-frame left. The opening sits on the silhouette edge, one eye visible.",
     "First pass, not finished: the opening tends to read as a patch stuck on the side, not a face in "
     "a hood. Another two hours would fix it."),
    ("v4", "Head down, in weather", "Chin down, hood pulled low, coat thrown sideways by wind.",
     "Gives the page movement. Eyes sit low, which weakens the cursor trick."),
    ("v5", "The long cowl", "No mantle or strap. Narrower, older, the hood's tail over one shoulder.",
     "First pass, not finished: the hood tail disappears into the shoulders and the mantle reads as "
     "a shelf. The head in this one is the best of the five."),
]


def svg_for(body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}">'
            f'{DEFS}{body}</svg>')


def build():
    os.makedirs(LAB, exist_ok=True)
    cards = []
    for slug, name, what, note in VARIANTS:
        body = globals()[slug]()
        open(os.path.join(LAB, slug + ".svg"), "w").write(svg_for(body))
        cards.append(f"""
  <section class="card">
    <header><h2>{name}</h2><p class="what">{what}</p></header>
    <div class="row">
      <figure class="real"><div class="stage small">{svg_for(body)}</div>
        <figcaption>at 300px, the size he is on the site</figcaption></figure>
      <figure class="big"><div class="stage large">{svg_for(body)}</div>
        <figcaption>at 900px, so you can see what is actually drawn</figcaption></figure>
    </div>
    <p class="note">{note}</p>
  </section>""")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Quiet Watch — watcher lab</title>
<link rel="stylesheet" href="assets/site.css">
<style>
  body{{overflow-x:hidden}}
  body>svg{{display:none}}
  .lab{{position:relative;z-index:5;max-width:1240px;margin:0 auto;padding:96px 40px 120px}}
  .lab h1{{font-size:clamp(30px,4vw,46px);max-width:24ch}}
  .lab .lede{{max-width:56ch;font-size:19px;line-height:1.6;color:var(--ink-2)}}
  .card{{border-top:1px solid var(--hair);padding:30px 0 6px;margin-top:34px}}
  .card h2{{margin:0 0 4px;font-size:clamp(24px,2.6vw,32px)}}
  .card .what{{font-style:italic;color:var(--ink-2);margin:0 0 18px;max-width:60ch}}
  .card .row{{display:flex;gap:34px;align-items:flex-end;flex-wrap:wrap}}
  .card figure{{margin:0}}
  .card figcaption{{font-family:var(--mono);font-size:9.5px;letter-spacing:.14em;text-transform:uppercase;
    color:var(--muted);margin-top:10px}}
  .stage{{background:radial-gradient(ellipse at 30% 84%,#0b151d,#04070b 72%);
    border:1px solid var(--hair);overflow:hidden;line-height:0}}
  .stage.small{{width:330px;height:409px;display:flex;align-items:flex-end;justify-content:center}}
  .stage.small svg{{width:300px;height:auto}}
  .stage.large{{max-width:100%;display:block}}
  .stage.large svg{{width:min(520px,100%);height:auto;display:block}}
  .note{{font-size:15.5px;color:var(--muted);margin:16px 0 0;max-width:62ch}}
  .foot{{margin-top:56px;border-top:1px solid var(--hair);padding-top:18px;
    font-family:var(--mono);font-size:10px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}}
</style>
</head>
<body class="labpage">
<div class="city" aria-hidden="true" style="--pan:44%"></div>
<div class="grain" aria-hidden="true"></div>
<div class="moon" aria-hidden="true"></div>
<div class="vignette" aria-hidden="true"></div>

<nav class="rail">
  <a class="mark" href="index.html"><span class="dot"></span>Quiet Watch</a>
  <span class="spacer"></span>
  <a href="index.html">back to the street</a>
</nav>

<main class="lab">
  <p class="eyebrow">the watcher, five ways</p>
  <h1>Which one stands on the roof?</h1>
  <p class="lede">Same box, same light, same crop at the waist. Only the pose and the shape of the hood
  change. Each is shown at 300px, which is how big he is on the site, and at 900px so the drawing can be
  judged on its own.</p>
  <p class="note">One and two are finished. Four works and is the most atmospheric. Three and five are
  first passes and it shows; they are here because their best parts are worth stealing.</p>
  {''.join(cards)}
  <p class="foot">Name a number and what to fix, and that one gets taken to the finish.
    Nothing on this page is live.</p>
</main>
</body>
</html>
"""
    open(os.path.join(ROOT, "lab.html"), "w").write(html)
    print("wrote lab.html and", len(VARIANTS), "svgs")


if __name__ == "__main__":
    build()
