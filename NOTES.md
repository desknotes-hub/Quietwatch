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
