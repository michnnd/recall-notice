-- The ledger. Meko answers "which memories fit this alert". An audit asks the reverse:
-- "which decisions did this memory touch, and through which later memories".
-- Plain SQL: the same files run on SQLite and on Postgres.
CREATE TABLE memory (
  id TEXT PRIMARY KEY, week INTEGER NOT NULL, written_by TEXT NOT NULL, role TEXT NOT NULL,
  exception_key TEXT, body TEXT NOT NULL, meko_id TEXT NOT NULL
);
CREATE TABLE memory_parent (
  child TEXT NOT NULL REFERENCES memory(id), parent TEXT NOT NULL REFERENCES memory(id),
  PRIMARY KEY (child, parent)
);
CREATE TABLE decision (
  alert TEXT PRIMARY KEY, shift INTEGER NOT NULL, verdict TEXT NOT NULL, reason TEXT NOT NULL,
  frozen_context TEXT NOT NULL
);
CREATE TABLE exposure (
  alert TEXT NOT NULL REFERENCES decision(alert), memory TEXT NOT NULL REFERENCES memory(id),
  place INTEGER NOT NULL, cited INTEGER NOT NULL, PRIMARY KEY (alert, memory)
);
