# Quiet Watch: how we run clients

Written 2026-12-22. This is the operating model, not the pitch. The pitch is `README.md` and the site; the
market research is `/srv/library/30-analysis/quietwatch-market.md`. Read this before promising anything to
anyone, because the promises live here.

## 1. The model in one sentence

One directory per client, everything about them in data, one canonical event record, three ways to receive it.

Nothing about a client belongs in the shared loop. A client name inside `watchproof.py` or any shared file is
a bug, because it means the next client's request will be answered by editing code that every other client
depends on.

```
clients/
  _template/           the shape of a client; copy it, do not edit it
  <slug>/
    config.json        what to watch, how to filter, where to deliver, price
    requests.md        every special request, how it was classified, what was quoted, when it shipped
    CHANGES.md         what changed for this client and why, newest first
    events.jsonl       their own record of what was detected and what was held
    state.json         the hashes that decide "changed"
    adapters/          only if they needed a source type nobody else did
```

`config.json` is the contract. If a request cannot be expressed by editing it, it is not a config request and
gets priced accordingly (section 3).

## 2. The data model (this is what "give users their data" means)

**Superseded 2026-12-22:** email is not the delivery model. Clients get a central page and platform
(`platform/app.py`, see NOTES.md section 8): the record lives there, and email is only a notification that
may be switched off. The paragraphs below are kept because the reasoning about one event record still holds.

One event per source per change, identical for every delivery channel. Email is a rendering of it; the JSON
feed is it; a CSV export is it flattened.

```json
{"v": 1, "id": "acme-consult-2026-12-22T09-14", "client": "acme", "source": "uk-consultations",
 "url": "https://www.gov.uk/government/consultations",
 "detected_at": "2026-12-22T09:14:03Z", "changed_at": "2026-12-22T09:10:00Z",
 "added": ["Open consultation: ..."], "removed": [],
 "held": ["cookie banner"], "sent": true, "why": "matched keep=consultation"}
```

- Storage: `clients/<slug>/events.jsonl`, append-only, 90 days hot, older archived to the NAS.
- Delivery: email digest, a per-client JSON feed over HTTPS (token in the URL, one token per client, rotate on
  request), and a CSV of the same rows when a client asks. Same fields, so support answers are the same answer.
- The `held` array is not decoration: it is the product's proof. A client who can see what was filtered out
  can tell whether the filter is still correct, which is the thing a VA cannot show them.

## 3. Special requests: four levels, each with a rule and a price

| level | what it is | cost to us | what we say |
|---|---|---|---|
| L1 config | add/remove a source, change filters, change cadence or digest time | minutes | included, same week |
| L2 adapter | a page type nobody else has: PDF, JSON API, JS-rendered, login | hours to days | quoted per adapter, reused for the next client |
| L3 output | their format: CSV to Dropbox, webhook to their Slack, digest layout | hours | quoted, becomes a channel option for everyone |
| L4 feature | something that changes the product for all clients | days | roadmap only, never promised to one person |

Process for every request, in `requests.md`, no exceptions:

1. **Intake line**: date, the ask in the client's own words, who asked.
2. **Classify** as L1 to L4 before touching anything. An unclassified request is how a config change turns into
   an unpaid rebuild.
3. **Quote** if L2 to L4, in writing, before work starts. L1 gets "yes, by Thursday".
4. **Dry run**: with the new config, show what it would have sent over the last 7 days of stored state. If it
   would have fired 40 times, the filter is wrong and the client hears that instead of 40 emails.
5. **Ship**: commit, add a `CHANGES.md` line in their words plus ours, and reply with the dry-run sample.
6. **Close**: mark the intake line done with the date. Unclosed lines are the backlog, and they are reviewed
   weekly.

## 4. Isolation, so one client cannot spoil the rest

- Per-client caps in `config.json`: max 25 sources, max 10 alerts a day, source interval floor of 10 minutes.
- One fetch budget shared by the whole host: a per-host politeness limit (default one request every 5 seconds
  per host) and a global fetch registry, so 30 clients watching the same GOV.UK page cost one request, not 30.
- Per-client `try/except` in the loop and a per-client lock: a broken filter on one account must not stop the
  sweep, and the failure is written to that client's own log, not into everyone's.
- Every feed and every digest carries `last_sweep`. Silence must be visible as silence, not as "nothing
  happened".

## 5. The free stack (verified 2026-12-22)

| part | what we use | limit | why it is enough |
|---|---|---|---|
| compute | this box | 4 vCPU, 15.9 GB | measured: 0.96 s per source per sweep |
| inbound HTTPS | Cloudflare Tunnel, Zero Trust free plan | under 50 users, $0 | gives client feeds a real URL without opening a port |
| email | Resend free tier | 100 emails/day, 3 domains | a daily digest for ~20 clients still fits under it |
| marketing site | GitHub Pages, already live | none | proves the watcher is real |
| storage | files + git, NAS backup nightly | 84 GB free | 1.07 MB of state per six sources |
| billing | manual invoices | none | until there are more clients than patience |

What breaks first: the 100 emails a day cap, at roughly 15 to 25 clients on daily digests. Then Postmark at
$15/mo for 10,000. Second: the single box, which is why the NAS backup and the visible `last_sweep` exist.

## 6. Build order

1. `clients/` layout, template, and `tools/clients.py check|new|plan` (done 2026-12-22).
2. Run two phantom clients through the loop for a week, delivering to Jonas only. This is the test that the
   multi-client path works before money is involved.
3. First real client from the accountant channel. Setup fee, one config file, one digest. Nothing else.
4. Only when the second client asks for the same thing does it become a feature.
