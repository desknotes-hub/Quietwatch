# Working in this repo

The paid platform is `platform/` (stdlib-only Python, `quietwatch-platform.service`, binds
`127.0.0.1:8099`). The marketing site is the root `*.html` files, published to GitHub Pages. This
directory is its own git repo: commit from here, not from `/srv/library`.

## Before you say a change is done

```
./tools/selftest.sh
```

It seeds its own scratch database, starts a private server on a spare port, runs `platform/test_e2e.py`
against it, and tears both down. The live database and the live service are never touched. A suite run
by hand needs four environment variables, a seeded passphrase and a spare port; that friction is why it
stopped being run, so the script exists.

Then, for anything behind the passphrase or on disk: `systemctl --user restart quietwatch-platform.service`
and `curl -s -o /dev/null -w '%{http_code}' localhost:8099/health` returns 200. After editing
`assets/site.css` or `assets/site.js`, run `./bump.py`, or returning browsers keep the old rules.
The platform stamps its own asset hashes, so `platform/theme.css` needs no bump.

Check the phone layout at `@media (max-width:44rem)` after any layout change: the bar scrolls sideways
in one row, tables scroll, stat strips go 2-up. It is a requirement, not a nicety.

## Where things are written down

- `NOTES.md` records decisions and the traps already paid for, numbered in order. Read the last few
  before changing layout or the change feed.
- `BACKLOG.md` is the ordered build list with the reasoning attached; item 2 (self-serve add-a-watch)
  is the next feature.
- `/srv/library/50-skills/house/quietwatch-ship/SKILL.md` is the shipping checklist, including the CSS
  and sticky-header traps that have cost real time.
- `COMPLIANCE.md` for what may be claimed about clients and data.

## Rules that are not style preferences

- Every client-facing query is filtered by `client_id` server-side. The operator branch is deliberate.
  Never widen a query without saying so in the commit message.
- Nothing in a page is trusted: highlight, links and notes are escaped, and a link renders only if it
  starts with `http://` or `https://`.
- Anything broken or questionable found while working, and not fixed in that pass, goes into `BACKLOG.md`
  section 0 in the same session, with the date and what "fixed" means. Never leave it in a chat message only.
- Tests must pass on a database that has been used before, and must not depend on page 1 of an
  unfiltered feed still containing the row they assert about. Filter to the watch owning the row.
