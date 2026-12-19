# Quiet Watch

A separate shop window for the automation and auditing work. Deliberately not on the desk site: a
research journal whose latest fund is down 99% is a bad place to sell a service, and the two things
should be judged on their own merits.

## Files

- `index.html`, `uses.html`, `proof.html` the shop: three static pages sharing `assets/site.css`.
- Colours: quiet rouge. Muted oxblood (#8a2f34) on warm paper (#faf7f2), serif headings, hairline rules.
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
