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

## 23. The walls: what a 403 actually is

Dobbies, Blue Diamond and gardencentre.co.uk all fail, and none of them for the reason a first guess
suggests. Measured with `curl` and with our own fetcher, carrying a real Chrome user agent:

  * **dobbies.com** and **gardencentre.co.uk** return `403` with `cf-mitigated: challenge` and a page titled
    "Just a moment...". That is Cloudflare's managed browser check. It is not a user-agent rule, so no
    header, no cookie and no clever retry passes it. `robots.txt` is served to anyone; the HTML is not.
  * **blue-diamond.com** is not protected at all: it 302s to `hugedomains.com/domain_profile.cfm`. The
    domain is **parked for sale**. The 403 we saw was the parking page's Cloudflare challenge, one hop
    later.
  * **wyevale.co.uk** resolves to parking IPs (76.223.105.230, 13.248.243.5) and kills the TLS handshake
    (`UNEXPECTED_EOF_WHILE_READING`). The site is gone. Nothing to fix on our side.

So "get around the 403s" is really three different questions, and the sweeper now answers them
differently instead of logging "HTTP 403 (not a change, will retry)" every ten minutes forever.

**The ladder** (`tools/sweep_clients.py`): a failed read raises `FetchError(kind, detail, retry_hours,
permanent)` where kind is `challenge | blocked | not_found | moved | tls | timeout | unreachable |
no_renderer | empty_feed | bad_feed`. `sources` gained `kind, last_error, error_kind, error_count,
last_attempt, paused_until, etag`. A failure is written down, the watch backs off exponentially from its
own `retry_hours` up to 24 hours, and a permanent failure (404, moved off-site) waits a week. `last_sweep`
is only ever written on success, so a wall can never look like a healthy sweep.

Two new source kinds, because the durable answer to a wall is a source that is not a wall:

  * `"kind": "feed"` parses RSS/Atom, where the site tells you what changed instead of you guessing from
    HTML. Tested against BBC business RSS: 50 items with links.
  * `"kind": "render"` asks a rendering service for the page after JavaScript has run, configured by
    `QW_RENDER_URL` and `QW_RENDER_TOKEN`. It refuses to pretend when unconfigured (`no_renderer`). This is
    the only honest way past a bot check: a real browser, paid per fetch, priced per client before it is
    switched on. Evading the check with a fake fingerprint is not on the list.

Also added: conditional GET (`If-None-Match` from the stored ETag) so an unchanged page costs a 304, and an
off-site redirect is classified as `moved` rather than a mystery 403, because a parked domain is what
killed two of the three watches above.

The client sees the truth on their Watches page: "We cannot read this page. challenge: HTTP 403 bot
challenge (cloudflare)" plus the sentence explaining the options. `clients.py check` reports those as
unreadable warnings, not as silent rot, and the audit still passes. Bramble's `dobbies-offers` watch is
kept in the demo on purpose: showing a blocked watch with its reason is better sales material than a demo
where nothing can ever fail.

## 24. Pausing a watch, and picking a date range

Two things clients ask for within a week of starting, both cheap now that the state lives in the database:

  * **Pause** on the Watches page: a week or a day, and "Resume now". It sets `paused_until`, the sweeper
    skips paused watches, and the card says when it comes back. Owners only, CSRF-checked, 404 on someone
    else's watch.
  * **Date range** on Changes: `from` and `to` date inputs beside the search box, combined with the
    existing search, sentiment and watch filters, carried through pagination by `url_for`. A malformed date
    is ignored rather than turned into an error page.

`test_e2e.py` grew to 68 checks (pause, resume, unknown watch, bad token, date range, bad date, empty
range) and all pass. `watch_state()` and `clients.py` both learned to put the wall ahead of the pause: a
backoff leaves a `paused_until` behind, and reporting that as "paused" would hide the one thing a human has
to decide.

## 25. Free ways past a bot wall, measured

Before paying anyone, the free routes were tested from this box. Results, with the numbers that decide it:

| route | dobbies.com (CF challenge) | gardencentre.co.uk (CF challenge) | notes |
|---|---|---|---|
| plain fetch + Chrome UA | 403 challenge | 403 challenge | measured; no header passes |
| `r.jina.ai/<url>` free reader | **200, 414 lines, 325 links, 0.6s** | 200 but only 17 lines of interstitial | free, no key, `x-ratelimit-limit: 20, 20;w=60` |
| Wayback latest snapshot | 200, but the newest is **2026-09-17** | none usable | too stale for weekly offers |
| Wayback "Save Page Now" | not tried | **520** from this box | their crawler was refused too |
| robots.txt | 200 (no sitemap listed) | 403 | a site can be readable at the door and walled inside |
| self-hosted Chromium | not tested: no chromium on the box, ~150MB to install | untested | may pass a managed challenge, may escalate to a captcha; RAM cost and upkeep |

Two routes are therefore real today:

  * **A free reader (`kind: "reader"`)**, wired into the sweeper: `read_with_jina()` fetches through
    `https://r.jina.ai/` (override with `QW_READER_URL`), and `_lines_from_markdown()` turns the answer's
    markdown into our usual lines and label→href map, so changed lines stay clickable. One switch per
    watch, not a new pipeline. Bramble's Dobbies watch now baselines through it: 414 lines, and the
    "cannot read this page" card is gone from the client's Watches page.
  * **The site's own distribution**: a newsletter subscription or an affiliate/product feed. Free, meant
    for exactly this audience, and for a retailer it is a *better* signal than the homepage because it
    carries the offers rather than the navigation.

What is honest to say about the reader: it is somebody else's browser doing the work. It can start
requiring a key, it answers 429 when busy (we back off a quarter hour and say `reader_busy`), and it fails
on the harder walls, as gardencentre.co.uk shows. That is why it is a per-watch choice with the reason
written on the watch, and why `seed.py` now carries `kind` through from the config instead of dropping it.

The paid `render` service stays available for the cases where the free reader loses, and the choice is
priced per client before it is switched on.

## 26. The chain, and the smallest possible answer to a wall

The wall no longer needs a human. `read_source()` tries the plain fetch, and on a `challenge` or `blocked`
asks the free reader once. If what comes back looks like a page it switches the watch to the reader for
good (`sources.kind = 'reader'`), so later sweeps cost one request instead of two. If it does not, the wall
is recorded with its backoff exactly as before and the watch keeps trying the direct route, because a
reader that fails today may be fixed tomorrow.

The judgement call is content, not status: `looks_like_a_page()` wants 20+ lines and no apology
("refresh this page", "checking your browser", "just a moment"). A 200 full of bot-wall is a failure, and
treating it as a page would produce a change record full of nonsense, which is worse than a blocked watch.

Proven both ways on the live database:

  * Dobbies reset to `kind = html`, swept: "challenge on a plain fetch, trying the free reader" →
    "switched to the free reader for good" → 414 lines, no error, no config edit.
  * A temporary watch on gardencentre.co.uk, swept: "the reader returned an apology, not the page" →
    `challenge` recorded, retry in 6h, `kind` still `html`.

One thing worth having found by accident: a redirect that leaves the site is now stopped in a
`SameSiteRedirects` handler, at the hop, rather than diagnosed afterwards. Blue Diamond redirects to
hugedomains.com and that is why it used to show up as an unexplained 403. A watch that silently starts
reading somebody else's page would report changes forever without anyone noticing.

`tools/test_fetch_chain.py` covers the judgement calls offline against a throwaway HTTP server that
answers like the hostiles: challenge vs refusal vs 404 vs off-site redirect, relative and absolute links,
apology vs real page, and markdown from the reader. 13 checks, no internet, no database, runs in a second.

To turn the reader off entirely: `QW_READER_DISABLED=1` in the unit's environment. Nothing else changes,
and every walled watch falls back to being visibly blocked.

## 27. Acting as a client, without pretending to be one

View-as used to be read only, on the theory that an operator must never put words in a client's mouth. The
theory was half right: testing pause and the request queue needs the buttons, and clicking through them as
yourself is how you find out they work.

What changed, and the line that stayed:

  * While looking as a client an operator may use **the client's own actions**: pause/resume a watch, and
    raise a request. Everything else (team, account settings, the feed token) is still refused with "Not
    here, not as them", because those are not the client's experience, they are the account.
  * **Attribution is never laundered.** A request raised this way stores `asked_by = 'admin (operator, as
    bramble-garden-centre)'`, and the operator queue now has a "Raised by" column, so a request that came
    from us is visibly ours. A pause leaves a working note in the client's own record: "squires-offers
    paused for 1 day(s) by admin (operator, testing as the client)".
  * The banner says so in plain words instead of implying read only.

Proven on the live platform as `admin`, then checked from the other side: the request appeared in
`/admin` under "Request queue (6)" with the operator as raiser, and the pause appeared under Working notes.

Two things this shook out:

  * `platform/schema.sql` never learned the sweeper's health columns, so `seed.py` on a *fresh* database
    died with `table sources has no column named kind` while the live one was fine (it had been altered in
    place). The schema now carries `last_lines, kind, etag, last_attempt, last_error, error_kind,
    error_count, paused_until`, and `seed.py` adds them if a restored backup predates them.
  * `test_e2e.py` grew to 76 checks: looking as a client, pausing and resuming their watch, raising a
    request in their name, still being refused on `/team/add`, and the queue showing the request attributed
    to the operator rather than the client.

## 28. The dead end behind "Tell us a bit more"

A screenshot of a request failing showed only two words on an otherwise empty page: "Tell us a bit more."
The form was fine, the handler was fine. The note was simply under ten characters, and the handler answered
a bare 400 with a heading and no form, no navigation beyond the bar, and no way to send the words again. So
the product's answer to a short question was "start over", which reads as a bug even when it is a rule.

What changed:

  * The bar for a request is four characters, not ten: it exists to stop an empty send, not to grade prose.
  * A rejected request now returns the Requests page itself, with the reason in the same `.problem` style the
    Watches page uses for a blocked watch, the form still there, and **the words still in the box**.
  * The same dead end existed in the operator's note form (`/admin/note`), which answered a one-character
    note with "Say a little more." and nothing else. It now returns the client's page with the reason.
  * `view_requests(con, u, msg="", err="", draft="")` and `view_admin_client(con, u, cid, msg="", err="")`
    carry the failing text, so nothing a person typed is ever thrown away by a validation rule.

Rule for the rest of the platform: a form that refuses something returns the form. Anything else costs the
person their typing and makes a working feature look broken.

## 29. From "something happened" to "read this"

The platform could tell you a page moved. It could not tell you whether today needed you, which is the
difference between a monitoring tool and a product somebody opens. Three things were added, all cheap
because the data was already there:

**A count, not a hope.** `users.seen_at` is stamped when a person opens Changes or the brief, and every
page renders the number of events since then as a badge on the Changes link. The first question anyone
asks a watcher is "is there anything?", and it now has an answer without opening anything. The count is
scoped the same way the pages are: a client sees their own, an operator looking as a client sees theirs.

**The brief (`/brief`).** The Changes page is the archive: complete, searchable, and the wrong thing at
7am. The brief is one screen for six hours, a day, three days or a week: what we sent (with the lines and
links, via the same `feed_item`), then *Checked and quiet* with the last time each watch was looked at,
which is the half of the story an alert feed never tells: proof of work on days when nothing happens. Held
records are listed separately with their reasons. A `<details>` block holds the whole thing as plain text
to paste into an email or a group chat, because that is what a shopkeeper does with a summary.

**Matched words are marked.** A changed line now shows *why* it was sent: `mark_terms()` wraps the parts of
the line the keep rule matched in `<mark>`, escaping each segment separately so a hostile page cannot smuggle
markup through the highlight, and degrading to plain text on a broken regex instead of a 500. "Christmas
Sale" with "Sale" lit is a different line from "Christmas Sale".

**Installable.** A web manifest and an SVG icon, so "add to home screen" gives clients an app rather than a
bookmark in a tab. Served at `/manifest.webmanifest`, icon at `/assets/qw-icon.svg`, theme colour in the head.

`test_e2e.py` is at 89 checks: the brief at 6h/day/nonsense windows, the copy box, the manifest and icon,
the badge appearing when `seen_at` is pushed back and clearing after a visit, and `<mark>` on a matching line.

### The next fruits, in the order I would pick them

1. **Tune the filter from evidence.** On a held line, a button that says "this sort of thing should reach
   me": append the quoted phrase to the keep rule, escaped as a literal, and log who widened it. Turns the
   best feature (showing what was held) into a self-correcting one.
2. **Per-event notes.** A short "what this means" written once, attached to the change, shown in the brief
   and the feed. The operator already writes client notes; this is the same idea one level down, and it is
   what a paid L2/L3 actually is.
3. **Saved views.** `?show=&src=&q=&from=&to=` is already a complete, linkable filter; give it a name and a
   chip row on Changes ("Squires, offers only, last fortnight").
4. **A week in numbers** (`/numbers`): changes per watch, how often we alerted versus held, median time from
   page change to alert. One page, no JavaScript, and the honesty metric is in the last one.
5. **Deadline detection.** Dates and "deadline|closes|opens|response by" are cheap to spot; tagging a line
   as *action* rather than *notice* would make the brief sharper than a list of changes.

## 30. The filter learns from the evidence, and every change can carry a sentence

Two features, both living on a change's own page, both turning something the platform already knew into
something a client can act on.

**Tuning the filter from the evidence.** Every line on a change's page now carries one button: on a held
line, *always send this*; on a sent line, *treat this as noise*. Pressing it appends the phrase to that
watch's keep (or drop) rule and writes a working note into the client's record with the person's name on
it: `squires-offers: keep rule widened with "Two 'free delivery over £50' strips" by bramble-garden-centre`.
Three deliberate choices:

  * The phrase is `re.escape`d. A line is text, never a pattern: a headline with brackets or a `+` would
    otherwise widen a rule into something that matches half the page. Verified: after promoting a line
    containing `(with brackets) 50%`, the rule matches that line literally and still rejects a cookie
    banner.
  * The confirmation says the change applies **from the next change onward**, because it does. The line you
    just looked at was judged before the rule existed, and pretending otherwise would be a lie the archive
    would catch.
  * Guards: the source must belong to the client whose page you are on (404 otherwise), the phrase needs
    four characters, the rule is capped at 800 characters, and the result must compile before it is saved.

This is the cheapest version of "the product learns": no model, no training, just the client telling us what
they meant once, in the place where they can see what they missed.

**A sentence on the change.** `events.note`, `note_by`, `note_at`, written by an operator from the change's
own page ("Say what it means"). It renders as *What this means* on the change, and inline under the change
in the feed and the brief, attributed and dated. A client cannot write one (403): the note is our reading,
not their words, which is the same line drawn for view-as. This is what an L2/L3 request buys, in the place
the client is already looking.

`test_e2e.py` is at 97 checks, including: promoting a held line widens the rule and escapes the phrase,
another client's change cannot be retuned, a too-short phrase is refused, a client cannot write a note, an
operator can, and the client sees it in their feed.

## 31. Saved views, a numbers page, and a cache that cannot lie again

**The cache.** The manifest and the icon were being linked by bare name, so a client's browser would hold
the old ones indefinitely; the stylesheet was the only asset with a content hash in its URL. All three now
carry `?v=<hash>`, and `asset_version()` falls back to the product's `assets/` directory so an icon can be
versioned the same way a stylesheet is. Anything served with a version gets `immutable`, anything without
gets `no-cache`. If a page ever looks stale again, the fix is a file touch and a reload, not a mystery.

**Saved views.** `?show=&src=&q=&from=&to=` was already a complete, linkable filter; now it has a name. On
Changes, once any filter is on, a box appears: type a name, press Save. It stores the query string and
renders as a chip beside the watch chips, with a small × to remove it. Per client, shared with the team,
unique by name (saving the same name twice replaces the filter rather than piling up duplicates). Empty
names and filterless views are refused with the page and the reason, not a dead end.

**The numbers page (`/numbers`).** The page a client reads before asking whether this is worth the money,
built only from what the platform recorded: changes in the window, sent versus held and the share of moves
that were worth attention, per watch checks/changes/sent/held plus "changed" and "sent" rates, quiet days,
and requests raised, open and median time to close. `sources.checks` is new: the sweeper counts every
attempt, so "changed 12% of the time" is a fact rather than an estimate. It starts at zero the day the
column appeared, and the page says so, because a number that quietly pretends to be older than it is would
be the exact sort of dishonesty this product is meant to avoid.

First live sweep after this: 11 watches, 1 change (uk-announcements, 4 lines, held by quiet hours), and the
check counter reading 1 per watch.

`test_e2e.py` is at 108 checks: the numbers page and its windows, saving a view, the unique-name replace,
the one-letter refusal, the filterless refusal, and removal.

### Still on the list

1. **Deadline detection** (`deadline|closes|opens|response by`, plus dates): tag a line *action* versus
   *notice* and the brief gets sharper than a list of changes.
2. **A week by email-free delivery**: the brief already produces plain text; a "send this to me at 07:30"
   switch that writes to a queue would close the loop for people who do not open tabs.
3. **Per-watch notes for the client** ("why we watch this page"), which is the same idea as the operator
   note one level up.

## 32. Lines that carry a date, and a brief that waits for you

