# Quiet Watch — state of play

Written 2026-12-20, after the day the site stopped being a placeholder. This file is the handover: what is
live, what is running, what was decided and why, and what is still wrong. `README.md` holds the long
build notes; this holds the current picture.

---

## 1. Where it lives

- **Live:** https://desknotes-hub.github.io/Quietwatch/ (GitHub Pages, branch `main`, repo root)
- **Repo:** git@github.com:desknotes-hub/Quietwatch.git
- **Local:** /srv/library/40-products/quietwatch
- CSS is hash-stamped into every page by `bump.py` after any edit to `assets/site.css`. Pages caches for up
  to 10 minutes, so a fresh deploy can look old on the first load. Hard refresh before believing a change
  failed.
- `.nojekyll` is present so Pages serves the folder as-is.

## 2. Pages, and what each one is for

| file | role | state |
|---|---|---|
| `index.html` | hub: one statement, the last line the watch caught, live watcher panel, lamp | current |
| `watch.html` | the argument: three parts, claims, rate card, why not a monitoring tool, who it is for | current |
| `uses.html` | six perches (job boards, tenders, prices, rules, files, community) with limits printed | strongest page, untouched |
| `proof.html` | honest evidence: live watcher log at the top, dated measured runs, seven audit checks, four refusals | current, rebuilt today |
| `privacy.html` | the notice: no cookies, no analytics, no third-party requests, what an email costs you, rights and retention | new today, linked from every footer |
| `demo.html` | **the room**: six sources, filtered feed, mail rules, intake verdict, rules editor, health, sweep log | new today |
| `proto.html`, `proto2.html`, `proto3.html` | prototypes from the city/figure exploration | parked, not linked |
| `lab.html`, `lab2.html`, `lab3.html`, `lab4.html` | idea labs (figure-less directions, etc.) | parked, not linked |

## 3. What is actually running

A real watcher, independent of the demo page:

- `tools/watchproof.py` — fetches six public pages, normalises, hashes, records what moved and whether a
  filter would have sent or held it. Failures are logged as failures, never as changes.
  Sources: Hacker News front page (filtered to `hiring|Show HN`), RemoteOK job feed, GOV.UK statistics list,
  GOV.UK announcements, GOV.UK consultations, Companies House filing history.
- `tools/proofstats.py` — turns `proof/runs.jsonl` + `proof/events.jsonl` into `proof/stats.json` and rewrites
  the live section of `proof.html` between `<!--PROOF-LIVE:START-->` and `<!--PROOF-LIVE:END-->`.
- `tools/hub_live.py` — reads `proof/runs.jsonl` and rewrites two marked blocks in `index.html`: the
  rail's status line and the hub's live panel (four sources, last look, state, "held back" count). It
  also writes `proof/live.json`, which `assets/site.js` fetches on load, so the clock on the page is the
  real one rather than the time of the last build. The baked rows stay as the no-JavaScript fallback.
  The page cannot claim a number the log does not support.
- `tools/publish.sh` — the publisher. Rebakes the pages (`hub_live.py`, `proofstats.py`), re-stamps the
  cache-busting hashes (`bump.py`), and commits and pushes **only if something changed**. One commit an
  hour at most, with the numbers that are now baked in; silent no-op otherwise.
- **Cron** (user crontab, verified installed):
  - `*/10 * * * *` → `tools/watchproof.py --once && tools/hub_live.py`
  - `7 * * * *` → `tools/proofstats.py`
  - `12 * * * *` → `tools/publish.sh` (hourly deploy, so the site never goes stale waiting for a hand push)
- Output: `proof/runs.jsonl` (one line per source per sweep), `proof/events.jsonl` (one line per detected
  change), `proof/state.json` (snapshots, gitignored), `proof/watch.log`.
- First hours of data: 5 sweeps, 20 checks, 3 real changes, 203 lines held back, 0 sent.

Renders: `tools/city3d.py` (night city, the backdrop), `tools/lamppost.py` (the lamp post, 18s render).
Blender needs `LD_LIBRARY_PATH=/home/agent/3dlibs/usr/lib/x86_64-linux-gnu` and
`/home/agent/.venv-3d/bin/python`.

Compliance record: `COMPLIANCE.md` (processing register, retention, the greps that back each claim on
`privacy.html`, and what is still missing).

## 4. The angle, and why

Researched 2026-12-20; full numbers and sources in `/srv/library/30-analysis/quietwatch-market.md`.

- 5.64m UK small businesses, 4.3m of them employ nobody but the owner; only 55% of those use any software to
  run the business, and 55% still keep paper records.
