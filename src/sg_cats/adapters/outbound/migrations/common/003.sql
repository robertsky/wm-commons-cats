CREATE TABLE collections (
 collection_id TEXT PRIMARY KEY, name TEXT NOT NULL, query_spec TEXT NOT NULL,
 status TEXT NOT NULL, coverage_notes TEXT NOT NULL DEFAULT '[]',
 created_at DOUBLE PRECISION NOT NULL, updated_at DOUBLE PRECISION NOT NULL
);
CREATE TABLE search_checkpoints (
 collection_id TEXT REFERENCES collections, shard_key TEXT, kind TEXT NOT NULL,
 params TEXT NOT NULL, depth INTEGER NOT NULL DEFAULT 0,
 continuation TEXT, status TEXT NOT NULL, updated_at DOUBLE PRECISION NOT NULL,
 PRIMARY KEY(collection_id, shard_key)
);
CREATE TABLE file_snapshots (
 page_id BIGINT PRIMARY KEY, title TEXT NOT NULL, page_rev_id BIGINT NOT NULL,
 image_sha1 TEXT NOT NULL, image_size BIGINT NOT NULL, image_width INTEGER NOT NULL,
 image_height INTEGER NOT NULL, image_mime TEXT NOT NULL, thumb_url TEXT,
 wikitext TEXT NOT NULL, categories TEXT NOT NULL, uploader TEXT, captured_at TEXT,
 lat DOUBLE PRECISION, lon DOUBLE PRECISION,
 mediainfo_id TEXT, mediainfo_rev_id BIGINT, mediainfo_digest TEXT, mediainfo_json TEXT,
 wikidata_id TEXT, wikidata_rev_id BIGINT, wikidata_digest TEXT,
 thumb_path TEXT, privacy_route TEXT NOT NULL, security_status TEXT NOT NULL,
 observed_at DOUBLE PRECISION NOT NULL
);
CREATE TABLE collection_files (
 collection_id TEXT REFERENCES collections, page_id BIGINT REFERENCES file_snapshots,
 added_at DOUBLE PRECISION NOT NULL, last_seen_at DOUBLE PRECISION NOT NULL,
 PRIMARY KEY(collection_id, page_id)
);
CREATE TABLE snapshot_changes (
 change_id TEXT PRIMARY KEY, page_id BIGINT REFERENCES file_snapshots,
 change_kind TEXT NOT NULL, old_version TEXT, new_version TEXT,
 detected_at DOUBLE PRECISION NOT NULL
);
CREATE INDEX snapshot_changes_page ON snapshot_changes(page_id, detected_at);
CREATE TABLE category_expectations (
 title TEXT PRIMARY KEY, expected TEXT NOT NULL, observed TEXT NOT NULL,
 page_id BIGINT, checked_at DOUBLE PRECISION NOT NULL
);