**Tagging.** `tag_line()` labels a line as `deadline`, `opens` or `date` from a short word list plus a date
pattern: deadline, closes, response by, submit by, must be received, end on, cut-off, and the usual date
shapes. Dutch courage, not magic: it is a prompt to look, and the brief says so in as many words ("spotted
by the words, not by reading"). The label is stored on the change (`events.flags`) at write time by the
sweeper, so the archive can be filtered: a "needs a date" chip sits beside sent and held, and both demo
accounts now carry one real line with a date on it. Old rows are backfilled once at startup.

**The morning brief.** `tools/build_digests.py` runs every 15 minutes from cron and, for each client in
their own timezone, writes the 07:30 brief once a day into `digests`: what we sent, how many watches were
checked, what was held, and anything with a date on it. `QW_DIGEST_FORCE=1` builds it now, which is how it
was tested outside the morning window. Nothing is emailed: the overview says "Your 2026-12-22 brief is
waiting" until the client opens `/digest`, which marks it read and keeps the text exactly as it was written.
That is the point of storing it rather than rendering it: a client who disagrees about what we said on a
Tuesday can be shown the Tuesday text.

One bug this shook out, and it is the same class as the schema one before: the dashboard queried `digests`
before any table creation knew about it, so every dashboard 500'd on a fresh database. Both `schema.sql` and
`ensure_schema()` now create it. Less: every new table needs to exist in three places (schema, ensure_schema,
and the script that writes it), and the audit only catches the third.

### The list, updated

1. **A delivery switch per client** (the queue exists now; a 07:30 switch that writes it to a webhook is an
   L3 job, priced like one).
2. **Per-watch "why we watch this page"** notes, which would make the brief readable to somebody new.
3. **A week-by-week trend on /numbers** once a few weeks of real checks exist; before then it is a chart of
   one afternoon.

## 33. The demo that ate real work, and a bar that drifted

**What happened to Bramble's data.** Rerunning `platform/demo_retail.py` wiped the account: `clear()` deleted
every event, request and note for the client, not just the rows the script had written. That took out the
request an operator had raised while testing view-as and the working note a pause had left behind. Two bugs
in one:

  * **Ownership.** `events`, `requests` and `client_notes` now carry `demo INTEGER NOT NULL DEFAULT 0`. The
    demo scripts write `demo = 1`, and `clear()` deletes `WHERE client_id = ? AND demo = 1` unless it is
    explicitly asked to clear everything. Verified: a real request survives a demo rerun (5 requests after,
    4 demo + 1 real), and two consecutive runs leave 18 events rather than 36.
  * **A stale unpack.** `demo_retail.real_lines()` still did `_lines, links = fetch(url)` after `fetch()`
    grew a third return value for the ETag. The ValueError was swallowed by the `except`, so every retail
    event fell back to "Homepage headline changed". Now unpacked properly, and the competitor headlines are
    back: "Christmas Sale", "Half Price Christmas Sale", "2+1 free selected New season Bulb collections".

The account was rebuilt: 9 events with real competitor lines, 4 demo requests, 3 notes, and the operator's
test request put back by hand with the same words and the same attribution. Deleting a real record is a
mistake you can only partly undo, which is the argument for the `demo` flag in the first place.

Third time this session that a fresh database broke a writer over a column added somewhere else, so
`demo.py` now ensures its own columns (`ensure_demo_columns`) rather than trusting whoever ran before it.

**The drifting bar.** The sticky header and the "viewing as" banner both stuck with numbers typed by hand:
`top: 0` and `top: 3.1rem`, against a header whose real height depends on its content and padding, so the
banner sat a few pixels off and jumped when scrolling started. There is now one custom property,
`--barh: 3.2rem`, used by `header.bar { min-height: var(--barh) }` and `.viewas { top: var(--barh) }`. One
number, two consumers, no drift.

## 34. One sticky object, not two sticky neighbours (2026-12-22)

The `--barh` attempt in §33 was wrong in kind, not in arithmetic. Two sticky siblings each need their own
`top`, and the banner's `top` is the bar's height, which is not a number that can be typed correctly: it
depends on how many nav items fitted, whether the username wrapped, and the user's font size. Being two
pixels out is invisible until the page scrolls, at which point the banner visibly slides up under the bar.

The fix is to stop having two sticky things. `page()` now emits one container:

    <div class="topstack"><header class="bar">…</header><div class="viewas">…</div></div>

`.topstack` is the only `position: sticky` element. The bar and the banner are both `position: relative`
with `z-index: auto`, so neither has an offset to get wrong and they cannot move relative to each other.
The blur that used to live on the bar moved to the container, because a backdrop filter on a child of a
sticky parent blurs the wrong layer.

Lesson worth keeping: when two elements must move together, give them one ancestor that moves. Adjusting
two sets of coordinates to agree is a bug you re-report every few weeks.

## 35. Search, and the alias that sqlite would not guess (2026-12-22)

`/search?q=` looks in changes (added, removed, held, why, the operator note, the page URL and the watch
id), requests and working notes, scoped to the account, newest first. Linked from the "Your data" panel on
Changes. A search with no words is a form, not an error; a hostile query is escaped on the way back out.

It 500'd for every logged-in client and every operator viewing as one, while returning 200 for the operator
looking at everything, which is exactly the shape of bug a smoke test catches and a person does not: the
client filter was interpolated as a bare `client_id = ?` next to `LEFT JOIN sources`, and both tables have
a `client_id`, so sqlite raises `ambiguous column name`. The filter now carries its alias (`e.client_id`).

Five checks added to the suite for search (finds a known line, says so when there is nothing, asks for
words, escapes `<script>`, and is reachable from Changes). 119 checks, all passing.

**A second cause, found by reading the CSS rather than the pixels.** The first fix tied both offsets to one
property, which is why the banner still moved: `.viewas { top: var(--barh) }` only works if `--barh` is the
bar's real height, and it is a floor. The trustworthy version has no offsets at all. `.topstack` is sticky;
`header.bar` and `.viewas` are plain relative children of it. There is nothing left to get out of step, and
the container carries `withviewas` when the banner is present so the side panel can clear the taller stack.

The same reasoning then applied to `.col-side`, which used to stick at `top: 1rem` and slide under the bar
(it was always under the bar; it was only obvious once the bar got a backdrop blur). Both offsets are now
`calc(var(--barh) + …)`, deliberately a little generous: air below the bar is invisible, overlap is not.

## 36. Search from the bar, and a suite that can be run twice (2026-12-22)

The search box is now in the top bar on every page, not only in the "Your data" panel on Changes. It is
narrow on purpose and widens on focus, because a permanent search field competes with the nav for space
that the client's own name needs.

One check failed after this change and it was not the search box: the operator's note check looked for the
note on unfiltered page 1 of `/events`, which stops being true once the suite has been run a few times
against the same scratch database, because notes accumulate. It now filters to the note's own watch, and
the suite passes twice in a row on a used database (120 checks). A test that only passes on a fresh
database is a test that will be blamed for someone else's bug.

**The pill.** In a screenshot the boxed input plus a boxed "Find" button read as two more nav chips, and the
row of nav items visibly re-flowed around them. It is now a single rounded pill with a magnifier inside it,
border almost invisible until hover, ember ring on focus, and the field widens on focus instead of the row
moving. Enter submits; the submit button still exists for keyboard and screen readers but is not drawn.

No browser is installed on this host, so this one is design by reading rather than design by looking. If the
pill feels wrong, the two cheap variants are (a) no border at all until hover, (b) magnifier only, expanding
to a field on click.

**Baseline, and an icon that is not an element.** A screenshot showed the pill's middle a few pixels above
the nav text's middle, because `align-self: center` centres it in the flex line, not in the text. The first
repair (`align-self: baseline`) would have made it worse: an inline-flex box takes its baseline from its
first item, and a replaced element like `<svg>` uses its bottom edge, so the magnifier first in the pill
would have dragged it up again. The magnifier is now a background image on the input, where it has no
baseline to contribute, and the input's own text sits on the same line as "Overview". That is the third
time this bar has been fixed by removing a thing rather than by adjusting a number.

## 37. Price watching: the idea, and where it stops working (2026-12-22, not built)

Jonas asked whether a client could get prices rather than changed lines, and then the question that matters
commercially: a retailer hands us a CSV of their products and a list of competitor sites, could we scrape and
present the pricing? Nothing is built. This is the design and the honest ceiling.

**Today there is no number.** A price is a line. It appears on a change, as text ("£24.99"), with a link, if
the sweep saw the line change. `sources.last_lines` holds the current page text so the figure is in the
database, but nothing parses it, stores a series, or computes a move.

**What the smallest useful version is.** One optional `price` field per watch in `clients/<slug>/config.json`:
a pattern like `£(\d+\.\d{2})` with its currency. Each sweep already has the lines in hand, so it runs the
pattern, keeps the first match, and appends one row to `prices(source_id, at, value)`. On the watch card: the
current figure, the delta and the date of the last move; on the watch page a short table. A change event can be
built from the number ("Price £24.99 -> £19.99 (-20%)") and goes through the same quiet hours and rules as
every other event. An optional threshold ("tell me under £20") is the thing a buyer actually wants. Store the
matched text beside the number so a wrong match is visible instead of silent.

**The ceiling is fetches, not storage.** Storage is free: 1,500 product-target pairs swept every 10 minutes is
216k rows a day, tens of megabytes a month in SQLite. The sweeper is one process, one fetch at a time, 5 s
spacing per host (`HOST_SPACING_S`), ~1 s per page. So a pass over N URLs takes roughly N seconds plus the host
spacing, and a 10-minute interval is only honest up to a few tens of URLs per host. Everything above that is a
queue with per-host concurrency, not a cron.

The hard wall is JS-rendered and bot-walled sites. Our only free route past them is `r.jina.ai`, measured at
`x-ratelimit-limit: 20, 20;w=60`, i.e. 1,200 pages an hour per IP for the whole workload. A cohort of 500
JS-rendered pages therefore needs 25 minutes per pass at full rate and real money (a paid renderer or a
self-hosted headless browser) beyond that. Plain HTML pages do not have this problem.

**The ladder, as an estimate (inferred, not measured at these sizes):**

| pair count (products x targets) | what it needs |
|---|---|
| up to ~50-100 | the current engine as is; 10-30 min sweeps, plain HTML, reader for the odd blocked site |
| ~100-2,000 | batch queue with per-host concurrency and spacing; a sweep interval set per host rather than per watch; a plan for JS sites (reader budget or paid render) |
| 2,000+ | a different product: batch worker, paid unblocking priced per 1,000 requests, currency/VAT/member-price normalisation, and the matching problem below dominates; charge per product-target pair |

**The part that is not scraping: matching.** A CSV of "our products" is only useful against a competitor if
each row points at a URL on each target. With a URL column per target the job is a scheduler and pretty
reports. With names only, we have to find the product on each site: their own search pages are often
JS-rendered or bot-walled, and fuzzy name matching across retailers is where the errors come from. Sitemaps
and product feeds are the realistic route, and the client's buyers often already know the URLs. Variants
(size, colour, pack) mean several URLs per product-target; pick one canonical figure per pair and say which.

Also worth saying out loud before selling it: price scraping sits under each site's robots.txt and terms, and
a heavier crawl is more noticeable than a few watches. Per-host spacing and a modest interval are both the
polite answer and the one that keeps the reads working.

## 38. From a product name to a price: what the targets actually give us (2026-12-22, measured)

Question: the client gives a CSV of product names (maybe SKUs), can we find the product on a target site,
handle variants, and keep it running without a person? Measured against the six Bramble competitor sites with
a polite User-Agent, robots first, a handful of requests each.

| target | robots (general UA) | catalogue route | what it gave |
|---|---|---|---|
| perrywood.co.uk | Allow / (AI bots named and blocked) | **Shopify product feed** | `/products.json` 200: title, handle, variants with price, sku, compare_at_price, available. `/search/suggest.json?q=christmas+tree` 200: 10 products with title, url, price, available |
| crocus.co.uk | Allow / | sitemap index 200, `products-sitemap.xml` 200, 400+ product URLs | product page 200 but no JSON-LD in the HTML head, so price has to come from the page text or a per-site pattern |
| squiresgardencentres.co.uk | Allow / | sitemap index 200, 29 maps (plant_finder-sitemap1..15, categories) | `/?s=...&post_type=product` returns 200 HTML with no product links and no price in it: JS-rendered or a different route |
| britishgardencentres.com | Allow / | sitemap index 200, 15 maps | readable catalogue list |
| dobbies.com | Allow / | sitemaps listed in robots | `/products.json` and `/search/suggest.json` both 403 (Cloudflare); the reader is the only route |
| bents.co.uk | Allow / | no sitemap in robots | search endpoint 404; needs the site's own search or sitemap discovery |

So: two of six hand over their whole catalogue as JSON, most of the rest expose sitemaps, and the site's own
search box is the least reliable route of the three (half don't answer in HTML). That decides the order.

**The ladder, per target, cheapest first:**

1. **The platform's own feed.** Shopify: `/products.json?limit=250&page=N`, 200 products a request. Titles,
   handles, variants, prices, SKUs, availability, compare-at price. A daily refresh of a 2,000-product shop is
   ~10 requests. Variants stop being a matching problem: they are already grouped under the parent product.
2. **The sitemap.** Fetch robots.txt, follow sitemap_index.xml, pick the product maps, store the URL list.
   Fetching title and price for every URL is the expensive step, so the index is built once and refreshed
   weekly (compare the URL list, fetch only new ones). Prices come from JSON-LD where the page has it, else
   from a pattern.
3. **The site's own search**, as the fallback for "this product is not in my index": a per-target URL template
   (`?q={q}`, `/search?q={q}`, `/search/suggest.json?q={q}`), parsed into candidates, through the reader when
   the page is JS.

**Matching is local and scored, not magic.** Normalise names (case, punctuation, sizes, pack counts, colour
words), require the numeric tokens to agree (2L vs 3L is a different product), score candidates by token
overlap, boost an exact SKU/EAN, then take either a single result above a threshold or the top three shown to a
person. If nothing clears the bar: the row is recorded as **not found** and retried on the weekly refresh,
never guessed. A variant is chosen by matching the option against the CSV (size, colour, pack); otherwise the
default or cheapest variant is recorded, with a note saying which one.

**One human click removes most of the risk.** Each automatic match is shown once as "we think this is your
product: title, URL, price" with accept or replace-by-URL. Accepted pairs become ordinary per-URL price watches
and never need matching again; rejected ones are re-searched, not re-guessed. The client's buyers usually know
the URLs anyway, so the CSV can carry a URL column that skips the whole search.

**Keeping it alive.** Weekly: refresh the target indexes, retry not-found rows, re-match any watched URL that
starts returning 404. Per sweep: the price pattern on pinned URLs only, so the marginal cost of the whole
feature is one number per pinned pair, not a search.

## 39. Comparison sites as a price source: measured 2026-12-22

Asked whether PriceRunner or an alternative could be scraped instead of (or alongside) the target retailers.

| site | what a plain browser-UA fetch got |
|---|---|
| pricerunner.com / .co.uk | robots 200, allow general crawlers except a list that includes `Disallow: /results`, `/*search=`, and the price-history API paths. Sitemap index 200 (1,270 child maps), product pages `/sp/<slug>.html` 200 (~300KB) |
| pricerunner product page | no prices in the HTML: 865 mentions of "price", none a numeric offer. The page carries a config blob; offers load client-side from the API whose price-history paths robots disallows |
| pricerunner search | `?q=` redirects to `/results` and returns 202 with an empty body; `/uk/search` 404 |
| free reader (r.jina.ai) on a pricerunner product page | 200 in 16s with 92 characters: the reader does not get through it either |
| pricespy.co.uk | 403 challenge on the homepage and on search |
| kelkoo.co.uk | 403 |
| idealo.co.uk | 403, including robots.txt |
| uk.camelcamelcamel.com | 403 |
| bing.com/shop | 200, no prices in the HTML |
| google.com shopping | 200, no prices in the HTML |

Read together: the comparison sites are the most defended and the least permissive of everything looked at.
Their search and price-history endpoints are the product they sell, and they are named `Disallow` in robots.
The sitemaps are open, so product URLs are enumerable, but a product page fetched politely has no price in it.
That is the opposite of the retailers in §38, where two of six hand over their full catalogue as JSON. So the
source of truth stays the retailer; a comparison site only makes sense through a commercial feed or affiliate
agreement, not a scraper.

## 40. Google Shopping, and big retailers for common products (measured 2026-12-22)

The question: for everyday products (not specialist garden stock), could Google Shopping be the lookup layer?

- `google.co.uk/search?q=...&udm=28` (the old `tbm=shop` now redirects to `udm=28`): 200, ~95KB, and a
  JavaScript redirect shell. Zero occurrences of a price, GBP or a currency symbol; the visible text is
  "Please click here if you are not redirected". `&gbv=1`, the old basic-HTML parameter, gives the same shell.
- The free reader on the same URL: **403 from Google in under a second.** Google refuses the reader outright.
- Google's robots.txt disallows `/search`, so a polite crawler would not ask.
- The official Content API for Shopping is for a merchant's own Merchant Center account, not for looking up
  other shops' prices; there is no public query API for Google Shopping results.
- The workable-but-paid route is a third-party SERP API that handles Google's bot defences and bills per
  thousand searches. It returns merchant, price and link per offer, which is exactly the grid we want, so it
  is a real option if a client will pay per lookup; it is not the free path.

Big UK retailers, same probe as §38 (robots.txt, sitemap, Shopify feed):

| retailer | robots | sitemap | product feed |
|---|---|---|---|
| argos.co.uk | 403 | - | 403 |
| currys.co.uk | 403 | - | 403 |
| johnlewis.com | 200 | siteindex.xml | timed out |
| screwfix.com | 200 | sitemap-en-gb.xml | 404 (not Shopify) |
| diy.com (B&Q) | 200 | sitemap-index.xml | 404 |

So for common products it is the same picture as garden centres: several of the big ones are behind a bot wall
even for robots.txt, and the ones that are open are open through sitemaps, not feeds. Google is not the
shortcut around that. A reasonable next probe for common products would be the handful of open retailers
(John Lewis, Screwfix, B&Q) rather than the closed ones or Google.

41. **A client can add a watch (2026-12-26).** `/sources` grew a form and `POST /watch/new` behind it, so
    onboarding a page is no longer a config edit by the operator. All the refusals are server-side and in
    words: not `http(s)`, name shorter than three characters, a name already on the account, an interval
    under ten minutes or over a day, a pattern that does not compile, and the account's own
    `limits.max_sources` (read from `clients/<slug>/config.json`, 25 if unreadable). The kind is guessed
    from the address. It is in `CLIENT_ACTIONS`, so the operator can do it while looking as a client, and
    that action is written into `client_notes`.

    Deliberately left out: the platform does not fetch the page on submit. Doing that would put an
    arbitrary URL in the web process, hold a request thread for up to 30 seconds, and make the suite need
    a live page. The sweeper proves the watch within its interval, and `/sources` already says "blocked,
    here is why" when it cannot be read. The cost is the first look can take an hour; the next increment
    is a sweep of just-created rows.

    Three traps paid for on the way: the suite's `matched words are highlighted` check only passed on a
    database that already had a matching row on page 1 (it now sets a keep rule that matches a stored
    line, fetches that watch's own feed, and puts the rule back), `?src=` takes the watch's `sid` and not
    its numeric id, and the suite needed the passphrase of the client it logs in as, which is not the
    first client alphabetically. `tools/selftest.sh` now does all of that in one command: 133 checks.

42. **The watch is read once at the moment it is added (2026-12-26).** A client pasting a URL now sees the
    proof before the watch exists: "We read 587 lines just now: “Policy papers and consultations - GOV.UK”,
    “Cookies on GOV.UK” and 585 more". That is a real fetch from the platform process, so it is fenced:
    6-second timeout, 200 KB cap, http(s) only, and the host is resolved and refused if it is private,
    loopback, link-local, reserved or multicast, with a redirect to anywhere checked the same way. This is
    the one place a string from a client reaches the network, so the fence is the price of it.

    A refusal does not block the client. The error names the reason (HTTP status, no DNS, a bot wall, no
    text on the page) and the form has "Add it anyway if we cannot read it now", which creates the watch
    with `last_sweep` NULL so the sweeper keeps trying. `QW_PROBE_FAKE=1` makes `tools/selftest.sh` run
    without a live page: a canned page, and any URL containing "/blocked" raises a bot wall so the override
    path is tested too. 138 checks.

    Live proof, real network: added `gov-consultations` to the bramble demo account through the form and it
    read gov.uk on the first try. Kept, because a garden centre that cannot stock peat or water a display
    genuinely needs the consultation list.

43. **Suggested words at the moment of adding (2026-12-26).** A watch added without a pattern now comes back
    with the words that kept appearing in what we just read, as buttons: "gardening, show, garden, plants,
    advice, flower, grow, gardens" from 290 lines of the RHS advice page. Pressing one appends it to that
    watch's keep rule (`POST /watch/keep`), records it in `client_notes`, and nothing is applied unpressed.
    The frequency bar is 2 mentions on a page of 20+ lines and 1 on a shorter read: a short page otherwise
    suggested nothing exactly when a suggestion was wanted. Stopwords and page furniture (cookie, accept,
    privacy, menu, search, login) are filtered out. A watch added with a pattern gets no suggestions, because
    the client has already said what they care about. 145 checks.

44. **Why "sent" and "held back" looked random (2026-12-26).** Jonas: "it seems to send and hold back stuff
    at random". The rules are deterministic; the page was conflating three different things and calling two
    of them by one name.

    What actually happens on a sweep: `added` = every line that is new on the page. Each changed line then
    gets one of three verdicts, in this order: matches the **drop rule** → held; else matches the **keep
    rule** → sent, unless it is inside the client's **quiet hours**, in which case it is held with a why
    saying it will go out after; else → held. The `sent` column is a flag (it went out now), not a list.

    Measured on the live database before the fix: 63 changes, 584 held lines, and of those 550 (94%) had
    simply never matched anything the client asked for, 27 matched the drop rule, and 7 matched the keep
    rule but landed in quiet hours. The page printed "Held back: lines the rules kept out of your alerts",
    which described 27 of 584 lines, and printed every new line under "New on the page" whether or not it
    was reported. That is the randomness.

    Now the change page separates them: "Reported to you" (or "Would have been reported" inside quiet
    hours, with the window named), "Also changed, not reported" (nothing matched, shown so you can see the
    pattern is not hiding something), "Held back by your stop words", "Held back, not in the pattern". The
    feed teaser says which kind of held. The sweeper's own why no longer claims "every line matched the
    drop rule" when nothing matched any rule; it counts both. And the schema comment that called `sent` a
    JSON array is corrected. 147 checks.

45. **Every change keeps the page it came from (2026-12-26).** Backlog item 3. When the sweeper detects a
    change it files the page it read as `platform/data/snapshots/<event id>.html.gz` (1 MB cap, 50 kept per
    watch, oldest pruned), and the change page grows "see the page as it was" (`/snapshot?id=<event>`).
    Live proof: `gov-consultations`, 788 KB of gov.uk served back, `<base href>` pointing at the original so
    relative links still resolve.

    Decisions:
    * On disk, not in the database. A page is not a row. `sent`, `held` and the counts stay queryable.
    * Served under `Content-Security-Policy: sandbox; default-src 'none'; img-src https: data:; style-src
      'unsafe-inline' https:` plus `nosniff`. The snapshot is a stranger's HTML on our origin: sandbox gives
      it an opaque origin, kills scripts and forms, allows images so the page still looks like itself.
    * Ownership is checked in the database before a file is opened, and the id is cast to int, so a snapshot
      can never be a path.
    * The raw body rides out of `fetch()` in a module-level `LAST_PAGE` rather than changing its signature,
      because three call sites treat it as a 3-tuple. A change without a snapshot (anything older, or a run
      where the write failed) still has its lines; `/snapshot` says so in a sentence instead of a bare 404.
    * `QW_SNAPSHOT_DIR` points both the app and the suite at a scratch directory, so tests never touch the
      live archive. 155 checks.

46. **A bot wall was being sent to a client as news (2026-12-26).** The change at the top of the feed read
    "Title: Just a moment... / Warning: Target URL returned error 403: Forbidden / Performing security
    verification" and was badged SENT. Dobbies answers Cloudflare with a wall, that watch is on the `reader`
    path (it was switched there months ago after a previous wall), and the free reader answers **200 with its
    own apology**, which the sweeper turned into lines like any other page. The badge said sent because the
    wall replaced the page, so the sale links vanished, and vanishing lines that match the keep rule count as
    sent. So: no lines matched on the page we got, and the client was told something happened.

    Fixed in the sweeper, at three levels: `WALL_MARKERS` are checked against the top of every 200 body
    (`_wall_in_body`), the reader's own apology is rejected by content (`looks_like_a_page` plus an explicit
    "target url returned error" check), and the render path is checked too. A wall now raises
    `challenge`, which means no event, `last_lines` is not moved forward, and the retry backoff applies. The
    dobbies watch was re-baselined and now reports `challenge: the reader got the wall, not the page
    (retrying in 12h)` instead of inventing a change.

    Lesson recorded for the fourth time in this file: a 200 is not evidence that what came back is the page.

47. **One grid, top to bottom (2026-12-26, design pass three).** The second screenshot still had four faults, and
    three of them were the same fault in different places: nothing shared an edge.
    * Nav and page started at different gutters: the bar used `padding:1.1rem 2rem`, the content sat at the
      centred column's edge (77px at 1414). The bar now uses the same gutter as `main`, computed from the
      column width (`max(1.6rem,calc((100% - 74rem)/2 + 1.6rem))`, and 82rem above 86rem). Percentage, not
      `100vw`, so a scrollbar cannot shift it. Logo, `h1`, toolbar and side panel now all start at the same x,
      at every width.
    * The toolbar sat 15px below the side panel because it carried `margin:.9rem 0 0` of its own. Both columns
      now start at the same top.
    * The day label ("TODAY 1") sat left of the card text it names. `.dayrow` padding is now the card's.
    * The phone still had a 6.6rem gutter column: the `grid-template-columns:6.6rem` fix for the desktop
      timestamp was appended *after* the phone rule, and a media query carries no extra weight, so it won.
      Re-stated inside `@media (max-width:44rem)` with the body spanning `1/-1`. Lines now start at the card's
      padding edge instead of a third of the way across.
    * Material: verified rather than assumed. Event cards and side panels both compute
      `rgba(9,14,20,.9)` with `1px rgba(190,207,224,.17)` hairlines, so the "different colour" is gone.
    * No scrollbar was added anywhere: chips scroll on a phone with `scrollbar-width:none` and the page is a
      normal page scroll. `scrollWidth - clientWidth` is 0 at 420, 900 and 1414; the only element wider than
      the viewport is `div.city`, the decorative background.

    Verified with Playwright geometry (not just screenshots): logo/h1/filters/side all at x=77 on desktop, 14
    on a phone; both columns at top=237; `./tools/selftest.sh` all checks passed.

48. **Pass four: the dates sat low for a reason nobody would guess (2026-12-26).** The two date pills hung about
    a line below the search field. The toolbar was not at fault: the theme has a global
    `label{display:block;margin:.9rem 0 .25rem;...}` written for stacked form labels, and the date pills are
    `<label>` elements too, so each one carried .9rem of top margin. Nothing else in the toolbar had a margin,
    so only they dropped. Scoped away with `form.filters>.dates>label{margin:0}`.

    Same pass, from the same screenshot:
    * **More window.** The content column was 74rem inside a 1414px window (82rem only above 86rem, which that
      window just missed). It is 84rem, and 96rem above 94rem. The bar's gutter is computed from the same
      number, so the nav, `h1`, toolbar and side panel still share one left edge (checked at 1414, 1600, 420).
    * **A bar with room to breathe.** Nav gap 1.4rem → 1.7rem, the quiet search field 4.6rem → 6.2rem wide
      (12rem on focus). It is not a new control, it is the same one with space around it.
    * **The saved row** was an 18px serif sentence sitting under a 10px mono label, with `.hintline`'s .9rem
      margin, so it read as a stray paragraph hanging off the toolbar. It is one quiet line in the toolbar's own
      type now, baselined with its label.
    * The date pills sit on the card's right edge, where the clear-dates link appears, instead of stopping
      45px short.

    Still `scrollWidth - clientWidth` = 0 at 420, 1414 and 1600; selftest all checks passed.

49. **Walking every page (2026-12-27).** Went through all ten client pages and the change detail as the garden
    centre account. Four things were worth changing:
    * **Apostrophes were being deleted before they were saved.** `fetch()` and `_lines_from_html()` replaced
      `&[a-z]+;|&#\d+;` with a space *before* unescaping, so the character itself was thrown away:
      "Jobseeker&#39;s Allowance" was stored as "Jobseeker s Allowance", and `&amp;`, `&pound;`, `&eacute;`
      went the same way. Every page showed the holes. Decoding now happens first (`_strip_entities`), with the
      blanking pass kept only for entity-shaped noise that survives decoding. Rows already in the database
      still have the holes: the text is gone, and re-deriving it from a page that has since changed would be
      inventing data. New captures are correct.
    * **The panels really were different colours.** `--panel` was `rgba(8,13,19,.72)` over a *fixed photograph*
      of a city, so two cards at different page positions sat over different parts of the photo and rendered as
      two shades. That is the report I could not reproduce by comparing computed styles, because they matched.
      Now `.965`, so the photo tints a card but cannot change its value.
    * **The numbers table had two columns called SENT.** One is a count, one is a share. They read `Moved %`
      and `Sent %`, and the hint sentence uses the same words. "Median time to close" said `0.0 days`, which is
      true and unreadable; under a day now says `same day`.
    * **The side panel floated beside a feed that runs for pages**, leaving the right third of the window empty
      for screens at a time. It is `position:sticky` on a desktop screen. No `max-height`: a sticky box taller
      than the window would hide its own bottom behind a scroll region with no visible scrollbar.

    Left alone on purpose: the December Dobbies "Just a moment..." changes are still in the history, badged
    SENT. They were captured before the wall check existed (#46). They are what happened; the fix stops new
    ones, and deleting them would make the record lie. They read badly in a demo, so if a demo account is ever
    shown to a prospect, that is the one thing to explain rather than hide.

50. **Two pages called Brief (2026-12-27).** There are two, and they are not the same thing: `/brief` is live
    and recomputed every time, `/digest?day=` is the 07:30 text that was written that morning and kept exactly
    as it was sent. Both were titled "Brief", neither said which one you were looking at, and the archive is
    only reachable from a history link, so a client who follows one has no way back.
    * `/digest` is "Brief archive" now, its subtitle says it is the page you were sent and not one that changed
      under you, and it links to the live view. The nav still lights "Brief" for it.
    * The live `/brief` says, at the top, that the 07:30 brief for that day exists and links to it, because
      that is the page he actually reads. It also says the live page can differ from what was sent.

51. **The change card was a wall of boilerplate, and the isolation guard is now a walk (2026-12-27).**
    * `feed_item()` printed six added lines, three removed, two held ones *with their text*, then the rule that
      matched and the reason it was held. Every card carried the same four sentences, so by the tenth card the
      only thing you can see is the boilerplate. A card is now at most four added lines, one removed line, and
      counts ("and 56 more new lines, on the change itself", "9 more lines went", "60 other new lines, none of
      them in your pattern"), then the one reason. Detail stays on the change page, which is where it belongs.
      Card height on the dashboard went from ~300-400px to a uniform 275px.
    * Isolation had per-page tests for `/event` and `/snapshot` but nothing walked the rest. Nine checks now
      request the id-taking and day-taking routes as the wrong client and assert the other client's line never
      appears, plus two POSTs proving a foreign watch cannot be paused or have its rules rewritten. All passed
      on the first honest run, which is the result to hope for and not the result to trust: the earlier
      `paused` column guess in this same test failed, which is how you know the checks are really running.

52. **Adding a client without a shell (2026-12-27).** Every client so far was created by running `seed.py` on the
    server, which is the whole reason a sale costs an evening. `/admin/client/new` (operator only) now takes a
    client id, name, contact, first sign-in name and monthly rate, creates the client, an owner account and a
    feed token, and lands on that client's own page with the passphrase shown once. The second step already
    existed: the same page has the add-a-watch form and the note box, so the wizard is two pages and one of them
    is not new.
    * The passphrase is rendered on the POST response, never in a redirect, so it cannot end up in a URL, a log
      or a shell history.
    * Validations reuse the rules the other forms already use: client id, sign-in name, duplicates in both
      tables. One 400 lists every problem at once instead of one per round trip.
    * Ten checks, including a client POSTing the form and getting 403, and the new owner signing in with the
      passphrase the page showed.
    * Two traps paid for here: a `s.replace` of a block that appears twice in `app.py` put the passphrase block
      into `view_requests` and broke that page with a `created` NameError, which the suite caught as five
      unrelated 500s. When inserting into a 2,000-line function set, anchor on the function, not on the text.

53. **A test that reads the dispatcher (2026-12-27).** The isolation walk in #51 only protected the routes that
    existed the day it was written, and nothing would remind anyone about the next one. The suite now parses
    `app.py` for every literal the dispatcher compares `path` against, requires each to be classified in
    `ROUTE_SCOPE` (public / operator / owner / client), and requires every client route to have an isolation
    case. Proved the way a guard should be proved: a throwaway route added to the dispatcher made the suite
    fail with `['/a-new-route-someone-forgot']`, and removing it made the suite pass again.
    * It found three real gaps on its first run: `/sources`, `/requests` and `/docs` had no isolation case. All
      three now walk as the wrong client, with needles that cannot be confused with the query echo
      (`isolation-watch`, `second-co private request`, the other client's feed token).
    * Also added: a note cannot be written on another client's change, another client's watch words cannot be
      set, and their saved view cannot be deleted. 183 checks.

54. **One page to a working client (2026-12-27).** The create page now takes the first watch too: id, page
    address, keep rule, drop rule, interval. Validation moved into one `watch_problems()` used by both the
    wizard and the client's own add-a-watch form, because two copies of "a keep rule must compile" is two places
    to forget. A bad address or pattern refuses the whole form, so there is never a client with a broken watch
    nobody noticed.
    * The POST result is a handover sheet: sign-in address, account name, passphrase, feed URL with its token,
      quiet hours and the first watch. It says the passphrase exists on that page only, which is true: only the
      scrypt hash is stored.
    * The sheet's address comes from the request's `Host` header, not a constant, so the copy works from
      whatever name the platform is reached under.
    * Five more checks (188 total), including a refused first watch leaving no client behind. The passphrase is
      read out of the sheet with two spaces of context, because "the passphrase is not stored" earlier on the
      same page is a sentence the naive regex happily matched.

55. **Proof that a new client works (2026-12-27).** A client could be created, given a watch and handed the
    sheet without anything ever having fetched their page: "set up" and "known working" were the same word.
    Every watch row on the client page now has **sweep now**, which runs `sweep_clients.sweep_one()` for that one
    watch, imported from the tool rather than reimplemented, so the answer is the one the cron will give: first
    read and baseline, changed since the last read, nothing changed, or could not read it, plus the first six
    lines the page actually contained.
    * It writes what a sweep writes: a check counted, `last_sweep`, the baseline lines, and a switch to the
      reader path if a direct fetch hit a wall. A real sweep, so nobody has to trust a probe that agrees with
      itself.
    * Operator only, and it is in the route guard's table, which is how the missing 403 and the missing
      classification were caught before this was committed.
    * The tests point a watch at the test server's own sign-in page, so the sweep is hermetic: no outside
      network, and the lines read are ones the test can predict. Eight checks, 196 total.
    * A process note worth keeping: `pkill -f "app.py --port 8094"` also matches the shell that is running the
      command, so it kills the session mid-command and silently drops everything after it. Use a bracket
      pattern (`app.py --port 809[4]`) or kill by pid.

56. **Your own passphrase, without a support ticket (2026-12-27).** Every page here says the passphrase can be
    rotated on request, and every rotation until now meant the operator running `seed.py --reset-user` on the
    server. `/account` is reachable by clicking your name in the bar and changes it yourself: current passphrase
    required, twelve characters minimum, typed twice, not the same as the old one, and every *other* session of
    that user is deleted when it changes. The session you are holding stays, so you are not signed out of the
    page you just used.
    * Deliberately not editable there: username, role, client. Those are an owner's decision, and a page that
      lets a client rename themselves is a page that breaks the audit trail in `requests.asked_by`.
    * The sub-line says "last read" rather than "last sign in", because `seen_at` is set when someone opens
      Brief or Changes. Calling that a sign-in would be a small lie that gets repeated in a support call.
    * Ten checks, including the change working, the new passphrase signing in, and the suite putting the
      fixture passphrase back, which is what makes a second run possible.
    * `tools/selftest.sh` now runs the suite **twice** against the same scratch database, because "passes on a
      used database" was a rule in AGENTS.md enforced by memory. Run two is what caught nothing this time; the
      point is that next time it will.

57. **Atom, on the token that already exists (2026-12-27).** Item 6 was "RSS per client, small", and it was
    small for the reason it is worth doing: the events, the token and the ownership check were all there, so
    the feed is one query and a template. `/api/feed.rss?token=` returns the **sent** changes as Atom, newest
    first, fifty at most, and "Your data" now lists it as the fourth way to get the same records.
    * Sent only, deliberately. A reader is a reading list, not the record: held lines are on the platform and
      in the JSON feed, and a feed full of "held, not in your pattern" is a feed nobody keeps subscribed.
    * Entry ids are URLs built from the change time and are stable across requests, because an Atom reader
      decides what is new by id. A reader that re-announces everything every hour gets turned off.
    * The trap: `rel=text/html` unquoted is not valid XML, because an unquoted attribute value must be a Name
      and `text/html` contains a slash. The feed looked right in a browser and failed `ElementTree` at line 5,
      which is why the test parses the document instead of matching strings.
    * Six checks, including the entry count matching the sent changes exactly and a bad token getting 401.

58. **Read-only links, or what you send a buyer from a phone (2026-12-27).** `/share/new` on a change mints a
    token good for a week, a fortnight or a month, and `/s/<token>` opens that one change with no account: no
    nav, no sign-out, nothing clickable that needs a session, `X-Robots-Tag: noindex, nofollow`, and the global
    referrer policy rather than one of my own (a second `Referrer-Policy` header was being sent, which is
    harmless and sloppy; the global `same-origin` is enough because the page links nowhere).
    * Shares are their own table, not a column on the client's feed token. These are meant to leak: they get
      pasted into WhatsApp, and revoking one must never touch the token the client's own tooling polls.
    * The page counts opens and says it stops working on its own, because the expiry is the reason it can be
      sent at all. Expired and made-up tokens both answer 404 with different sentences: "expired" and "not
      working", because a buyer who gets nothing at all phones you.
    * `view_share` already renders a digest day as well as a change; nothing creates a brief share yet, which is
      the remaining half of item 4.
    * Eight checks (220 total), including the link opening in an opener with no cookie jar, and another client
      being refused when they try to share my change.

59. **The brief answered the wrong question (2026-12-27, Jonas: "still completely useless").** It said "here is
    your day" when the question is "is there anything I have to do". What it showed: a lead sentence about the
    quiet-hours queue, then six full change cards with four lines each, then a card per quiet watch with an "ok"
    badge, then a section headed "Checked and quiet". Almost every pixel was reassurance, and the one thing that
    mattered (a watch that cannot be read at all) was the fourth of seven identical cards.
    * The verdict is the h1 now: "Nothing needs you today" or "N things need you today".
    * **Needs you** is the only section above the fold: watches that cannot be read (a challenge is not a quiet
      day, it means you are blind there), and lines with a date on them. Everything else is below it, or gone.
    * **Worth reading** is one line per sent change: the first new line, then the watch and time underneath, and
      "and N more new lines". No cards, no repeated rules.
    * Quiet-hours and held-back changes are two sentences with a count and "nothing to do". The seven "ok" watch
      cards are one sentence: "5 watches were checked and found unchanged."
    * The plain-text copy block says the same four things, so a paste into a group chat matches the page.
    * Two CSS traps paid for in the same pass: a global rule gives every `li` a full hairline box, and `.tag` is
      a pill everywhere else, so the new rows looked like input fields with badges until both were scoped.

60. **The written 07:30 brief was worse than the page (2026-12-27).** The digest Jonas pointed at said:

        Quiet Watch · Saturday 26 December
        2 things worth reading:
          · dobbies-offers: Title: Just a moment...
            and 14 more line(s) on that page
          · dobbies-offers: Title: Dobbies Garden Centres
            and 59 more line(s) on that page
        6 watches, 2 change(s), 0 held back by your rules.

    Three faults in six lines. It led with the *first line on the page*, so a bot wall became "worth reading".
    It said nothing about the one thing that needed a person, a watch that cannot be read at all. And "and 14
    more line(s) on that page" is a fact about our extraction, not about the client's day.
    * `tools/build_digests.py` now writes the same shape as the live Brief page: the verdict, then **Needs you**
      (unreadable watches, dated lines), then one line per sent change with the watch and time under it, then
      the numbers, then one sentence each for held-back changes and for wall changes.
    * `is_wall()` keeps a page that answered with a challenge out of the reading list entirely, and the brief
      says how many changes it left out and that they are still in Changes. Passing a wall on as news was the
      original bug in #46; this is the same bug in a different renderer, three weeks later.
    * `QW_DIGEST_DAY=YYYY-MM-DD` rebuilds a day that was already written, which is how the demo's 26 December
      brief was corrected. That is rewriting a record, so it is an explicit flag, not a default.
    * Six checks including `is_wall()` both ways and a full `build()` against the suite's own database.

61. **One screen for the operator (2026-12-27).** Item 7 was "the leadership dashboard that nobody reads". The
    version built is `/admin/today`, linked from All clients, and it answers one question in its h1: N things
    need you today. Under it, four lists and nothing else: watches that cannot be read (error kind, how many
    times in a row, the interval), watches not swept on schedule, requests waiting to be classified, and briefs
    nobody has opened for two days or more.
    * Staleness is computed the same way the client pages compute it (age > max(45 minutes, 3 intervals)), so
      the two screens never disagree about whether a watch is late.
    * "A brief nobody opened" is deliberately on the operator's screen and nowhere else: it is a signal about
      the product, not an accusation at the client, and the page says so.
    * Three checks, and the route guard needed a classification for `/admin/today` before the suite would pass,
      which is the guard doing its job for the fourth time today.
    * Also fixed while here: `outlook.py` printed `funding -0%/yr` when the annualised rate rounded to zero.
      It says `0%` now, because `-0%` looks like a bug in a message that is otherwise all numbers.

62. **The brief's held-back sentence was two different facts in one sentence (2026-12-27).** This morning's
    written briefs (the first built in the new shape) ended with "5 other changes matched your filters and were
    held back: nothing to do, they go out on its own if the clock was the reason." Read cold, that says nothing:
    "held back" is two different things. A change held only by quiet hours goes out by itself when they end; a
    change that matched nothing the client asked to keep never goes out at all. `tools/build_digests.py` now
    splits the held rows on `why` the way `view_brief` already did and prints one sentence for each:
    * checked live: demo account 4 quiet-hours + 1 matched-nothing; Bramble 4 + 4, sums back to the header count
    * the header line no longer claims every held row was "held back by your rules", which was false for the
      quiet-hours ones.
    * the first 07:30 digest landed in the new shape this morning and the verdict/sections read correctly; the
      08:00 outlook message also posted for the first time, and `_pct()` did its job (funding `+1%/yr`).

63. **A read-only link for a brief day too (2026-12-27).** Item 4's second half. `view_share` could already
    render a digest day; nothing created the link. The Brief archive (`/digest`) now carries the same
    "send this brief to someone" row as a change page, posting `kind=brief&day=` to `/share/new`.
    * the day is looked up inside `cid_of(u)`, so another client's day is a 404 here exactly as on
      `/digest?day=`; the share row stores the digest's own `client_id`, not the caller's
    * same token, expiry (7/14/30 days), noindex header and revocation as a change link; `/s/<token>` renders
      the brief as written with no nav and no sign-in
    * four checks: the form is on the page, the link is made, it opens with no account and noindex, and another
      client gets 404. Suite run twice on the same scratch database, both green.

64. **Kinds of change, one labeller (2026-12-27).** Item 5. A line now carries one kind, from
    `platform/tagging.py`, shared by the sweeper (write time), the platform (read time) and the brief
    (counts). The duplicated copies in `tools/sweep_clients.py` and `platform/app.py` are gone; they were
    still identical, which is the only reason nobody noticed there were two.
    * order of precedence: deadline, stock, price, new, opens, moved, date. A line "£20.00 Out of stock" is
      an availability change, not a price change, because that is the one that decides whether to re-order.
    * "date" only wins when nothing stronger matched; it gets no badge on the card, only the "needs a date"
      chip, because a bare date is not a kind of action.
    * `tools/retag.py` backfills the flags for rows captured before the new kinds (pure function of the
      stored lines, idempotent). 18 live rows changed: 53 price lines, 23 dated, 2 deadlines, 1 opening.
    * the brief counts the kinds of the changes it sent, in both renderers ("In the 4 changes we sent:
      3 price changes, 1 product"), which is the sentence item 5 asked for.
    * `build_digests.build()` still windows on a 24-hour cutoff, which the test discovered the honest way:
      a fixture dated four days back produces "Nothing needs you today". The fixture now uses now().

65. **Price watching, first slice (2026-12-27).** Item 1 is a product, not a build; this is the smallest
    honest vertical slice of it: `sources.price_rule` (optional regex, group 1 is the number), a `prices`
    table with one row per MOVEMENT (not per sweep: a product at 12.50 for a month is one row), the
    sweeper writing it after every successful read, `/prices` as the grid, and the price with its delta on
    the watch card.
    * the label of the change and the price of the page come from the same line: item 5's `price` tag and
      `extract_price()` live in `platform/tagging.py` next to each other.
    * opt-in, and the first live sweep proved it had to be: with no rule, "the first currency amount on
      the page" turned "£4.4 million government funding" on a uk-announcements page into a price of 4.40.
      `record_price()` returns immediately when there is no rule, and that row was deleted. A price that is
      wrong is worse than no price.
    * a price that fails to record never fails the sweep: the call is wrapped and logged.
    * `/watch/price` is client-scoped like `/watch/pause`: another client's sid is 404, a pattern that does
      not compile is a 400 in words, an empty pattern turns tracking off. Route guard and isolation walk
      updated for both the new GET and the new POST.

66. **A page with one clear price tracks itself (2026-12-27).** The rest of the price-slice default:
    `extract_price()` with no rule returns a price only when the page is unambiguous, one distinct amount
    and no scale word after it. That turned the earlier opt-in into a sane default and closed the exact
    case that forced the opt-in: "£4.4 million government funding" now answers None rather than 4.40, and
    a page with two prices answers None rather than picking the first. The sweeper records either way, so a
    single-product page lands in `/prices` without anyone setting a pattern; a range listing still needs one.

67. **The #clients channel (2026-12-27).** Item 9, built early because Jonas had the webhook and asked.
    `platform/notify.py`: `clients` -> `clients_webhook` in ~/.config/goose/notify.json, no URL in code,
    no credentials in messages (a message containing "passphrase", "password", "token=" or "qw_sid" is
    refused before it is sent), and every failure swallowed: a notification must never fail the action it
    reports on.
    * the suite trap: the first test run posted a real message ("hello") to the channel, because
      `QW_PROBE_FAKE=1` was set for the scratch server and not for the test process, and the check that
      "send reports not-sent" is what caught it. `selftest.sh` now passes `QW_PROBE_FAKE=1` and a
      nonexistent `QW_NOTIFY_JSON` to both, so nothing in a suite run can reach Discord.
    * two test messages sit in #clients now (the wiring check and that "hello"); a webhook cannot delete
      its own history through the API, so they are Jonas's to remove.
    * posts: new client, client request, watch first failing (or permanently), brief that needs a person.

68. **A request raised while impersonating is not the client's request (2026-12-27).** Section 0 defect:
    the Bramble demo's Requests page showed "Test 123 :)" and "Test from admin while looking as the
    client". `requests.visible_to_client` (default 1) is set to 0 when `asked_by` is an operator
    impersonation, and the filter is applied server-side wherever a client reads requests: view_requests,
    the dashboard's open count, /search and /numbers. The operator still sees them in the All clients
    queue with a tag saying they are internal, and /admin/today's "Requests to classify" skips them so
    the screen only lists things a real person is waiting on.
    * the two live rows were updated in place (`asked_by LIKE '%(operator, as %'`), not deleted: the
      record keeps them and the client no longer sees them.
    * 3 new checks: internal marker in the admin queue, hidden from the client's /requests, not in
      /admin/today. Suite green twice.

69. **Correcting the demo's wall rows without deleting them (2026-12-27).** Section 0's demo defect, the
    narrow honest part. Four Bramble events were bot walls captured before the wall check existed; two were
    recorded `sent` (99 on 24 Dec, 104 on 25 Dec) and two `held`. All four now carry a correction note
    ("this was a bot wall ... it was not a change and was not news"), and the two sent ones are `sent=0`
    with the note saying they were originally recorded as sent. The garbled apostrophe-loss row (108) says
    why it reads badly and points at the readable re-read an hour later (111). Nothing was deleted, so the
    record still says what happened; it just no longer claims a wall went out as news.
    * found on the way, filed in BACKLOG section 0 rather than fixed in this pass: two Dobbies events were
      `sent` with raw reader boilerplate ("Skip to main content", "My FavouritesCart items"), and one sent
      event has zero added lines. That is a normaliser/drop-rule job, not a data correction.

70. **A clean demo account, and why a second one (2026-12-27).** Jonas: a new user we do not touch, with
    data to show. `platform/demo_clean.py` seeds `kent-garden-demo`, "Kent Garden Centre (demo)", as a
    second retail account on the same five competitor watches (squires, bents, perrywood,
    british-garden-centres, crocus), same story, own owner (`kent-demo`) and member (`kent-demo-buyer`).
    Every seeded row carries `demo = 1`, so a re-run replaces only its own rows (`demo.clear`), which is
    what lets the account stay clean while cron sweeps real pages into it: real events from now on are
    genuinely clean because the wall check and the entity fix are in place.
    * Bramble keeps its history and was renamed "Bramble Garden Centre (internal test)" so there is no
      ambiguity about which account is shown. Nothing was moved between accounts and nothing deleted.
    * fixed on the way: `demo_retail.real_lines` returned `[]` on a failed fetch while `build_events`
      unpacks two values (`lines, links`), so one unreachable competitor page killed the entire seed.
    * login check: all seven client pages answer 200 as `kent-demo`.
    * the sweeper now has ten retail watches across two accounts; the per-host spacing (5 s across every
      client) is what keeps that from being a hammer.

71. **Two priced watches on the clean demo, and the 0.00 it caught (2026-12-27).** `demo_clean.py` now
    adds `crocus-perennials` and `crocus-shrubs` with `price_rule = From £([\d,.]+)`: a category page's
    entry price, which is a price a garden centre actually cares about, unlike the "first price on the
    page" on an offers page. First sweep recorded 8.99 and 9.99, and `/prices` shows both as `kent-demo`.
    * the same sweep caught a hole in the unambiguous default: perrywood's page has "ITEM)£0.00 GBP" and
      that was the one amount on the page, so 0.00 was stored as a price. Zero is a placeholder, not a
      price; `extract_price` now drops anything <= 0, the row was deleted, and the suite has a check.

72. **Navigation furniture is dropped before the diff (2026-12-27).** Section 0's Dobbies item. The reader
    yields "Skip to main content", "Search", "My FavouritesCart items" as lines; when a page was re-read
    after a wall those went out as sent news. `_boilerplate()` in `tools/sweep_clients.py` drops a line
    whose entire content is one of a short list of navigation labels (plus two glue patterns), applied in
    all three normalisers so the diff never sees them. Events 90 and 103 carry a correction note; event 79
    (sent with additions empty and removals only) stays: a section coming off a page is a change.

73. **The price grid: products down, sites across (2026-12-27).** Item 1's CSV half, first cut. A client
    pastes their product list as CSV (`/grid`): the header must have a `name` column (`product`, `title`
    also accepted) and optionally `code`/`sku`/`ref`; every other column is ignored on purpose because a
    list out of a spreadsheet also carries cost and stock, and none of that is ours to store. Rows land
    in `products(client_id, code, name, created, demo)`; a name already on the list is skipped so pasting
    the same file twice does no harm, and the grid holds 300 per client for now.
    * a cell is a watch linked to a product: `sources.product_id`, set by hand on the grid (one select
      per watch, "not linked" to undo). The grid header is the host of the linked watches' URLs, with
      `www.` stripped as a label only (`_host`); the machine name is unchanged. New routes `/grid` (GET,
      client), `/grid/import`, `/grid/link` (POST, client), all in ROUTE_SCOPE with isolation cases.
    * the number in a cell is the newest row in `prices` for that watch, the delta is against the row
      before it, and a move in the last 24 hours carries a `moved` tag. No reading yet or no linked
      watch is a dash, not a guess: matching a product list to competitor pages automatically (the
      discovery and scoring in this item) is still to do, and the clean demo shows an honest dash by
      seeding one product with no watch.
    * why a link rather than a guess: on a category page the entry price is not one product's price.
      The grid only claims "this watch is this product" once somebody has said so; the demo links the
      two priced Crocus category watches to "…, entry price" products, which is what they really are.
    * still to do in item 1: automatic discovery/matching, per-product thresholds flowing into quiet
      hours, and the paid per-pair tier.

74. **Discovery: find the product in the rival's own catalogue (2026-12-27).** Item 1's matching half,
    first cut: a local, scored matcher (`platform/matching.py`) and a by-hand tool (`tools/discover.py`)
    that pulls a target's catalogue and proposes a page for each product on the grid.
    * order of routes is the measured one from §38: Shopify `/products.json` first (one candidate per
      variant, so a 40L and a 60L bag are two candidates), sitemap second (robots.txt's Sitemap lines,
      product maps first, the title read off the URL slug; no price until a watch reads it). A live run
      against perrywood.co.uk today saw `/products.json` answer 429 and fell back to the sitemap: 566
      candidates, recorded honestly rather than guessed.
    * the numeric rule is a hard gate: a product with a size/pack token only matches a candidate that
      carries the same token (40l ≠ 60l; "40 litre" == "40L"); a code/SKU in the title is an exact 1.0.
      Otherwise the score is the share of the product's words present in the candidate's words, and a
      suggestion needs 0.8 (three of four words is 0.75 and is not enough: "Peat Free Compost 40 Litre"
      missing "multipurpose" is not the same product).
    * results land in `matches(client_id, product_id, site, url, title, price, sku, score, state,
      alternatives, found_at)`: `suggested`, `not_found`, or left as `confirmed`/`rejected` on any later
      run. `/grid` shows suggestions with the price from the catalogue and up to two alternatives, and
      one click per row: accept creates an ordinary watch (360 min interval, no price_rule yet, so the
      unambiguous default or a pattern set later takes over) and links it to the product; reject is
      remembered. New route `/grid/match` (POST, client), in ROUTE_SCOPE with an isolation case.
    * live demo: three products against perrywood.co.uk came back not found, which is the right answer
      for "Perennial plants, entry price" against a rival's real titles. The demo's grid products are
      category entry prices, not SKU-level products; a real product CSV is what this was built for.
      Two SKU-level products were added to the demo list ("Westland Farmyard Manure 50L", "Melcourt Bark
      Nuggets 60L"), and discovery then suggested perrywood's pages for both at 100% with a 67% runner-up
      for the bark. The same run showed the sitemap route needs a readable slug: crocus's product URLs
      are `vid.4119` / `plcid.8`, so those are filtered out (`1 candidate` left on crocus instead of
      2,999 ids), and files like `agents.md` are dropped too. Crocus products can only be matched
      through the search route later or a URL column in the CSV.
    * still to do: the site's own search as a third route, per-product thresholds, the weekly refresh
      on cron, and the paid per-pair tier.

75. **Discovery shows its source; the product paste takes what people actually paste (2026-12-27).**
    Jonas: link to where a suggestion was pulled from, and make the product paste friendlier.
    * `matches.via` stores the catalogue URL the run used (`/products.json` or the first sitemap). The
      suggestion row on `/grid` now says "found in the sitemap" (or "product feed") with a link to it,
      so a client can check the rival's own catalogue themselves. `discover.catalogue` returns `via`
      with the candidates; existing rows were refreshed by rerunning discovery.
    * `parse_product_csv` no longer demands a header: it sniffs tab / comma / semicolon (cells pasted
      out of Excel or Sheets arrive tab-separated), strips a BOM, and when no row names a name column
      it takes the text column as the name (the column with the longest average value) and a column of
      short code-like cells as the code; one-letter names are skipped. A plain list of names, one per
      line, imports as-is. The form also takes a CSV file: a small inline reader fills the textarea so
      the upload path is the same paste path, no multipart parser needed.
    * a "Your product list" table on `/grid` with a Remove button per product (`/grid/product/remove`,
      POST, client, in ROUTE_SCOPE with an isolation case): removing unlinks but never deletes watches.
    * the old suite check "a list with no name column is refused" became "a headerless two-column paste
      takes the text column as the name" — refusing was the unfriendly behaviour it was there to pin.

76. **Discovery measured on a wider demo list (2026-12-27).** The clean demo list went from 5 to 18
    products: 6 more Perrywood-type goods (bark, mulch, soil improver, Levington, Ooni-style pizza oven,
    barbecue), 5 Squires plants by cultivar, and two the rivals do not sell (an RHS seed mix, a Sneeboer
    spade) so the not-found side is measured too. Discovery across all five watch hosts:
    * perrywood.co.uk: 265 product candidates (only `/products/` paths now), 8 suggested, 10 not found.
      All 8 are an exact title match (1.00), including the two neighbour pairs that are the real test:
      "Melcourt Bark Nuggets 60L" vs "Melcourt Ornamental Bark Mulch 60L", and "Levington Multi Purpose
      with added JI 50L" vs "Westland Multi Purpose with JI 50L" — the right one each time, the other as
      an alternative.
    * squiresgardencentres.co.uk: 2,568 plant_finder candidates, 5 suggested (all 1.00, botanical names
      match exactly: acer palmatum beni maiko, calathea makoyana, camellia japonica lovelight, alcea
      ficifolia, acer palmatum trompenburg), 13 not found. No false positive, the two products nobody
      sells came back not found on both sites.
    * the other three sites report "no product catalogue": bents has no sitemap, britishgardencentres'
      sitemap is events, tags and blog pages (0 product paths), crocus's product URLs are `vid.N` ids.
      The sitemap filter now keeps only product-ish path segments (`products`, `plant_finder`, `shop`,
      `item`, ...) so a news post can never become a match; before that, blog titles from perrywood and
      tag pages from British Garden Centres were candidates.
    * score of the sample: 13 suggested, 13 correct; 2 genuinely absent, both not found. The search
      route is what would cover crocus and British Garden Centres.

77. **The scraper reads the page's own product data (2026-12-27).** Jonas: the suggestions are right but
    no prices were coming through. The reason was the price reader: `extract_price` worked on the text
    lines and, with no `price_rule`, only accepted a page with one distinct amount. A rival product page
    never has one amount: Perrywood's Melcourt Bark Nuggets page had £13.99, £10.99, £12.99, £8.99,
    £0.00 and a delivery figure. So nothing was recorded.
    * `tagging.structured_price(raw_html)`: JSON-LD `offers` (`price`, `lowPrice`, `highPrice`,
      `priceSpecification.price`, through `@graph` / `mainEntity` / `itemListElement`), plus meta tags
      (`og:price:amount`, `product:price:amount`, `name/property/itemprop="price"`) and `itemprop="price"`
      elements with content. One distinct value is the price; several (a variant range or a list and a
      sale price) gives the lowest, labelled "from £X (lowest of N …)". Zero is ignored, as in the text
      path.
    * the sweeper's `record_price(con, r, lines, raw=None)` order: a watch's `price_rule` always wins;
      else the structured price from the raw HTML (`LAST_PAGE["raw"]`, available after a direct
      fetch; not after the reader, which returns markdown); else the unambiguous-text default.
    * verified against a live fetch of perrywood.co.uk/products/melcourt-bark-nuggets-60l:
      `structured_price` gives (13.99, "£13.99 from the page's own product data"). Perrywood answers
      429 to the sweeper's fetch intermittently (curl with the same UA got 200 a minute later), which
      the sweeper already treats as a retryable `http` error.
    * found while checking: Squires' plant_finder URLs redirect to the homepage now; recorded in
      BACKLOG section 0 (discovery should verify a candidate URL exists before suggesting it).

78. **Numbers on the demo, and the 429 that was an HTTP version (2026-12-27).** Jonas: get numbers
    flowing. Accepting the 8 Perrywood suggestions as `kent-demo` created watches, but the sweep got
    HTTP 429 on every one. The 429 is Cloudflare's "local_rate_limited", and it is aimed at HTTP/1.1:
    `curl --http2` with the same UA answers 200 every time, `curl --http1.1` and Python's urllib (no
    HTTP/2 in the stdlib) both get 429. The sweeper now retries a 429 on an html watch once through
    `curl --http2` (`_curl_http2`, temp files, only when curl is on the box, only on 429); the page
    then parses like any other fetch, and `structured_price` gives the product's own number.
    * first readings: Koda pizza oven 499.00, Traveler barbecue 399.00, Melcourt bark nuggets 13.99,
      ornamental bark mulch 12.99, Levington 7.99, Westland landscape bark 10.99, farmyard manure 6.99,
      soil improver 6.99. `/grid` shows them in the cells (with the `moved` tag, since they are new
      today) and `/prices` says 10 watches with a price.
    * discovery now verifies a suggested URL before offering it (`verify_url`): Squires' plant_finder
      pages 301 to the homepage, so all 5 Squires suggestions were dropped and recorded as not found
      (5 gone), and the BACKLOG §0 item is closed. Rate limits count as "unknown" and keep the
      suggestion.
    * the 8 watches had one hour of pause written by the first 429 runs; cleared along with their error
      state before the real sweep, since the fault was ours (HTTP/1.1), not the page's.

79. **What gets past a bot wall, measured again (2026-12-27).** Jonas asked whether there is really no way
    around Cloudflare. The ladder, with what was measured from this box:
    * plain HTTP/1.1 fetch: 403 challenge on Dobbies and gardencentre.co.uk; 429 on Shopify hosts behind
      Cloudflare (fixed for 429s with a curl --http2 retry, §78).
    * the free reader (r.jina.ai): 200 on Dobbies (414 lines), interstitial on gardencentre.co.uk.
    * a real browser: Playwright's Chromium already on this box (`.venv-render`, used by the site audit)
      with a normal Chrome UA and headless mode got **Dobbies' 200 full page (1.39 MB, 130 £ amounts, no
      challenge)** in about 8 seconds. **gardencentre.co.uk** stayed on "Just a moment..." for 24 seconds
      and never resolved: it is asking for an interactive check, not just JS.
    * what is not being built: residential proxy rotation, CAPTCHA solving, stealth-patched browser
      fingerprints. They are brittle, cost per fetch, and push against the site's terms; the honest paths
      are the reader, a real browser, and the retailer's own feed.
    * what is still the best answer for big retailers: their own distribution (affiliate network product
      feeds such as Awin/Partnerize carry price and stock per SKU under terms meant for this; newsroom
      RSS). A feed is cleaner than any browser.
    * option this opens: the paid `render` hook in the sweeper can point at a local Playwright script
      instead of a paid service, which removes the per-fetch cost for the sites a real browser passes.

80. **The scraper now has four rungs, and what they cover (2026-12-27).** Jonas: we need a method for
    80-90% of pages. Measured on the homepages of 20 UK garden and retail sites (plain fetch, then
    browser, then reader, in that order):
    * **plain fetch 9** (perrywood, crocus, squires, britishgardencentres, bents, screwfix, toolstation,
      johnlewis, bmstores), **curl --http2 on a 429** (Shopify/Cloudflare),
      **local headless Chromium 5** (dobbies, diy.com/B&Q, currys, therange, thompson-morgan) — the
      browser launches `tools/render_page.py` through the Playwright venv that was already on the box
      for the site audit, polls until the managed challenge clears (~5-7 s), keeps the raw HTML so the
      structured-price reader works behind a wall too, and the watch is switched to kind=render.
    * **reader fallback** stays behind the browser; **thin page = JS shell** (under 40 lines from a
      plain fetch) now tries the browser before accepting the shell (waitrosegarden.com came back as
      13 lines: that site is closed, "no longer available").
    * readable with content: 14 of 19 live sites (74%); the 20th is closed. Not 80-90% on homepages.
      Product pages should do better than homepages (less JS, often JSON-LD), but that is a guess until
      measured.
    * the 5 that resist everything: argos (DataDome), homebase, wickes, gardencentre.co.uk (Cloudflare
      interactive check: headless Chromium stayed on "Just a moment..." 24-31 s, Firefox the same, the
      reader returns the interstitial), blue-diamond (domain parked). A real browser is not hiding who
      it is; these sites ask for a person.
    * routes for those, in order of how defensible they are: **the retailer's own feed** (affiliate
      networks: Awin/Partnerize/CJ product feeds for Argos, Wickes, Homebase); **a paid unblocking
      service** — wired: set `QW_RENDER_URL` to a GET template containing `{url}` and `{key}` (ScraperAPI,
      ScrapingBee, ZenRows shape) and `QW_RENDER_TOKEN` to the key, and the render rung calls it before
      the local browser. Cost is per fetch and it is somebody else's residential proxy pool; the
      honest reading is "works, costs money, and the site can still ban the pool".
    * not built: stealth patches, CAPTCHA solving, rotating proxies of our own.

81. **Two more vendors, and discovery behind the wall (2026-12-27).** Added Thompson-Morgan and Dobbies
    as discovery targets for the clean demo, and made discovery use the same ladder as the sweeper:
    plain fetch, then curl --http2 on a 429, then the local browser for a 403/503 challenge. Both sites
    put robots.txt/sitemap.xml behind Cloudflare, so before this every catalogue fetch just failed.
    * product URLs come in more shapes than our `/products/` rule: Thompson-Morgan `/p/<slug>/<code>`,
      Dobbies `<slug>/<number>.c` (Dynamics 365 commerce). `_product_like()` now accepts those, and
      the title is read from the most word-like path segment, so `pl-001bTM` no longer becomes a
      product name. Sitemap maps are all collected now (Dobbies' product map is named MDD1z, so the
      map name cannot decide) and the product filter runs on each URL.
    * measured: Thompson-Morgan 2,999 candidates (the sitemap is 7.4 MB about 50k URLs; the 3,000 cap
      stops inside the A's, so recall there is partial until the cap is raised — BACKLOG item 1),
      Dobbies 596 product-like URLs, Perrywood unchanged at 265. One demo product matched on
      Thompson-Morgan (Acer Palmatum Trompenburg, 1.00), accepted, and the sweep switched the watch to
      render by itself: 1,746 lines, price 39.99 from the page's own product data. That is the first
      end-to-end pass on a vendor that walls everything: discovery through the browser, watch through
      the browser, structured price out.
    * Dobbies found nothing for the demo's garden-centre product names, which is honest: it stocks
      different brands.

82. **Each cell now leads to its own history, and the grid exports (2026-12-27).** Jonas asked what else
    the grid wants. Three things, all built:
    * `/price?sid=<watch>`: one pair's whole price history, oldest first: the current figure and the
      change since the first reading, an inline SVG sparkline (no JavaScript, no library, `price_spark`
      with an aria-label saying the readings and the two ends), and a table of every movement with the
      line it was read from. A watch that is not this client's is a 404, not an empty page. Every price
      in a grid cell links here, with the time of the last move in the tooltip.
    * `/grid.csv`: the grid as a spreadsheet (product, code, site, price, previous, change %, last move,
      watch), client-filtered, linked from the "CSV" pill on the grid. This is the shape a buyer sends on
      to a colleague.
    * `.up`/`.down` colours and `svg.spark` added to `platform/theme.css` (the platform stamps its own
      asset hash, so no bump).
    * checks: history page shows both readings and the sparkline, an unknown watch 404s, the CSV has the
      right header and carries the linked pair, and the two new routes are in ROUTE_SCOPE with isolation
      cases (`/price?sid=isolation-watch` and `/grid.csv` walked as the wrong client).

83. **A number that crosses a line, the week's biggest move, and discovery on a timer (2026-12-27).** The
    first three of the grid improvements Jonas approved.
    * **Threshold alerts.** `sources.alert_below` / `alert_above` (one pair, one or both bounds, blank
      clears it), set from a two-field form on the pair's history page and posted to `/watch/alert`
      (404 for another client's watch, 400 "That is not a number." for junk, positive figures only, and it
      redirects back with "Alert saved"). `_price_alert` fires on a **crossing**: the previous reading on
      the other side, or no previous reading at all and the first number already on that side. That way a
      product that sits under the line is one event, not one per sweep. The event goes through the same
      quiet-hours rule as every other change (`in_quiet_hours` from the client's own timezone and window:
      recorded, `sent=0`, `why` says "held inside quiet hours"), and the INSERT is built from the columns
      the `events` table actually has, because older databases lack `flags`/`links`.
    * **Biggest moves.** `grid_movers` compares each linked watch's newest reading with the oldest inside
      seven days and shows the top four above half a percent, one line each (name, host, %, from-to), as a
      strip above the grid. A watch with one reading in the window is not a move and is left out: the
      demo's eleven linked watches all have exactly one reading today, so the strip is correctly absent
      live and will fill itself in as second readings land.
    * **Weekly discovery on cron.** `10 4 * * 1` runs `tools/discover.py --client kent-demo` under
      `timeout 3000`, logging to `platform/data/discover.log`. Rejected pairs are left alone, not found
      pairs are retried, so a weekly run costs nothing but the fetch.
    * **Sitemap window raised 3,000 -> 20,000 URLs** (crawl ceiling 40,000 -> 60,000). Measured on
      Thompson-Morgan: 10,862 product candidates in 8.4 s, against the 3,000 that recall used to stop at
      (its map is 7.4 MB, roughly 50k URLs, so the old cap ended inside the A's).
    * Suite: every client route still has an isolation case; new checks for the alert form (set, junk
      refused, another client's watch 404, shown on the history page, cleared), the crossing (fires once,
      not on a second move on the same side, held in quiet hours), and the movers strip (absent with one
      reading, present with a labelled percentage). Two test bugs fixed on the way: the probe watch kept
      its `price_rule='Delivery £([\d.]+)'` from the precedence check, so nothing was recorded at all, and
      the crossing block read the client row before changing its quiet window, so the held-in-quiet-hours
      case was never actually inside one.

84. **Variant choice: the 60L price for the 60L product (2026-12-27).** Until now a page that listed
    several named variants was read as "from £X (lowest of N)": honest, but the wrong number for the row.
    * `structured_price(raw_html, want=...)` now keeps each price's own `name` (the JSON-LD object the
      offers hang off, so `itemListElement` -> `item` -> Product and `hasVariant` both carry one).
    * When `want` is the linked product's name, the variants carrying **every** numeric token of that name
      survive (`matching.tokens`, the same tokeniser that gates candidate pages, so 40L and 40 litre can
      never disagree between the two places). One survivor is read as *its* price and the line names the
      variant, so a person can check the reading; several survivors fall back to the lowest of those,
      labelled; no survivor falls back to the old labelled lowest.
    * `record_price` looks the product name up from `sources.product_id` and passes it, so the behaviour
      belongs to a linked watch and nothing changes for an unlinked one.
    * Real pages checked: Perrywood's Melcourt Bark Nuggets 60L (rendered through the browser rung, 267 KB)
      carries one Product and one price, so variant choice correctly leaves it at 13.99; the range case is
      covered by unit checks (11.99 for the 60L, 8.49 for the 40 litre, labelled lowest for a size the page
      does not list). No live page with named 40L/60L variants has been observed yet, so the first one
      that appears will be worth a look in the sweep log.

85. **The shop's own search as a third discovery route (2026-12-27).** The route that does not need a
    feed or a readable sitemap.
    * `search_candidates(site, product_name)` tries the common search paths in order
      (`/search?q=`, `/search?query=`, `/search/?q=`, `/search?search=`, `/catalogsearch/result/?q=`,
      `/?s=...&post_type=product`), through the same `get()` ladder the catalogue uses, and reads the
      result page's same-host product links. The path list is a guess, not per-vendor configuration: the
      first one that comes back with usable links wins.
    * `_cand_for(url)` is now one function shared by the sitemap route and the search route, so the blog,
      tag, machine-id and file filters cannot drift apart between them.
    * `_relevant(hits, name, floor=0.5)` keeps only hits sharing half the product's words before the 0.8
      suggestion bar applies. Needed, not decorative: asking Crocus for "Melcourt Bark Nuggets 60L"
      returned two nesting baskets from its WordPress search, which would otherwise have seeded the
      matcher with nonsense.
    * It is per product, so `run()` only calls it when the catalogue could not place that product, at most
      `SEARCH_PER_SITE` (30) fetches a site, and after `SEARCH_MISSES` (2) fruitless searches in a row the
      site's search is left alone for the rest of the run. The run line says how many searches were spent.
    * The matched suggestion records `via` = the search URL, and `/grid` labels it "found in the search".
    * A search results page that comes back as a JavaScript shell gets one browser render per product
      (`_render`), because that page is the likeliest of any on a site to need it.
    * **Measured, 2026-12-27:** Crocus 403s its search to both a plain fetch and the headless browser
      (the `?s=` WordPress fallback answers 200 but with nav links only); British Garden Centres answered
      none of the six paths with product links in 32 s. So the route is built and unit-tested end to end
      (a product the catalogue cannot place is found, labelled search, and shown on the grid), but no live
      site has yet been won by it. Thompson-Morgan, Perrywood and Dobbies are already covered by the feed
      or the sitemap, so the search route's real value is the next vendor, not these three.

86. **What 500 products actually costs, measured (2026-12-27).** Jonas: "we might end up with like 500+
    items in the grid, we need to be prepared for that". Measured before changing anything, with a new
    `tools/bench_grid.py` (seeds a scratch database: products, one linked watch per product per site,
    price history per watch; times the pages and counts the SQL through `set_trace_callback`).
    * **Before:** 500 products x 4 sites (2,000 linked watches, 80,000 price rows): `/grid` **2,259 ms,
      4,003 queries, 57 MB of HTML**. The query count was one per cell, and the size was the "which watch
      is which product" table printing a 500-option `<select>` in each of 2,000 rows.
    * **After:** `/grid` **144 ms, 14 queries, 79 KB**. `/grid.csv` 318 -> 359 ms (one query instead of
      2,002). Movers strip 129 ms / 2,002 queries -> 24 ms / 7 queries. `/prices` and one pair's history
      were already fine (30 ms and 1 ms).
    * What changed: `grid_latest()` reads the newest two readings for every watch in **one windowed
      query** (`ROW_NUMBER() OVER (PARTITION BY source_id)`, in chunks of 400 for SQLite's variable
      limit); cells are an index of `(product_id, host) -> watch` rather than a scan per cell;
      `grid_movers` is one query for the window; the grid is paginated at `PER_PAGE` 60 products with
      `?page` and `?q` (name or code), the unlinked-watch list at 25, the client's own product list at 40,
      suggestions render 20 at a time with a count of the rest.
    * The product picker on the pairing rows is **one `<datalist>`** of names for the whole page instead of
      500 `<option>`s per row, and `/grid/link` accepts a typed name (`product=`) as well as an id, refusing
      a name that is not on the list rather than guessing. `view_grid` keeps `?page`/`?q` through a POST
      (`self.qs`), so a link or remove lands back where the person was.
    * **Matching at that size:** 500 products against 10,862 candidates (Thompson-Morgan's real catalogue)
      is **57.7 s** on this machine, about 10 ms per product per site. Weekly cron at 4-6 sites is fine;
      at ten sites or thousands of products it wants a token index to cut candidates before scoring.
    * **Sweeping at that size:** 2,000 watches on a 720-minute interval is ~28 fetches per 10-minute tick
      (the cron only fetches due watches); at 60 minutes it is ~33 a minute, which is too fast for most
      hosts, so interval is the dial that matters, not the sweeper's speed. Price rows are written only on
      movement: 2,000 watches moving a few times a month is a few thousand rows.
    * **Guard:** the suite now seeds 90 products on 3 sites and checks the grid table has exactly 61 `<tr>`
      (60 products plus the header), page 2 carries the rest, `?q` narrows to one row, and the CSV still
      exports all 270 pairs. The first version of that guard searched the whole page and was wrong: the
      pager and the datalist mention every product, so "on the page" is not "in the grid".

87. **Coverage: from 11 pairs to 25, and which shops will not play (2026-12-27).** Jonas picked coverage over
    the scale risks. Started at 11 linked pairs with 11 readings on 3 hosts; ended at **25 pairs with 25
    prices on 4 hosts**, every linked pair priced.
    * **Products added where two vendors both stock them.** Rather than invent a list, I compared the two
      catalogues that work (Perrywood's sitemap, Marshalls' Shopify feed) and took the eight titles that
      appear in both: six were not on the demo list, so they went in through the paste form
      (`KGC-150..155`, the Westland sundries). That is coverage by construction: every product added had
      two pages waiting for it.
    * **Vendors tried, honestly:** Marshalls (Shopify feed, 3,678 products, 9 suggestions), Perrywood
      (now answers `/products.json` too, 319 products, 8 suggestions), Thompson-Morgan (10,862 sitemap
      candidates after the 20k window, 1 suggestion), Crocus (2 category watches, no product pages),
      Dobbies (nothing for these names), Squires (5 suggestions, all dead pages), and six that give
      nothing to match against: Suttons, British Garden Centres, YouGarden, JParkers, diy.com (B&Q),
      therange.co.uk. The last six either 403 their search, answer with a JavaScript shell, or publish a
      sitemap of category pages. therange has 1,617 product-ish candidates and matched none of 24
      products, which is a real answer: it does not stock these lines at these sizes.
    * **Discovery now asks the search route when there is no catalogue at all** (`run()` used to `continue`
      past a site with no feed and no usable sitemap, which is exactly where search was meant to help).
    * **Promotional prices read as prices.** Five Westland lines all read £6.99 at Perrywood, which looked
      like a scraping fault and is not: the page's own JSON-LD carries one Offer at 6.99 with
      `priceValidUntil` the next day, so it is a promotion ending tomorrow. Worth surfacing later (a price
      that expires is a different fact from a price), logged in BACKLOG.
    * **Defect found and fixed in the same pass:** accepting a suggestion whose page name collides with an
      existing watch id hung the request forever. `slug` was built as `f"{base}-{site}"[:40]`, and the
      dedupe loop appended `-2` and then truncated it away again, so it never found a free id. John Innes
      No.2 and No.3 slugify to the same 40 characters, which is how it surfaced: the accept returned
      nothing and the watch was never created. Fixed by sizing the base to leave room for the number, with
      a 50-iteration guard so a bug there can never hang a request again; regression check in the suite
      (two products, near-identical names, two watches, distinct ids).

88. **A testing pass before a client finds it (2026-12-27).** Jonas: "lets get testing and find the issues
    before a client does". Adversarial walk of the platform as a client would use it: odd pastes, hostile
    data, absurd amounts, parallel load, and a member account. **Seven real defects, all fixed:**
    * **A tab paste broke on any product name with a comma in it.** The delimiter was "whichever character
      appears most in the first line", and `Compost, peat-free 40L` outvoted the tab: the row parsed as one
      column split mid-name, so the code and the rest of the name were lost. Now tabs win when most lines
      have one (a tab is a far stronger signal than a comma inside text), then consistent semicolons, then
      commas; and ragged columns with no header mean a list of names, so `Compost, peat-free 40L` on its
      own line stays whole.
    * **The CSV export could execute in a spreadsheet.** A cell beginning `=`, `+`, `-` or `@` is a live
      formula in Excel and Sheets, and a product name can start with any of those. Every text cell now goes
      through `_csv_safe`, which prefixes an apostrophe.
    * **The CSV export silently dropped products with no linked watch.** The grid shows them with a dash;
      the export now writes the row with blanks, so the file matches the screen (39 rows on the demo, not
      26).
    * **A rival page could put a `javascript:` link on screen.** Suggestion URLs and their alternatives came
      from someone else's catalogue and were escaped but not scheme-checked; a match row with
      `url=javascript:alert(document.cookie)` rendered as a clickable link. `safe_href` now gates every
      such URL (suggestions, alternatives, the "found in the sitemap/search" link, a watch's own URL, the
      snapshot's `<base href>`), and a URL that fails it renders as text.
    * **`NaN`, `inf` and `1e999` were accepted as price alerts** (`float()` parses all three; `"NaN" <= 0`
      is False, so it slipped past the positive check) and an alert that can never fire (under £100, over
      £5) saved happily. Both refused in words now.
    * **A member could import and delete the client's product list**, and the page offered them the
      buttons. Product-list changes are owner-only now (403 with a sentence saying so), the controls are
      hidden for members, and a line says whose list it is; members keep the grid, linking and alerts.
    * **The new grid controls had no CSS**: `form.gridfind` and the typed product picker were unstyled on
      desktop and phone. Added, with the phone rules (the finder stays one row, the picker goes full width,
      the pager wraps).
    * **Verified clean:** `page` clamps for 0, -3, abc, 9999 and 1e9; `<script>`, NUL and `" OR 1=1--` in
      `q` are escaped or harmless; unknown `sid`s 404; a 2,000-line paste imports in 37 ms and stops at the
      300 cap saying so; a 100,000-character name is cut to 120; É, emoji and quoted commas survive the
      round trip into the CSV; 12 parallel `/grid` requests during a 273-row write all returned 200 in
      under 40 ms, so there is no write-lock contention to design around yet.

89. **A shoe demo, because a big market is where it breaks (2026-12-27).** Jonas: "set up another demo for
    shoes... so we can really test what can and will go wrong with bigger sites". `platform/demo_shoes.py`
    seeds a second account, `stride-shoe-demo` (Stride & Sole, owner `shoe-demo`, member
    `shoe-demo-buyer`): 30 real models ("Nike Air Force 1 '07 White", "Adidas Samba OG", "Hoka Clifton 9"),
    all seeded `demo = 1` so a re-run replaces only its own rows. Names carry the model, not the size,
    because size is a variant and that is exactly what a shoe shop stresses.
    * **Measured across 14 retailers.** Only four produced usable candidates, and one of those only through
      the search route: JD Sports (14 suggestions of 30, no catalogue at all - sitemap has no product
      paths), END (6), Tower London (3), Wynsors (0 of 30, it does not stock these models). Office has
      3,922 product URLs and **no product name in any of them** (`/view/product/office_catalog/2,17/
      5507900078`), so every candidate was titled "office catalog"; the catalogue is now diagnosed as
      useless (fewer than one distinct name per ten URLs) and the search route is tried instead, which
      finds nothing either. Schuh, Footasylum, MandM, Zalando, Clarks, Dr Martens, Vans, New Balance and
      ASOS gave nothing: bot walls, JavaScript-only search, or sitemaps of category pages. **None of the 14
      publishes a Shopify feed** except END, Wynsors and Tower London.
    * **The search route earned its place**: JD Sports is a walled site with no catalogue and it was the
      single best source on the demo, 14 correct matches across six brands, all priced on the first sweep.
    * **`database is locked`.** Two discovery runs overlapped and one died: `run()` held an open write
      transaction across the `verify_url` network fetches (seconds each), and a fresh connection's default
      busy timeout is 5 s. Fixed by committing after every product, a 60 s busy timeout in discovery and
      30 s in the platform and sweeper, and re-measured by running two discoveries at once (both finished,
      no lock errors). This is the failure mode that a big market makes normal: long crawls, ten-minute
      sweeps and page requests all writing the same file.
    * **Structured data can be wrong, and that is the interesting case.** Tower London publishes £1,328 for
      a Dr Martens 1460 that every other shop sells for about £170 - in its own JSON-LD, for all seven
      sizes. Our reading was faithful; the shop's data is not. So `record_price` now compares a reading
      against the same product's other shops: with two or more other readings, a figure more than three
      times away is stored with "(check this: N other shops read between £x and £y)" and does not fire an
      alert. On the demo it flagged Vans Old Skool at £554 against £70 and £110. It cannot help the Dr
      Martens: only one shop in this demo sells it, and with a single source there is nothing to compare.
    * Page weight, for the record: a JD Sports product page is 1.5 MB of rendered HTML (Perrywood's
      garden page is 195 KB), so a fourteen-page sweep takes about 25 s and the browser rung is doing most
      of the work.

## 90. A size is a question, and "not that size" is an answer (2026-12-27)

The shoe demo made one thing obvious that garden products hide: a shoe is not one product, it is a run of
sizes, and a page prices each one separately (or, worse, quotes one price for the whole run).

* `tagging.size_key("UK 9")` is `{("UK","9")}`; a variant named "Dr. Martens 1460 - UK 6 / EU 39 / US 7"
  yields all three pairs. A size is a pair, never a bare number: 9 is not 9 once one shop means UK and the
  next means US. Kept apart from `_size_tokens` (the pack gate) so "UK 9" can never be read as "9 litres".
* `structured_price(raw, want=..., want_size="UK 9")` picks the named variant carrying that size and
  labels the reading `£170.00 for UK 7`. It is checked **before** the single-price shortcut, because one
  price for seven sizes still does not answer "do you have a UK 9".
* When the page names its variants and none is the wanted size, the answer is
  `(None, "UK 9 is not on this page (it lists UK 3, UK 4, ...), so no price was read")`. That `None` is
  deliberately different from "nothing found": `record_price` stores **no price row at all** instead of
  falling through to the text default, which on a size run would record a neighbouring size's price.
  Live: Tower London lists UK 3 to UK 8, so a UK 9 watch reads nothing and the cell says why.
* The reason is kept on the watch (`sources.price_note`), cleared on the next reading that works, and
  shown in the grid cell (`—` plus the sentence) and on /prices. A dash with no explanation is the thing
  a client cannot act on.
* Size lives on the watch (`sources.size`), with `products.size` as the fallback for a product that is
  always compared in one size. The link form on /grid has an optional size box, so pairing a watch is now
  "this page is this product in UK 9".
* A reading whose price did not move used to keep its old line forever; it now refreshes the line on the
  newest row (same price, better words, same row), so a cell labelled "the page's default size" becomes
  "£1,328 for UK 6" without inventing a price change.
* Suite: six checks over a three-size run (a wanted size, the first size, an absent size, record with an
  absent size writing nothing but the note, record with a present size writing the size's price, and the
  grid rendering the note plus the product's size tag). Both runs exit 0.

## 91. A promotion is a price with an end date (2026-12-27)

Perrywood's five Westland lines at £6.99 were real promotions, not a scraping fault, and the page said so
in its own `priceValidUntil`. The old model had nowhere to put that, so a figure that reverts at midnight
looked identical to a list price.

* `tagging.promo_until(raw)` walks the JSON-LD for `priceValidUntil` and returns the latest ISO date.
* `prices.until` stores it, the line reads "£6.99 from the page's own product data (promo until 28 Dec)",
  the grid cell shows "promo until 28 Dec" under the figure, and the CSV gained a `promo_until` column.
* When a new reading arrives with no end date and the previous row had one, the line says "(the promotion
  has ended)": the number moved because the sale did, and a client reading a jump to full price should not
  have to work that out from the calendar.
* The same-price refresh now also updates the date, so a promotion extended without a price change is not
  left showing yesterday's end date.
* Live: six Perrywood watches carry the 28 Dec date after one sweep. Suite: four checks (date read, no
  date is none, stored with the line, promotion-ended wording), both runs exit 0.
* Not done yet: the history page shows the date on each reading but does not shade the promo window, and a
  page that only shows the promo in visible text (no `priceValidUntil`) is still stored as a plain price.

## 92. One source, two opinions: the page's text against the page's own data (2026-12-28)

The cross-shop outlier flag cannot help a product only one shop sells, which is the case that produced the
£1,328 Dr Martens. The second opinion that does not need a rival is the page's own visible text.

* `tagging.visible_mismatch(lines, value)` returns "the page itself shows £170.00" when the page repeats a
  figure that is not the price we read, else "". Deliberately narrow: a figure must appear **at least
  twice** to count as what the page shows (a single "over £70" in a delivery line is not a product price),
  and a page with no repeated figure is silent rather than guessed at.
* `record_price` appends " (check this: the page itself shows £x, not this figure)" and, like the cross-shop
  flag, suppresses the alert: two sources disagreeing is a reason to look, not a reason to text a client.
  The reading is stored, not overwritten - the page's number is still the page's number.
* Measured before shipping, on 14 live product pages across Perrywood, Marshalls and END: **0 flags**. On
  those pages the reading agrees with the visible text, including the ones with several cross-sell prices.
* The first live sweep flagged three Tower London pages with "(the page itself shows £50.00)". That was shop
  furniture, not a price: their sidebar band filter reads "UP TO £50" and "£50 - £100" four times over.
  `_FURNITURE` now drops a line that is a band ("up to/above/under/over/between" before a currency symbol, or
  a "£x - £y" range) or a delivery/shipping/free line, before any figure is counted. Re-probed: the three
  pages are silent again, and the 14 garden/END pages are still 0 flags.
* The known blind spot is honest and logged: a JS-rendered price produces no visible text at all, so the
  check says nothing. That is exactly the Tower London page, so the original £1,328 would still pass. The
  next step is reading the rendered add-to-basket element, not the line list.
* Suite: four checks (a repeated contradicting figure flags, the agreeing page does not, a single delivery
  figure is ignored, and end to end the reading keeps its value, gains the flag and fires no alert).

## 93. Two ways the sweeper could be taken down by one page (2026-12-28)

Found while probing pages with the new visible-price check, both pre-existing and both worse than the bug I
was hunting:

* `read_source` did `len(lines)` on the `None` a 304 returns. Every page that honours `If-None-Match` - which
  is the polite case, the one the etag is sent for - raised a TypeError inside the read.
* The handler for that was `record_failure(...)`, which **did not exist**. So the TypeError propagated out of
  `sweep_one`, out of the loop in `main`, and ended the run: one changed page could stop every client's sweep,
  and cron would report it as a crash with no per-watch record.
* Fixed: `if lines is None: return ...` before the length check (the caller already treats None as "no
  change"), and `record_failure` written properly: it records `error_kind`, `last_error`, `error_count` and
  logs the watch, and it pauses only for the kinds that mean a page is refusing or gone (challenge, blocked,
  not_found, moved, tls, no_renderer) with a backoff that grows with the count, capped at a week. Timeouts and
  unknown errors are recorded and retried on the normal interval, because the weather is not a wall.
* Suite: a stub that answers 304 returns "no change" instead of raising; a stub that raises ValueError returns
  "error", leaves `error_kind='unknown'`, `error_count=1` and the message on the watch. Both runs exit 0, and a
  23-watch live sweep reports 0 errors.

## 94. "Not on this page" was a lie about JD Sports (2026-12-28)

Adding the size dimension made a wrong statement possible, and the first sweep found it. JD Sports publishes
one price for the product and a rendered size picker ("Size 6" to "Size 11") with no system label; asked for
UK 9, the new code answered `UK 9 is not on this page (it lists no sizes in that system), so no price was
read` and recorded nothing. JD does sell UK 9. A missing reading that explains itself wrongly is worse than
a number with a caveat.

* The verdict "this size is not on the page" now needs evidence: variants named **and** at least one of them
  naming a size in the wanted system. Named-but-not-by-size variants (a colourway, a bundle) and unnamed
  products no longer produce a refusal.
* When no size can be separated, the price is still recorded, with the honest label: "£110.00 from the
  page's own product data (one price for the whole size run: the page does not price sizes apart, so UK 9 is
  not checked one by one)". The client gets the number and knows exactly what was not checked.
* Verified live on the three shapes: JD (one price, unlabelled picker) records £110 with the caveat, Tower
  London UK 9 still records nothing with the list of sizes it does have, Tower London UK 6 still reads
  £1,328 for that variant.
* Suite: one new check (a flat single-price page asked for a size returns the price with the caveat), both
  runs exit 0. Live: the Nike Air Force 1 watch now reads £110.00 with the caveat and no note outstanding.

## 95. Matching at 500 products, 37x cheaper without changing an answer (2026-12-28)

NOTES §86 measured 57.7 s to match 500 products against one 10,862-title catalogue, and ten target sites a
week would have made that ten minutes of CPU. Two changes, neither of which alters a score:

* `matching._tok` caches tokenisation with `functools.lru_cache`. The same catalogue title was being
  re-tokenised once per product: 5.4 million regex passes for one site. `tokens()` hands back copies, so a
  caller that mutates its result cannot poison the cache.
* `best()` skips a candidate before scoring it when it shares **no word** with the product and the product's
  code is not in its title. That is safe by construction: the score is the share of the product's own words
  found in the title, so a title with none of them scores 0, and the only other way to clear 0.4 is the
  exact-code rule, which is checked in the prefilter too.
* Measured with the new `tools/bench_match.py` (synthetic catalogue, because a bench that needs the network
  stops being run): 500 products x 10,862 titles, **87.5 s -> 2.4 s, 37x**, 16.1 us per pair down to 0.44 us,
  and the same number of products placed. The 87.5 s reproduction clears the cache per pair, which is what
  the old code did.
* Suite: four checks that the prefilter cannot lose a match (numeric token decisive, code match without a
  shared word, an unplaceable product still unplaced, and a title scored twice answers the same), both runs
  exit 0.

Checked on real data the same evening, because a synthetic bench proves speed and not correctness: the live
Thompson-Morgan catalogue (10,862 real titles) scored against the 27 products on kent-garden-demo, old code
and new, gave **0 differences** in what was placed (1 suggestion either way) in 0.24 s against 0.37 s. The
gap is smaller there than in the bench because the old code now shares the token cache; without it, that is
where the 37x comes from. A full discovery run for that site (catalogue + 30 search fallbacks) took 1m24s
wall and 16.8 s of CPU.

## 96. The sweep spent most of its hour asleep (2026-12-28)

The sweeper was serial with a 5 s gap between any two reads. That gap is a per-host rule, but it was applied
between every pair of watches, so a run across thirty shops waited on the one it had just read while
twenty-nine sat idle. At 2,000 watches on a 60-minute interval, that is a walk an hour long.

* `sweep_rows()` reads `SWEEP_WORKERS` watches at once (default 4, `--workers`, `QW_SWEEP_WORKERS`), one
  sqlite connection per worker, because a connection belongs to the thread that made it.
* `HostGate` enforces `HOST_SPACING_S` **across** workers: `try_take(host)` reserves the next slot
  atomically, so four workers cannot between them read one host twice inside five seconds.
* A worker takes the first watch whose host is free, not simply the next row. The first cut walked the list
  in order and put all four workers to sleep on the same three shops (measured 16.5 s where the floor was
  2 s); after the change the same bench lands on the floor.
* `tools/bench_sweep.py` (network replaced by a fixed delay, so the number is the scheduler's): 96 watches
  on 24 hosts went 14.4 s -> 4.5 s at 4 workers; 600 watches on 30 hosts 30.1 s -> 10.5 s, against a
  spacing floor of 9.5 s per host, i.e. it stops exactly where politeness says it must.
* Live: two sweeps running at the same time, four workers each (eight readers, eight writers), both finished
  with **0 errors and 0 "database is locked"**, which is the failure mode that adding writers invites.
* Suite: both runs exit 0. The per-watch failure path is unchanged and covered since NOTES §93.

## 97. The £1,328 Dr Martens was 1,328 kroner, and that was our bug (2026-12-28)

Jonas spotted it on the grid: Tower London's cells were in a different currency from every other shop. The
page's own JSON-LD says `"priceCurrency":"DKK"` (45 times, all consistent), and 1,328 DKK is about **£149** -
which is exactly what every other shop charges for that boot. So there was never a shop publishing a wrong
price. We were reading a number and calling it pounds.

That also rewrites two earlier notes: the cross-shop outlier flag "caught" a currency mismatch, and the
visible-text check's silence on that page was not the interesting part. The lesson is in the NOTES §92 entry
about a page's own data being wrong: it was not wrong, and a number without its currency is only half a fact.

* `tagging.currency_of(raw)` reads the code from JSON-LD `priceCurrency`/`currencyCode` and the price meta
  tags, taking the mode rather than the first hit. `tagging.symbol_for()` puts the right sign in every label,
  so a kroner reading now reads "kr 1,327.00 for UK 6" instead of "£1,327.00".
* `prices.currency` stores what the page quoted in. Old rows are labelled: Tower London DKK, END EUR
  (endclothing also quotes euros - 33 EUR is £27.63, not £33), everything else GBP.
* `platform/fx.py`: one request a day to a free rate service (frankfurter), cached in `data/fx.json`, and if
  the service is unreachable the last table is used. No table at all means **no conversion and no
  comparison** - a figure in the wrong currency is worse than a figure with no comparison.
* Comparisons happen in pounds: the cross-shop outlier check, the alert thresholds (clients set them in
  pounds) and the previous-reading comparison all convert first, and a shop whose currency has no rate is not
  counted as a witness.
* Display: the grid cell shows the shop's own figure with "~£149" under it, the history page the same, and
  the CSV grew `currency` and `price_gbp` columns so a spreadsheet cannot silently add kroner to pounds.
* Live after one sweep: END cells read "€33.00" with the pound value, Tower London "kr 1,327.00", no
  invented outliers. Suite: six checks (rate table, unknown currency, currency read from a page, a kroner
  reading stored as kroner and not called an outlier, the history page, the grid cell and the CSV), both runs
  exit 0.
* Not done: an alert threshold is still pounds only; if a client ever wants to be alerted in another currency
  the form needs a currency beside the number. And a shop that changes currency again will show up as a
  relabelled row the way Tower London just did, which is honest but easy to miss on a page of numbers.

## 98. The size the page has selected, not the size we hoped for

The other half of the size question (BACKLOG 0.12). A page that prices its sizes apart still publishes one
figure, the price of whichever variant the shop has selected. Before this, a watch set to UK 9 on such a page
recorded the default size's price with nothing on the reading to say so: the label said "from the page's own
product data", which reads as the product's price and is really the UK 8's.

`tagging.selected_size(raw)` reads the page's own answer, from two narrow signals: a `<select>` whose own
attributes mention size, and the `<option>` it marks `selected`; and any element with
`aria-selected="true"` whose text is a real size token. Both must produce a `UK 9`-shaped token, so a colour
swatch or a content tab that happens to be selected is not read as a size.

Then, in the single-price branch:

* selected size is the wanted one: "£180.00 ... (this is the size the page has selected, UK 9, the one
  asked for)". Now verifiable at a glance.
* selected size is a different one: "£180.00 ... (the page has UK 8 selected, so this may be that size's
  price: UK 9 is not shown on its own)". The reading is kept, and it names the size it belongs to.
* no selector at all: unchanged, "one price for the whole size run ... not checked one by one" (JD Sports).

Deliberately a caveat, not a refusal. §94 is the reason: refusing to record on a page that does sell the size
was a false statement about a real shop, and "the page is showing UK 8" is a fact the reading can carry. A
watched size being absent is the case that refuses, and only with evidence (a named variant list in that
size system).

Not done, and why: reading a per-size price map out of the page's own script data. The shops that publish one
(the ones that would prove it) answer our reads with a bot wall or 403: schuh and office both refused a
plain fetch on 2026-12-28, and the two live size watches we have are JD Sports (no per-size pricing) and
Tower London (one JSON-LD price, in kroner). Writing a parser for a shape no live page of ours shows is a
guess, so it stays in BACKLOG 0.12 with the reason recorded rather than shipped untested. Five suite checks
cover the selector reading: option text, the swatch that is not a size, the wanted size selected, another
size selected, and that the latter is still a reading.

## 99. The price was on the page all along; our number reader was English-only

The rendered-price blind spot (BACKLOG §0, the item that would not close). The belief was that Tower
London's product price arrives only after JavaScript runs, so no rival-free check could see it. It is not
true. The page the sweeper already fetches carries the price four times as visible text:

    1.328,00 kr

and our money reader only matched `£`/`$`/`€` *before* the number and a `.` decimal, so it saw no figure at
all. The blindness was in `_MONEY`, not in the page. Measured by rendering the page in Chromium (677 KB) and
diffing against the plain fetch (594 KB): the amounts are identical, nothing about the price is added by
JavaScript. That also settles the "read the add-to-basket element" plan: it would have meant a browser launch
per watch, about 6 s each, to fetch a figure that is already in the response we have.

`_money_number()` now reads both conventions: "1.328,00", "1,328.00", "1,328", "9,99", "1.234.567,89". Rule:
when both separators appear the last one is the decimal; a lone comma with exactly three digits after it is a
thousands separator; anything else is a decimal. `visible_mismatch()` scans with the same reader, so on a
continental page it can finally disagree: `visible_mismatch(lines, 170.0, "DKK")` on the live page now answers
"the page itself shows kr 1,328.00" where before it answered "" for every value. Reviews and ratings joined
the furniture list, because "34,000+ reviews" is a number on the page that is not a price.

**The size map was in the same response.** Each size option is `UK 6 / EU 39 / US 8 - 1.328,00 kr`, and
`disabled="disabled"` is the size the shop does not have. `tagging.size_prices()` reads that as
`{("UK","6"): (1328.0, False), ...}`, so BACKLOG 0.12's last open half is answered from the page's markup
rather than from its JavaScript. Live on the one size watch we have (Tower London, UK 6):

    before: kr 1,327.00 for UK 6 ("Dr. Martens 1460 Smooth Women's - UK 6 /")
    after:  kr 1,328.00 for UK 6 (the page's own size list, sold out on this page)

A size outside the list is refused with the sizes the page does list, in the wanted size system only ("UK 11
is not on this page (it lists UK 3, UK 4, UK 5, UK 6, UK 6.5, UK 7, UK 8)"), not with all 21 UK/EU/US entries.
The per-size map is checked before the JSON-LD variant list and before the single-price shortcut, because it
is the shop's own statement about each size.

Twelve suite checks cover the new ground: the size map (priced, sold out, not listed), the money reader in
both conventions, and the continental visible-mismatch case (flagged in the shop's currency, silent when the
page agrees). Both runs exit 0, service restarted, /health 200.

## 100. An alert is a number a person typed, so it carries the currency they typed it in

The gap left open by §97: thresholds were pounds, full stop, while the grid happily shows kroner and euros.
A client who set "alert me under 1,000" while looking at a Danish shoe page meant 1,000 kroner, about £112,
and the sweeper compared it with pounds, so the alert could never fire. That is the worst kind of quiet: a
number stored, a page that looks configured, and nothing to say why no message ever arrived.

- `sources.alert_currency` (TEXT) holds the currency, defaulting to GBP for every watch that had a threshold
  before this existed. The one live threshold (Melcourt Bark Nuggets, £9) was backfilled to GBP, which is what
  it was set in — that is a record of a past decision, not a guess.
- The form on `/price` gained a currency picker (GBP, EUR, DKK, USD, SEK, NOK, CHF, PLN), and the "alert set"
  line reads "under kr 1,000.00" instead of putting a pound sign on a kroner number.
- The picker is a fixed list and the POST refuses anything else with 400: a free-text currency lets a typo
  ("POUND") live on a watch forever and silently stop the conversion.
- Comparison: readings are still compared internally in pounds, so `_for_alert()` reaches the threshold's
  currency from there (`fx.from_home`, value × rate). A shop already quoting in the alert's own currency needs
  no rate at all. When the alert's currency has no rate (offline, cold cache) the comparison falls back to
  pounds and the message says £, rather than pretending a kroner figure was honoured. A reading that could
  not be put into the alert's currency does not fire anything (`value is None` returns early).

Suite: six checks — kroner stored with the watch, the history page showing kr, a typo currency refused, and
the pair that matters: 1,328 kroner fires a 1,000 kroner alert ("Now kr 1,328.00, at or over your alert of
kr 1,000.00"), while the same threshold set in pounds does not fire on it. Both runs exit 0.

## 101. "Every 60 minutes" is not what a shop with fourteen watches on it gets

The last item of the series on telling the truth with numbers. The dashboard said "checked as often as every
60 minutes", and for Stride & Sole that was 14 watches on jdsports.co.uk: fourteen reads an hour on one host,
one about every four minutes, and in practice the sweeper's 5-second-per-host spacing is what sets the pace
(measured in §96 with tools/bench_sweep.py: 600 reads across 30 hosts land on the per-host floor, 9.5 s, not
on the sum of the intervals). A client reading "every 60 minutes" would conclude their watch is read once an
hour. It never is.

- `app.host_load(srcs)` groups the account's active watches by host and returns, per host with more than one
  watch: the count, the shortest interval among them, and the real minutes between two reads
  (`shortest / count`, floored at `HOST_SPACING_S / 60`). Hosts are normalised through `_host()`, so
  `www.jdsports.co.uk` and `jdsports.co.uk` are one shop.
- The dashboard line now adds the busiest host: "23 watches, checked as often as every 360 minutes · 14 of them
  on jdsports.co.uk, so that shop is read about every 26 minutes".
- The add-a-watch form's interval box no longer defaults to 60 regardless: `_suggest_interval()` offers the
  shortest interval the account already uses (never under 10). Under it, `_load_hint()` states the pace for
  the busiest host, and where the floor rather than the interval decides (800 watches at 60 minutes is 4.5
  seconds apart, under the floor) it says so plainly: "a shorter interval there will not make it quicker".
- Sub-minute paces print as seconds ("about every 18 seconds"), because "every 0 minutes" is worse than
  saying nothing.

Live: Phantom Accountant 3 gov.uk pages every 60 → read about every 20 minutes; Kent Garden 14 perrywood pages
every 240 → every 17 minutes; Stride & Sole 14 JD Sports pages every 360 → every 26 minutes. Seven suite
checks (grouping, one-per-host silence, the floor case, both wordings, the suggestion). Both runs green.

## 102. Two small honesties: a role check that answers the right code, and a promo you can see

**A member's refused suggestion answered 400.** `POST /grid/match` looked the suggestion up and then fell
through to "That suggestion cannot be accepted." for anything it did not like. A team member pressing "It is
this" therefore got a 400, which says their request was malformed when what is wrong is that the product list
is not theirs to change (the same rule `/grid/import` and `/grid/product/remove` already enforced with a 403).
The role check now comes first, before the row lookup, and answers 403 with the sentence the other two use.
Nothing leaked before and nothing leaks now; the difference is whether the message is true. Suite: a member
posting to `/grid/match` gets 403 and the word "owner", and the existing isolation case (another client's
suggestion, as the owner) still gets its 404.

**The promo window is drawn, not just dated.** The history page listed each reading with "promo until 28 Dec"
inside the line text; the sparkline showed shape with no idea that part of the shape was a temporary price. Now
every reading carrying an end date shades the stretch it was in force on the sparkline (`<rect>` with
`opacity=".13"` on currentColor, so the stylesheet does not move and no asset bump is needed), the table gains a
"Promo until" column, and the SVG's aria-label says "shaded where the page quoted an end date". The column only
appears when the page has ever quoted one: a column of dashes trains nobody and pushes the line that matters
off a phone screen. Suite: a promo watch's page has the shading, the column and "28 Dec"; a watch that never had
a promotion has no such column.

Both runs exit 0 twice, service restarted, /health 200.

## 103. The marketing pages got a test instead of a look

The oldest carried-over item ("marketing-pages testing pass"), closed as a tool rather than a session.
`tools/site_check.py` checks the six pages two ways:

- static: every local `href`/`src` on a real tag resolves on disk (a JS template string is not a link, which
  is why the naive regex reported eleven broken links on demo.html that do not exist); every stylesheet and
  script URL carries the sha of the file it names, so a page that would serve yesterday's rules from cache
  fails here instead of in a browser; exactly one `<h1>`; a `<title>`, a `lang`, a usable description; every
  `<img>` has an `alt`; every link has text or an `aria-label`; no placeholder text; and no price from the card
  that was retired.
- `--browser` (run under `/home/agent/.venv-render/bin/python`): each page at nine widths, failing if the
  document is wider than the window, the fault a screenshot shows and `curl` cannot.

What its first run found, and what was fixed:

- **`index.html` had no `<h1>` at all.** The homepage's whole statement was `<p class="lede">`. It is now
  `<h1 class="lede">`; `.note .lede` sets font, weight, size and margin, so the element change is invisible on
  screen and correct for a screen reader and a search engine. Checked at 390px and 1280px afterwards.
- **The front page was advertising our own escaping.** The "last thing the watcher caught" block showed
  `"description": "<div><span>AHEAD builds platforms …\u00c2\u00a0…` — the newest *sent* event belonged to the
  RemoteOK JSON feed, and its kept line is a field of a payload. `hub_live.caught()` now walks back through
  the events for a line that reads as a sentence (`_readable`: no `"field":`, no `\uXXXX`, no tags, at least
  three real words) and shortens it at a word boundary (`_shorten`, 150 chars). It shows the Hacker News
  headline instead, which is a better advert anyway.
- **The meta description quoted the retired rate card**: "Setup 199, then 25 a month", while the body says
  £149 / £19 and NOTES §4 decided pounds on 2026-12-21. The description is what a search result shows, so that
  was the most-shown wrong number on the site. Fixed, and the check now fails on the old card (proved by
  putting it back and watching the check complain).
- `proofstats.py` said "1 hours logged" for the first hour; now pluralised, which was already written down in
  NOTES §4 as known-wrong.

Left as it is, deliberately: `proof.html`'s three "measured 19 December 2026" blocks are one-off measurements
taken before the continuous log (which starts 2026-12-20 17:38Z), so I cannot date them from anything on this
box. Inventing a date to tidy a page is worse than the note already there (NOTES §4).


## 104. Pricing is parked until the tool is worth pricing (Jonas, 2026-12-28)

Asked whether the no-login link should be the entry tier and how a per-pair tier should be priced, Jonas's
answer: "im not sure what would make most sense, as i dont want to be too expensive and loose customers. Lets
sit on it for a while before we actually have a tool worth using."

Recorded so the next session does not reopen it: **no pricing decision, and no work on pricing, until the tool
is worth pricing.** The market note (`10-topics/uk-price-monitoring/notes/2026-12-28-market-rates.md`) is the
shelf it will sit on when it is: software at £12–63 a month for 50–500 monitors, the official UK tender-alert
service at £100 + VAT a year, and the standing worry that a number set too high loses the customer before the
tool has shown what it does. The rate card in §4 stays as it is by default.

## 105. A watch card that shows what the last read saw

The add-a-watch form already probed the page and quoted the first lines in a notice (that had been written
down as "not shipped" in BACKLOG §2; the code disagreed with the backlog, so the backlog was corrected). What
was missing is that the notice is the only time a client ever saw those lines: the watch card on `/sources`
said "Last checked 18:10" and nothing about what was found. "We read it" is a claim; two quoted lines are
evidence.

The card now carries a "Read" row built from `last_lines`: the first two lines, each cut at 70 characters,
with "+N more" when there are more, and escaped with `esc()` because the text came from someone else's page
(suite check: a line containing `<img src=x onerror=…>` arrives as `&lt;img …&gt;` and no live tag).

Not done, and not missed: the "probe new rows immediately" half of the old plan. A client-added watch is read
in the request that adds it, so it does not wait for the sweeper at all; the rows that wait up to ten minutes
are the operator's (a suggestion accepted on `/grid/match`, a discovered page), which is the right place for
that delay.

Both suite runs exit 0, service restarted, /health 200.

## 106. The page as it was when we started watching

The other half of BACKLOG §3 (the snapshot at each change shipped on 2026-12-26): a watch now keeps its
*baseline* page too, so "what did it say when we started" has an answer a client can open instead of a
memory. `tools/sweep_clients.save_baseline()` runs on the first successful read (`prev_lines` empty) and
writes `base-<source_id>.html.gz` beside the change snapshots, gzipped and capped like them. It writes once:
a re-baseline later (lines cleared by hand) must not overwrite the page the client was first shown.

`/snapshot?first=<sid>` serves it, under the same CSP sandbox as a change snapshot, with the same `<base>`
so its relative links point at the original page, and with the watch looked up inside the caller's own
account first, so another client's baseline is a 404 like everything else. The watch card links it ("the page
as it was when we started") but only while the file exists: watches that were already running before this
have no baseline, and a link to a 404 would be worse than no link.

Suite: baseline written once and not overwritten; served; sandboxed; another client gets 404; the card's
link disappears with the file. Both runs exit 0. Not done: the thumbnail or overlay on the snapshot, which
needs a rendering step and stays in BACKLOG §3.

## 107. The page's own lines with the change in its place: the snapshot overlay

The last thing open in BACKLOG §3 was "a thumbnail or the matching lines overlaid on the snapshot". An
overlay on the real page is not available: the snapshot is deliberately served under `sandbox; default-src
'none'` (NOTES §45) so a stranger's HTML cannot run on our origin, and marking a DOM needs a script. So the
overlay is done without one: `/snapshot?id=<event>&view=lines` runs the kept page through **the sweeper's own
normaliser** (`_lines_from_html`, loaded once by `_sweeper()`) so the lines are cut exactly as the diff cut
them, finds the reported lines, and shows each in a window with 12 lines either side.

- A window, not a prefix. The first attempt capped at the first 400 lines of the page, and a live JD Sports
  page is 821 lines: the marked line was simply not in the view. The test for it puts the changed line at
  line 300 of 361 and checks it is shown while line 5 is not.
- A reported line can be a fragment rather than a sentence: the live event 183's whole "change" is `7.5` (a
  size label). Exact whole-line matching finds it; anything looser would mark every price on the page.
- When nothing matches, it says so and links the untouched page. When the change was only lines that *left*
  the page, it lists them struck through, because they are not on this page to mark.
- The event page now offers two chips: "see the page as it was" and "the lines it changed, marked".

Suite: marked view served, links back to page and change, not sandboxed (it is our own page), another
client's 404, the deep-line window, and the removed-only case. Both runs exit 0, service restarted, /health
200. Checked against six live snapshots: events 181 and 183 mark their one changed line with 25 window rows;
the removed-only events (178–180, 182) list what left the page.

## 108. The free reader returned a bare list, so the only reader watch could never succeed (2026-12-28)

Auditing the live catalogue (65 active watches across 4 clients) turned up one watch with no text at all:
`bramble-garden-centre/dobbies-offers` (kind `reader`, `error_kind challenge`, 11 errors, `paused_until`
2026-12-30, no `last_lines`). Its log was a trail of `TypeError: sequence item 0: expected str instance,
list found`, `TypeError: can only concatenate list (not "tuple") to list` and `ValueError: too many values
to unpack`, all against the same thing: `fetch(kind="reader")` returned `_lines_from_markdown(...)[0]`, a
bare list of lines, while every caller (`read_source`, which unpacks `lines, links, _`) expected the same
three-part answer as `html` and `render`. So a reader watch failed on its own *success*: the reader did
get through on 26 December (17 lines kept as a baseline), the next sweep blew up, and after enough
failures the backoff parked the watch for days against a wall the reader had already passed.

Fixed in `tools/sweep_clients.py`:

- `kind="reader"` now returns `(lines, links, None)`, with the links `_lines_from_markdown` already
  collected (it returned them and the caller threw them away).
- A watch whose kind is `reader` and whose reader is handed a wall, blocked, rate limited or failing now
  tries the local browser and switches to `render` for good, instead of raising immediately. The browser
  fallback existed for `html` watches only, which is how a watch that had already landed on the reader
  could sit out a week of backoff while a renderer that gets through dobbies.com was on the same box.

Three suite checks: the reader answer shape (with a real markdown sample and a link), a reader watch
handed a bot wall switching to `render`, and both routes failing keeping the original `challenge` error
rather than a crash. Both runs exit 0.

Live: unpaused the dobbies watch and swept it by hand. The reader got through this time: baseline, 370
lines, hash 1fedd08e681ac04c, `error_count` 0, `paused_until` NULL, kind still `reader`. Its 7 old events
are all reviewed (five corrected as bot walls, two annotated as real reads that included navigation
furniture).

Also re-checked the structured-line suspicion from the same audit: across the newest 400 events no added
line matches a tag, JSON or `\uXXXX` escape; the event that had looked structured (108) was already
corrected on 27 December for the entity bug. Nothing to do there.

## 109. The room's rows now open: what the last read saw, the line it changed, the page as it was (2026-12-28)

Jonas: "feel free to expand on our current demo." `demo.html` (the room) is sample data in the markup, and
the one thing it showed was the feed: picking a source filtered the four sample alerts and that was it,
while the paid room's watch card shows much more than a feed row. Expanded the same way, still sample data
labelled as such:

- **Picking a source opens its detail above the feed**: name, address, when it was last read, how often,
  how many lines the read saw, how long the watch has been online, and a sentence saying what happened
  (changed and mailed, changed and held back, no change, see below).
- **The lines the read actually saw**, with the changed line marked in place (`<mark>`, the same idea as
  the platform's `view=lines` overlay). Two failure states are shown as states, not as blank pages: the
  supplier feed's 403 since Thursday and the council watching paused Sunday 21:04 because the page moved.
- **"the page as it was when we started"** (or "the price before it moved") is a button that opens the
  baseline lines — the same baseline-snapshot idea added to the platform in §106.
- **An empty view says so**: picking a source with no row in the current filter shows one line instead of
  an empty pane.

Two defects found while in the file:

- The **Council planning list `<li>` sat outside the `<ul class="srcs">`** (after the closing tag), so the
  newest row was not styled by `.srcs li` and sat flush to the pane. Moved inside; the list now has 7 rows
  and the header tag reads "6 live · 1 paused" rather than "6 live".
- The `<h1>` said "Six sources" while 6 live + 1 paused are listed; now "Six live sources, and you're not
  in here."

Checked: `tools/site_check.py` clean, `--browser` clean at all nine widths; a Playwright pass clicks every
state (detail hidden until a row is picked, marked line present, baseline reveals, empty state on a filter
with no rows, council detail says paused) at 1280 and 390 px with 0 horizontal overflow and no console
errors (only the expected `file://` font CORS). No `assets/site.css` change, so no bump.

## 110. Prices grouped and readable, the brief collapses repeats, the grid gets its numbers (2026-12-29)

Jonas: "we need the prices page fixed, brief page is still useless, so either we do a full rewamp or we scrap
it. we also need to get some more numbers in the grid, theres way too much empty space."

**Prices (`/prices`).** The page was a 26-row dump of watch slugs (`acer-palmatum-trompenb-marshallsgarden-c`),
"before" printed without a currency, and no room for what a row is. Rewritten: one table per shop, each row
the product (linked to its history) with the watch slug underneath, Now / Moved / Before (formatted in the
reading's own currency) / Last move / Reads / Trend (sparkline of the stored readings, promo shading included).
A four-number strip (priced, shops, moved 7d, on promo) opens it. A move is shown as a dash, not a percentage,
when the reading before it was flagged "check this" — the sweeper's own second opinion. The whole table is two
windowed queries (`_price_histories`, `_price_suspect`), not one per row.

**Brief (`/brief`).** It was useless for one reason: 15 of 15 "Worth reading" items read
`matched the keep rule: .` — a removal-only event has `added=[]`, so the view fell back to the `why` string
as the headline, and 13 perrywood pages losing the same menu line were 13 rows. Now sent events are grouped
by their exact `(added, removed)` lines: "gone: Tiptree Christmas Dining and 3 more lines left the page —
13 pages on perrywood.co.uk", with the page names underneath and "15 changes, 3 distinct" in the section tag.
`why` is only used when there is no line at all. Additions read as additions; removals as struck text. The
plain-text copy says "gone: …" too. Not scrapped: the verdict, Needs you, quiet hours and held-back counts
were already right; it was the list under them that was broken.

**Grid (`/grid`).** 25 of 108 product × shop cells had a number. Added: a four-number strip (prices, moved,
on promo, linked watches), `Lowest` and `Spread` columns per row (compared in pounds, so a kroner shop is not
called cheapest for the wrong reason; a dash where only one shop prices it), and a footer row per shop
("3 priced · 0 moved"). Cells with no reading are still an honest dash.

Two suite time bombs found while running it, both nothing to do with the pages:

- The checks quoted `1,328 DKK = £148.74` but the app read the live `platform/data/fx.json`, and the daily
  refresh moved DKK from 8.9285 to 8.9477 overnight: two checks failed for a reason that had nothing to do
  with the code. `platform/fx.py` now honours `QW_FX_FILE` and `QW_FX_OFFLINE`; `tools/selftest.sh` writes a
  pinned rate table and passes both to the scratch server and the suite. A test must not depend on today's rate.
- A deadline fixture was dated `2026-12-22T09:00` and queried inside a 168h window: it was inside the window
  on the 28th and outside it on the 29th. Now stamped `now`.

Checked: `./tools/selftest.sh` green twice; screenshots of all three pages at 1440 as kent-demo; 0 horizontal
overflow at 390 px on all three (tables scroll, strips go 2-up). Open item left in BACKLOG §0 for the
`lowest of 2 prices` reading behind the Koda 760% move — that one is a reading problem, not a display one.

## 111. The brief says what changed in a sentence (2026-12-29)

Jonas sent a screenshot of the Stride & Sole demo brief: "still no use at all for this page". The first fix
(§110) grouped repeats but the headline was still the first raw diff line — `black`, `628,00 kr`,
`1.330,00 kr` — so a reader had to reconstruct what happened from two shop strings and a currency code.

New `platform/brieftext.py` is the one place that turns an event into a sentence, and both renderers use it
(the live page in `view_brief` and the 07:30 archive in `tools/build_digests.py`):

- `price` — "now kr 628.00, was kr 629.00 (-0.2%)", with ", the first reading" or ", the page says until 30
  Dec" when those apply. The previous reading is taken within a 15-minute window around the event, from
  `prices`, and shown in the reading's own currency (DKK cells stay kroner, no fx guess).
- `gone` — "no longer on the page: ASICS GEL-KAYANO 14 Women's"
- `new` — "new on the page: black"
- `changed` — "out: Nike Vomero 18 · in: adidas Sportswear Adizero EVO SL Trainers"
- else the sentence is the event's `why`, clipped to 120 chars, never a bare diff token.

Both queries now join `products` so the product name is the headline and the watch slug is a quieter line
under it. Rows sort price, gone, changed, new. A suite check asserts the price sentence appears in /brief
and that the raw "628,00 kr" string is gone from the Worth reading block. `./tools/selftest.sh` green twice,
also on a previously used DB. Screenshot of /brief as stride-shoe-demo at 1440 and 390: 0 horizontal
overflow, six rows now read as sentences.

Left in BACKLOG §0: the two kroner watches flip by 1 kr (629→628, 1329→1330, "Save 19%"↔"Save 20%") and each
flip is sent as a price change. That is a real diff but probably not something a shop owner wants to read.

Trap worth remembering: the platform edits had already been committed by the hourly watcher's own
`git add -A` before I got to them (commit 95b10a0, message "watch: ... (auto)"), so the brief work sits
inside a commit whose message says nothing about it. Anything uncommitted after a sweep can be taken by
that cron. Noted in BACKLOG §0.

## 112. A figure that moved by one unit is not a change (2026-12-29)

Jonas on the fixed brief: "much better, but plus minus 1 kroner is likely just an artifact of something and
not actually worth noting." He is right, and the brief was printing it three times (629,00 kr → 628,00 kr,
1.329,00 kr → 1.330,00 kr, and the "was" line behind them, 1.779,00 kr → 1.781,00 kr).

One rule, defined once in `platform/brieftext.py` and used in three places:

- `one_unit_apart(a, b)` — the two lines must have the same skeleton with every run of digits replaced by
  `#`, so a line that gained or lost a word is never swallowed; and every figure must differ by one unit,
  or by two when that is under half a percent of the figure (the derived "was" price of a one-kroner move,
  1.779 → 1.781). A cheap product moving £15 → £13 is still a change.
- `drop_noise(added, removed)` pairs those lines out of a diff.
- `trivial_move(a, b)` is the same idea on the recorded price: |a-b| <= 1.

Where it bites:

1. `tools/sweep_clients.py` drops the pairs before `classify`, so such a line no longer becomes an event at
   all: no alert, no held line, no brief row. When that leaves nothing, the sweep logs "differed by one
   unit, no change worth an event", still moves `last_lines`/`last_hash` on (or the same difference would be
   re-reported every sweep for ever) and returns `noise`. The reading itself is still recorded by
   `record_price`, so the prices page and the grid keep the true figure.
2. `brieftext.what_changed` returns kind `noise` for an event whose only content is such a difference, and
   the diff branches now use the post-drop lists, so `out: 1.329,00 kr · in: 1.330,00 kr` cannot be printed
   as a change. This catches the rows recorded before the rule existed.
3. Both renderers skip `noise`, count it separately, and the live brief says so in one line: "3 further
   differences of one unit in a figure on a page, left out: too small to be a price." Silent dropping would
   be worse: the reader should know the page moved and we judged it too small.

Checked: `./tools/selftest.sh` exit 0 twice; two new suite checks (a one-unit fixture is left out and said
so; the rule still keeps 15 → 12 and 1330 → 1328). Screenshot of /brief as stride-shoe-demo: four rows before,
three after, 0 horizontal overflow at 1440 and 390. BACKLOG §0's 1-kr item closed.

Along the way the suite caught its own trap twice: the noise fixture's `INSERT` hit the
`sources(client_id, sid)` unique index on the second run, because an aborted run had left the row behind —
the fixture now deletes any leftover first. That is the "tests must pass on a database that has been used
before" rule doing its job.

## 113. More prices per product: the locale-redirect bug was costing a whole vendor (2026-12-29)

Jonas: "can we get more matching prices on the grid? like nb 9060 can we get prices from all 3 vendors?
if not then we need to add more vendors, and likely atleast a couple more."

The grid had 16 priced cells on 23 watches and 14 products with no price at all. Not because the pages
were unreadable but because `discover.verify_url` rejected a perfect match: endclothing answers
`/products/<slug>` with a 301 to `/en-eu/products/<slug>` -- the same product with a locale prefix -- and
verify_url called any path change "gone". Every suggested endclothing page was thrown away, and
endclothing is the one rival whose sitemap is open (18,994 product URLs).

Fixed: a redirect is "gone" only when the last path segment changes; when it is the same product the
verdict is "ok" and the redirect target is returned, because that is the URL the watch should use.

Result on the Stride demo after one discovery run and accepting 12 suggestions: **38 priced cells on 38
watches** (was 16 on 23), four products priced by three shops (Vans Old Skool, New Balance 574, New
Balance 9060, ... ), eight by two, ten by one. NB 9060 now reads jdsports (GBP), endclothing (EUR) and
offspring (GBP) -- Jonas's example.

A third vendor, offspring.co.uk: readable, product pages give a structured £ price, but their search is
script-only and their sitemap names products by machine id, so `discover.py` cannot match them. Their
brand browse pages (`/view/brand/new+balance`) are server-rendered, so the New Balance products were
found by reading 40 product pages off that page, taking each `<title>` and structured price, and matching
on the title: 9060 £110, 530 £100-110, 574 £75. Three watches added, three prices read. **This route is
not in discover.py yet** -- it was done by hand for one brand, and it is in BACKLOG §0 as the next
discovery improvement.

Worth knowing for the next vendor: schuh, office, drmartens, vans, newbalance, zalando and asos answer
403 to a plain fetch even with a browser UA; size.co.uk answers 403 on product pages; footasylum and
sportsdirect publish no product list we can match (size.co.uk is in the RIVALS list but is not usable
without the render path).

## 114. The grid got its vendors, and the "lowest of N prices" guess cost the demo its credibility (2026-12-29)

Follow-on from §113. With four shops on the grid and 38 priced cells, the demo showed an Adidas Samba OG
at "kr 1.33, -97.0%" and a 40,265% spread, and a Gazelle Indoor spread of 244%. Both came from the reading,
not from the display.

Two things were wrong in `platform/tagging.py`:

1. **The same money counted twice.** endclothing publishes the price twice in its product data, in units
   and in cents (`115.00` and `11500`). The extractor read them as two different prices, so the
   "several prices, take the lowest" path fired on pages that really give one price, and on the Samba the
   pair (`1.33` and `133`) produced kr 1.33. Now a value whose hundredfold partner is also present is
   dropped, so those pages read as the single price they are. A suite check covers it.
2. **The lowest of several prices was presented as the product's own.** It is a floor: on a page with a
   size run, a sale price and a related-product price there is no way to know which is this product's.
   It is still recorded, because the page does say it, but the line now ends `check this: the page gives
   more than one price and this is the lowest, so it may be another variant`, which the prices page treats
   as suspect (dashes the change) and the brief does not read as a move. If the figures disagree by a
   factor of ten or more it is a unit confusion, not a variant, and nothing is recorded at all.

Live effect: 38 priced cells on 38 watches kept, no absurd figures left in the table (was one at kr 1.33),
the Samba spread gone. Still open in BACKLOG §0: the Gazelle Indoor's €33 against a €110 page, where the
page's own product data disagrees with its own text and the reading cannot tell which block is the product.

Method note: to re-read after a rule change, clear `last_hash`/`last_lines` for the watches whose prices
were dropped, or the sweep answers "unchanged" and never takes a new reading. and when a rule refuses,
delete the rows the old rule wrote, or the grid keeps showing them.

## 115. offspring gets twelve products, not three, and the reader carries it (2026-12-30)

Jonas: "we cant have a vendor like offspring with only 3 items visible, its simply not going to fly at
all." Right. Two new tools, one shared rule.

**`tools/discover_browse.py`** is the third discovery route, for a shop whose own search is script-only and
whose sitemap names products by id (`/view/product/offspring_catalog/5,20/3864552877`). It reads the
shop's **brand page**, matches the client's products against the link text, then reads only the pages it
chose to confirm the title. Brand pages come from a small table (`BROWSE[host] = ".../view/brand/{brand}"`),
so adding a shop is one line once its product pages are proved readable.

The parts that cost the time, all found live:

- **The brand page is read twice over.** Its HTML anchors carry no text; its reader markdown carries the
  product names. So the tool parses labelled anchors, and when a page has links but no labels it re-reads
  the same URL through the reader.
- **This box is IP-blocked by offspring.** A plain fetch, and even headless Chromium, get 403; the free
  reader (r.jina.ai) does not, because it comes from its own IP. `get()` falls back to the reader after the
  third 403, and once a run knows it is blocked it goes straight there instead of spending three failed
  fetches and fifteen seconds per page. Everything is cached (`platform/data/browse_cache.json`, 7 days),
  so a re-run costs nothing and a block costs one attempt, not the run.
- **The reader's markdown header was being read as the page title.** `Title: <title>` then `URL Source:` on
  the next line: splitting the document on `|` put 88 KB of navigation into the title and every match
  failed with "not found" (15 of 24). One line to fix, an hour to find.
- **A price from the reader is not a price.** The money that repeats on a shop page is "free UK delivery
  over £80". The tool records no price at all; the sweeper reads the real one once the watch exists.

**`strict_match()`** is the matching rule the browse route applies on top of `matching.score`, which is
tuned for a garden centre. On a trainer shop every title shares Nike, black, white and trainers, so a score
of 0.6 offered "Nike Air Max 95" for "Nike Dunk Low Retro White Black". The rule now: every word of the
model has to be in the title, and the title may not carry a number the model does not ("Cloud 5" is not
"Air Max 95"; "Gazelle Indoor" may be the Bad Bunny Gazelle Indoor, same shoe, colourway). Ten cases are in
the suite, including the two that were wrong before the rule.

**`tools/accept_suggestions.py`** accepts a batch through the platform's own POST, printing what it added.
Written because discovery now proposes twenty pages at once and clicking twenty times is not review. Two
traps in it: the platform renders `name=csrf value=...` **unquoted**, so a quoted-only regex found no token
and reported "not added" for every row while the watches were in fact being created; and the success
sentence is read from the notice text, not from a class name that has already changed once.

Result: offspring 3 -> 12 watches (Samba OG, Gazelle Indoor, Stan Smith, Gel-Kayano 14, NB 530/574/9060,
Air Max 90, Cloud 5, XT-6, Knu Skool, Old Skool). Stride demo now 47 watches, 40 priced, six products at
three shops. Seven products have no watch on any readable shop (Dunk Low, 1080v13, Run Star Hike, Jadon,
Gel-Nimbus 26, Speedcross 6, Ghost 16).

Next for this route (BACKLOG §0): paginate the brand page (offspring shows ~60 products per brand and we cap
at one page, which is why 15 products still read "not found"), and try the same route on the other shops
once their product pages answer at all.

## 116. A shop that says 429 was being asked thirty times an hour (2027-01-01)

The kent demo had been blind on perrywood.co.uk and marshallsgarden.com since 13:00: every sweep logged
17-22 watches "http: HTTP 429", every 10 minutes. Not a wall and not a challenge: a rate limit, answered
after a burst and refilled over time. A plain fetch of the same URLs from this box returns 200 while the
sweeper is refused, which is what made it look like a bug in the fetcher rather than a shop asking for
fewer reads.

Three things were wrong, and one of them was in the log, not the code:

- **Every log line was written twice.** `log()` printed to stdout and appended to the same file that cron
  redirects stdout into (`>> sweep.log 2>&1`), so each sweep looked like two sweeps running at once and I
  spent twenty minutes looking for a lock problem that did not exist. `log()` now checks whether stdout is
  already that file (same dev and inode) and skips the second write.
- **Nothing respected a 429.** A 429 was retried like any other error, per watch, forever. Now a 429 after
  the curl/HTTP-2 retry silences that **host** for the rest of the run (45 minutes by default,
  `QW_HOST_BACKOFF_S`), the queue moves on to the other shops, and the run says which shops asked and how
  many watches it left.
- **The run had no per-host allowance.** Thirty watches on one host meant thirty reads per run. A run now
  reads at most `HOST_CAP` (8, `QW_HOST_CAP`) pages per host and leaves the rest, logged as "left for the
  next run". And the queue is ordered by `last_attempt` rather than by slug, so the allowance rotates
  across that host's watches instead of always reading the eight whose slugs sort first.

Data as well as code: the 24 perrywood/marshallsgarden watches now have a 240-minute interval instead of 60,
which is 24 reads an hour across both hosts rather than 180.

Still open (BACKLOG §0): nobody knows the shop's actual allowance. The cap of 8 and the four-hour interval
are a guess that stops the bleeding, not a measurement. The next step is to watch the 429 rate per host per
run and let the cap adapt, and to show a "this shop is asking us to slow down" line on the client's page
instead of leaving twenty rows looking broken.

The backoff has to outlive the process, and that was the second half of the bug: cron starts a new sweep
every ten minutes, so an in-memory "leave this host alone for 45 minutes" was forgotten the moment the run
ended and the host was asked again six times an hour. It is now on disk (`platform/data/host_slow.json`,
pruned on write, overridable with `QW_HOST_SLOW_FILE`, and pointed at the scratch directory by
`tools/selftest.sh` so the suite never inherits the live state). A run that starts while a host is still
slowed skips it: 22 watches left for a later run and 0 errors, against 22 errors an hour earlier.

## 117. The biggest-moves list compared kroner with pounds, and a reading that flips currency (2027-01-01)

The grid's "biggest moves, last 7 days" read "Adidas Gazelle Indoor, offspring.co.uk, -84.9%, £629.00 to
£95.00". offspring quotes pounds; £629 is a kroner figure six hundred times too large. Two faults:

1. **`grid_movers` compared raw values across currencies.** It took `value` and ignored `currency`, so a
   DKK reading against a GBP reading is a percentage of nothing. It now converts both ends through
   `_fx().to_home` and compares pounds, and it skips any reading whose line carries "check this" - a
   reading we have already said we do not trust is not a move. The list is now one honest line
   (Dr Martens 1460, tower-london, -1.9%).
2. **The same page reads in two currencies from one sweep to the next.** `adidas-gazelle-indoo-offspring-co-uk`
   alternates kr 629.00 / £95.00, and `adidas-stan-smith-offspring-co-uk` alternates £90 / £98 / £165. Both
   are offspring's own structured data: several offers (colourway, size, a sale) with prices in more than
   one currency block, and `currency_of()` is a page-wide guess rather than a per-offer fact. Written into
   BACKLOG §0 as the next reading defect, because this is the concrete case for the context-aware reader
   Jonas asked for: attribute a price to *this* product, and say which currency that offer is in.

Checked: suite green twice, grid screenshotted at 1440 and 390 (0 overflow), movers list rebuilt from the
live database before and after.

## 118. The kroner on a pounds watch was another worker's page, and the site now shows pounds only (2027-01-01)

Jonas: "We need to remove all mention of dkk from the site, it clearly is causing issues like showing
massive price fluctuations and such. Also gazelle indoor still just shows 33£. ASICS Gel-Kayano 14 are
also incorrectly priced currently on offspring on our site for some reason. We absolutely can not have
such errors."

**The cause was not a currency guess at all.** Every price the sweeper recorded came from a module
global, `LAST_PAGE`, that `fetch()` filled in and `sweep_one()` read a moment later. The sweep reads eight
watches at once in threads, so between those two lines another worker could overwrite the buffer. A
reader watch (the twelve offspring watches) has no raw HTML of its own at all, so it read *whatever page
another thread had just fetched*. Proof, from the snapshot files: the £98 booked against ASICS Gel-Kayano
14 on offspring is JD Sports' Ultraboost 5 page, and the kr 535 booked against the same watch is
tower-london's Vans Old Skool page. The stored line even said so - "check this: the page itself shows
£165.00, not this figure" - and the reading was written anyway. `LAST_PAGE` is now `threading.local`, one
buffer per worker, with a check in the suite that a page set in one thread is invisible in another.

**Second half: a reader watch had no page of its own to read a price from.** `r.jina.ai` was asked for
markdown, which has neither JSON-LD nor meta price tags, so the structured reader never ran and the watch
fell back to guessing among the amounts in the text. The reader takes `X-Return-Format: html` and returns
the page's own HTML (the same one request). Reader watches now get HTML, `_lines_from_html` makes the
lines, the raw page is kept, and the price comes from the page's structured data like every other watch.
Because the line shape changes from markdown to HTML, the first read of a reader watch is re-baselined
instead of firing one enormous fake "the page changed" into the client's feed.

A third small gap: `currency_of()` ignored `<meta itemprop="priceCurrency" content="GBP">`, which is how
offspring publishes its currency, so the currency came back None and was defaulted to pounds. It is read
now.

**DKK is gone from the site.** Readings keep the currency the page quoted - that is the fact, and
tower-london really does quote kroner - but everything shown is pounds: `fmt_money` converts through
`fx.to_home` (a number with no rate is shown without any currency symbol rather than in kroner),
`_home_note` no longer prints the "~£149" second line, `_pounds_only` rewrites a kroner figure inside our
own stored label ("kr 1,328.00 for UK 6" -> "£148.74 for UK 6"), and `brieftext._money` converts too.
Checked on the live pages as the demo owner: /grid, /prices and /brief contain no "kr", no "DKK", no "€"
and no "~£". The alert form still offers a currency the client picks, because a threshold is a number the
client typed; the figure it shows is in pounds.

**The dirty rows were deleted, then re-read.** All 82 readings on the twelve reader watches were another
shop's page, so all 82 went (BACKLOG §114's lesson: a rule fix without deleting what the old rule wrote
leaves the wrong number on screen). Also the two contradicted non-pound rows on HTML watches and one £98
row on tower-london. `last_hash`/`last_lines`/`last_sweep` cleared on those watches, then two sweeps of
stride-shoe-demo: all 47 watches priced again and the figures are the shops' own - Gel-Kayano 14 £165 at
offspring, Gazelle Indoor £120 at offspring, Stan Smith £70, NB 9060 £110.

**A flagged reading no longer sets the row's price.** endclothing's Gazelle Indoor reads €33, which is
real: it is the clearance price on the two tiny sizes left (Jonas' own explanation). The reading is
flagged, but the grid still printed it as the cell and as the row's Lowest, which is the "336% spread"
Jonas saw. A cell whose reading carries "check this" is now muted, marked "? check this", and left out of
Lowest and Spread (the row reads £95 lowest, 26.3% spread). `grid_latest` now selects `line`, which it did
not, so the grid could not see the flag at all.

Checked: `./tools/selftest.sh` green twice; grid screenshotted at 1440 and 390 (no horizontal overflow,
tables scroll); service restarted, /health 200. Still open in BACKLOG §0: the clearance-on-two-sizes case
is only flagged, not understood; a shop's own locale (endclothing en-eu EUR vs en-us USD from the same
URL) is still whatever the reader's browser decides.

## 119. The changes page said "Store Locator My Account @OffspringHQ" and nothing else (2027-01-02)

Jonas: "we need to do something about the changes page, now that we have a lot more data, its presented in a
way that makes it near impossible to use the data ... these are not useful at a glance, even the sent ones
are not really useful. We need to figure something out to make the data more digestible and readable."

Two separate faults, and both had to go.

**1. A card led with raw diff lines instead of the change.** `feed_item()` opened with `added[:4]` and
`removed[:1]`, so a card read "Store Locator My Account @OffspringHQ / Currency / Store Locator My Account
£ GBP @OffspringHQ" and the actual change (a price move, a size going out of stock) was never said. It now
leads with the same sentence the morning brief writes (`brieftext.what_changed`: "now £145.19, was £144.97
(+0.2%)"), then the product or watch name, then why it was held. The page's own lines are still there, as
evidence, inside one closed `<details>` ("9 lines on the page"). `/events` now joins `products`, so the
card is titled "Adidas Gazelle Indoor" rather than "adidas-gazelle-indoo-offspring-co-uk".

**2. The shop's own buttons were being recorded as changes, and then sent.** Twelve offspring watches and
twenty endclothing watches share every line of their header, footer, cookie banner, delivery promise and
"Find in store" button, and the reader's HTML renders those labels as text lines. So one nav change became
twelve events, each matching an empty keep rule and queued to go out after quiet hours. Two detectors now:

- **Site chrome, detected not listed** (`brieftext.chrome_lines`): a line that appears in the last read of at
  least three other watches on the same host, and in at least 40% of them, is that shop's furniture. The
  sweeper subtracts those lines from the diff before anything is classified; if the whole difference was
  furniture, there is no event and the baseline moves on. This catches nav, banners and footers on any shop
  without a hand-written list per site.
- **Furniture vocabulary** (`brieftext.furniture`), for what turns up once and so is never in the chrome set:
  "Find in store", "Choose a store", "Find out how fast you can collect from store and view stock levels",
  "Store Locator My Account @OffspringHQ", "Currency £ GBP", "**Your Account**", "Login/Register", "0My Bag",
  the delivery promises ("Order by 6pm for Next Working Day UK delivery"), "6 more colours", the shop's leaked
  performance counters ("CLOUD, getAggregateRating, 3ms"), and a long ALL-CAPS banner line ("NEW IN
  SNEAKERS: ADIDAS, NEW BALANCE, RICK OWENS"). Short caps are kept on purpose: "7.5 LOW STOCK!" is a size
  running out, which is about the product. The sweeper's line normaliser uses the same list, so such a line
  never enters the diff at all; `what_changed` uses it so an old event stops quoting one; the brief skips a
  change whose every line is furniture without counting it as a rounding.

**3. The sentences were still quoting kroner.** "out: 1.364,00 kr · in: 1.366,00 kr" on a tower-london watch
after §118 removed kr from the figures: `_clip` now runs the line through `brieftext.pounds_text`, which
handles both `kr 1,328.00` and the European `1.364,00 kr` (whichever separator comes last is the decimal).
`app._pounds_only` is a thin call into the same function, so there is one definition.

**4. The rows already written were cleaned.** 122 events whose every line is furniture, then 33 more after
the banner and markdown-bold rules: 522 events down to 364, sent 193 down to 149. Deleted, not hidden -
they were never about a product.

Checked: `./tools/selftest.sh` green twice (new checks: furniture recognises the shop's buttons and keeps
"7.5 LOW STOCK!"; a kroner quote comes back as pounds; an all-furniture change returns kind "furniture";
the feed card carries the sentence and a `<details>` fold; site chrome is detected from three other watches
on the host). /events screenshotted at 1440 and 390 as shoe-demo: 0 overflow, and the top cards now read
"New Balance 9060 · availability · no longer on the page: 7.5 LOW STOCK!", "Dr Martens 1460 Smooth · now
£145.19, was £144.97 (+0.2%)". Service restarted, /health 200.

## 120. Sub-1% "moves" are conversion noise, and a shop's UK price is a different number from its kroner one (2027-01-02)

Jonas: "can we do something about the sub 1% changes? they are likely an artifact of our price conversion ...
Is it possible to get uk prices instead of dk prices?"

**Why the small moves were not real.** A shop that quotes kroner goes through `fx.to_home`, and the rate is a
daily cached average, so the same shop price lands a few pence away from the last reading each day
(£145.19 for £144.97, +0.2%). Nothing in the shop changed. `brieftext.SUB_PCT = 0.01` is now the one
definition: `one_unit_apart` also pairs two lines whose identical-skeleton figures are under 1% apart (the
whole figure compared, so "£145.19"/"£144.97" and "1.364,00 kr"/"1.366,00 kr" are both caught), and
`trivial_move` calls a move under 1% trivial. So the sweeper drops the pair before it becomes an event at
all; the brief's second gate skips the rows already recorded; the grid's "moved" count and its movers list
use `MOVED_PCT = 1.0`, and a sub-1% delta is no longer printed beside the price at all (it was "+0.2%" on
six tower-london cells). The reading stays in `prices`: it is still what the page said.

**And yes, the UK price is available.** tower-london is Shopify with per-market pricing: this box is in
Denmark, so it is served `"priceCurrency":"DKK"`, the free reader (a US address) is served USD, and the UK
price is a third number. Measured on Vans Old Skool Black: 535 DKK = £59.61 and $75 = £59.00, against the
page's own UK price of **£51.00**. So converting was not just noisy, it was 17% too high for a UK shop -
Jonas was right to ask. `?country=GB` is Shopify's market selector and returns the shop's UK price for both
tower-london and endclothing (Gazelle Indoor: £29.00 with `?country=GB`, against €33 converted to £27.49).

The sweeper now asks for it: when a page quotes a currency other than GBP and the URL has no country
parameter, it re-reads the same URL with `?country=GB`; if that page quotes GBP, the watch keeps the UK URL
for good, is re-baselined on it (no fake "the page changed") and its events carry the new URL. One extra
read, once per watch; a shop that ignores the parameter answers as before and nothing changes. The 21
watches on those two hosts were switched to the UK URL in the same session, so the next read of each gets
the shop's own pounds figure.

Checked: suite green twice (new checks: a 0.2% figure pair is dropped from the diff, a 4% move is still a
change, a price row under 1% is not a move, 1330 to 1328 kroner is now left out, a foreign-currency watch
is re-asked with `?country=GB` and its URL moves). Service restarted, /health 200.

**Addendum, same night.** The 21 watches on tower-london and endclothing were moved to the UK URL and both
hosts answered 429 to this box for the next half hour, so those watches were switched to the free reader as
well (its IP is not blocked, and it honours `?country=GB`: endclothing's Gazelle Indoor reads £29.00,
tower-london's Vans Old Skool £51.00). All 21 now have a UK pound reading; the old kroner/euro rows stay in
the history as what the page said at the time. The reader returns endclothing's page with only 26 text lines
(the rest is script), so its watch diffs are thin - the price is still exact, and the discovered gap goes in
BACKLOG §0. One more thing that showed up on the grid: a watch that switched currency printed "-90.5%" for
£51 against a previous 1303 DKK, so a percentage is no longer computed between two readings in different
currencies (`app._pct_between`).

## 121. With no keep rule, only lines that say something get sent (2027-01-02, morning after)

The overnight run was the test of §119, and it showed two gaps: the shop's counters ("CLOUD,
getAggregateRating, 4ms") still made events because the furniture list was used by the sentence writer and
the cleanup but *not* by the sweeper's diff, and jdsports' related-product carousel ("adidas Cloudfoam
Cuxxion Rapidfit Shoes", "was £150.00") arrived as 36 new lines on a watch for a different shoe.

Code: the sweeper now drops `brieftext.furniture()` lines from the diff as well as site chrome, so a read
whose only difference is furniture records nothing and moves the baseline on. The vocabulary grew with what
the night showed: "POPULAR", "Top categories", "Track your order", "Recently viewed", "8 others are looking
at this".

The carousel is not a vocabulary problem, it is a rule problem: a watch with **no keep rule** matched every
changed line and sent them. `classify()` now sends, with no rule, only the lines that carry one of tagging's
kinds - price, availability, a date, a deadline, a launch, a page move - and holds the rest, where the feed
shows them and the client can promote what they do want. That is a narrowing of what "no rule" means, on
purpose, and it is said in the commit message. First run afterwards: 3 events across 89 watches, all of them
lines with a price or a date in them; the counters and carousels recorded nothing.

Checked: suite green twice. Live: 89 watches swept, 0 errors, /health 200.

## 122. A brand page is a window of sixty, so discovery read the same sixty every time (2027-01-02)

The grid's own diagnosis said it: seven products with no watch at all and seventeen with one, on a shop
that stocks most of them. The brand-browse route was reading a single brand page per brand, and offspring's
brand page lists about sixty products - `?page=2` of its ASICS page is a different sixty (measured
2027-01-02). So the route was sampling the shop, not reading it.

Code: `candidates_for_brand` now follows `?page=2..6` (`BRAND_PAGES = 6`) until a page adds no new URL and
stops at `PAGE_CAP = 240` products per brand. On the next live run: adidas 240, new balance 240, nike 240,
asics 141, on 158, vans 79, converse 64, salomon 58, hoka 56 - against 60 for every one of them before.

Two bugs surfaced on the way, both of which would have kept producing "not found" rows indefinitely:

- **An HTML anchor gave an empty label.** `product_links` collected `href`s with no text, so the HTML shape
  of a brand page had no product names and every brand fell through to the reader (a live network read from
  the suite's own fixture, and an extra read per brand per run). The anchor's own inner text is the label now.
  This also made the new pagination check in the suite reach the network; it is now patched shut there too.
- **`strict_match` was applied after the score, not before it.** `best()` alone proposed "Nike Air Max 95"
  for "Nike Dunk Low Retro White Black" and "Salomon XT-6" for "Salomon Speedcross 6". The strict rule
  (every word of the model in the title, no number the model does not have) now gates the candidate list,
  so a dry run and a live run agree and no wrong row is stored even briefly.
- **A possessive apostrophe made a token nobody could match.** "Nike Air Force 1 '07" tokenised `'07`, so
  that product was not found anywhere; `_tokens` strips apostrophes from both ends.

Result on the live demo client: 3 suggestions, page-verified by `confirm()` (title and price read from the
product page itself), accepted through the platform's own route - Converse Run Star Hike £88.00, Nike Air
Force 1 '07 White £95.00, On Cloudmonster £110.00, all reading GBP on a plain fetch, no error. Twelve
remain genuinely absent from offspring's brand pages (Dunk Low Retro White Black, Fresh Foam 1080v13,
Jadon Boot, Gel-Nimbus 26, Speedcross 6, Brooks Ghost 16 among them) - that is the "more vendors" item, not
a matching bug. `brooks` and `clarks` brand pages list nothing usable and `dr martens` only 8 products,
which is a route problem and is in BACKLOG §0.

Checked: suite green twice; the three new watches swept to baseline with their prices; /health 200.

## 123. offspring's product card carries the name and the price, and the anchor carries a picture (2027-01-02)

Dr Martens was "8 product(s) read" and none of them had a name: the brand page puts only a `<picture>` inside
the product anchor, so the link text is empty, and eight real products were dropped as unnamed junk. The same
page carries a JSON blob on the card element - `data-details='{"item_id":"5556746281","item_name":"Dr. Martens
San Mules Savannah Tan Hairy Suede","price":50,"currency":"GBP"}'` - which has the name, the id and the
*price*, so `brand_cards()` reads that and only falls back to anchor labels when a shop has no cards. Titles
are HTML-unescaped (`Men&#039;s`), and the price now travels with the candidate, so the confirmation read is
checking a price rather than being the only place one exists.

Two brands turned out to be a shop fact, not a bug: offspring's Brooks and Clarks brand pages list no products
at all - the page says so itself - so the run now prints "'brooks' has no products on this shop's brand page"
instead of "listed nothing usable". Dr Martens really does list only eight products (all mules), which is why
the 1460 and the Jadon Boot still have no watch; that is in BACKLOG §0 as a shop-side gap, and the answer to it
is another vendor, not a different reader.

Checked: suite green twice (a card fixture asserts the name, the price and the URL); a full live discovery run
after the change: 3 suggestions on the previous run stand, 12 products absent from the shop's pages.

## 124. endclothing's reader HTML was a shell; its markdown is the page (2027-01-02)

Seventeen endclothing watches had been reading 26 lines since the day the reader HTML switch went in: a
banner repeated four times, "You have no items in your cart", "Choosing a selection results in a full page
refresh", and a `\u00a3{{amount}}` template. Every one of those lines is furniture, so those watches could not
see a sale, a size or a restock - they could only see the price, because the structured price reader works on
the raw HTML.

Both halves are real and neither alone is enough: the HTML is the only route to the page's own product data,
and the markdown is the only route to its words. So a reader fetch whose HTML gives fewer than 40 lines now
also asks for the markdown, and when that says more than four times as much (endclothing: 26 against 1115,
1169, 1133, 1396) its lines are used while the HTML stays the page for the price reader. One extra reader
call, only for pages that were already near-useless, and the same wall check applies to the markdown.

Checked the way §114 says to: the 17 watches had their `last_lines` cleared and were re-read, rather than
being left to report 1300 "new" lines on their next cron run. Result: 8 re-baselined at 1115-1396 lines with
the right prices (Gazelle GBP 29, Samba GBP 38, Stan Smith GBP 99, Ultraboost 5 GBP 72, Kayano 14 GBP 93); the
rest were left for the next run by the host's read allowance, which is the sweeper behaving. Suite green
twice.

## 125. Watches are grouped by product, and a watch is named by its product and its shop (2027-01-02)

Fifty watches were listed by slug, alphabetically. A watch is (product, shop), so the slug repeats the
product four ways - `adidas-gazelle-indoo-endclothing-com`, `...-offspring-co-uk`, `...-jdsports-co-uk` - and
sorting by it separates nothing. The client lists now group instead:

- `/sources`: rows ordered by product name, with a group row per product ("Adidas Gazelle Indoor · 3 shops"),
  the row named by the shop (`endclothing`, `offspring`, `jdsports`), and the slug kept as the small print
  because it is what a link and a support question use. Card headers read "Adidas Samba OG · offspring".
- `/events`: one chip per product, and a product watched on three shops asks for all three at once through a
  new `?product=<id>` filter (`s.product_id`, so it needs no extra join and is still filtered by `client_id`
  server-side). The fifty individual watches moved into one closed `<details>` picker, which is also the
  phone item from BACKLOG §0: the flat chip row was most of the first screen. The "36 sent, 126 held back"
  clause is now only shown when nothing is filtered, because those counts were never the filtered ones.
- New helpers `_shop_name` (host to one word), `_short_name` (a product name that fits a chip, cut on a word
  boundary) and `_watch_label` (product · shop), so the three pages name a watch the same way.

Checked at 390px and 1440px: /events and /sources both report zero horizontal overflow, the product chips
scroll sideways in one row, and the group rows read as headings inside the table.

One defect found and fixed on the way: `/sources` had been scrolling 50px sideways on a phone since before
this change (a 425px watch card inside a 390px main, from an unbreakable child - a long keep rule or a sized
input). The phone block now clips the card, caps its inputs at 100% and lets the long rules wrap. Suite green
twice.

## 126. A price on a page nobody can buy from, and a fifth vendor that answers (2027-01-02)

**Out of stock is now read from the page, not inferred.** The Adidas Gazelle Indoor on endclothing ran out in
every size and its own product data still published 29.00, so the watch filed that as a price: 1381 lines,
thirty-nine "Out of stock" markers, no buy button, and a clean-looking GBP reading. `tagging.availability()`
answers out / in / unanswered from the page's own vocabulary, and a reading on an out-of-stock page carries
"(check this: out of stock on this page in every size, so this is not a price anybody can pay today)". That
one string is enough for everything downstream, because it is the same path a clearance floor already takes:
the grid cell is muted, the percentage is a dash, Lowest and Spread leave it out, and the reading stays in
the history because the page really did say 29.00.

Three attempts got it right, and the first two are the lesson:

- The page contradicts itself. endclothing's JSON-LD holds eighteen variant offers saying OutOfStock and one
  aggregate offer saying InStock, plus eighteen "available": false and five true. Counting the first
  availability entry found said "in".
- Voting alone then branded ten readings out of stock. Six were right (endclothing, verified: no buy button,
  forty-one out-of-stock markers). Four were wrong: tower-london's Vans Old Skool, Dr Martens 1460 and Clarks
  Wallabee publish a hundred variant flags each (14 of 99 available) and a working "Add to bag" button on a
  page we can buy from for GBP 51, GBP 124 and GBP 60.
- The rule that holds puts the buy control first, because that is the shopper's own test, then the votes for
  a page with no control, then the size list, then the visible words. A close split with no control is left
  unanswered rather than guessed. The four wrong labels were stripped from the readings once the rule changed
  (the row keeps its figure, the doubt goes away).

**A fifth vendor: office.co.uk.** It is the same shop software as offspring and answers the reader the same
way: a brand page with sixty named and priced products and product pages with a structured GBP price. Sixteen
watches were discovered, page-verified and accepted, and eight had a price within minutes, including a Dr
Martens 1460 Smooth at GBP 170 - a product that had no watch on any site until today. The other rivals in
`demo_shoes.RIVALS` were probed the same day with the same recipe and none answered: schuh, size, footasylum,
sportsdirect and thehipstore return 403 or 14-17 lines of nothing through the reader, footasylum answers 200
with no structured price, mandmdirect gives 621 lines and no product link our patterns recognise. That is
recorded in `BROWSE` next to the two that do work, so the next person does not re-probe them.

Checked: suite green twice (six availability checks, including the buy-button precedence and the JS-string
false positive); the sweep of 66 watches wrote no false alarm; /health 200.

## 127. A 429 that survives curl is not a broken page, it is this box being asked to come from elsewhere (2027-01-02)

The portfolio audit went red with "22 unreadable" watches, all of them `error_kind = http`, twelve of them
perrywood.co.uk. That shop answers 429 "local_rate_limited" to HTTP/1.1 and the sweeper already had one retry
through `curl --http2` for exactly that. It stopped working: curl over HTTP/2 got 429 as well, so the retry
returned nothing, `slow_down()` was called and the watch was recorded as "HTTP 429" and left there. Twelve
garden watchers were effectively dark, and the audit was right to shout.

Code: a 429 that curl cannot get past now raises `rate_limited` instead of `http`, and `read_source` treats it
as a wall worth another route, so the real browser takes the page and writes `kind = render` for good. That is
the same path a bot challenge takes; the difference is only in the reason recorded. First sweeps after the
change: the browser got through on perrywood and marshallsgarden, watches switched to `render`, errors went 22
-> 12 -> 6 -> 0 across five runs, and 13 reads were left for the next run by the host's own allowance, which is
the sweeper behaving rather than failing.

Worth remembering for the next time the audit goes red on "unreadable": the count is watches with a stale
`error_kind`, so a single bad hour of rate limiting looks exactly like twelve broken pages. Read the kind
before believing the number.

## 128. What maintenance and scaling look like from the numbers (2027-01-02)

Asked whether anything is a problem today. Measured rather than guessed:

- **One full sweep of every watch: 125 s for 108 watches** (64 read, 44 left for the next run, 0 errors), so
  about 1.2 s per watch. Cron starts a sweep every ten minutes, which leaves room for roughly 500 watches
  before a run stops fitting its own slot - the same 500 the grid was designed for.
- **Nothing stopped two sweeps running at once.** That was the one real gap: cron every ten minutes, no lock,
  and a run that overran would read every page twice, write two readings and two events for one change, and
  double the rate on hosts that already ask us to slow down. `take_lock()` now holds an exclusive flock next
  to the database (so the suite's scratch run never blocks the live one) and a second run logs that it is doing
  nothing. A crashed run releases it with its descriptor.
- **Storage is small and bounded**: the database is 3.0 MB (150 price rows, because a reading is only written
  when it changes), snapshots are 56 MB in 522 files at 106 KB each, pruned to 50 per watch, so the ceiling is
  about 570 MB at today's 108 watches. Events, prices and matches have no retention policy: 411 events and 678
  match rows today, which is years of room at the current rate but is worth knowing before it is not.
- **The per-shop cap is 8 reads per run**, 48 an hour at cron's cadence, which fits 288 watches on one shop at a
  6-hour interval. The busiest shop is endclothing with 17.
- **Routes**: 44 watches read as HTML, 41 through the free reader, 23 through the headless browser. The reader's
  published limit is 20 requests a minute per IP and the pacing is per shop, not per reader, so several reader
  shops coming due together can burst past it - `reader_busy` retries in 15 minutes so nothing is lost, but the
  reader route caps throughput at about 1,200 reads an hour whatever the watch count. The browser is the
  expensive one at about 6 s a page: a hundred render watches would fill the ten-minute slot on their own.
- **SQLite is in WAL**, so the platform's reads do not wait behind a sweep's writes.
