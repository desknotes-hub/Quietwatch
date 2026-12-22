# To be built

Decided as worth doing, not yet done. Design detail is in `NOTES.md`; the section numbers are given so this
file can stay short and the reasoning stays next to the measurements.

## 1. Price watching at CSV scale (raised 2026-12-22)

**The brief.** A retail client hands us a CSV of their products and a list of competitor sites; we find each
product on each site, track the price, and present it as a grid: product by target, current price, last move,
and a flag when it changed. Optionally thresholds ("tell me under £20"), flowing through the existing quiet
hours and event rules. Jonas: "this could be a good seller for the product".

**Where the thinking is.** `NOTES.md` §37 (the idea, what is missing today, the ceiling) and §38 (what the six
Bramble target sites actually expose, measured). §39 covers comparison sites as a data source.

**What v1 looks like.** Optional `price` pattern per watch; one row per sweep into `prices(source_id, at,
value)`; current figure and delta on the watch card; a `Price` change event built from the number; a per-client
price grid page; the same engine, sweep and rules, no new service.

**Discovery, per target, cheapest first.** Platform product feed (Shopify `/products.json`) -> sitemap index
-> the site's own search template through the reader. Matching is local and scored, not a search per product.
Every automatic match is confirmed once by the client; unmatched rows are recorded as not found and retried
weekly, never guessed. Variants come from the feed where it exists, otherwise from the CSV's size/pack against
the variant title.

**Scale ladder (estimated).** ~50-100 pairs: current engine as is. ~100-2,000: batch queue, per-host
concurrency and spacing, interval per host, a budget for JS-rendered targets (free reader is 20 req/min for
the whole workload). 2,000+: paid unblocking, normalisation (VAT, member prices, currency), charge per pair.

**Open decisions.** Whether v1 includes threshold alerts; whether to charge per pair or per client; how much of
the "confirm each match" step is self-service in the platform.

**Do not treat comparison sites as the source.** Measured 2026-12-22: PriceRunner product pages and sitemaps
answer 200 but price data is not in the HTML and its search and price-history routes are disallowed in
robots.txt; PriceSpy, Kelkoo and idealo answer 403 to a plain fetch; Google and Bing Shopping return pages
with no prices in the HTML. The primary retailer sites are both more accessible and the real source. A
comparison site would be a commercial feed question, not a scraping one.

**Google Shopping: not a source (measured 2026-12-22).** Google returns a JavaScript shell to a plain fetch
(no price anywhere in the HTML), 403 to the free reader, and disallows /search in robots.txt. The Content API
for Shopping only serves a merchant's own account. A paid SERP API is the only workable route and bills per
search. Big UK retailers measured the same day: Argos and Currys 403; John Lewis, Screwfix and B&Q publish
sitemaps. Details in NOTES.md §40.