- Their obstacles are competition (40%), tax (37%), energy (36%), red tape (30%). Accountants are the most
  common source of advice (34%).
- Rival shelf: Visualping from $14/mo, Distill from $15/mo, tender alert services £35–99/mo, a UK virtual
  assistant £15–35/hr.

**Conclusion:** we cannot sell checks or page counts, because a self-serve monitor undercuts us tenfold. The
product is a watched list *run for you*: the setup, the filter that stays correct, and a person to write to.
Price against an hour of a VA, not against Visualping.

## 5. Decisions, in order, with dates

- **2026-12-20** — The SVG rogue is retired. He sat at the left edge above nothing and read as a shape
  floating in the street.
- **2026-12-20** — The 3D watcher figure is parked (three sessions, no result). What worked was never
  geometry, it was one flat silhouette plus one light. `tools/rogue3d_f.py` and `watcher-sil.png` remain in
  the tree, nothing depends on them.
- **2026-12-20** — The figure was dropped entirely; the cursor lamp stayed as the one interactive thing.
- **2026-12-20** — Dashboard built as **the room**, framed as *ours*, never the client's. The site still
  sells "no dashboard", and the room is the thing we open so they don't have to.
- **2026-12-20** — Features added from competitor weaknesses, not guesses: broken-watch detection, Friday
  heartbeat, intake verdict, rules editor with "what turning this off costs".
- **2026-12-20** — Presentation: one number per section. The three-tile `.figures` grid is gone from every
  page, replaced by `.claim` lines and the `.docket` rate card.
- **2026-12-20** — Limits stated as rules we keep, not things we lack. "Four things we turn down, and why"
  instead of "what we cannot show".
- **2026-12-20** — The left column stopped being empty: a live countdown instrument, a Blender lamp post, and
  a slow band of light. On the hub the lamp is the fixed object and the city no longer pans under it.

## 6. Design rules that came out of this

1. A dark object reads by its edge and its one highlight. Detail at this size is wasted work.
2. One number per section. If three numbers matter equally, there are three sections.
3. A limit stated as a rule is a standard; the same limit stated as a lack is an apology.
4. Nothing interactive that makes the world move when the object should. The lamp answers the pointer; the
   street stays still.
5. Say the cadence, the limits and the price plainly. The buyer has no systems to hide behind.

## 7. Known wrong, or unfinished

- **`proof/live.json` is only as fresh as the last push, and Pages caches.** Fixed 2026-12-20 late: the
  panel now prints `as of HH:MM, logged N min ago` by the visitor's clock, and turns ember with "this
  page ships when we push" past two hours.
- **`.post` numbers.** Fixed 2026-12-20 late: the instrument now prints the log's own figures ("4 pages
  armed", "nothing sent since 21:00", "checks logged 80", "lines kept 14"), baked by hub_live.py after
  every sweep and refreshed from proof/live.json in the browser. What it formerly printed (576 checks,
  6 pages armed, 2 mails) was written by hand.
- **Mobile still loses the lamp post and the sweep graphics** below 860px. The hub's live panel replaced
  the old countdown there, so the phone page now has real content in that space, but it is not the same
  design.
- **Currency and market are unresolved.** Statistics are UK, prices are in dollars, the footer says
  Copenhagen. Pick one.
- **`proof.html` dates its measured runs 19 December 2026** because the proof page was written then; the runs
  themselves predate it slightly. Confirm before anyone looks closely.
- **Hub index stagger** pushes row 05 past the list's right edge on wide screens.
- **"1 hours logged"** in the live proof line — grammar, not logic.
- **The room's numbers are sample data.** Six sources, 576 checks, 0.4% wrong: all plausible, none measured.
  The proof page is the only page with real numbers on it.

## 8. Next, in the order I would do it

1. **Deferred on 2026-12-20:** the lamp on mobile. Jonas is not worried about the phone layout for now,
   so this waits behind the content and outreach work.
2. Say "as of" beside the panel's clock so a reader knows the file is from the last deploy.
3. Let the watcher run a week, then rewrite `proof.html` around what actually happened, including the misses.
4. Send the ten outreach messages, rewritten toward bookkeepers (`40-products/outreach.md`).
5. Content rewrite in the order: `watch`, then `index`, then `uses` labels, then `proof` prose.
6. Decide currency and beachhead market, then sweep prices and copy.

## 9. Deployed

- 2026-12-20 21:00 — pushed to `main` at `fd2442e` and checked on the live URL, not just locally: all
  five pages 200, `proof/live.json` 200, the panel fills from the feed over the network, no console
  errors, page exactly 1280x800. The hub now prints four sources, real look times and "61 held back".
