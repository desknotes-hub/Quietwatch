# To be built

Decided as worth doing, not yet done. Design detail is in `NOTES.md`; the section numbers are given so this
file can stay short and the reasoning stays next to the measurements.

## 0. Open defects and risks (kept current; newest first)

- [ ] **2027-01-02 · Nothing has a retention policy except snapshots (open, low urgency).** Events (411),
      prices (150, only written on change) and matches (678) grow forever, and snapshot pruning is tied to the
      event list. At today's rate that is years of room on a 3 MB database. **Fixed** would mean: a stated
      horizon ("keep two years of events, all price changes") and a `prune` step in the hourly job, so the
      answer is a policy rather than "it is small for now".
- [ ] **2027-01-02 · The sweeper has no lock-free way to be fast enough past ~500 watches (open, by design).** One
      full run is 125 s for 108 watches and cron gives it 600 s, so the ceiling arrives at about 500 watches;
      past that runs are skipped by the new lock rather than overlapping, which is safe but means watches start
      going stale. **Fixed** would mean: splitting the sweep by host or client across the ten-minute slot, or
      raising cron's cadence, once the count justifies it.
Anything found while walking the site that was not fixed in the same pass goes here, with the date and what
"fixed" would mean. It is the first section on purpose: a defect that lives only in a conversation is a
defect that gets shipped again.

- [x] **2027-01-02 · A 429 the curl retry could not get past left twelve watches recorded as "HTTP 429" for hours (fixed the same day).**
      perrywood.co.uk and marshallsgarden started answering 429 to HTTP/1.1 *and* to `curl --http2`, which was
      the only retry, so the watch was recorded as an http error and never tried another route: the audit
      counted 22 unreadable watches. A 429 that survives curl is now `rate_limited`, treated as a wall, and the
      real browser takes the page and switches the watch to `render` for good. Errors 22 -> 0. NOTES §127.
- [x] **2027-01-02 · Discovery read sixty products per brand and called the rest "not found" (fixed the same day).**
      Brand-browse read one page per brand; offspring's `?page=2` lists a different sixty. It now follows up to
      six pages and 240 products per brand, an HTML anchor's own text is the candidate label, and the strict
      matching rule gates the candidate list instead of judging it afterwards. Three watches added on the demo
      client (Run Star Hike, Air Force 1 '07, Cloudmonster), each price read from the page. NOTES §122.
- [x] **2027-01-02 · offspring's brooks and clarks brand pages listed no product names (fixed the same day).**
      Both pages render their cards as a JSON blob on the card element and put only a picture inside the
      anchor, so the link text was empty and the brand was skipped. The cards are read now
      (`brand_cards`), name and price together, and eight Dr Martens products that had been unnamed junk
      became usable candidates. Brooks and Clarks turn out to be stocked by nobody on that page: the page
      itself says it has no products, and the run now says so instead of claiming a discovery pass.
      NOTES §123.
- [ ] **2027-01-02 · offspring's Dr Martens brand page lists eight products, all mules (open, shop-side).**
      The 1460 and the Jadon Boot the client watches are not on it, so those two products have no watch on any
      site. Nothing to fix in our reader: **fixed** means a different vendor carries them, or offspring's own
      search/sitemap route is read instead of the brand page.
- [ ] **2027-01-02 · Six of the demo client's products have no watch on any site (open).** Nike Dunk Low Retro
      White Black, New Balance Fresh Foam 1080v13, Dr Martens Jadon Boot, ASICS Gel-Nimbus 26, Salomon
      Speedcross 6, Brooks Ghost 16 are on none of the shops' pages that discovery can read. **Fixed** would
      mean: a second vendor with a readable catalogue (jdsports or size?) covering those six, which is the
      "more vendors" item, not a matching change.
- [x] **2027-01-02 · Sub-1% price "moves" and kroner-converted prices (fixed the same day).** A shop quoting
      kroner was converted through a daily rate, so the same price landed 0.2% away and read as a move; and
      the shop's UK price is a different number from its kroner one (Vans Old Skool: £51 UK against 535 DKK =
      £59.61). Under 1% is now trivial everywhere (`brieftext.SUB_PCT`, `app.MOVED_PCT`) and no delta is printed
      beside the price; foreign-currency watches are re-asked with Shopify's `?country=GB` and keep the UK URL.
      NOTES §120.
- [x] **2027-01-02 · A watch with no keep rule sent the related-product carousel and the shop's counters (fixed the same day).**
      "CLOUD, getAggregateRating, 4ms" and 36 carousel lines arrived as sent changes. The sweeper now drops
      furniture from the diff too, and with no keep rule only tagged lines (price, availability, date,
      deadline, launch, move) are sent; the rest are held and visible in the feed. NOTES §121.
- [x] **2027-01-02 · endclothing through the reader yields 26 text lines, so its watch sees banners only (fixed the same day).**
      The box is 429-blocked by endclothing, so its 17 watches read through r.jina.ai, whose HTML keeps the
      price data but only a screenful of text. A reader page whose HTML gives fewer than 40 lines now also
      asks for the markdown and uses its lines when they say more, keeping the HTML as the page for the
      structured price. The 17 watches were cleared and re-read: 1115-1396 lines each, prices correct.
      NOTES §124.
- [ ] **2027-01-02 · A shop that ignores `?country=GB` still converts (open, low risk).** Only Shopify markets
      are known to honour it. A shop that prices by IP only would keep its foreign currency and be converted,
      which is honest but may differ from the UK shelf price. **Fixed** would mean: detect a currency that
      ignores the parameter and say so on the watch, rather than silently converting.
- [x] **2027-01-02 · The changes page was raw diff lines, and the shop's own buttons were "changes" (fixed the same day).**
      A card opened with `added[:4]` ("Store Locator My Account @OffspringHQ / Currency" on twelve offspring
      watches), and the empty keep rule queued that furniture to go out after quiet hours. Now: the card leads
      with the brief's own sentence, the page's lines sit in a closed `<details>`, site chrome is detected from
      the other watches on the same host, a furniture vocabulary covers what appears once, and 155 all-furniture
      events were deleted. NOTES §119.
