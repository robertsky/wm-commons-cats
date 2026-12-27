import json
from uuid import uuid4

from sg_cats.domains.discovery.model import (
    BoundingBox,
    CategoryExpectation,
    CategoryExpectationStatus,
    DiscoveredFile,
    GeoPoint,
    ImageVersion,
    MediaInfoVersion,
    SearchShard,
    SnapshotChange,
    WikidataVersion,
    diff_versions,
)


def _row_to_file(row) -> DiscoveredFile:
    coords = None
    if row["lat"] is not None and row["lon"] is not None:
        coords = GeoPoint(row["lat"], row["lon"])
    mediainfo = None
    if row["mediainfo_id"] is not None:
        mediainfo = MediaInfoVersion(
            entity_id=row["mediainfo_id"],
            revision=int(row["mediainfo_rev_id"]),
            statements_digest=row["mediainfo_digest"],
            statements=json.loads(row["mediainfo_json"] or "{}"),
        )
    wikidata = None
    if row["wikidata_id"] is not None:
        wikidata = WikidataVersion(
            entity_id=row["wikidata_id"],
            revision=int(row["wikidata_rev_id"]),
            digest=row["wikidata_digest"],
        )
    return DiscoveredFile(
        page_id=int(row["page_id"]),
        title=row["title"],
        page_rev_id=int(row["page_rev_id"]),
        image=ImageVersion(
            sha1=row["image_sha1"],
            size=int(row["image_size"]),
            width=int(row["image_width"]),
            height=int(row["image_height"]),
            mime=row["image_mime"],
            thumb_url=row["thumb_url"],
        ),
        wikitext=row["wikitext"],
        categories=tuple(json.loads(row["categories"])),
        uploader=row["uploader"],
        timestamp=row["captured_at"],
        coordinates=coords,
        mediainfo=mediainfo,
        wikidata=wikidata,
    )


