# Quiet Watch

**Current state, what is running, open problems: see [NOTES.md](NOTES.md).**
This file is the long build log, newest at the bottom.


A separate shop window for the automation and auditing work. Deliberately not on the desk site: a
research journal whose latest fund is down 99% is a bad place to sell a service, and the two things
should be judged on their own merits.

## Files

- `index.html`, `uses.html`, `proof.html` the shop: three static pages sharing `assets/site.css`.
- Treatment: the night watch, not a newspaper. A hand-built SVG scene (assets/night.svg, drawn by
  tools/make_night.py) of a hooded figure on a rooftop under a moon, with the eyes as the only warm
  colour on the page. Palette: night #070a0e, ink #d3dce6, ember #d9614c. EB Garamond for text, system
  monospace for every label, price and figure. No cards, no gradients that pretend to be glass, no
  stock imagery.

## What it says, and why

- One sentence: one small job that watches something and speaks only when it matters.
- Two prices, both fixed: $199 setup + $25 a month, or $99 for an audit of automation you already run.
- The free week comes before any money, because nobody believes an alert tool from a description.
- The limits are stated on the page: browser-rendered pages are out, and that is said before the job
  rather than after.

## To put it online

1. New GitHub repo, e.g. `quietwatch`, with this folder as its root.
2. Settings, Pages, deploy from branch `main`, folder `/ (root)`. Live in a minute at
   `https://desknotes-hub.github.io/Quietwatch/`.
3. Optional: buy a domain and point a CNAME at it. The page has no absolute links, so it works at any
   path or domain without edits.
4. Swap "Quiet Watch" in the title, the header and the footer if a better name appears. Three places,
   nothing else depends on it.

## After editing the css

Run `./bump.py`. It stamps `assets/site.css?v=<hash>` into all three pages so a browser cannot serve a
cached stylesheet against new markup. That exact failure, same URL and new rules, is what made the desk
site look broken and unchanged at the same time, and it is what made this site look unstyled once.

## To change later

- The email in the CTA is the desk's public address. Change it in one place if the shop should have
  its own.
- Prices live in the two cards and in the table in `index.html`. Nothing else quotes money.
- Payments are not wired up on purpose: for the first few customers, an email and an invoice beat a
  checkout button nobody has tested with real money yet.

## Open questions for the human

- Selling as "we" or "I"? The page says "we", which is fine for a one-person shop and is what the
  desk already uses.
- Danish or English first? The page is English because automation work is often remote. A Danish
  variant is a copy job, not a rewrite.

## The watcher and the city

Two generated drawings, one copy each:

- `assets/city.svg` from `tools/make_city.py` — a 2800x1000 night panorama in three depth bands.
  Every page sets `--pan` on the body, so moving through the site is moving down the same street:
  the hub looks at 44%, the watch at 60%, where it sits at 76%, the proof west at 22%.
  Hovering an index row on the hub pans the street to that page early.
- `assets/rogue.svg` from `tools/make_rogue.py` — the watcher, waist up. Drawn, not traced: a deep
  hood that is a third of the shoulder width, a mantle over the shoulders, a strap with a buckle, a
  blade behind the shoulder. Two lights only, a moon at his right and the city at his left.
  `tools/embed.py` pastes him into every page between `<!--rogue-->` markers.
  The first version failed because the hood was as wide as the shoulders. Proportions are the whole
  thing: shoulders span x 40-380 of 420, hood is 148-280, head 196 tall. The drawing lives in one file and is
  pasted into every page between `<!--rogue-->` and `<!--/rogue-->` markers. Run `embed.py` after
  editing the figure. An `<object>` was tried first and painted a white box behind him.

Fog is two fixed sheets (`.fog`, `.fog.b`) blended with `screen`, blurred, drifting on a 54s and 76s
loop, both still under reduced motion. They sit above the figure and below the rooftop, so his boots
come out of mist rather than out of nothing.

`assets/site.js` moves his pupils toward the pointer and drifts the street a few pixels, both off
under `prefers-reduced-motion`. Each page sets `--rogue-x`, `--rogue-b` and `--roof` (parapet height),
so his legs are cut by a rooftop edge that sits at a different height in each street.

## Speed

The page was doing 15fps while the pointer moved. Three causes, all fixed, measured with a
requestAnimationFrame harness that fires a pointermove every 8ms:

1. every pointer move set `--drift`, which changed `background-position` on a 4300px-wide panorama.
   That is a full repaint per frame. The parallax is gone; 16px of drift was not worth 14 frames.
2. the pupils were SVG elements, so moving them repainted the whole drawing. They are two tiny
   `.eye` divs now, moved with `translate3d`, sitting after the svg so they paint on top.
