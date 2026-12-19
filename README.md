# Quiet Watch

A separate shop window for the automation and auditing work. Deliberately not on the desk site: a
research journal whose latest fund is down 99% is a bad place to sell a service, and the two things
should be judged on their own merits.

## Files

- `index.html`, `uses.html`, `proof.html` the shop: three static pages sharing `assets/site.css`.
- Treatment: a newspaper in the desk's own palette, with the ledger green (#24564a) as its one accent.
  Warm paper #f8f2e4, cell #eee4cf, rules #d6c9ad, ink #14110f. Playfair Display and EB Garamond,
  self-hosted woff2 (SIL OFL, copied from the desk site, licences in fonts/). Monospace for labels,
  prices and figures. No sans body, no font CDN.
- Furniture: nameplate, one dateline, a lead column with a side column, a figures band, a ticker strip,
  ruled rows, one pull quote, a folio in the footer. Two-column prose above 1000px.
- `feedwatch/` (one level up in `40-products/`) the actual product being sold, tested against live feeds.

## What it says, and why

- One sentence: one small job that watches something and speaks only when it matters.
- Two prices, both fixed: $199 setup + $25 a month, or $99 for an audit of automation you already run.
- The free week comes before any money, because nobody believes an alert tool from a description.
- The limits are stated on the page: browser-rendered pages are out, and that is said before the job
  rather than after.

## To put it online

1. New GitHub repo, e.g. `quietwatch`, with this folder as its root.
2. Settings, Pages, deploy from branch `main`, folder `/ (root)`. Live in a minute at
   `https://<user>.github.io/quietwatch/`.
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
