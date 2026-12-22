# Quiet Watch — state of play

Handover, written 2026-12-20 and kept current. `README.md` is the manual (how it works, how to edit, how to
deploy). This is the picture: what is live, what binds, what is still wrong, what is next.

## 1. Live now

- Site: https://desknotes-hub.github.io/Quietwatch/ — six pages, deployed hourly by `tools/publish.sh`.
- Watcher: six public sources, swept every ten minutes, log published on `proof.html`.
- Publisher: hourly at :12, commits only when something changed, pushes. No hand deploys.
- Compliance: `privacy.html` plus the record in `COMPLIANCE.md`. No cookies, no analytics, no third-party
  requests anywhere on the site.
- Repo: 55 tracked files, ~2 MB working tree, history rewritten 2026-12-20 to drop render and log bloat.

## 2. The angle, and why

Researched 2026-12-20; numbers and sources in `/srv/library/30-analysis/quietwatch-market.md`.

- 5.64m UK small businesses, 4.3m of them employ nobody but the owner; only 55% of those use any software.
- Their obstacles are competition (40%), tax (37%), energy (36%), red tape (30%); accountants are the most
  common source of advice (34%).
- Rival shelf: Visualping from $14/mo, Distill from $15/mo, tender alerts £35–99/mo, a UK virtual assistant
  £15–35/hr.

We cannot sell checks or page counts, because a self-serve monitor undercuts that tenfold. The product is a
watched list *run for you*: the setup, the filter that stays correct, and a person to write to. Price against
an hour of a VA, not against Visualping. That is why the rate card is $199 setup and $25 a month.

## 3. Decisions that still bind

- **No dashboard for the client.** The room exists so they never have to open one. It is framed as ours.
- **The lamp is the fixed object.** Same silhouette, same place, every page; only its light changes, and it
  answers the pointer rather than making the street move.
- **Navigation is one idiom.** A dot, then a mono name. The hub's left index and the inside pages' rail say
  the same words in the same order. Numbers were retired: they implied a sequence the site does not have.
- **Nothing on the site is hand-typed if the log can supply it.** `hub_live.py` and `proofstats.py` bake from
  `proof/runs.jsonl`; the browser refreshes from `proof/live.json`.
- **Limits are stated as rules kept**, not as things we lack. "Four things we turn down, and why."
- **One number per section.** The old three-tile grid is gone from every page.
- **Retired for good:** the SVG rogue, the 3D watcher figure, the pointer light, the numbered rail, the nine
  parked prototype pages. Their scripts stay in `tools/` only where something still runs them.

## 4. Known wrong, or unfinished

- **Currency and market: decided 2026-12-21.** Britain, in pounds. Every source the watcher reads is British
  (GOV.UK statistics, announcements and consultations, Companies House filings), so the prices now speak the same
  currency as the evidence: £149 setup, £19 a month, £79 audit, £6 a page beyond three, against £8 self-serve
  monitors. Copenhagen stays in the footer as the workshop, not the market, and `watch.html` says so in one
  line. The dollar prices are gone from every page, including the demo's worked example.
- **Mobile loses the lamp and the sweep graphics** below 860px. Jonas deferred this on 2026-12-20; it waits
  behind content and outreach.
- **"1 hours logged"** in the proof page's live line when the watcher is young. Grammar, not logic, and it
  will read correctly again after two hours. Fix by pluralising in `proofstats.py`.
- **`proof.html` dates its measured runs 19 December 2026** while the live log is newer. Confirm the run
  dates before anyone reads the page closely.
- **The room's numbers are sample data** and labelled as such on the page. The proof page is the only page
  with real numbers on it.
- **No signed processing agreement with the host**, and the contact address is a personal Gmail. Both noted
  in `COMPLIANCE.md` as gaps to close if a client's compliance team asks.

## 5. Next, in the order I would do it

1. Decide currency and beachhead, then sweep prices and copy.
2. Let the watcher run a week, then rewrite `proof.html` around what actually happened, including the misses.
3. Content pass in the order: `watch`, then `index`, then `uses` labels, then `proof` prose.
4. The mobile pass: the lamp and the sweep, or an honest phone layout that does not pretend.
5. Send the ten outreach messages, rewritten toward bookkeepers (`40-products/outreach.md`).
6. A domain and an address that is not Gmail, when there is a reason to spend the money.

## 6. Deploy log, recent