- [x] **2027-01-02 · The changes page still lists 40 watch chips above the feed on a phone (fixed the same day).**
      With 47 watches the filter row was most of the first screen. The row is now one chip per product (a
      product on three shops filters all three through `?product=`), and the individual watches sit behind one
      closed "50 single watches" picker. `?product=` is filtered by `client_id` server-side like every other
      query. NOTES §125.
- [x] **2027-01-02 · /sources scrolled 50px sideways on a phone (fixed the same day).** A watch card measured
      425px inside a 390px main, because one unbreakable child (a long keep rule or a sized input) widened the
      document. The phone block now clips the card, caps its inputs at 100% and wraps the long rules. Measured
      at 390px: zero overflow on /sources and /events. NOTES §125.
- [x] **2027-01-01 · Kroner and pounds flipping on one watch (fixed the same day).** Not a currency guess:
      the sweeper kept the fetched page in a module global shared by its eight worker threads, so a reader
      watch (which has no raw HTML of its own) booked whatever page another thread had just fetched - £98 was
      JD Sports' Ultraboost, kr 535 was tower-london's Vans. `LAST_PAGE` is per-thread now, the reader hands
      back the page's own HTML so the structured price reader works on it, and the site shows pounds only
      (grid, /prices, /brief, movers, brief sentences). The 82 contaminated readings were deleted and the
      twelve watches re-read. NOTES §118.
- [ ] **2027-01-01 · A clearance price on the last two sizes is still only flagged, not understood (open).**
      endclothing's Gazelle Indoor reads €33 because sizes 3 and 3.5 are all that is left; the grid used to
      print it as the row's Lowest ("336% spread"). It is now muted and marked "? check this" and left out of
      Lowest/Spread. **Fixed** would mean: when the page's own variant data shows only one or two sizes in
      stock, say so in the label and treat it as a clearance price rather than the shop's price. NOTES §118.
- [ ] **2027-01-01 · The same shop serves a different locale to the reader's browser (open).**
      endclothing's `/en-eu/products/...` URL comes back as `/en-us/...` with USD 39 where the EU page said
      EUR 33. The reading is converted to pounds, so nothing looks broken, but the number can move when the
      reader's browser picks another locale. **Fixed** would mean: pin the locale on the URL (or detect the
      redirect and re-ask) so a watch reads the same shop's same prices every time. NOTES §118.
- [ ] **2027-01-01 · One page reads in two currencies, and picks a different offer on each sweep (open).**
      `adidas-gazelle-indoo-offspring-co-uk` alternates kr 629.00 and £95.00; `adidas-stan-smith-offspring-co-uk`
      alternates £90 / £98 / £165. The page's structured data carries several offers and `currency_of()` is a
      page-wide guess, not a property of the offer that was read. **Fixed** would mean: take the currency from
      the same offer block as the price, and when a page's offers disagree about price by more than a rounding,
      prefer the one whose offer is in stock and whose size matches the watch - the first real job for the
      context-aware reader. The movers list no longer shows the damage (it converts and skips flagged
      readings), but the grid cell still flips between pounds and kroner. NOTES §117.
- [x] **2027-01-01 · The biggest-moves list compared kroner with pounds (fixed the same day).** `grid_movers`
      ignored `currency`, which is how "-84.9%, £629.00 to £95.00" appeared. Fixed by converting both ends to
      pounds and skipping readings flagged `check this`. NOTES §117.

- [ ] **2027-01-01 · The per-host read allowance is a guess, and a rate-limited shop looks broken in the UI (open).**
      perrywood.co.uk and marshallsgarden.com answer 429 to a burst and refill over time; the demo was blind on
      them for a day. Now: 8 reads per host per run, a 45-minute host backoff after the first 429, rotation by
      last attempt, and a 240-minute interval on those watches. **Fixed** would mean: measure the allowance
      (raise the cap until 429s return, per host), let the cap follow that measurement, and put a line on the
      client's page - "this shop is asking us to slow down, next read at HH:MM" - instead of twenty watches
      reading "cannot be read (http)". NOTES §116.
- [x] **2027-01-01 · Every sweep log line was written twice (fixed the same day).** `log()` printed and also
      appended to the file cron redirects stdout into, which read like two sweeps running concurrently. Fixed by
      comparing dev/inode of stdout and the log file. NOTES §116.
- [x] **2027-01-01 · The sweep read the same eight watches on a host every run (fixed the same day).** The due
      list was ordered by slug, so with a per-host cap the alphabetically late watches would never be read. Now
      ordered by last attempt.

- [ ] **2026-12-30 · The brand-browse route reads one page per brand, so a shop with a long catalogue still shows as "not found" (open).**
      offspring is now 12 watches out of 30 products; 15 products read "not found" because the brand page
      lists about 60 products and the route takes the first page only. **Fixed** would mean: follow the brand
      page's own pagination (offspring: `?page=2`, and the same for the other hosts once proved) up to a cap,
      with the same gap and cache, and a per-brand count in the log so a short read is visible. NOTES §115.
- [x] **2026-12-30 · A clearance price on two tiny sizes is read as if it were the product's price (fixed 2027-01-02).**
      Half of it, anyway: the reading is still the page's figure, but a page that says the product cannot be
      bought is now read as such (`tagging.availability`) and the reading says so, which keeps it out of
      Lowest, Spread and "moved" while leaving it in the history. What is still open is the *clearance* half:
      reading "one or two sizes left" out of a page that prices sizes apart. NOTES §126.
