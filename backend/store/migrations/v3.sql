CREATE TABLE review_event_v3 (
    inspection_id TEXT NOT NULL REFERENCES inspection(id) ON DELETE CASCADE,
    finding_id TEXT NOT NULL,
    version INTEGER NOT NULL CHECK (version BETWEEN 1 AND 32),
    created INTEGER NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('accept', 'reject', 'correct')),
    label TEXT NOT NULL CHECK (label IN ('gap', 'occupied', 'unknown')),
    reason TEXT NOT NULL,
    elapsed_ms INTEGER,
    observed_category TEXT CHECK (observed_category IS NULL
        OR observed_category IN ('pantry', 'drinks', 'snacks', 'household', 'other')),
    PRIMARY KEY (inspection_id, finding_id, version)
);
INSERT INTO review_event_v3 (inspection_id, finding_id, version, created, action, label, reason, elapsed_ms,
                             observed_category)
    SELECT inspection_id, finding_id, version, created, action, label, reason, elapsed_ms, observed_category
    FROM review_event;
DROP TABLE review_event;
ALTER TABLE review_event_v3 RENAME TO review_event;
PRAGMA user_version = 3;
