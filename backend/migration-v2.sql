ALTER TABLE review_event ADD COLUMN observed_category TEXT
    CHECK (observed_category IS NULL OR observed_category IN ('pantry', 'drinks', 'other'));
PRAGMA user_version = 2;