- 2026-12-20 22:34 — publisher verified after the history rewrite: committed, pushed, then `nothing changed`.
  Live check: six pages 200, `lab.html` 404, audit clean at seven widths.
- 2026-12-20 22:28 — `privacy.html` and `COMPLIANCE.md` shipped; six pages audited at seven widths, clean.
- 2026-12-20 21:21 — first automatic publish by cron.

## 7. Clients (added 2026-12-22)

- The operating model for more than one client is `PLAN-clients.md`: one directory per client, config as
  data, one event record, three delivery channels, and four priced levels for special requests.
- `clients/_template` is the shape, `clients/phantom-accountant` is the first test client (real sources,
  delivery to Jonas, no money). `tools/clients.py check|plan|new` validates and prices the fleet.
- The hourly portfolio audit runs `clients.py check` as a gate, so a client config that stops validating
  reaches Discord on its own. Phase 2 of the build order is running the phantom client for a week.

## 8. The central platform (added 2026-12-22)

Jonas killed the email delivery model outright: "we are not doing this via email... We need to have a
central page and platform they can go to for everything." So email is demoted to a notification that may
or may not exist, and the record lives on a page we host.

- `platform/schema.sql` - SQLite, WAL, foreign keys. clients, users, sessions, sources, events, requests,
  client_notes. Every row a client could see carries `client_id`, so "their data" is a WHERE clause.
- `platform/app.py` - stdlib only (http.server + sqlite3), server-rendered HTML, no JavaScript, no build
  step, no pip install to start. scrypt passphrases, HMAC-signed CSRF, cookie sessions (7 days, HttpOnly,
  SameSite=Lax, Secure when behind TLS). Routes: / , /events (+ /events.csv), /sources, /requests, /docs,
  /admin, /api/feed.json?token=, /health.
- `platform/seed.py` - reads `clients/<slug>/config.json` so the client directories stay the truth, applies
  the schema, creates one operator account (client_id NULL) plus one login per client, and prints each
  passphrase once. Rerunning never resets a live passphrase; `--reset-user <name>` does it on purpose and
  ends that account's sessions. `--check` is the audit gate: no DB, missing tables, no operator, orphaned
  users or a client with no login all exit 1.
- Special requests are the product's other half: a client writes the request on /requests, the operator
  classifies it L1-L4 and sets a status on /admin, and nothing is worked on before a row says so. That is
  the same table PLAN-clients.md prices, now with a place to type it instead of an inbox.
- Delivery of their own data, three ways, same records: the page, /events.csv, and a per-client token feed
  at /api/feed.json for their own tooling. Rotating a token is one UPDATE.
- Runs as `quietwatch-platform.service` on 127.0.0.1:8099 (Restart=always, enabled, linger already on).
  TLS and public hostname are deliberately not in this file: put a proxy or a Cloudflare Tunnel in front.
  Logins handed over in /home/agent/.config/goose/quietwatch-platform.txt (600).
- End-to-end tested over real HTTP with a 35-check script on a throwaway DB: anonymous redirect, bad token
  401, per-client isolation (a second client sees zero rows and only its own CSV header), CSRF rejection,
  request submit and classify, logout ends the session. Two bugs found and fixed: /docs crashed for the
  operator (client_id NULL) and any handler exception dropped the connection - now a logged 500 page.

## 9. The demo account (added 2026-12-22)

`platform/demo.py` fills the phantom client with enough records to show the whole product on one screen:
five watches with different intervals and rules, eighteen events across three days including two held back
in quiet hours, four requests covering every status and all four price levels, and three operator notes.
Timestamps are relative to the run so the pages never look stale, and `--clear` takes it all out again.

The client is now named "Phantom Accountant LLP (demo)" with $199 setup and $25 a month in `plan`, which
is illustrative pricing for a firm of that shape and not money anyone owes. `clients/phantom-accountant/
config.json` was rewritten to match the five watches so seeding it again does not revert the demo.

## 10. The theme, and serving it (added 2026-12-22)