- [ ] **2027-01-02 · office.co.uk is the fifth vendor; the rest of RIVALS still does not answer (open).**
      schuh, size, footasylum, sportsdirect, thehipstore and mandmdirect were probed with the same recipe
      (brand page or search through the reader, then a product page for a structured price) and none gave a
      named, priced catalogue. **Fixed** would mean: a route for one of them (a sitemap + JSON-LD, or the
      render path for the ones that answer 200 with an empty document), which is what would cover the products
      still without a watch anywhere.
- [ ] **2026-12-30 · A clearance price on two tiny sizes is read as if it were the product's price (open).**
      Jonas explained the Adidas Gazelle Indoor at €33 on endclothing: it only comes in sizes 3 and 3.5, so the
      shop is clearing the rest of the stock. The reading is correct and the grid then shows a 244% spread
      against jdsports' £95, which is not a comparison a buyer would make. **Fixed** would mean: when the page's
      own size list shows one or two sizes left, say so in the reading ("clearance, 2 sizes left") and leave
      that cell out of Lowest/Spread until the sizes are gone. This is the first concrete case for the
      context-aware reader Jonas asked for, and it is why that work matters.
      **2027-01-02: still open, and the case has moved on.** That Gazelle page is now out of stock in every
      size (1381 lines, thirteen "Out of stock" markers, no purchasable size), and the structured data still
      publishes £29, so the watch records £29 as a price today. It is no longer *compared* with anything: the
      reading carries "check this: 2 other shops read between £95.00 and £120.00", the grid cell is muted, the
      percentage is a dash and it is kept out of Lowest/Spread (`_price_suspect`). `tagging.size_prices` reads
      an `<option>` size list (tower-london) and returns nothing for endclothing, whose variants are Shopify
      JSON, so "2 sizes left" is not something we can say yet. **Fixed** now means: read the page's own
      availability (structured `availability`, or a size list with nothing purchasable) and record the reading
      as "out of stock, not buyable" - kept in the history, excluded from Lowest/Spread and from "moved", and
      sent as an availability change rather than sitting there as a price.

- [ ] **2026-12-29 · Discovery has no route for a shop whose search is script-only and whose sitemap uses machine ids (open).** offspring.co.uk is readable (structured £ price on every product page) but invisible to `tools/discover.py`: `/view/search?q=` returns results by script, and sitemap URLs are `/view/product/offspring_catalog/5,20/3864552877`. Its brand pages are server-rendered with product links, so the New Balance products were matched by hand off `/view/brand/new+balance` (title + structured price per page). **Fixed** would mean a third route in discover.py: brand page -> product links -> read each title and price -> match, with a cap and a gap so a brand with 300 products is not a 300-fetch run. Also: size.co.uk is in the RIVALS list but 403s on product pages, so it needs the render path or should come out of the list. NOTES §113.

- [ ] **2026-12-29 · The hourly watcher commits the whole working tree, so hand edits get an "(auto)" message (open).** `platform/brieftext.py` and the `app.py`/`build_digests.py` wiring landed in commit 95b10a0 "watch: 6 pages, 7174 checks, 2656 kept (auto)" because the sweep does `git add -A` and ran while the edits were uncommitted. The code is right; the history is not, and `git log -- brieftext.py` now points at a commit about a web sweep. **Fixed** would mean: the sweep stages only the files it writes (`index.html`, `proof.html`, `watch.html`, `uses.html`, `proof/`), or refuses to run with unrelated modifications present (log a WARN instead). NOTED, not fixed.
- [x] **2026-12-29 · A 1-krona flip on the Tower-London watches is sent as a price change (fixed the same
      day).** Puma Suede Classic read 629,00 kr then 628,00 kr and Dr Martens 1460 read 1.329,00 kr then
      1.330,00 kr; each landed in Worth reading as a move. Jonas: "plus minus 1 kroner is likely just an
      artifact". **Fixed:** one rule in `platform/brieftext.py` (`one_unit_apart`, `drop_noise`,
      `trivial_move`) used by the sweeper (such a pair never becomes an event; the reading is still
      recorded) and by both brief renderers (older events of that shape are skipped and counted in one
      line). A cheap product moving 15 -> 13 is still a change. NOTES §112.
- [x] **2026-12-29 · A reading that took "the lowest of 2 prices" produced a 760% move, kr 1.33 on a Samba and a 40,265% spread (fixed the same day, one case open).**
      The lowest of several prices was read as if it were the product's own. **Fixed:** a value whose
      hundredfold partner is also in the product data is dropped (shops that publish units and cents
      were read as two prices); a multi-price read is flagged `check this` so the prices page dashes the
      change and the brief does not call it a move; a tenfold disagreement between the page's own
      figures records nothing. NOTES §114. **Still open:** the Adidas Gazelle Indoor on endclothing reads
      €33 while the same page's text shows €110, so its spread against jdsports (£95) reads 244%. Fixed
      would mean preferring the figure the page shows in its own body text for the product over a JSON
      block that may belong to a related product.

