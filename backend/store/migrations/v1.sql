CREATE TABLE IF NOT EXISTS inspection (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    created INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'ready', 'failed')),
    report TEXT,
    error TEXT
);
CREATE INDEX IF NOT EXISTS inspection_owner ON inspection(owner, created);
CREATE TABLE IF NOT EXISTS preview (
    inspection_id TEXT NOT NULL REFERENCES inspection(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    kind TEXT NOT NULL,
    jpeg BLOB NOT NULL,
    PRIMARY KEY (inspection_id, role, kind)
);
CREATE TABLE IF NOT EXISTS review_event (
    inspection_id TEXT NOT NULL REFERENCES inspection(id) ON DELETE CASCADE,
    finding_id TEXT NOT NULL,
    version INTEGER NOT NULL CHECK (version BETWEEN 1 AND 32),
    created INTEGER NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('accept', 'reject', 'correct')),
    label TEXT NOT NULL CHECK (label IN ('gap', 'occupied', 'unknown')),
    reason TEXT NOT NULL,
    elapsed_ms INTEGER,
    PRIMARY KEY (inspection_id, finding_id, version)
);
PRAGMA user_version = 1;
