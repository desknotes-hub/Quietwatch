# Compliance — what this site processes, and the evidence

Written 2026-12-20. This is the working record behind `privacy.html`, kept in the repo so it is versioned
with the thing it describes. It is a technical record, not legal advice.

Reviewed against the checklist in "Vibe Coding and GDPR" (agentsroom.dev, 2026-06-28): consent before
cookies, lawful basis, minimisation, retention, data subject rights, third-party transfers, record of
processing. The site scored well on the first by having almost nothing to consent to, and badly on the
last two, which is what this pass fixed.

## 1. Controller

Quiet Watch, Copenhagen, Denmark. One person. Contact: techyyy000@gmail.com.
Supervisory authority: Datatilsynet.

## 2. What is actually processed

| # | category | personal data | where it lives | basis | retention |
|---|---|---|---|---|---|
| 1 | a visit to this site | none held by us. The host sees the visitor's IP in order to serve the page | GitHub Pages logs, not accessible to us | n/a for us | GitHub's own policy |
| 2 | an email enquiry | email address, name if given, message body, the page named | one mailbox | legitimate interest (answering) then contract | 12 months if nothing comes of it |
| 3 | a client engagement | contact details, the pages watched, filter words, delivery address | same mailbox plus the watcher config | contract | job + 30 days; invoices as long as bookkeeping rules require |
| 4 | watcher logs (`proof/*.jsonl`) | none. public page text, counts, hashes | this repo, published | n/a | kept, because the log is the product's evidence |

No special-category data. No profiling. No automated decisions about people. No marketing list.

## 3. Technical statements, and how to check them

Each line of `privacy.html` is verifiable from the repo. The checks that back them:

- **No cookies set by this site.** No server code, no `document.cookie` anywhere in `assets/site.js` or the
  pages. `curl -sI` on the live page returns no `Set-Cookie`.
- **No analytics, pixels, frames.** `grep -i "gtag|analytics|googletagmanager|plausible|<iframe"` over the
  five public pages returns nothing.
- **No third-party requests at all.** Every `src` in the public pages points at this domain, and the only
  `href` that leaves it is the link to Datatilsynet on `privacy.html`, which is a link, not a load. The fonts
  are local woff2 with their OFL licence files in `fonts/`.
- **No client-side storage.** No `localStorage`, `sessionStorage` or `indexedDB` in the site's js.
- **The intake box sends nothing.** `demo.html` handles `submit` with `preventDefault()` and answers from
  strings in the page. No fetch, no XHR. The note under the box says so and links to the notice.
- **The only personal data in the repo is our own contact address**, which is on the site on purpose.

## 4. Where personal data could leak, and the guards

- `proof/state.json` holds raw fetched text, and job-feed text can contain third-party addresses
  (`recruiting@...` in a posting). It is **gitignored and never published**. `proof/runs.jsonl` and
  `proof/events.jsonl`, which are published, hold counts, hashes and short public lines only.
- The publisher commits the whole working tree. Anything gitignored stays out, which is why the state file is
  in `.gitignore` rather than merely unused.

## 5. Rights, as a working path

Ask by email with "privacy" in the subject. Answer within one month (GDPR art 12(3)). For a subject access
request the search is: one mailbox, one watcher config directory. Erasure is deleting the thread and the config.
This is small enough to do by hand and to test by hand.

## 6. Transfers outside the EU

The site is hosted on GitHub Pages, so serving a page necessarily involves US infrastructure. GitHub states
that it logs IP addresses and similar data to run and secure the service, and describes its own transfer
safeguards in its privacy statement. We do not receive those logs.

## 7. Known gaps

- No signed data processing agreement with the host; standard terms only. Acceptable at this size, revisit if
  a client's own compliance team asks.
- The contact address is a personal Gmail rather than a domain address. Not a GDPR issue, but it reads as one
  to a procurement reviewer.
- ~~No privacy notice on the parked prototype pages (`lab*.html`, `proto*.html`).~~ Resolved 2026-12-20: the
  nine parked pages and their unused svgs are deleted from the repo, so the only pages served are the six with
  a notice or a rail.
- A client's own data (their filters, their page list) is not encrypted at rest beyond the host's disk. Worth
  a line to clients if the first real engagement involves anything sensitive.