The platform wears the site's clothes: `platform/theme.css` copies the tokens out of `assets/site.css`
(night #04070b, ink #dbe4ec, ember #d9614c, hairline rgba(190,207,224,.17)), loads the same EB Garamond
`woff2`, and puts the same city panorama behind every page under a gradient and a vignette. One CSS file,
served from disk, so the diff against the site is readable.

New static route in `app.py` for `/theme.css`, `/assets/*`, `/fonts/*`: bare filename, whitelisted
extension, no listing, no traversal (`/assets/../../platform/data/quietwatch.db` returns 404, tested).
CSS caches five minutes, images a day.

Layout: hero with an eyebrow, status tags and the counts in panels; the dashboard is a two column split with
a sticky aside ("Where it lands", "Your data", "Ask for something"); changes render as a feed with a time
gutter, green additions, struck-through removals, italic held lines and a bordered why; `/events` has
everything/sent/held chips that are plain links, so filtering works with no JavaScript.

`platform/test_e2e.py` is the 35 check HTTP suite, now in the repo rather than /tmp. Run it against a
scratch database with QW_TEST_BASE / QW_TEST_DB / QW_TEST_CLIENT_PW / QW_TEST_OP_PW. It caught three
regressions during the restyle, which is why it stays.

## 11. Operator viewing as a client (added 2026-12-22)

`/admin` has a "see their page" link per client. It sets a `qw_view` cookie holding that client's id, and
while it is set every client view (dashboard, events, sources, requests, docs, CSV) renders as that client
would see it. A strip under the header says whose page you are on and links back, so it is never ambiguous.

Two deliberate limits: it only works for operators (a client setting the cookie is ignored), and writes are
refused with a 403 while it is set, because an operator submitting a request as a client would put words in
their mouth and land in their request queue as if they had said them.

Accounts can be renamed without touching their password:
`python3 platform/seed.py --rename-user old new`. The rename runs before the operator is ensured, so renaming
the operator does not quietly create a second operator account with a fresh password. Learned the hard way:
the first version renamed after, which created a duplicate operator; it was deleted, the original restored.

## 12. The client sweeper (added 2026-12-22)

`tools/sweep_clients.py` is the piece that makes the platform's pages real. It walks the watches that are
due, fetches each page, normalises it to lines, diffs against the lines it saw last time, classifies every
changed line through that watch's keep and drop rules, and writes one event row: what appeared, what went,
what was held and why. Then it moves `last_sweep`, `last_hash` and `last_lines` forward.

- State lives in the database, not in a json file per client, so the platform and the sweeper cannot
  disagree about what a watch last saw. `last_lines` is a column added in place by `ensure_columns`; older
  databases get it on first run.
- One host is never hit more often than once every five seconds, across every client. Two clients watching
  gov.uk must not add up to a hammer.
- A failed fetch is not a change: it is logged, the watch's state is left alone, and the next run retries. A
  broken source must never look like an empty page.
- Quiet hours are honoured at write time. Inside the window the event is recorded with `sent=0` and a why
  that says so, so "we held it" is a fact in the data rather than a claim on a page.
- Cron: every ten minutes, `*/10`, log to `platform/data/sweep.log`. That log is now a portfolio vital, so
  a sweeper that dies reaches Discord within the hour instead of being noticed when a client complains.

`tools/clients.py check` now also reads the database and fails (exit 1) when a watch has not been swept in
three of its own intervals (or 45 minutes, whichever is longer). A watch that stops being swept is the
failure nobody reports: the page looks fine and simply stops changing. Tested by forcing one watch 13 hours
stale, seeing exit 1, then sweeping and seeing exit 0.

First real sweeps, 2026-12-22 17:40Z: four baselines and one genuine bug, `hmrc-manuals` returning 404
because `/hmrc-internal-manuals` no longer exists as an index. Pointed at
`/government/collections/hmrc-manuals` instead, which is where GOV.UK now lists the manuals. That is the
sweeper earning its keep on the first run.

Proven against a local page that changes under it: baseline, no change, a change that passes the keep rule
(sent=1), a change where every line matched the drop rule (sent=0, held, why explains it), and a change
inside quiet hours (recorded, not sent). Then the test server and its database were removed.

## 13. Operator tools for a live client (added 2026-12-22)

`/admin` now links each slug to `/admin/client?id=N`: that client's watches with last-swept and a stale
badge, their eight newest detections rendered as the client sees them, their requests, their notes, and two
forms. **Add or change a watch** takes an id, URL, interval, keep and drop rule, and validates the way the
client tooling does: id lowercase-dash, URL https, both rules must compile as regex, interval floor 10
minutes. **Add a note** appends to `client_notes`, which is the answer to "why did this change".

That closes the loop the product claims: a client asks on `/requests`, the operator classifies it on
`/admin`, and fulfilling an L1 request is now typing a rule into a form rather than editing a file on the
server. Tested end to end: a refused bad watch (400, with each problem named), a saved valid watch, the
sweeper picking that watch up and baselining it on the next run, and the note landing in the database.
The test suite grew to 45 checks to cover it.

## 14. Two decisions on the audit warnings (2026-12-22)

- **Feedwatch is closed.** Quietwatch does the same job with per-source keep and drop rules, a client
  platform and a sweeper on cron; keeping Feedwatch open means maintaining a worse version of something we
  already run. The script and its config stay on disk and in git. `portfolio.py` learned a `closed` status:
  a closed project still appears in the listing, with the reason, but is not audited and cannot warn.
- **The desk site's `_runs/publish.log` vital is gone.** The 08:10 chain appends every step to
  `_runs/site.log`, including the publish output; `_runs/publish.log` only moved when publish.sh was the
  run's own redirect, so during the outage recovery it stayed on the old timestamp and warned at 34 hours
  while the site had actually published at 16:15. `site.log` is already a vital on that project, so one
  accurate clock replaced two where one lied.

## 15. Every change has its own page (added 2026-12-22)

`/event?id=N` shows one detection in full: the watch, the time, sent or held, the why, and the complete list
of lines added, removed and held, with no truncation. The feed truncates at six lines for readability; this
is where a client checks the claim that we show what we did not send.

Ownership is enforced the same way as everywhere else: a client asking for another client's event gets a 404,
which is deliberately indistinguishable from an event that does not exist. An operator can open any of them,
because they are the one answering the phone. Covered by four checks in the suite, including one that the
foreign client's line never appears in the body.

## 16. Making the tabs survive their own volume (added 2026-12-22)

A list of changes grows forever, so the page has to be readable at a hundred records and at ten thousand:

- **Changes** has a search box over the lines, the page URL and the why (`?q=`), chips for everything /
  sent / held back, chips for each watch (`?src=`), and day headings with a count per day. All of it is
  plain GET links, so a filtered view is a URL you can send to someone. The summary line reads
  "3 records matching “audit” · 16 sent, 2 held back".
- **Watches** opens with a one-line-per-watch summary (id, interval, last swept, ok or state) then cards
  under "Needs attention" and "Watching", using the same staleness rule as the audit.
- **Requests** splits into Open and Done, with counts in the header line.
- Long lines clamp to three lines in the list and stay whole on the change's own page. Nothing is cut
  silently: the permalink is right there.
- The nav item you are on is lit; before this you could not tell where you were without reading the page.
- Copy cleaned: "everything, in order" and similar filler is gone, the badge says `filtered` when a filter
  is on and `everything` when it is not.

## 17. Decision: the platform code stays in the public repo (2026-12-22)

Jonas does not mind either way, so: keep it. It is the only copy off this machine, since the library git
ignores the whole Quietwatch directory, and source being readable is not a risk. What does not go in is
anything credential-shaped: the database, the signing key and feed tokens stay out (the token in
clients/*/config.json was removed and rotated before the next push). The real reason to care is that
removing a file later does not remove it from git history, so the rule is decided once, here: code in,
secrets out.

## 18. Using the width, calming the background (added 2026-12-22)

At 60rem the page sat in a narrow column with empty dark on both sides of a wide monitor. Now:

- `main` is 74rem, 82rem on a very wide screen. The content column stays readable; the space beside it
  carries what you would otherwise scroll to find.
- **Changes** is a two column split: the list on the left, a rail on the right with "This view" (records,
  sent, held, the current search), "By watch" (the six busiest watches, each a link that filters the list),
  "On this page" (newest and oldest record shown) and "Your data".
- **Watches** and **Requests** lay their cards out two across when there is room, one when there is not.
- The sign-in card sits in the middle of the room instead of the top left corner.

The background is out of focus rather than noisy: the city panorama is blurred 9px, desaturated and
darkened, the gradient veil is heavier, and the grain went from 0.14 to 0.04. A grain you notice is a grain
that is too strong.

## 19. The cache that made the site look broken (2026-12-22)

Jonas sent a screenshot of the Changes page rendering as unstyled HTML: styled pills and buttons next to a
bulleted list and run-together chips. That combination is impossible from one stylesheet, which is the clue
I missed for too long. The first version of the static handler served every file with `max-age=86400`, so a
copy of `theme.css` from before the page was styled was cached for a day, and the browser kept serving new
HTML with the very first CSS.

Fix, and the rule from here on: the stylesheet link carries a hash of the file (`/theme.css?v=<hash>`), so
editing the CSS changes the URL and a stale copy cannot survive. Versioned requests are `immutable` for a
year; unversioned ones are `no-cache`. Verified that touching `theme.css` changed the version hash on the
next request. The stylesheet is also now checked with a real CSS parser (128 rules, 0 errors) and the markup
is checked for classes with no rule behind them (31 classes, none unstyled), because "looks wrong" from a
screenshot and "is wrong" in the file are two different bugs.

## 20. Sub-accounts: one client, several people (added 2026-12-22)

`users.role` is `operator`, `owner` or `member` (column added in place by `ensure_schema`, so a live database
needs no migration step). The first account created for a client is the owner; everybody added afterwards is
a member unless the owner says otherwise.

- **Owner** can open `/team`: add an account with a username and a role, see who exists and when they last
  signed in, issue a new passphrase, remove someone. The passphrase is generated here and shown **once** on
  the page, never emailed, because email is a notification and not a dependency.
- **Member** reads everything: overview, changes, watches, requests, their own data. They cannot reach
  `/team` (403) and there is no Team link in their nav, so the page does not advertise a door that is locked.
- Guards: a reset ends that account's sessions immediately; a removed account is deleted with its sessions;
  the **last owner cannot be removed**, because a client whose only owner is deleted has nobody who can add
  people back. All four are covered by the suite.

Demo has a member now, `books-at-phantom`, so the Team page shows a group rather than a single row.

The top bar is sticky, and the "viewing as" strip sticks under it, so you are always one click from anywhere
and always aware of whose data you are looking at.

## 21. Changed lines that are links

A changed line is only half the record. "A consultation opened" is a fact; the consultation is the thing
the client wants to read. The sweeper now keeps the anchors it sees: before the tags are stripped, every
`<a href>` with a label longer than three characters is recorded as label → absolute URL, and each event
stores the subset that matches the lines it actually changed (`events.links`, a JSON map). Resolution is
exact label first, then containment for long labels, because a heading often carries a strapline.

The platform renders a line as an anchor only if the stored href starts with `http://` or `https://`, with
`target=_blank rel="noopener noreferrer"`. A watched page must never be able to put a `javascript:` URL on
a client's screen, so anything else stays plain text.

Two consequences worth keeping:
  * `tools/backfill_links.py` fills the map for changes recorded before this existed. It refetches one page
    per watch, not one per change, and leaves whatever it cannot match as text. Honest by construction: a
    line that is not on the page today does not get a link.
  * The demo events now use real, currently published lines from the watched pages rather than invented
    ones ("Reforms to the Employment Tribunal", "Energy leads government's drive to reindustrialise
    Britain"). Invented lines can never be linked, and a demo that cannot show the feature is not a demo.

`test_e2e.py` lost its hardcoded fixture: it reads the event count and a sample line from the database, so
editing the demo no longer fails the suite for no reason. All 61 checks pass.

## 22. The retailer demo: Bramble Garden Centre

A second demo account for a retail pitch. Fictional business, real pages: one garden centre watching five
competitors in its own branch (Squires, Bents, Perrywood, the British Garden Centres buying group, and
Crocus as the online price signal), 120-360 minute intervals, quiet hours 18:00-07:00 London, a buyer as a
second user, and a request queue that includes the two things retailers actually ask for (a Friday digest
at L2, a webhook into the stock sheet at L3) plus one declined at L4 with the reason.

The events are built at fill time from the competitor pages as they stand, scored towards offer/range/event
headlines and filtered away from cookie banners, carts and price strings. That is why the demo shows ten
clickable "Half Price Christmas Sale" / "2+1 free selected New season Bulb collections" lines instead of
lorem ipsum. `platform/demo_retail.py` sets the dataset on `demo.py` and reuses its writer, so the two
demos cannot drift apart in behaviour.

Note for the pitch: dobbies.com, blue-diamond.com and gardencentre.co.uk answer 403 to a plain fetch, and
wyevale.co.uk fails at TLS. That is a real constraint to be honest about, not a scrape target: a watch on a
hostile site fails loudly in `sources.last_sweep` and shows as stale, which is the failure we chose.
