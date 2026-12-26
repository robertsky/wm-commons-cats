from dataclasses import dataclass
import json
from time import monotonic

from sg_cats.application.observability.ports import Disabled, IngestionMetric, Telemetry
from sg_cats.application.screen_image import ScreeningResult, screen_image
from sg_cats.domains.discovery.model import (
    CategoryExpectation,
    CoverageReport,
    DiscoveredFile,
    DiscoveryFilter,
    SearchShard,
    SnapshotChange,
    initial_shards,
    opaque_identifier,
)
from sg_cats.domains.discovery.ports import DiscoveryRepository, DiscoverySource
from sg_cats.domains.privacy.classification import LocalPrivacyDetector, ScreeningSignals
from sg_cats.domains.privacy.policies import Route
from sg_cats.domains.vision.model import DecodeLimits, MediaDecoder, UnsafeMediaError
from sg_cats.shared.records import FileSnapshot, Work


class _NullDetector:
    def inspect(self, image, context_text: str = "") -> ScreeningSignals:
        return ScreeningSignals(detector_failed=True)


@dataclass(frozen=True)
class DiscoveryOutcome:
    collection_id: str
    files: tuple[DiscoveredFile, ...]
    changes: tuple[SnapshotChange, ...]
    coverage: CoverageReport
    screenings: dict[int, ScreeningResult]
    rejected_pages: tuple[int, ...]


def _serialize_filter(filt: DiscoveryFilter) -> dict:
    spec: dict = {}
    if filt.bbox:
        spec["bbox"] = [filt.bbox.south, filt.bbox.west, filt.bbox.north, filt.bbox.east]
    if filt.radius:
        spec["radius"] = {"lat": filt.radius.center.lat, "lon": filt.radius.center.lon, "radius_m": filt.radius.radius_m}
    if filt.polygon:
        spec["polygon"] = [[v.lat, v.lon] for v in filt.polygon.vertices]
    if filt.category:
        spec["category"] = filt.category
    if filt.uploader:
        spec["uploader"] = filt.uploader
    if filt.date_range:
        spec["date_range"] = {"start": filt.date_range.start, "end": filt.date_range.end}
    if filt.explicit_files:
        spec["explicit_files"] = list(filt.explicit_files)
    return spec


def make_collection_id(name: str, filt: DiscoveryFilter) -> str:
    payload = json.dumps({"name": name, "filter": _serialize_filter(filt)}, sort_keys=True)
    return opaque_identifier("col", payload)


def verify_expected_absent_category(
    repo: DiscoveryRepository,
    source: DiscoverySource,
    title: str,
) -> CategoryExpectation:
    expectation = source.check_category(title)
    repo.record_category_expectation(expectation)
    return expectation


def discover_collection(
    name: str,
    filt: DiscoveryFilter,
    *,
    source: DiscoverySource,
    repo: DiscoveryRepository,
    decoder: MediaDecoder | None = None,
    storage=None,
    detector: LocalPrivacyDetector | None = None,
    telemetry: Telemetry | None = None,
    limits: DecodeLimits | None = None,
    collection_id: str | None = None,
    refresh: bool = False,
    max_subdivision_depth: int = 3,
    clock=None,
) -> DiscoveryOutcome:
    telemetry = telemetry or Disabled()
    detector = detector or _NullDetector()
    now_fn = clock or (lambda: 0.0)
    col_id = collection_id or make_collection_id(name, filt)
    repo.create_collection(col_id, name, _serialize_filter(filt))

    if refresh and hasattr(repo, "reset_checkpoints"):
        repo.reset_checkpoints(col_id)

    pending = repo.pending_checkpoints(col_id)
    if not pending:
        for shard in initial_shards(filt):
            repo.save_checkpoint(col_id, shard, None, "pending")
        pending = repo.pending_checkpoints(col_id)

    all_changes: list[SnapshotChange] = []
    screenings: dict[int, ScreeningResult] = {}
    rejected_pages: list[int] = []

    while pending:
        shard, continuation = pending.pop(0)
        seen_tokens: set[str] = set()
        if continuation:
            seen_tokens.add(json.dumps(continuation, sort_keys=True))

        while True:
            page = source.search_page(shard, continuation)
            if page.dense and shard.bbox is not None and shard.depth < max_subdivision_depth:
                children = [
                    SearchShard(
                        child.key,
                        "geosearch",
                        {"bbox": [child.south, child.west, child.north, child.east]},
                        shard.depth + 1,
                        child,
                    )
                    for child in shard.bbox.subdivide()
                ]
                for child in children:
                    repo.save_checkpoint(col_id, child, None, "pending")
                repo.save_checkpoint(col_id, shard, None, "complete")
                pending = repo.pending_checkpoints(col_id)
                break

            for file in page.files:
                if not filt.matches_record(file):
                    continue
                started = monotonic()
                thumb_path: str | None = None
                privacy_route = Route.LOCAL.value
                security_status = "clear"
                outcome_code = "ingested:metadata_only"

                if decoder is not None and file.image.thumb_url:
                    try:
                        raw = source.fetch_thumbnail(file)
                        sanitized = decoder.decode_and_reencode(raw, limits=limits)
                        if storage is not None:
                            thumb_path = str(storage.store_thumbnail(sanitized.png_bytes))
                        work = Work(FileSnapshot(file.page_id, file.page_rev_id, file.image.sha1))
                        result = screen_image(
                            work,
                            sanitized,
                            detector,
                            decoder,
                            context_text=file.wikitext,
                            now=now_fn(),
                        )
                        screenings[file.page_id] = result
                        privacy_route = result.route.value
                        outcome_code = f"ingested:{result.route.value}"
                    except UnsafeMediaError:
                        security_status = "rejected"
                        privacy_route = Route.HOLD.value
                        outcome_code = "rejected:unsafe_media"
                        rejected_pages.append(file.page_id)

                changes = repo.upsert_file(col_id, file, thumb_path, privacy_route, security_status)
                all_changes.extend(changes)
                elapsed_ms = (monotonic() - started) * 1000.0
                telemetry.ingestion(
                    IngestionMetric(
                        collection_id=col_id,
                        item_id=file.opaque_id,
                        duration_ms=elapsed_ms,
                        outcome=outcome_code,
                    )
                )

            if page.continuation:
                token = json.dumps(page.continuation, sort_keys=True)
                if token in seen_tokens:
                    raise ValueError("Repeated continuation token detected")
                seen_tokens.add(token)
                continuation = page.continuation
                repo.save_checkpoint(col_id, shard, continuation, "running")
            else:
                repo.save_checkpoint(col_id, shard, None, "complete")
                break

    files = tuple(repo.collection_files(col_id))
    with_coords = sum(1 for f in files if f.coordinates is not None)
    without_coords = len(files) - with_coords
    limitations: list[str] = []
    if filt.is_spatial:
        limitations.append(
            "Spatial queries only return files with Commons coordinates; ungeocoded photographs in this area are not included."
        )
    if without_coords > 0:
        limitations.append(
            f"{without_coords} discovered file(s) lack geographic coordinates and cannot be verified spatially."
        )
    repo.update_coverage(col_id, tuple(limitations))
    report = CoverageReport(
        collection_id=col_id,
        total_unique_files=len(files),
        files_with_coordinates=with_coords,
        files_without_coordinates=without_coords,
        spatial_filter_applied=filt.is_spatial,
        limitations=tuple(limitations),
    )
    return DiscoveryOutcome(
        collection_id=col_id,
        files=files,
        changes=tuple(all_changes),
        coverage=report,
        screenings=screenings,
        rejected_pages=tuple(rejected_pages),
    )
