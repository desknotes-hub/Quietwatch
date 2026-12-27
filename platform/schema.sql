-- Quiet Watch platform schema. SQLite, one file, WAL. No ORM: the queries are few enough to read.
-- Every table carries client_id where a client could ever see the row, so "their data" is a WHERE clause
-- and not a promise.

PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS clients (
  id            INTEGER PRIMARY KEY,
  slug          TEXT UNIQUE NOT NULL,
  name          TEXT NOT NULL,
  contact       TEXT NOT NULL,
  status        TEXT NOT NULL DEFAULT 'pilot',      -- phantom | pilot | active | paused | closed
  setup_usd     REAL NOT NULL DEFAULT 0,
  monthly_usd   REAL NOT NULL DEFAULT 0,
  quiet_from    TEXT DEFAULT '18:00',
  quiet_to      TEXT DEFAULT '07:00',
  timezone      TEXT DEFAULT 'Europe/Copenhagen',
  api_token     TEXT,                                -- for the JSON feed; null means no feed
  webhook_url   TEXT,                                -- optional push, never the only channel
  max_sources   INTEGER NOT NULL DEFAULT 25,
  max_alerts    INTEGER NOT NULL DEFAULT 10,
  created       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
  id            INTEGER PRIMARY KEY,
  client_id     INTEGER REFERENCES clients(id) ON DELETE CASCADE,  -- null = operator
  username      TEXT UNIQUE NOT NULL,
  pw_salt       TEXT NOT NULL,
  pw_hash       TEXT NOT NULL,
  is_operator   INTEGER NOT NULL DEFAULT 0,
  role          TEXT NOT NULL DEFAULT 'member',      -- owner | member, for client-side accounts
  created       TEXT NOT NULL,
  last_login    TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
  sid           TEXT PRIMARY KEY,
  user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires       TEXT NOT NULL,
  created       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS digests (
  id            INTEGER PRIMARY KEY,
  client_id     INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
  day           TEXT NOT NULL,          -- the client's local date
  at            TEXT NOT NULL,
  body          TEXT NOT NULL,          -- the brief as it was written, kept verbatim
  opened_at     TEXT,
  UNIQUE (client_id, day)
);

CREATE TABLE IF NOT EXISTS views (
  id            INTEGER PRIMARY KEY,
  client_id     INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
  name          TEXT NOT NULL,
  qs            TEXT NOT NULL,          -- the filter, as a query string: show=&src=&q=&from=&to=
  created_by    TEXT,
  created       TEXT NOT NULL,
  UNIQUE (client_id, name)
);

CREATE TABLE IF NOT EXISTS sources (
  id            INTEGER PRIMARY KEY,
  client_id     INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
  sid           TEXT NOT NULL,                       -- the client's own id for it, e.g. uk-consultations
  url           TEXT NOT NULL,
  interval_min  INTEGER NOT NULL DEFAULT 60,
  keep_rule     TEXT DEFAULT '',
  drop_rule     TEXT DEFAULT '',
  note          TEXT DEFAULT '',
  active        INTEGER NOT NULL DEFAULT 1,
  last_sweep    TEXT,
  last_hash     TEXT,
  last_lines    TEXT,                                -- the previous page, so a diff is possible
  kind          TEXT NOT NULL DEFAULT 'html',        -- html | feed | reader | render
  product_id    INTEGER,                             -- the product this watch is a price for (the grid)
  alert_below   REAL,                                -- tell me when the price goes under this
  alert_above   REAL,                                -- ... or over this
  etag          TEXT,                                -- conditional GET: an unchanged page costs a 304
  last_attempt  TEXT,                                -- the last try, successful or not
  last_error    TEXT,
  error_kind    TEXT,                                -- challenge | blocked | moved | not_found | tls | ...
  error_count   INTEGER NOT NULL DEFAULT 0,
  paused_until  TEXT,                                -- a wall's backoff, or a client's own pause
  checks        INTEGER NOT NULL DEFAULT 0,          -- how many times we actually looked
  created       TEXT NOT NULL,
  UNIQUE (client_id, sid)
);

-- One row per detected change. added/removed/held are JSON arrays of lines, because the product's claim is
-- that it can show what it held back as well as what it sent. `sent` is a flag (1 = it went out now), not a
-- list: which of the added lines were the ones sent is decided at render time from the watch's keep rule.
CREATE TABLE IF NOT EXISTS events (
  id            INTEGER PRIMARY KEY,
  client_id     INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
  source_id     INTEGER REFERENCES sources(id) ON DELETE SET NULL,
  detected_at   TEXT NOT NULL,
  changed_at    TEXT,
  url           TEXT,
  added         TEXT NOT NULL DEFAULT '[]',
  removed       TEXT NOT NULL DEFAULT '[]',
  held          TEXT NOT NULL DEFAULT '[]',
  sent          INTEGER NOT NULL DEFAULT 1,
  why           TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS events_client_time ON events (client_id, detected_at DESC);

-- A special request, from the client's own words to a closed line with a price. Nothing is worked on
-- without a row here, which is what stops a favour turning into an unpaid rebuild.
CREATE TABLE IF NOT EXISTS requests (
  id            INTEGER PRIMARY KEY,
  client_id     INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
  asked_at      TEXT NOT NULL,
  asked_by      TEXT DEFAULT '',
  body          TEXT NOT NULL,
  level         TEXT,                                -- L1 | L2 | L3 | L4, classified before work starts
  quote_usd     REAL,
  status        TEXT NOT NULL DEFAULT 'new',         -- new | quoted | accepted | shipped | declined
  resolution    TEXT DEFAULT '',
  closed_at     TEXT
);
CREATE INDEX IF NOT EXISTS requests_open ON requests (status, asked_at);

-- Operator-visible notes about a client, append-only, so "why did their alert change" has an answer.
CREATE TABLE IF NOT EXISTS client_notes (
  id            INTEGER PRIMARY KEY,
  client_id     INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
  at            TEXT NOT NULL,
  body          TEXT NOT NULL
);

-- Item 1's CSV half: a client's own product list. A watch linked to one (sources.product_id) becomes
-- a cell in the price grid, keyed by the competitor's host.
CREATE TABLE IF NOT EXISTS products (
  id            INTEGER PRIMARY KEY,
  client_id     INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
  code          TEXT,
  name          TEXT NOT NULL,
  created       TEXT NOT NULL,
  demo          INTEGER NOT NULL DEFAULT 0
);

-- Discovery (item 1's matching half): one row per product and target site. suggested waits for a click
-- on /grid; confirmed has become an ordinary watch linked to the product; rejected is remembered;
-- not_found is retried when discovery next runs. Never guessed.
CREATE TABLE IF NOT EXISTS matches (
  id            INTEGER PRIMARY KEY,
  client_id     INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
  product_id    INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
  site          TEXT NOT NULL,
  url           TEXT,
  title         TEXT,
  price         REAL,
  sku           TEXT,
  score         REAL,
  state         TEXT NOT NULL,
  alternatives  TEXT,
  found_at      TEXT NOT NULL,
  demo          INTEGER NOT NULL DEFAULT 0,
  UNIQUE (client_id, product_id, site)
);
