-- Stage 2 law-native store (SQLite). Chunks in Qdrant link via entity_id / section_id.

CREATE TABLE IF NOT EXISTS acts (
    id TEXT PRIMARY KEY,
    canonical_act_id TEXT UNIQUE,
    title TEXT NOT NULL,
    act_no TEXT,
    year INTEGER,
    doc_type TEXT,
    source_file TEXT,
    entity_id TEXT,
    enacted_date TEXT,
    effective_date TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sections (
    id TEXT PRIMARY KEY,
    act_id TEXT NOT NULL REFERENCES acts(id),
    section_number TEXT NOT NULL,
    heading TEXT,
    body_text TEXT,
    effective_date TEXT,
    repealed_date TEXT,
    UNIQUE(act_id, section_number)
);

CREATE INDEX IF NOT EXISTS idx_sections_act ON sections(act_id);
CREATE INDEX IF NOT EXISTS idx_acts_entity ON acts(entity_id);
CREATE INDEX IF NOT EXISTS idx_acts_canonical ON acts(canonical_act_id);