- [x] **2026-12-29 · The prices page was a dump, the brief was a wall of the same sentence, the grid was mostly empty (fixed the same day).** `/prices` listed watch slugs with an unformatted "before"; `/brief` printed `matched the keep rule: .` fifteen times because removal-only events have no `added` line and the `why` string stood in for one; `/grid` had 25 priced cells out of 108 and no numbers about itself. **Fixed:** prices grouped by shop with a stats strip, product names, formatted previous figures, sparklines, a "check" flag and a dash where the previous reading is not trustworthy; brief groups identical changes ("gone: Tiptree Christmas Dining and 3 more lines left the page — 13 pages on perrywood.co.uk") and never uses `why` when there is a line; grid gains a four-number strip, Lowest / Spread columns (in pounds) and a per-shop footer of priced and moved counts. NOTES §110. Also fixed two time bombs in the suite found doing this: it depended on the live fx table (1,328 DKK = 148.74) and on a fixture dated 22 Dec inside a 168h window.
- [x] **2026-12-28 · The marketing pages had a look, not a test (closed the same day).** Four faults the page
      itself could not report: the homepage had no `<h1>`; the front page printed our own escaped JSON
      (`"description": "<div>…\u00c2\u00a0…`) as "the last thing the watcher caught", because the newest kept
      line came from a JSON feed; the meta description still quoted the retired dollar card ("Setup 199, then
      25 a month") while the body said £149 / £19, and a description is what a search result shows; and
      `proofstats.py` said "1 hours logged". **Fixed:** `tools/site_check.py` (static checks plus an optional
      nine-width browser pass under the render venv), `hub_live.caught()` picking the newest *readable* line and
      shortening it, the `<h1>`, the description, and the plural. The price check was proved by putting the old
      card back and watching it fail. NOTES §103.
- [x] **2026-12-28 · An alert threshold had no currency, so a kroner alert compared pounds (fixed the same
      day).** Found while closing the currency work (NOTES §97 left it open, and it was never written into this
      file, which is why it is recorded here now): a client typing 1,000 while looking at a kroner page meant
      1,000 kroner, about £112, and the sweeper compared it with pounds, so it could never fire. **Fixed:**
      `sources.alert_currency` (the one live threshold backfilled to GBP, which is what it was set in), a
      currency picker on `/price` with a refused typo, comparisons made in the alert's own currency from the
      internal pound value, and the message in that currency ("Now kr 1,328.00, at or over your alert of
      kr 1,000.00"). Six suite checks, both runs green. NOTES §100.

- [x] **2026-12-27 · Testing pass: seven defects found, all fixed the same day (NOTES §88).** A tab paste
      broke on names containing commas; the CSV export could run `=`-cells as spreadsheet formulas and
      dropped unlinked products; a rival page could put a `javascript:` link on screen; `NaN`/`inf`
      alerts and impossible bands were accepted; a member could edit the product list; the new grid
      controls had no CSS. Each now has a check in the suite.

- [x] **2026-12-27 · Minor: a member's refused suggestion action answers 400, not 403 (fixed 2026-12-28).**
      **Fixed:** the role check in `/grid/match` now runs before the row lookup and answers 403 for a non-owner
      with the same sentence `/grid/import` uses; suite check added (a member gets 403 and "owner"), and the
      owner's cross-client case still 404s. NOTES §102.
- [x] **2026-12-27 · Minor: a member's refused suggestion action answers 400, not 403.** Closed 2026-12-28
      by the entry above (role check first in `/grid/match`, 403, suite check). Kept only so the numbering
      stays readable.

- [x] **2026-12-27 · Accepting a suggestion could hang the request (fixed the same day).** The watch id
      was `f"{product}-{site}"[:40]` and the dedupe loop appended `-2` then truncated it away, so for two
      products whose names share a long prefix (John Innes No.2 / No.3 on Marshalls) it spun forever and
      accepted nothing. **Fixed:** the base is sized to leave room for the number, the loop has a guard,
      and the suite checks that two near-identical names produce two watches with distinct ids. Found by
      coverage work, not by the suite: no test had two products with the same 40-character slug.

- [x] **2026-12-28 · A 304 could end the whole sweep (fixed the same day).** `read_source` measured the
      length of the `None` a 304 returns, and the `record_failure` it then called did not exist, so any page
      honouring `If-None-Match` crashed the run for every client. **Fixed:** the None is returned as "no
      change", and `record_failure` exists: per-watch record, backoff that grows with the failure count and
      pauses only for walls and dead pages. NOTES §93, two suite checks (304 stub, raising stub).

- [x] **2026-12-27 · `database is locked` when two discovery runs overlap (fixed the same day).** The
      write transaction stayed open across the per-product URL checks, so the second run died after the 5 s
      default busy timeout. **Fixed:** commit per product, 60 s busy timeout in discovery, 30 s in the
      platform and sweeper; two concurrent runs now both finish. NOTES §89.

- [x] **2026-12-28 · Walked back: the £1,328 Dr Martens was 1,328 **kroner**, our bug, not the shop's.**
      Tower London quotes in DKK (`"priceCurrency":"DKK"`, 45 places) and 1,328 DKK is about £149, the price
      every other shop charges. Fixed as NOTES §97: `prices.currency`, `platform/fx.py` daily rates,
      currency-aware labels, comparisons and alert thresholds in pounds, and `currency`/`price_gbp` in the CSV.
      END is in euros too. The entry below is kept only to record how it was first diagnosed and why that was
      wrong.

- [x] **2026-12-27 · A price the shop publishes wrongly, with only one source (partly fixed the same
      day).** Tower London's £1,328 Dr Martens was flagged only when the same product had two or more other
      readings (NOTES §89). Shipped in NOTES §92: `tagging.visible_mismatch()` compares the reading against
      the page's own visible text and, when the page repeats a figure and it is not ours, stores the reading
      with "(check this: the page itself shows £x, not this figure)" and suppresses the alert. Measured on
      14 real product pages: 0 false flags.
      **Still open, and smaller than it looked:** the check cannot see a JS-rendered price at all, so the
      Tower London page (visible text has no product amount) goes in unmarked. Checked further on 2026-12-28:
      that page's own script data says `"price":132800` in 45 places, consistently, so there is no second
      representation on the page to disagree with - the £1,328 is simply what the shop publishes. Detecting it
      needs a rival shop (the cross-shop flag, which needs two) or someone who knows the product. Fixed means
      reading the rendered add-to-basket element on the watches whose page renders its price after load, which
      widens the check to more pages but cannot settle this one.
      **Closed 2026-12-28, first half (NOTES §99), and the premise was wrong.** The Tower London price is not
      rendered: the page the sweeper already fetches shows "1.328,00 kr" four times, and our money reader only
      understood `£` in front of the number with a `.` decimal. Rendering the page in Chromium (677 KB) and
      diffing against the plain fetch (594 KB) showed no price added by JavaScript. `_money_number()` now reads
      both conventions, so `visible_mismatch()` works on continental pages too: live, it answers "the page
      itself shows kr 1,328.00" where it used to answer nothing for every value.
      **Still open, small and unproven:** a page whose price genuinely arrives only after JavaScript *and*
      publishes no structured data at all. No live watch of ours is such a page (every price watch we have
      carries JSON-LD or a meta price), so the add-to-basket reader stays unbuilt: a browser launch per watch
      to cover a case we cannot point at yet. **Fixed means** one real page of that kind, kept as a fixture.

- [x] **2026-12-27 · A promotional price is stored like any other price (fixed the same day).** Found
      during coverage work: five Westland lines at Perrywood read £6.99, and the page's JSON-LD says why
      (`priceValidUntil` the next day). Shipped as NOTES §91: `prices.until` holds the date,
      `tagging.promo_until()` reads it, the line and the grid cell say "promo until 28 Dec", the CSV has a
      `promo_until` column, and a reading that loses its date says "(the promotion has ended)" so a jump to
      full price is not read as a rival's choice. Live on six Perrywood lines the same evening.
      **The history page half is done 2026-12-28 (NOTES §102):** the sparkline shades the stretch each promotional
      reading was in force, the table has a "Promo until" column (only when the page has ever quoted one), and
      the aria-label says what the shading means.

- [x] **2026-12-27 · At 500+ products, one thing left will bite before the grid does.** Closed 2026-12-28.
      NOTES §86. (a) **fixed 2026-12-28, NOTES §95:** matching was 57.7 s for 500 products x one
      10,862-candidate catalogue; tokens are now cached and a title sharing no word with the product is
      skipped before it is scored, measured 87.5 s -> 2.4 s (37x) in `tools/bench_match.py` with the same
      products placed. (b) Politeness is serial only: the sweeper already waits 5 s
      between two reads on the same host (`HOST_SPACING_S`), which holds for one pass, but it serialises the
      whole run, so 2,000 watches on a 60-minute interval is a single-threaded walk of an hour rather than
      33 fetches a minute. **Fixed means** (a) a token prefilter in `matching.best` with the same
      results, and (b) a small worker pool with the per-host spacing enforced across workers (not one
      thread per watch), plus the interval suggestion in the UI scaled to how many watches that host has.
      **Both done 2026-12-28:** (a) NOTES §95 (37x, same answers); (b) NOTES §96 for the worker pool and
      NOTES §101 for the interval hint, which now states the real per-host pace and says when the 5-second
      floor, not the interval, is what decides.

- [x] **2026-12-27 · Discovery can suggest a URL that no longer exists (fixed the same day).** Squires
      Garden Centres' sitemap still lists `plant_finder/<plant>/` pages, but they 301 to the homepage.
      **Fixed:** `discover.verify_url` fetches each suggested URL before it is offered: 200 at its own
      path is ok; 404/410 or a redirect that lands elsewhere is gone and the alternatives are tried in
      order; a rate limit or timeout is "unknown" and the suggestion is kept. Squires now records 5
      gone pages as not found and offers none; Perrywood's 8 still verify.

- [x] **2026-12-27 · Tenant isolation audit (done) and its guard.** Every client-facing query must remember
      `client_id`, and nothing in the code stops a new route from forgetting. Audited: `view_event`,
      `view_dashboard`, `view_brief`, `view_events`, `view_digest`, `view_search`, `view_numbers`,
      `view_sources`, `view_requests`, `view_docs`, `/events.csv`, the token feed and every `/watch/*` and
      `/rule` POST filter on `client_id` server-side. Nine checks now walk the id-taking and day-taking routes
      as the wrong client (`/digest?day=`, `/search`, `/brief`, `/`, `/numbers`, `/events`, `/events.csv`,
      `/watch/pause`, `/rule`) and one asserts a foreign watch is refused with 404. 164 checks in total.
- [x] **2026-12-27 · The guard for the guard (done).** The suite now reads the dispatcher's own source, lists
      every route it compares against, and fails unless each one is classified as public / operator / owner /
      client and every client route has an isolation case. Proved by adding a throwaway route: the suite failed
      naming it, and passed again once removed. Three routes were missing a case when it first ran
      (`/sources`, `/requests`, `/docs`), which is exactly the drift it exists to catch.
- [x] **2026-12-27 · Dobbies navigation text went out as news (fixed the same day).** Events
      90 and 103 on Bramble are `sent` with the raw reader boilerplate ("Skip to main content", "Search",
      "My FavouritesCart items", "Promotion b..."), and 79 is sent with no added lines at all. They predate
      the reader/normaliser work. Fix = either extend `dobbies-offers`'s drop rule to the nav words or add a
      boilerplate filter in `fetch()` (`skip to main content`, `basket`, `my favourites`), and decide whether
      a change with zero added lines should ever be sent. What "fixed" means: no sent event on that watch has
      nav boilerplate in `added`, and the two old rows carry a correction note like the wall rows now do.
      **Fixed:** `_boilerplate()` in `tools/sweep_clients.py` drops a line whose whole content is a
      navigation label (search, menu, skip to main content, my favourites, basket, accept cookies, ...) or
      the Dobbies "My FavouritesCart items" glue, in all three normalisers, before the diff. Events 90 and
      103 carry the correction note. Event 79 (sent with only removals) is left as it is on purpose: a
      section that came off the page is a change, and the card shows what disappeared. Check added for the
      filter.
- [x] **2026-12-27 · The demo account is full of our own history (done: a clean account).** Dobbies bot walls ("Just a moment...")
      still sit in the newest changes, badged SENT, captured before the wall check existed; older rows also
      lost their apostrophes to the entity bug fixed in NOTES §49. Fix = a clean demo account seeded from real
      pages, and keep the messy history on a separate account for internal testing. Deleting it from the demo
      is not the fix: the record would lie.
      **Done 2026-12-27 (narrow):** the four wall events (74, 99, 102, 104) carry a correction note, and the
      two that were recorded `sent` (99, 104) are now `held` with the note saying they were originally sent;
      the garbled row 108 says what happened to it and points at the readable re-read (111).
      **Done the same day:** `platform/demo_clean.py` seeds a second retail account, `kent-garden-demo`
      ("Kent Garden Centre (demo)"), with the same five competitor watches, the same retail story, nine
      events / four requests / three notes, all `demo = 1` so a re-run replaces only its own rows. It has
      its own owner (`kent-demo`) and member (`kent-demo-buyer`), and it is never used for testing: its
      watches are real and the sweeper fills it with genuine changes over time. Bramble was renamed
      "Bramble Garden Centre (internal test)" so nobody shows it by mistake. Logins are in
      ~/.config/goose/quietwatch-platform.txt. Also fixed while seeding: `demo_retail.real_lines` returned
      `[]` on a fetch error where the caller unpacks two values, which crashed the whole seed.
- [x] **2026-12-27 · Admin test rows are visible to the client (done).** `requests.visible_to_client`:
      a request raised by the operator while looking as a client is stored with 0 and is filtered out of the
      client's Requests page, the dashboard count, `/search` and `/numbers`; the operator sees it in the All
      clients queue marked "internal, hidden from client" and it is left out of `/admin/today`'s classify
      list. The two live Bramble rows ("Test 123 :)", "Test from admin while looking as the client") were
      flagged by `asked_by`, not deleted, so the record stays. What is not done is the second half of the
      fix as written: a rule that new demo/test data goes on the demo account only. That is a habit, not
      something the code can enforce; it is recorded here so the next session does not remake the row.
- [x] **2026-12-27 · Two brief pages (decided: stay separate, cross-linked both ways).** `/brief` is live and
      can differ from what was sent; `/digest?day=` is the dated record of the 07:30 text. Merging them would
      put a live view and an immutable one on the same page and make "what we said that morning" unfalsifiable,
      which is the one thing the archive is for. So they stay two pages: `/brief` links the newest written brief
      ("read that one"), every archive day links back to `/brief` and says which is which, and `/digest` now
      also carries the share form (NOTES §63). Nothing left open here.
- [x] **2026-12-27 · The first half of the setup wizard (done).** `/admin/client/new` creates the client, its
      owner account, a feed token and the rate, and shows the passphrase once on the client's own page, which is
      where the watches and the note are added. Nothing is sent by email. A client POSTing it gets 403.
- [x] **2026-12-27 · The rest of the setup wizard (done).** The create page optionally takes the first watch
      (id, address, keep rule, drop rule, interval), validated by one shared `watch_problems()` so the wizard and
      the client page cannot drift apart; a bad address or pattern refuses the whole thing, so no half-made
      client is left behind. The result is a "hand this over" sheet with the sign-in address, account,
      passphrase, feed URL with token, quiet hours and the first watch.
- [x] **2026-12-27 · The last mile of onboarding (done).** Every watch row on the client page has a "sweep
      now" button. It runs the real sweeper for that one watch, not a probe, so the answer is the one the cron
      will give: first read and baseline, changed, nothing changed, or could not read it, plus the first six
      lines it read. A client is now known working before the handover sheet is copied.
- [x] **2026-12-27 · Onboarding says nothing about the Discord side (done).** `notify.send` on client create
      and on a watch going from working to unreadable; see item 9. Four checks, offline in the suite.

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

**Shipped 2026-12-27 (see NOTES §82-83).** Per-pair price history with a sparkline and the source line of
each reading, CSV export, movement colours; per-pair threshold alerts (`alert_below`/`alert_above`) that fire
on a crossing and obey quiet hours; a "biggest moves, last 7 days" strip above the grid; weekly discovery on
cron; the sitemap window raised to 20,000 URLs (10,862 Thompson-Morgan candidates now, measured); variant
choice from the product name's size token (40L gets the 40L price, not "from the lowest"), with the variant's
name in the stored line. Also shipped 2026-12-27: the site's own search as a third discovery route (NOTES §85), built and
unit-tested, with two live sites measured as not responsive to it yet (Crocus 403s its search, British
Garden Centres yields no product links), so it is the next vendor's route rather than a win on these.

Left: the paid per-pair tier.

**Measured at 500 products x 4 sites (2026-12-27, NOTES §86).** `/grid` was 2,259 ms, 4,003 queries and
57 MB before the fix and is 144 ms, 14 queries and 79 KB after: one windowed query for readings, paginated
grid (60 products), one datalist instead of a 500-option select per row. Matching 500 products against a
10,862-candidate catalogue is 57.7 s, which is fine weekly; a token index would be needed at ten sites or
thousands of products. `tools/bench_grid.py` re-measures any of this in seconds.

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

**First slice shipped 2026-12-27 (not the CSV scale).** A watch can now track a price: an optional
`price_rule` regex on the watch card (group 1 is the number, set/cleared by the client), one row per
*movement* into `prices(client_id, source_id, at, value, line)` written by the sweeper, and a `/prices`
page (new nav entry) showing each tracked watch: now, % moved, before, when it last moved, how many moves.
The card on Watches shows the current price and delta. Ten checks, including isolation of the POST and
of the grid.

A watch with a rule always uses it. With no rule the page is tracked only when it is unambiguous: one
distinct amount in the whole page and no scale word after it ("million", "billion", "per month"). That
closes the hole the first live sweep found, where "the first currency amount on the page" read a gov.uk
line about "£4.4 million government funding" as a price of 4.40, and it leaves a range listing with
fifteen prices alone rather than guessing. Still to do in this item: matching a product list to
competitor pages, thresholds, and the paid tier.

**The CSV grid shipped 2026-12-27 (first cut, not the matching).** `/grid` (nav: Grid) takes a pasted
product CSV (`name`, optional `code`; other columns ignored), stores it in `products`, and draws products
down against the hosts of linked watches across. A watch is linked to a product by hand on the page
(`sources.product_id`); a cell shows the newest `prices` row, the % against the row before, and a `moved`
tag for a move in the last 24 hours. An empty cell is a dash. NOTES.md §73.

**Discovery shipped 2026-12-27 (first cut).** `platform/matching.py` scores a product name against
catalogue titles (numeric size/pack tokens are a hard gate, SKU in the title is exact, otherwise word
coverage with a 0.8 bar). `tools/discover.py --client <slug> [--site URL]` pulls each site's catalogue
(Shopify `/products.json` per variant, else the sitemap) and writes `matches`: `suggested` rows show on
`/grid` with a price and alternatives and one click each (accept makes an ordinary watch linked to the
product; reject is remembered); nothing clear is `not_found` and retried next run, never guessed. Still
to do: the site's own search as the third route, the weekly refresh on cron, per-product thresholds
through quiet hours, and the paid per-pair tier. Each suggestion links back to the catalogue it was
pulled from (`matches.via`), and the product paste takes spreadsheet cells, CSV files or a plain list
(NOTES.md §75). Measured on 18 demo products across five sites: 13 suggested and all 13 correct, the
two products nobody sells both not found, three sites have no product catalogue at all (sitemap filter:
product-ish paths only). NOTES.md §76. Discovery also uses the browser ladder now and reads Thompson-Morgan
(`/p/<slug>/<code>`) and Dobbies (`<slug>/<id>.c`) product URLs; the sitemap URL cap (3,000) truncates
large catalogues (Thompson-Morgan is ~50k), so raise or paginate it for full recall. NOTES.md §81. Each cell links to that pair's price history
(`/price?sid=`) with an inline sparkline, and the grid exports as `/grid.csv`. NOTES.md §82.

**Structured price scraping shipped 2026-12-27.** Product pages print many amounts (delivery, related
items, old price), so the unambiguous-text default found nothing. The sweeper now reads the page's own
product data first: JSON-LD `offers` (price, lowPrice, priceSpecification; several values give the
lowest, labelled "from") and price meta tags (`og:price:amount`, `product:price:amount`,
`itemprop="price"`). A watch's own `price_rule` still wins; the text default is the last resort.
Verified on a live Perrywood product page: £13.99. NOTES.md §77.

## 2. Self-serve "add a watch" (first pass shipped 2026-12-26)

**Shipped:** the client pastes a URL on `/sources` and the watch exists. Validation is server-side and
answers in words: address must be `http(s)`, name is slugged and must be 3-40 characters and unique on
that account, interval 10-1440 minutes, the optional pattern must compile, and the account cannot exceed
its own `limits.max_sources` from `clients/<slug>/config.json` (25 if the file cannot be read). The kind
is guessed from the address (`feed` for rss/atom/xml/json, `html` otherwise). Works for a client and for
the operator looking as a client, and the operator's action is recorded in `client_notes`.

**The fetch-and-show step is shipped too** (found written down as "not shipped" on 2026-12-28, when the
code disagreed): `probe()` in `app.py` reads the page once inside the add request, refuses an unreadable one
unless the client ticks "add it anyway", and the notice quotes the first two lines it saw plus suggested
keep/drop words. It does put the web request on the network for the length of one probe, deliberately, with a
timeout and a public-host check (`_public_host`, so no localhost or private address).

**Done 2026-12-28 (NOTES §105):** the watch card on `/sources` now shows what the last read saw, two quoted
lines from `last_lines` with "+N more", escaped like everything else from a stranger's page. Before, those
lines were shown once in the add notice and never again.

Open questions unchanged: whether a client-added watch starts paused until we have looked at it (today it
does not), and what to do when the first fetch meets a bot wall (today: the state says blocked and why).

## 3. A snapshot of the page at each change (shipped 2026-12-26)

Done: `/snapshot?id=<event>` serves the page as it was, gzipped on disk, 50 kept per watch, sandboxed with a
CSP so a stranger's HTML cannot run on our origin. See NOTES §45. **Baseline snapshot done 2026-12-28
(NOTES §106):** the first read is kept once as `base-<source_id>.html.gz`, `/snapshot?first=<sid>` serves it
under the same sandbox and client filter, and the watch card links it while the file exists. **The marked
lines view is done 2026-12-28 (NOTES §107):** `/snapshot?id=<event>&view=lines` shows the kept page's own
lines with the reported change marked in a 12-line window either side, using the sweeper's own normaliser and
no script (the sandbox stays shut). A thumbnail image would still need a rendering step and is not promised.

## 4. Read-only links (shipped 2026-12-27, both halves)

`/share/new` on a change makes a token good for a week, a fortnight or a month, and `/s/<token>` opens that one
change with no account: no nav, no sign-out, nothing clickable that needs a session, `X-Robots-Tag: noindex` and
no referrer. It stops working on its own at the expiry, and a share is a separate table row so revoking one (or
one leaking) never touches the client's own feed token.

The brief half is now live too: every day in the Brief archive has the same "send this brief to someone"
form, which posts `kind=brief&day=` to `/share/new` and answers with the link. The day is looked up inside
the caller's own account, so a day belonging to another client is a 404 there exactly as it is on
`/digest?day=`, and it has the same expiry, noindex header and revocation as a change link. Tested
(open with no account, noindex, another client refused).

## 5. Change tags beyond deadlines (shipped 2026-12-27)

Lines now carry one kind each, from one labeller in `platform/tagging.py` that the sweeper (at capture),
the platform (on read) and the brief (for counts) all share; the two copies it used to have were already
one edit from disagreeing. Kinds, in the order they win: `deadline`, `stock` (out of stock, sold out, in
stock, low stock, discontinued), `price` (£/$/€ amounts and "1200 gbp"), `new` (new range, new arrival,
newly listed), `opens`, `moved` (has moved, moved to), `date`. The labels sort a list; they never hide a
line.

* `/events` has one chip per kind that has rows (price 53, has a date 23, deadline 2, opens 1 on today's
  database) and `?show=price` / `?show=stock` / ... filter on them; the card shows the kind as a badge, with
  deadline staying the loud pill.
* the brief, live and written, counts them: "In the 4 changes we sent: 3 price changes, 1 new product."
* `tools/retag.py` recomputes the labels for rows captured before the new kinds existed (idempotent, the
  flags are a pure function of the lines stored on the event); 18 rows changed on the live database.
* ten checks: the labeller on each kind and on a plain line, the wording helper, the badge, the filter, the
  live brief's count line and the written brief's. Suite green twice on the same scratch database.
* not done, on purpose: matching a price *change* (old value to new value) is the price engine in item 1,
  this is only the label of a line that contains a price.

## 6. RSS feed per client (shipped 2026-12-27)

`/api/feed.rss?token=` returns the sent changes as Atom, newest first, on the token that already exists for the
JSON feed, and "Your data" lists it as the fourth way to get the same records. Sent only: a reader is a reading
list, not the record, and the held lines stay on the platform and in the JSON feed. Entry ids are URLs built
from the change time, because a reader that thinks every entry is new is a reader the client turns off.

## 7. Operator "needs you today" page (shipped 2026-12-27)

`/admin/today` (linked from All clients) is one screen with a verdict in the h1 and four lists under it: watches
that cannot be read (with the error kind and how many times in a row), watches not swept on schedule, requests
waiting to be classified, and briefs nobody has opened for two days or more. Working notes are the only thing
still missing from the original description; everything else here already existed on eleven different pages,
which was the problem.

## 8. Passphrase self-service (shipped 2026-12-27)

**Done:** every signed-in user has `/account` (the name in the bar is the link) with "change your passphrase":
current passphrase required, twelve characters minimum, typed twice, and every other device signed out as you
when it changes. Owners still reset a member's from Team, and `seed.py --reset-user` still exists for the
operator's own account. What is left of this item is nothing.

## 9. A #clients Discord channel (shipped 2026-12-27)

Jonas supplied the webhook on 2026-12-27 and asked for it to be built though there is no client yet.
`platform/notify.py` is the one helper: channel name -> key in `~/.config/goose/notify.json`
(`clients_webhook`), never a URL in the repo or the database, and it refuses any message containing a
passphrase, password or token. Sending is best-effort: a failed post never fails the thing it reports on.
Under `QW_PROBE_FAKE=1` (the suite) it posts nothing, and `selftest.sh` also points `QW_NOTIFY_JSON` at a
path that does not exist, so a test run cannot reach the real channel.

What posts to it now: a new client created (slug, name, who created it, first watch if any — no
passphrase, no token); a request raised by a client; a watch that cannot be read, once, on the transition
from working to failing (a permanent failure posts too, a watch failing for a week does not repeat); a
morning brief that needs a person ("2 things need you today").

## Research, not code

- **UK and GBP is decided** (2026-12-23, recorded in the market note). Not an open question. The
  Copenhagen footer is settled too (NOTES §48): it stays as the workshop, not the market, and `watch.html`
  says so in a line. Nothing to do here.
- **Should the no-login link be the entry tier?**
  **Parked 2026-12-28 by Jonas (NOTES §104):** "i dont want to be too expensive and loose customers. Lets sit
  on it for a while before we actually have a tool worth using." No pricing decision before the tool is worth
  pricing; the market numbers are in `10-topics/uk-price-monitoring/notes/2026-12-28-market-rates.md` for when
  it is.
- **What paid price monitoring costs in the UK** (researched 2026-12-28): the note is
  `10-topics/uk-price-monitoring/notes/2026-12-28-market-rates.md`. Tool-side anchors, verified: Distill $15 /
  $35 / $80+ a month (£12–£63 for 50–500 monitors), Visualping's free plan 5 pages / 150 checks a month with no
  paid figure readable (JS table), Skuuudle aimed at budgets from €10,000. Service-side anchor: the official UK
  Tenders Alert Service is **£100 + VAT a year** after a three-month trial. Consequence for pricing: at those
  tool prices a per-pair premium has to be justified by the person keeping the filter right, so the per-pair
  tier should be argued per year against the £100 tender-alert subscription and the £15–35/hr VA hour, not
  against Visualping.

### 0.12 Sizes are matched on the page, not chosen by the shop (closed except the script-data map, 2026-12-28)

A desired size is matched against the variant names a page happens to publish. The dangerous half is fixed:
a page that publishes one price and no per-size data (JD Sports, the best shoe source we have) used to be
answered "UK 9 is not on this page" and record nothing, which is a false statement about a page that sells
UK 9. It now reads "£110.00 ... (one price for the whole size run: the page does not price sizes apart, so
UK 9 is not checked one by one)". Notes §94.

**Done 2026-12-28 (NOTES §98):** the size the page has selected is read from its own selector (a `<select>`
whose attributes mention size and the `<option>` it marks selected, or an `aria-selected="true"` element whose
text is a size), and the reading now says which size it belongs to: "this is the size the page has selected,
UK 9" or "the page has UK 8 selected, so this may be that size's price: UK 9 is not shown on its own". A
caveat, not a refusal, for the §94 reason. Five suite checks.

**Done 2026-12-28, the same day (NOTES §99):** the per-size price map *was* in the page the sweeper already
fetches, in the size selector: `UK 6 / EU 39 / US 8 - 1.328,00 kr`, with `disabled="disabled"` marking the
sizes the shop does not have. `tagging.size_prices()` reads it, is checked before the JSON-LD variants and the
single price, and says "sold out on this page" where that is the case. Tower London's UK 6 watch now reads from
the list. Fully closed: no part of §0.12 is open.
