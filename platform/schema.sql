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
  created       TEXT NOT NULL,
  UNIQUE (client_id, sid)
);

-- One row per detected change. held[] and sent[] are JSON arrays of lines, because the product's claim is
-- that it can show what it held back as well as what it sent.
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