3. two full-screen `filter:blur()` + `mix-blend-mode:screen` fog layers, plus a dotted grain layer
   with `overlay`. The blur was doing what the gradients already did; the grain is a 128px PNG tile.

The panorama is baked to `assets/city.webp` (30 KB, was a 230 KB svg with ~2000 rects behind it).
`tools/make_city.py` still owns the drawing; re-bake after editing it with a 2800x1000 screenshot.

Result: 15.4 -> 60 fps, capped, at 1280x800 in software rendering.

After any css edit: `python3 bump.py` (hashes the stylesheet into all four pages), then push.

## The 3D watcher (in progress)

The live site still uses the SVG figure. These are renders from `tools/rogue3d_cloth.py`
(bpy + Cycles, CPU, ~2 min at 760x980 / 96 samples), working toward a painted-looking
watcher to replace it.

    LD_LIBRARY_PATH=/home/agent/3dlibs/usr/lib/x86_64-linux-gnu \
      /home/agent/.venv-3d/bin/python tools/rogue3d_cloth.py p1

What works: the head. A closed cowl with a black surface laid on its front reads as an
opening lost in shadow, and two small ember eyes inside it carry the face. Cold key plus a
rim plus fog give a silhouette with a lit edge.

What does not, yet:
- hands down the attempt to give the figure shoulders. Every separate garment loft meets
  the cowl at a hard intersection, and that intersection shows as a horizontal shelf or
  a plate across the chest. Rolling the hem, lowering it out of frame and thinning it have
  all failed to hide it.
- the folds. Angular radius modulation gives two or three large soft bays, not cloth ribs.
  A finer rib needs either real cloth sim on a much denser mesh, or folds built as separate
  strip meshes instead of one loft.
- silhouette. Without arms, the body is a cone.

_Update, e-series._ These three notes are now in: the values came down (key 105, rim 540,
exposure -0.45, cloth base ~0.004), the face is recessed instead of laid on top, and the cowl
has a rolled edge.

How the head is built now, because it took a few wrong turns:
- the cowl is a closed loft with an elliptical hole cut in the front;
- a tube is swept round that hole to make the rolled edge, thickest at the jaw, thinnest at
  the brow. Its only job is to cover the cut, which is what was showing as a shelf before;
- a lining loft at 0.93 of the cowl radius sits inside so nothing but shadow shows through;
- the hood's solidify writes the lining material to the inner shell and the rim
  (`material_offset`), so the inside of the cowl is black rather than lit cloth;
- the eyes are two small emitters at the lining surface, deliberately unequal.

f-series, for menace: the opening is narrower and taller with a pointed brow, the rolled edge is
thinner at the brow and heavier at the jaw, the crown is pulled into a peak that leans back, the
cowl has creases, the material is wool not silk (sheen 0.38), the key sits further round the side
so the brow shadows the eyes, and the camera is a little below eye line. The lining is a pure
diffuse black, so it cannot catch a highlight.

Menace pass: the embers are now flat slanted lozenges (scaled 1.45 x 0.52 and turned inwards 15
degrees), which reads as a glare where two round dots read as eyes; the cheeks are squared off
instead of bulging; the shoulder line is squarer; the brow line is tilted so the shadow over the
eyes is not level; the crown slouches backwards off centre. A tall pointed crown was tried and
rejected, it reads as the wrong thing entirely.

`renders/watcher-f22.png` (also `watcher-best.png`) is the current best frame.

Next: build the cloak out of a few overlapping panels (front left, front right, back, each
a rolled-edge sheet) rather than one closed loft, and keep the current head. The framing
that works is the close portrait (p1); the waist-up shot needs the panels first.

## Simple fallback

`assets/watcher-sil.png` is the f22 render flattened to a silhouette by script (no more 3D work):
darks crushed, colour pulled cold, embers left. One asset, no live geometry.

## proto3 — Blender night city + the lamp