class DiscoveryStore:
    def __init__(self, db):
        self.db = db

    def create_collection(self, collection_id: str, name: str, query_spec: dict) -> None:
        with self.db.transaction() as q:
            now = self.db.now(q)
            q(
                """INSERT INTO collections(collection_id,name,query_spec,status,coverage_notes,created_at,updated_at)
                   VALUES (?,?,?,'active','[]',?,?)
                   ON CONFLICT(collection_id) DO UPDATE SET updated_at=excluded.updated_at""",
                collection_id,
                name,
                json.dumps(query_spec, sort_keys=True),
                now,
                now,
            )

    def save_checkpoint(self, collection_id: str, shard: SearchShard, continuation: dict | None, status: str) -> None:
        with self.db.transaction() as q:
            now = self.db.now(q)
            q(
                """INSERT INTO search_checkpoints(collection_id,shard_key,kind,params,depth,continuation,status,updated_at)
                   VALUES (?,?,?,?,?,?,?,?)
                   ON CONFLICT(collection_id,shard_key) DO UPDATE SET
                   continuation=excluded.continuation,status=excluded.status,updated_at=excluded.updated_at""",
                collection_id,
                shard.shard_key,
                shard.kind,
                json.dumps(shard.params, sort_keys=True),
                shard.depth,
                json.dumps(continuation, sort_keys=True) if continuation is not None else None,
                status,
                now,
            )

    def pending_checkpoints(self, collection_id: str) -> list[tuple[SearchShard, dict | None]]:
        with self.db.transaction() as q:
            rows = q(
                """SELECT shard_key,kind,params,depth,continuation
                   FROM search_checkpoints
                   WHERE collection_id=? AND status != 'complete'
                   ORDER BY depth, shard_key""",
                collection_id,
            ).fetchall()
            items = []
            for row in rows:
                params = json.loads(row["params"])
                bbox = BoundingBox(*params["bbox"]) if "bbox" in params else None
                shard = SearchShard(row["shard_key"], row["kind"], params, int(row["depth"]), bbox)
                cont = json.loads(row["continuation"]) if row["continuation"] else None
                items.append((shard, cont))
            return items

    def reset_checkpoints(self, collection_id: str) -> None:
        with self.db.transaction() as q:
            q("DELETE FROM search_checkpoints WHERE collection_id=?", collection_id)

    def upsert_file(
        self,
        collection_id: str,
        file: DiscoveredFile,
        thumb_path: str | None,
        privacy_route: str,
        security_status: str,
    ) -> list[SnapshotChange]:
        with self.db.transaction() as q:
            now = self.db.now(q)
            existing_row = q("SELECT * FROM file_snapshots WHERE page_id=?", file.page_id).fetchone()
            previous = _row_to_file(existing_row) if existing_row else None
            changes = diff_versions(previous, file)
            q(
                """INSERT INTO file_snapshots(
                   page_id,title,page_rev_id,image_sha1,image_size,image_width,image_height,image_mime,
                   thumb_url,wikitext,categories,uploader,captured_at,lat,lon,
                   mediainfo_id,mediainfo_rev_id,mediainfo_digest,mediainfo_json,
                   wikidata_id,wikidata_rev_id,wikidata_digest,
                   thumb_path,privacy_route,security_status,observed_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(page_id) DO UPDATE SET
                   title=excluded.title,page_rev_id=excluded.page_rev_id,
                   image_sha1=excluded.image_sha1,image_size=excluded.image_size,
                   image_width=excluded.image_width,image_height=excluded.image_height,
                   image_mime=excluded.image_mime,thumb_url=excluded.thumb_url,
                   wikitext=excluded.wikitext,categories=excluded.categories,
                   uploader=excluded.uploader,captured_at=excluded.captured_at,
                   lat=excluded.lat,lon=excluded.lon,
                   mediainfo_id=excluded.mediainfo_id,mediainfo_rev_id=excluded.mediainfo_rev_id,
                   mediainfo_digest=excluded.mediainfo_digest,mediainfo_json=excluded.mediainfo_json,
                   wikidata_id=excluded.wikidata_id,wikidata_rev_id=excluded.wikidata_rev_id,
                   wikidata_digest=excluded.wikidata_digest,
                   thumb_path=COALESCE(excluded.thumb_path, file_snapshots.thumb_path),
                   privacy_route=excluded.privacy_route,security_status=excluded.security_status,
                   observed_at=excluded.observed_at""",
                file.page_id,
                file.title,
                file.page_rev_id,
                file.image.sha1,
                file.image.size,
                file.image.width,
                file.image.height,
                file.image.mime,
                file.image.thumb_url,
                file.wikitext,
                json.dumps(list(file.categories)),
                file.uploader,
                file.timestamp,
                file.coordinates.lat if file.coordinates else None,
                file.coordinates.lon if file.coordinates else None,
                file.mediainfo.entity_id if file.mediainfo else None,
                file.mediainfo.revision if file.mediainfo else None,
                file.mediainfo.statements_digest if file.mediainfo else None,
                json.dumps(file.mediainfo.statements, sort_keys=True) if file.mediainfo else None,
                file.wikidata.entity_id if file.wikidata else None,
                file.wikidata.revision if file.wikidata else None,
                file.wikidata.digest if file.wikidata else None,
                thumb_path,
                privacy_route,
                security_status,
                now,
            )
            q(
                """INSERT INTO collection_files(collection_id,page_id,added_at,last_seen_at)
                   VALUES (?,?,?,?)
                   ON CONFLICT(collection_id,page_id) DO UPDATE SET last_seen_at=excluded.last_seen_at""",
                collection_id,
                file.page_id,
                now,
                now,
            )
            for change in changes:
                q(
                    """INSERT INTO snapshot_changes(change_id,page_id,change_kind,old_version,new_version,detected_at)
                       VALUES (?,?,?,?,?,?)""",
                    uuid4().hex,
                    change.page_id,
                    change.kind.value,
                    change.old_version,
                    change.new_version,
                    now,
                )
            return changes

    def collection_files(self, collection_id: str) -> list[DiscoveredFile]:
        with self.db.transaction() as q:
            rows = q(
                """SELECT f.* FROM file_snapshots f
                   JOIN collection_files cf USING(page_id)
                   WHERE cf.collection_id=?
                   ORDER BY f.page_id""",
                collection_id,
            ).fetchall()
            return [_row_to_file(r) for r in rows]

    def file_changes(self, page_id: int) -> list[dict]:
        with self.db.transaction() as q:
            rows = q(
                """SELECT change_kind,old_version,new_version,detected_at
                   FROM snapshot_changes WHERE page_id=? ORDER BY detected_at, change_id""",
                page_id,
            ).fetchall()
            return [dict(r) for r in rows]

    def file_record(self, page_id: int) -> dict | None:
        with self.db.transaction() as q:
            row = q("SELECT * FROM file_snapshots WHERE page_id=?", page_id).fetchone()
            return dict(row) if row else None

    def list_files(self, limit: int = 200) -> list[dict]:
        with self.db.transaction() as q:
            rows = q(
                """SELECT page_id,title,categories,thumb_path,privacy_route,security_status
                   FROM file_snapshots ORDER BY page_id LIMIT ?""",
                limit,
            ).fetchall()
            out = []
            for row in rows:
                item = dict(row)
                item["categories"] = json.loads(item["categories"])
                out.append(item)
            return out

    def record_category_expectation(self, expectation: CategoryExpectation) -> None:
        with self.db.transaction() as q:
            now = self.db.now(q)
            q(
                """INSERT INTO category_expectations(title,expected,observed,page_id,checked_at)
                   VALUES (?,?,?,?,?)
                   ON CONFLICT(title) DO UPDATE SET
                   expected=excluded.expected,observed=excluded.observed,
                   page_id=excluded.page_id,checked_at=excluded.checked_at""",
                expectation.title,
                expectation.expected,
                expectation.observed.value,
                expectation.page_id,
                now,
            )

    def category_expectation(self, title: str) -> CategoryExpectation | None:
        with self.db.transaction() as q:
            row = q("SELECT * FROM category_expectations WHERE title=?", title).fetchone()
            if not row:
                return None
            return CategoryExpectation(
                title=row["title"],
                expected=row["expected"],
                observed=CategoryExpectationStatus(row["observed"]),
                page_id=row["page_id"],
            )

    def update_coverage(self, collection_id: str, limitations: tuple[str, ...]) -> None:
        with self.db.transaction() as q:
            now = self.db.now(q)
            q(
                "UPDATE collections SET coverage_notes=?, updated_at=? WHERE collection_id=?",
                json.dumps(list(limitations)),
                now,
                collection_id,
            )

    def collection_info(self, collection_id: str) -> dict | None:
        with self.db.transaction() as q:
            row = q("SELECT * FROM collections WHERE collection_id=?", collection_id).fetchone()
            if not row:
                return None
            info = dict(row)
            info["query_spec"] = json.loads(info["query_spec"])
            info["coverage_notes"] = json.loads(info["coverage_notes"])
            return info
