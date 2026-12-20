# Quiet Watch

A one page site selling a watched page: we read the page you keep opening and say something only when it
changes. It is also its own proof, because the watcher that sells the service runs in this repo and publishes
its log.

Live: https://desknotes-hub.github.io/Quietwatch/ · Pages, branch `main`, served from the repo root.
`.nojekyll` is present so the folder is served as-is.

## The six pages

| file | role |
|---|---|
| `index.html` | the hub: one statement, the last line the watch caught, the live panel, the index down the left |
| `watch.html` | the argument: three parts, rate card, why not a monitoring tool, who it is for |
| `uses.html` | six perches, each with its limit printed beside it |
| `proof.html` | the watcher's own log, dated measured runs, the seven audit checks, four refusals |
| `demo.html` | the room: a sample of what the client never has to open. Sample numbers, labelled as sample |
| `privacy.html` | no cookies, no analytics, no third-party requests, and what an email costs you |

Every footer links the notice. `COMPLIANCE.md` is the record behind it.

## The watcher

`tools/watchproof.py` fetches six public pages, normalises the text, hashes it, and records what moved:

- Hacker News front page, filtered to `hiring|Show HN`
- RemoteOK job feed
- GOV.UK statistics list
- GOV.UK announcements
- GOV.UK consultations
- Companies House filing history (BP P.L.C., company 00102498)

One line per source per sweep in `proof/runs.jsonl`, one line per detected change in `proof/events.jsonl`,
snapshots in `proof/state.json` (gitignored, because raw feed text can carry third-party addresses).
A failed check is logged as a failure, never as a change.

## Baking and publishing

Nothing on the site is hand-typed that the log can supply.

- `tools/hub_live.py` rewrites the marked blocks in `index.html` and the `.post` numbers on the inside pages
  from the logs, and writes `proof/live.json`, which `assets/site.js` fetches so the panel is right on the
  visitor's clock rather than the build's.
- `tools/proofstats.py` writes `proof/stats.json` and the live section of `proof.html`.
- `bump.py` stamps a short hash of `assets/site.css` and `assets/site.js` into the URL on all six pages. Run it
  after any edit to either, or the browser serves yesterday's file.
- `tools/publish.sh` runs the three above, commits only if the tree changed, and pushes. Silent otherwise.

## Cron

```
*/10 * * * *  tools/watchproof.py --once && tools/hub_live.py
  7  * * * *  tools/proofstats.py
 12  * * * *  tools/publish.sh
```

The site therefore never waits for a hand deploy. `proof/publish.log` and `proof/watch.log` are the receipts.

## Editing

```
cd /srv/library/40-products/quietwatch
python3 -m http.server 8899        # file:// blocks webfont loads, so serve it
# edit, then
python3 bump.py
```

Pages caches for up to ten minutes, so check a change with a query string (`index.html?x=12345`) before
believing it failed. `tools/publish.sh` deploys; nothing else does.

Layout is `assets/site.css` (shared chrome: city, fog, grain, the lamp, the rail, the sheet) plus a little
per-page css inside `demo.html`. Type is Garamond and Playfair, both served from `fonts/` under their OFL
licences. The lamp is `assets/lamp2.webp`, one silhouette, the same object in the same place on every page;
only the light changes.

## Rules this site follows

1. A dark object reads by its edge and its one highlight. Detail at this size is wasted work.
2. One number per section. Three equal numbers means three sections.
3. A limit stated as a rule is a standard; the same limit as a lack is an apology.
4. Nothing interactive that makes the world move when the object should. The lamp answers the pointer; the
   street stays still.
5. Say the cadence, the limits and the price plainly. The buyer has no systems to hide behind.
6. No number on a page that the log cannot support.

## Docs

- `NOTES.md` — the handover: what is live, what binds, what is still wrong, what is next.
- `COMPLIANCE.md` — processing register, retention, and the checks that back the notice.
- `renders/README.md` — how to re-render the lamp and city with Blender.

## Mistakes worth not repeating

Each of these cost a session. They are here so the next one does not.

- **Ask for a screenshot before re-litigating.** Three rounds went into the lamp because the complaint said
  "column of light" and the lamp was the obvious light. The cause was the copy's own scrim being inset 4% from
  the left, leaving a strip of bright city beside it. A four-value `inset` is a rectangle, not a margin.
- **Count braces after any css edit that changes nothing.** An unclosed `@media` block silently confined every
  rule below it to that breakpoint.
- **Run a generator twice.** `proofstats.py` re-inserted its own block with a two-space indent, so the indent
  grew each run and the publisher committed forever. The second run must say `nothing changed`.
- **Version control is not a backup and not an archive.** 55 MB of render iterations and 97 MB of tick logs
  were being carried for no reason. Intermediates belong on disk.
- **A number you typed is not evidence.** Every figure on the site now comes from the log, or it is not there.