tools/city3d.py renders the backdrop (procedural boxes, procedural window shader,
ground, moon, two haze volumes, glare). Latest bake: renders/city-city3.png at
2400x800 -> assets/city2.webp (top 42% faded into #05080d) -> proto3.html.

proto3.html framing notes:
- city sits `center bottom/100% auto`, filter brightness(1.16) saturate(1.02) blur(.6px)
  so the windows stop reading as hard rectangles
- .sky::after scrim is only rgba(4,7,11,.14); the old flat 30% wash killed the glow
- the old .horizon line at 26vh and the .ground slab were removed: they drew a
  straight line across the mid-rise band that did not match the render's own ground
- .watchclip silhouette narrowed to shoulders + body; 86%-wide hem read as a cone
- .lit radial dropped to .34 alpha; at .50 the top of the cowl went milky

## The SVG rogue is retired (2026-12-20)

All four pages now use the Blender city (assets/city2.webp, baked from
renders/city-c1.png at 4800x1600, downscaled to 3600x1200, brightness 1.22,
top 34% faded into #05080d) and the light-only watcher:

- `.rogue`, `.eye`, `.eye-glow`, `.parapet` and `.moon` are gone from site.css;
  the baked render carries its own moon and haze
- `.watcher` is a clip-path silhouette: `.fill` hides the city behind him,
  `.lit` and `.rim` exist only inside a mask centred on `--lx/--ly`,
  `.eyes` is two slanted slivers under the same mask
- `.cone` is the 600px lamp, `mix-blend-mode:screen`, moved with translate3d
- site.js lerps the lamp at 0.14 and writes `--lx/--ly` on a rAF tick that stops
  when the pointer settles, so an idle page does no work (measured 58.6 fps at 1440)
- `.city` background-size is `100% auto` (width fit, bottom anchored). The old
  `auto 154%` zoom blew the windows up into blobs on a 3:1 render
- hub `.before` scrim strengthened to .92/.62 so the copy survives over the skyline

Render cost: 4800x1600 @ 128 samples with both fog volumes took 2949 s on this CPU.
3600x1200 @ 96 is the sensible default from here (RES=3600,1200 SAMPLES=96).

## The figure is gone too (2026-12-20)

Dropped the `.watcher` markup, CSS and the mask-variable code from site.js. On the
live pages he stood at the left edge in a wide sky with nothing under him, so he read
as a shape floating in the middle of the street rather than a man on a roof. No plan
earned him his place, so he came out.

What is left of the idea is the lamp: `.cone`, 600px, `mix-blend-mode:screen`, lerped
at 0.14 and moved with translate3d. It brightens the windows it passes over, which is
the one part of "you are the one watching" that does not need a body. Measured 60.9 fps
on watch.html with the pointer moving. Removed on small screens, where there is no
pointer to hold it.

## demo.html — the room (2026-12-20)

The dashboard is ours, not the client's: six sources, the feed of what came out,
the mail rules, and the sweep log. Self-contained page (site.css for the chrome,
inline <style> and <script> for the dashboard), sample data in the markup.

Working, not a picture:
- click a source to filter the feed to it; chips filter everything / mailed / held back
- four mail toggles; turning off both instant and digest greys the preview and says
  the message would be dropped
- "send a test" appends a row to the sweep log and raises a toast
- clock and "next sweep in N min" are real, from the visitor's own clock
- the 24-bar strip is generated, two bars marked as the days changes came in

Standing rule the copy has to keep working around: the site sells "no dashboard",
so the room is always framed as the room we sit in, never one the client has to open.
Pages that contradicted that were reworded: index kicker, watch.html h1.

## Copy pass from the market research (2026-12-20)

Research note: /srv/library/30-analysis/quietwatch-market.md (LSBS 2025 + BPE 2025 + one secondary).

- hub: added a subline that names the pages ("a tender portal, a competitor's price, a filing list,
  a supplier's stock feed ... no notification, no RSS, nobody to ask"), so the first screen sells the
  job rather than the concept
- watch.html: new "Who this is for" section, three profiles (sole trader bidding, maker selling online,
  two-person firm with obligations) plus the bookkeeper line
- outreach.md: bookkeeper/accountant variant added, with the reasoning (34% of no-employee businesses
  ask an accountant; they are the only channel that does not need the website to work)
- bump.py now stamps demo.html too (it was carrying a stale ?v=)

## Room features added from the need research (2026-12-20)

Four features, each one answering a failure the rival tools are known for:

1. **Broken-watch detection.** Every watch re-read in full nightly; if the rows change shape the watch is
   paused and the client is told with old and new layout side by side. Evidence: selectors "can be noisy
   without proper selectors" and JS-rendered pages fail silently (thunderbit comparison, fetched).
2. **Friday heartbeat.** One line a week when nothing has happened, so silence means "nothing changed"
   rather than "nothing is watching". Evidence: the whole pitch rests on quiet, and unearned quiet is the
   one failure a client cannot see.
3. **Intake verdict.** Paste a url and the page classifies it: feed / plain html / procurement portal /
   login wall we will not take. Evidence: Visualping "states it will not solve CAPTCHAs or bypass crawling
   protections" (same source), so the limits have to be said at the door, not in terms.
4. **Rules editor with a price on each rule.** Toggling a suppress rule off shows "+22 mails a week".
   Evidence: the value is the filter, so the room has to make the filter visible and make weakening it
   feel expensive.

All four are inference from the research plus the existing pitch, not measured demand.

## Presentation pass on proof.html (2026-12-20)

Replaced the equal-weight tile grid in the live section with:

- **a hero number**: lines sent over lines held ("0 / 40"). One number per section, sized to be the
  only thing you read first
- **a sweep strip**: one fixed-width mark per sweep, coloured quiet / held / sent / failed, right-aligned
  and capped at 72 marks (12 hours). Quiet becomes a shape instead of a claim, and the page gets better
  the longer it runs
- **the mails themselves** as small cards: source, timestamp, the lines that were sent (or the plain
  "no line survived the filter, nothing was sent"), and the added/removed/held counts

Generator: tools/proofstats.py, run hourly by cron. The strip and cards are built from proof/runs.jsonl
and proof/events.jsonl, so the page cannot be flattered by hand.

## Killing the three-tile grid (2026-12-20)

`.figures` gave every number the same weight, so nothing landed. Replaced on watch.html and proof.html:

- **.claim** — one number (mono, ember, 20-30px) against one sentence, ruled top and bottom. Used for
  "15 min / 1 / $0" and for the 205 / 4 / 0 measured runs.
- **.docket** — the existing price-list pattern (label · dotted leader · value), now also used for what
  the monthly covers. Reads as a rate card rather than three equal boxes.

Rule going forward: one number per section. If a section needs three numbers of equal importance, the
section is actually three sections or none.

## The left column is no longer empty (2026-12-20)

Three things now stand in the 42vw of city beside the sheet pages:

1. **.post** — the instrument. A real countdown to the next sweep (from the visitor's own clock, 15-minute
   cycle), 96 tick marks for the last day of sweeps with the current one lit, and two numbers: checks today,
   mails sent. Fixed, pointer-events none, hidden under 860px.
2. **.lamp** — a Blender render (`tools/lamppost.py`, 900x1800, 48 samples, film transparent, 18s) of one
   street lamp: slim pole, quarter-bend arm, shallow head with a weak filament. Baked to assets/lamp.webp at
   620px. Sits at left 20vw, 76vh tall, scale-flipped off, z-index 2 so the sheet and the post sit over it.
3. **.scan** — a 30vh band of light crossing the page every 90s, 5% opacity. Honest about being atmosphere;
   removed under prefers-reduced-motion and under 860px.

Lesson from the earlier figure work applied here: a dark object reads only by its edge, so the lamp is one
silhouette plus one warm bulb and one cold rim, not a model with detail nobody will see at this size.

## Disclaimers rewritten as policy (2026-12-20)

The proof page had a section headed "Better printed here than discovered later" that listed everything we
cannot do, starting with "No clients". Read cold, that is a page telling the visitor why to leave. Replaced:

- lede: "This page is measurements, not testimonials" instead of "there are no clients yet"
- section: "Four things we turn down, and why" as a docket of refusals (login walls never, banned reading
  never, sub-15-minute not sold, interpretation is your adviser's call), with one paragraph explaining the
  reason for each

Rule: a limit stated as a rule we keep is a standard. The same limit stated as a thing we lack is an
apology, and it belongs in a footnote, not a headline.

## Hub rework: one fixed object, and a rail that says something (2026-12-20)

- **The lamp stays still.** The hub's index rows used to pan the city on hover, which read as the lamp
  drifting because the whole background slid under it. That preview is gone. The lamp is now the fixed
  object on the page: hovering a row sets body[data-lamp=lit], which warms the bulb's drop-shadow.
- **The menu is the index list.** The hub rail no longer repeats four links that appear two inches below
  it. It shows mark, a status line ("watching 6 pages · next look 04:24", off the visitor's clock) and
  contact. The numbered list below is the navigation.
- **Inside pages get numbered rail items** (01 the watch, 02 where it sits, 03 proof, 04 the room), with
  the current page's number in ember. Numbers match the hub index, so the two navigations agree.

## The hub stops lying, and the phone page stops being clipped (2026-12-20, evening)

Jonas's note was that the layout still reads as dead space and that he wants objects and life rather
than more prose. Three changes, all of them fixes before they are features.

- **The live panel.** The upper-right of the hub was empty. It now carries the watcher's own log:
  four sources, the clock time of their last look, quiet or changed, and "54 held back" in ember when
  a sweep found something the filter stopped. Built by `tools/hub_live.py` from `proof/runs.jsonl`
  after every sweep, so the hub cannot print a number the log does not support. The rail's status line
  comes from the same function: it said "watching 6 pages" while the watcher ran four.
- **Quantities, not adjectives.** One number per row, absolute clock times only. "3 min ago" written
  at build time is a lie by the next sweep.
- **Two layout bugs found by rendering rather than reasoning.** The fog layers ran 200px past the
  right edge, so every page was 77px too wide at 1280 and 23px at 390; and `html,body{height:100%}`
  locked the phone page to 844px, which put rows 03-05 and the price line below an unscrollable edge.
  Fixed with `overflow-x:hidden` on `html` and `min-height` on `body`; checked at 360, 390, 768, 1024,
  1280 and 1920 across all five pages: no overflow, nothing clipped.
- Removed the three `nth-of-type` padding rules that indented rows 02-04 by 9, 19 and 29px. It read as
  a mistake, because it was one.

Publishing is still a manual `git push`, so the live page shows the time of the last push, not of the
last sweep. That is stated in NOTES.md rather than hidden.
- Follow-up the same evening: the panel's clock was a build-time clock, which is stale within ten
  minutes on a page about not being stale. `hub_live.py` now also writes `proof/live.json` and
  `assets/site.js` fetches it on load, with the baked rows left in the HTML as the no-JS fallback.
  `bump.py` hashes `site.js` as well as the stylesheet now, for the same cache reason. Checked over
  http (not file://, where fetch would fail silently): panel and rail both render from the live feed,
  no console errors, and all five pages stay clean at 360, 390, 768, 1024, 1280 and 1920.

## One lamp, one place (2026-12-20, late)

Jonas: keep the lamp post in the same spot on every screen and looking the same, and if it ever differs
it should be obvious why, like the light being on.

It stood at `left:20vw; height:76vh` on the four content pages and `left:7vw; height:88vh` on the hub, so
walking from the hub into a page moved a fixed object for no reason a reader could name. Now:

- `.lamp` carries the only geometry: `left:7vw; bottom:-6vh; height:88vh`, one image, one dim glow. The
  `hub-lamp` and `hub-scan` variants are gone from the CSS and the markup.
- The only difference left is the light. `body[data-lamp="lit"]` warms and brightens it; it comes on while
  you are choosing where to go, on the hub's index and in the rail of every inside page alike.
- `.scan` runs at the same opacity everywhere, `.42`; the hub had it at `.35` and the pages at `.5`.

Measured, not eyeballed: at 1280, 1024 and 1440 the lamp's box is identical on `index`, `watch`, `uses`
and `proof` (1280 -> 90,144 352x704; 1024 -> 41,208 320x640; 1440 -> 101,144 352x704). `demo.html` is the
room and has no lamp at all; it is the one page that is deliberately a different thing.

Also worth knowing: an early pass thought the hub's menu rows were indented, 13px per row. Pixel-scanning
the render put every row's number at x=423 and every title at x=474. The diagonal was the dotted leaders,
which start after titles of different lengths. Nothing was misaligned; the eye was.

## The menu stops looking generated (2026-12-20)

Jonas: "it feels very AI right now." He was right, and the menu was the clearest example.

What it was: five numbered rows, `01` to `05` in ember, an uppercase monospace label in a right-hand
column, dotted leaders between label and description, a hairline under every row. That is the exact
furniture of a thousand generated landing pages, and worse, the numbers implied a sequence and a
priority the site does not have. There is no step one of five.

What it is now:

- Four plain sentences, no numbers: name, then what it carries, separated by a gap instead of dots.
- One rule above the group, none between the items. (The first attempt still had red lines between the
  rows: they were the global `a` underline, not a deliberate border. Killed with `border-bottom:0` on
  the row and an underline that appears only under the label on hover.)
- The mail is prose at the foot of the page rather than a fifth menu item, because it is an action.
- Labels say what they are: "Where it earns its keep", "the log from the watcher we run", "the dashboard
  we keep, so you don't have to". No "perches", no "the room, live".
- On a phone the rows stack label over description instead of the old three-column grid.

## The hub, reworked as a note (2026-12-20, last change of the day)

Jonas: "it still looks the same... rest should be reworked bottom up." He was right that changing the
menu's furniture was not a redesign. Kept, on his word: the lamp, the live panel, the night backdrop.
Everything else on the hub was rebuilt.

- No display headline with an italic flourish, no subline, no menu block, no numbering, no dotted
  leaders, no rules between items. The page is one column of prose: a small stamp, one line set larger,
  three short paragraphs at reading size, prices inside the prose.
- The menu is a sentence. "Read what the watch does, or where it earns its keep, or the log from the one
  we run, or the room we keep it in." Links are words in that sentence, not a list of destinations.
- The scrim moved with the column so the text sits on a darkened patch rather than on the brightest part
  of the skyline.
- Two alternatives were drawn first and are kept as `lab5.html` (this note) and `lab6.html` (a broadside
  with a large statement). The broadside was rejected because headline-over-paragraphs is the same shape
  the generated pages use; the note is the one that does not look like a landing page.

Two self-inflicted bugs on the way, both from replacing a CSS block by slicing between section comments:
once I cut the `.watchsheet` rules and the panel rendered as a bare bulleted list, and once I restored
15k of unrelated CSS by slicing to the wrong marker. The stylesheet was rebuilt from `fd46cf8` with the
hub block swapped and the panel rules re-attached explicitly. Worth remembering: slice by selector, not
by neighbourhood.

## The lamp gets its light, and the panel says how old it is (2026-12-20, last)

Jonas's note stood: the page still read as dead space, objects and life rather than more prose. Two
things, both fixes.

- **The lamp now casts.** The render has a lit bulb and nothing around it, so against a black sky the
  post read as a thin line and the 42vw to its left read as empty. `.lamplight` is one fixed div the
  same size and place as the lamp image (44vh wide, 88vh tall, 75% / 33% for the bulb, measured off the
  render): a small warm halo at the head and a shallow pool on the pavement below it. Static, pointer-
  events none, gone under 860px with the lamp. Only the bulb changes when the light comes on.
- **The vignette was eating it.** `.vignette` still held `rgba(1,3,6,.85)` at 8% 92% of a 44vw box,
  written when a figure stood there. It darkened the exact corner the lamp occupies. Down to .62.
  The lamp image itself is at `brightness(1.7)`, which is what makes the pole's cold edge read at all.
- **"As of".** The live panel prints the sweep's clock, which says nothing about how old the sweep is.
  A new `.wo` line under the panel prints `as of 21:20, logged 2 min ago`, computed in site.js from
  `proof/live.json`'s `generated` stamp against the visitor's clock. Past two hours it turns ember and
  adds "this page ships when we push", because the deployed file is only as fresh as the last push.
  hub_live.py bakes a no-JavaScript fallback between `<!--WATCH-AGE-->` markers.
- **A footer on the hub**, so the page ends on something to do (the mail) instead of 250px of skyline.

Known and not fixed: `.post` on watch.html still prints baked sample numbers (576 checks, 6 pages
armed) while the real watcher runs four sources. It is the same class of lie the hub panel was fixed
for, and it wants the same treatment: read proof/live.json, or drop the counts.

## The instrument stops inventing numbers (2026-12-20, later)

`.post` sat in the left column of watch, uses and proof saying "6 pages armed", "checks today 576",
"mails sent 2", "nothing to say since 09:12". Every one of those was typed by hand, on a site whose
argument is that the numbers are the watcher's own, and the hub panel had already been fixed for
exactly this. Now:

- `tools/hub_live.py` reads `proof/runs.jsonl` once and writes the three marked spans in all three
  pages: armed sources, the last time a line passed the filter, checks logged, lines kept. Baked, so
  the post still says something with javascript off.
- `assets/site.js` refreshes the same three from `proof/live.json`, which now carries `checks`, `sent`
  and `armed` as well as the rows.
- The label says **lines kept**, not mails sent. `watchproof.py` records `sent` as the lines that would
  pass the filter; no mail leaves this box. A number called "mails sent" with no clients would be the
  one lie on the page a visitor could not check.
- `.post .inner` got a faint left-to-right scrim, because the lamp pole now runs through the numbers
  and the numbers have to win.

## No more pointer light, and the hub shows something instead of describing it (2026-12-20, later still)

Jonas: "just blocks of text seems very boring, also theres a colum of light to the left for some
reason". Both were fair.

- **The column of light was `.cone`.** A 600px layer of screen-blended light that followed the cursor,
  left over from the figure work. With no pointer it parked wherever the cursor last was and read as an
  unexplained light standing in the street. Removed from all five pages, with its rAF loop and its CSS.
  The lamp post is now the only light on the page.
- **The lamp was also too bright.** `brightness(1.7)`, which I put there this evening to make the pole
  read, turned the pole into a luminous column. Down to 1.08: a dark post with a thin cold edge, a lit
  head, and the halo doing the work.
- **The hub shows one real thing.** `.catch` is the last line the watch actually caught, from
  `proof/events.jsonl`: the hour, the source, the line itself, and how many lines came and went that
  hour with only one surviving the filter. One line of real output says what three paragraphs of
  description were saying, and it changes every time the watcher finds something.
- The hub's prose is down from four paragraphs to two: the price and the browser caveat in one, the
  four links and the ask in the other.
- `hub_live.py` bakes the block between `<!--CATCH-->` markers; `site.js` refreshes it from
  `proof/live.json` (`catch` key) so the page updates without a push.

Still open, and Jonas's call: the lamp post itself. It is atmosphere, not content, and the hub now has
a real object a few inches to its right. Either it earns its place or it comes off.

## The column of light, third time lucky, and short links (2026-12-20, late)

Jonas came back with two more: the column of light was still there, and the lamp's light had visible
edges that got worse on hover. He was right on both, and both were mine.

- **The column was the drop-shadow.** `filter:drop-shadow(0 0 40px ...)` on a 620x1240 image glows
  round the tall thin pole as well as the head, so the post read as a soft vertical shaft, and the
  shadow's own falloff was the "edge". Removed. The lamp image is now at `brightness(1.05)` with no
  shadow at all.
- **The edges were radial-gradient banding.** Two gradients at 0.17-0.26 alpha over a near-black sky
  show their own contour rings, and `body[data-lamp="lit"]` pushed the alphas up, which made the rings
  worse on hover. Replaced with one solid ellipse plus `filter:blur(30px)`: no stops to band.
- **The halo over the head was cut too.** A blurred warm disc over the bulb turned into a brown smudge
  as soon as it crossed the city, because the Blender render already lights its own bulb and a second
  light only dirties it. What is left is the pool on the pavement under the head, which is what a
  street lamp actually puts on the ground. The lit state now brightens the image itself
  (`brightness(1.18)`) rather than adding a light layer, so hovering cannot introduce an edge.
- **The four links on the hub are short:** "Read the watch, what it watches, the proof, or the room."
  The old sentence spent a clause on each destination and read as a generated call to action.

Noted, not fixed: the hub's column scrim (`main.note::before`) sits above the lamp, so the post is
dimmer there than on the inside pages. Same object, same place, one different amount of copy ink over
it.

## The post is a silhouette now (2026-12-20, later still)

Jonas: "light column is still there". Every light layer had been removed, so the only thing left on the
left that emits anything was the post itself: the render's pole is a 1px line at 86/102/119 over 252
alpha, which at 88vh reads as a thin luminous column rather than a dark object against the sky.

`assets/lamp2.webp` is the same render with the darks multiplied by 0.42 and everything above 150
luminance untouched, so the pole and head go dark and the bulb stays white. That is the rule the figure
work ended on: a dark object reads by its edge and its one highlight, never by a surrounding glow.
Renamed rather than overwritten, because an image URL is not hashed by `bump.py` and a cached lamp would
have outlived the change.

If a column is still visible after this, it is not the lamp and not the pointer light, and it wants to be
described rather than guessed at: full height or lower half, at the very edge or a third in.

## The column of light was the scrim's left inset (2026-12-20, found at last)

Jonas sent a screenshot. That ended three rounds of guessing, and the answer had nothing to do with the
lamp: `main.note::before`, the scrim that darkens the page under the hub's copy, was declared
`inset:-8% -6% -4% 4%`. The fourth value is the left inset, so the scrim started 4% in from the left edge
and never covered the last ~80px. The city panorama showed through that strip at full brightness, next to
the scrimmed column of text, and the result read exactly as described: a column of light down the left
side with a soft edge.

Measured, at 2071x963 in the region below the copy: the strip was 19 against 10 a few hundred pixels in.
Now that the scrim reaches past the left edge (`-6%`), it is 10, 10, 10 across. The scrim also became a
flat 0.46 wash plus a softer ellipse behind the words, so there is no single boundary anywhere on the
page to read as an edge.

Lessons, both of them mine:
- A four-value `inset` is a rectangle, not a margin. The scrim was drawn as if the page had a left margin
  it does not have.
- Three rounds were spent on the lamp because the complaint said "column of light" and the lamp was the
  light I knew about. The screenshot took two minutes to settle it. Ask for one sooner.

## The links get a body: the index hangs off the lamp post (2026-12-20, last of the night)

Jonas: "only having simple text hyperlinks is not it. We have dead space on the left we can try to use."

The four links left the sentence. `.spine` is one vertical hairline in the left column, placed at
`calc(7vw + 16vh)`, which is exactly the x of the lamp post's pole; the four names hang off it with a
short tick each, evenly spaced, no numbers, no per-row rules, no descriptions. Read cold it is a table of
contents standing next to a lamp post, which is the one piece of furniture this page can have without
looking generated.

- The rule lines up with the pole so the two read as one vertical line: hairline above, dark post below.
- Hover: the tick grows and turns ember, the name lightens. Focus does the same, so it is usable by
  keyboard.
- The index sits in the top-left, above the lamp head, which is the emptiest part of the page; the copy
  column starts at 33vw so nothing collides. At 1024 it moves to `calc(4vw + 13vh)` with the lamp.
- The centre column lost the sentence, so it now ends on the ask: "name a page you keep opening and we
  will say whether it can be watched."
- On a phone the spine drops to a static list above the copy, since there is no column to hang it in.

Measured at 1024/1280/1440/1920: the index never reaches the copy column (1024: index ends 252, copy
starts 307).

## The index learns the site's language (2026-12-20, last)

Jonas: "better but lets see if we can do something to make it fit the theme." The first index was Garamond
names on a hairline, which is a book's contents page: fine in itself, wrong here, because every other
piece of furniture on this site is monospaced, letterspaced and carries a dot that means something.

- Names are mono, 12px, tracked out, with the caption idiom borrowed from the watcher panel ("the pages",
  a dot and a label). No numbers, still no rules between items.
- Each name sits on its own small lamp: a dot on the rule, dark at rest, ember with a glow when you point
  at it, so the index is four lights along the pole rather than four underlined words.
- The foot of the rule is a clock, not a label: "next look 02:46", the same fifteen minutes the watch runs
  on, counted down by the visitor's browser. The empty column now says something true instead of sitting
  there.
- Caption, items and clock all hang off a rule placed at `calc(7vw + 16vh)`, the pole's own x, so the
  hairline above and the dark post below read as one vertical line.

Bug found on the way, worth remembering: on a phone the index lost its caption and clock but kept its
items. `position:static` in the mobile query put the block under the fixed, z-indexed city/fog/grain
layers; the items survived only because they are `position:relative` themselves. The index is now
`position:relative` on small screens too, and paints above them.

## 2026-12-20 — the rail stops numbering, and the site publishes itself

Two things, both about the site telling the truth without a person in the loop.

**The rail lost its numbers.** The inside pages carried `01`–`04` beside their links while the hub's left
index had already dropped them. Numbers imply a sequence and a priority the site does not have, and the two
navigations disagreed on the same page-turning. So the rail now speaks the hub's language: a 4px dot, then
a mono name, ember on the current page. Labels match the hub word for word (the watch / what it watches /
the proof / the room), and `contact` stays dotless because it is not a page.

The rail's dots did not appear at desktop width after that edit, and the cause was not the rail at all.
`@media(max-width:1100px){.lamp,.lamplight{...}` was never closed. Every rule below it, including the whole
new rail block, was nested inside a max-width query, so it applied on narrow screens and vanished on wide
ones. `awk`-reading the file top to bottom hid it because the media line looked complete. A brace counter
over the whole file found it in one pass:

    python3 - <<'PY'
    s = open("assets/site.css").read(); d = 0
    for ch in s: d += (ch == "{") - (ch == "}")
    print("final depth", d)
    PY

Rule: after any CSS edit that changes nothing visible, count braces before debugging the selector.

**The publisher.** `tools/publish.sh`, hourly at :12. It rebakes from the logs, re-stamps the hashes, and
commits only when the tree actually changed, then pushes. The page used to say "this page ships when we
push", which was honest about a real weakness: the watcher wrote a line every ten minutes and the site only
learned about it when someone deployed by hand. Now the sentence only appears if the publisher itself has
stalled for two hours, and it says that instead.

The first version of the publisher committed every run, forever. `proofstats.py` found its marker with
`page.index("<!--PROOF-LIVE:START-->")` and then re-inserted the line with a two-space indent, so the
indent grew by two spaces a run: a one-character diff, a new commit, an hour later another. The fix is to
cut at the start of the line, not at the start of the marker:

    a = page.index("<!--PROOF-LIVE:START-->")
    a = page.rfind("\n", 0, a) + 1

Rule: any generator that rewrites its own output has to be run twice in a row before you trust it. The
second run must print `nothing changed`.

## 2026-12-20 — the repo stops carrying what the site does not load

The tracked tree was 57 MB, and 55 of it was `renders/`: ninety PNGs of city and figure iterations, every one of
them an intermediate. The pages load two images, both already in `assets/`. So `renders/` is now gitignored and
its PNGs are deleted from disk; the render scripts stay, and re-running them rebuilds any frame.

Nine parked pages went the same way (`lab.html`, `lab2`-`lab6`, `proto`, `proto2`, `proto3`) along with the ten
`assets/lab/*.svg` they used. They were unlinked, unreachable from any page, and the only pages on the site
without a notice. Nothing references them; `grep` for their filenames across the six live pages returns nothing.

History was then rewritten to drop both from every commit, and the remote force-pushed. A tree of 1.6 MB sitting
on 59 MB of history is not a small repo, it is a small repo with a large receipt. Backup bundle taken first.

Lesson worth keeping: version control is not a backup and not an archive. Intermediates belong on disk.
