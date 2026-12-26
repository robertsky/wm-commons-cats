from dataclasses import replace
from io import BytesIO
import json
import pytest

from sg_cats.adapters.outbound.commons import CommonsClient, ENDPOINT
from sg_cats.adapters.outbound.commons_discovery import CommonsDiscoveryAdapter, UPLOAD_PREFIX
from sg_cats.adapters.outbound.media.decoder import IsolatedMediaDecoder
from sg_cats.adapters.outbound.media.png_codec import encode_png
from sg_cats.application.discover_files import discover_collection, verify_expected_absent_category
from sg_cats.application.observability.ports import IngestionMetric
from sg_cats.bootstrap import Settings, build
from sg_cats.domains.discovery.model import (
    BoundingBox,
    CategoryExpectation,
    CategoryExpectationStatus,
    ChangeKind,
    DiscoveredFile,
    DiscoveryFilter,
    GeoPoint,
    ImageVersion,
    MediaInfoVersion,
    PolygonFilter,
    WikidataVersion,
    canonical_digest,
    evaluate_category_expectation,
)
from sg_cats.domains.discovery.ports import SearchPage
from sg_cats.domains.privacy.classification import ScreeningSignals
from sg_cats.domains.privacy.policies import Route


def _png(r=10, g=20, b=30) -> bytes:
    return encode_png(6, 6, bytes([r, g, b] * 36), color_type=2)


def _file(page_id, title, lat=1.283, lon=103.844, sha1="sha-1", rev=10, wikitext="desc", mi_rev=1, mi_stmt=None, wd_rev=1):
    mi_stmt = mi_stmt or {"P180": ["Q10"]}
    return DiscoveredFile(
        page_id=page_id,
        title=title,
        page_rev_id=rev,
        image=ImageVersion(sha1, 100, 6, 6, "image/png", f"{UPLOAD_PREFIX}thumb_{page_id}.png"),
        wikitext=wikitext,
        categories=("Category:Singapore",),
        uploader="Robertsky",
        timestamp="2026-06-01T12:00:00Z",
        coordinates=GeoPoint(lat, lon) if lat is not None and lon is not None else None,
        mediainfo=MediaInfoVersion(f"M{page_id}", mi_rev, canonical_digest(mi_stmt), mi_stmt),
        wikidata=WikidataVersion("Q10", wd_rev, canonical_digest({"v": wd_rev})),
    )


class _RecordingTelemetry:
    def __init__(self):
        self.metrics: list[IngestionMetric] = []

    def completed(self, elapsed: float) -> None:
        pass

    def ingestion(self, metric: IngestionMetric) -> None:
        self.metrics.append(metric)


class _ClearDetector:
    def inspect(self, image, context_text: str = "") -> ScreeningSignals:
        return ScreeningSignals()


class _FixtureSource:
    def __init__(self, pages_by_shard, thumbs=None, fail_on_call=None, categories=None):
        self.pages_by_shard = pages_by_shard
        self.thumbs = thumbs or {}
        self.fail_on_call = fail_on_call
        self.categories = categories or {}
        self.calls = 0

    def search_page(self, shard, continuation=None):
        self.calls += 1
        if self.fail_on_call and self.calls == self.fail_on_call:
            raise ConnectionError("Simulated interruption")
        key = (shard.shard_key, json.dumps(continuation, sort_keys=True) if continuation else None)
        if key in self.pages_by_shard:
            return self.pages_by_shard[key]
        # Default empty page for subdivided child shards not explicitly populated
        return SearchPage(files=(), continuation=None, dense=False)

    def fetch_thumbnail(self, file):
        return self.thumbs.get(file.page_id, _png())

    def check_category(self, title):
        status = self.categories.get(title, "absent")
        return evaluate_category_expectation(title, status, page_id=888 if status == "exists" else None)


def test_subdivide_paginate_interrupt_resume_and_deduplicate(tmp_path):
    app = build(Settings(location=str(tmp_path / "cat.sqlite"), var_dir=str(tmp_path / "var")))
    decoder = IsolatedMediaDecoder(app.storage)
    telemetry = _RecordingTelemetry()

    bbox = BoundingBox(1.20, 103.80, 1.30, 103.90)
    quads = bbox.subdivide()
    f1 = _file(1, "File:Temple_One.png", 1.22, 103.82)
    f2 = _file(2, "File:Temple_Two.png", 1.27, 103.87)

    # Parent bbox is dense -> subdivides into 4 quads.
    # Quad 0 returns f1 + continuation -> empty page + continuation -> f1 (duplicate!) & f2.
    pages = {
        (bbox.key, None): SearchPage(files=(), continuation=None, dense=True),
        (quads[0].key, None): SearchPage(files=(f1,), continuation={"ggscontinue": "p2"}),
        (quads[0].key, '{"ggscontinue": "p2"}'): SearchPage(files=(), continuation={"ggscontinue": "p3"}),
        (quads[0].key, '{"ggscontinue": "p3"}'): SearchPage(files=(f1, f2), continuation=None),
        # Overlapping quad 3 also returns f2 -> deduplicated!
        (quads[3].key, None): SearchPage(files=(f2,), continuation=None),
    }
    filt = DiscoveryFilter(bbox=bbox)

    # First run interrupts mid-pagination on call 3
    source1 = _FixtureSource(pages, fail_on_call=3)
    with pytest.raises(ConnectionError):
        discover_collection(
            "chinatown", filt, source=source1, repo=app.discovery, decoder=decoder,
            storage=app.storage, detector=_ClearDetector(), telemetry=telemetry,
        )

    # Resume from saved checkpoints without redoing completed shards
    source2 = _FixtureSource(pages)
    outcome = discover_collection(
        "chinatown", filt, source=source2, repo=app.discovery, decoder=decoder,
        storage=app.storage, detector=_ClearDetector(), telemetry=telemetry,
    )
    assert [f.page_id for f in outcome.files] == [1, 2]
    assert outcome.coverage.total_unique_files == 2
    assert outcome.coverage.spatial_filter_applied is True
    assert any("ungeocoded" in note.lower() for note in outcome.coverage.limitations)

    # Telemetry uses opaque IDs and never reveals filenames or coordinates
    assert telemetry.metrics
    for m in telemetry.metrics:
        assert m.duration_ms >= 0.0
        assert m.outcome == "ingested:standard"
        assert "Temple" not in m.collection_id and "Temple" not in m.item_id
        assert "1.22" not in m.collection_id and "1.22" not in m.item_id
        assert "103.82" not in m.collection_id and "103.82" not in m.item_id


def test_independent_changes_missing_coords_and_concurrent_category(tmp_path):
    app = build(Settings(location=str(tmp_path / "cat.sqlite"), var_dir=str(tmp_path / "var")))
    decoder = IsolatedMediaDecoder(app.storage)
    filt = DiscoveryFilter(explicit_files=("File:Building.png", "File:NoGPS.png"))

    f_initial = _file(10, "File:Building.png", 1.28, 103.85, sha1="v1", rev=100, wikitext="v1", mi_rev=1, mi_stmt={"P180": ["Q1"]})
    f_nogps = _file(11, "File:NoGPS.png", None, None, sha1="ng1", rev=200)
    src1 = _FixtureSource({("explicit:0", None): SearchPage(files=(f_initial, f_nogps))})

    res1 = discover_collection("explicit", filt, source=src1, repo=app.discovery, decoder=decoder, storage=app.storage, detector=_ClearDetector())
    assert res1.coverage.files_without_coordinates == 1
    assert any("lack geographic coordinates" in note for note in res1.coverage.limitations)

    # Refresh: MediaInfo statement changed WITHOUT editing file text or image
    f_mi = replace(f_initial, mediainfo=MediaInfoVersion("M10", 2, canonical_digest({"P180": ["Q1", "Q9"]}), {"P180": ["Q1", "Q9"]}))
    src2 = _FixtureSource({("explicit:0", None): SearchPage(files=(f_mi,))})
    res2 = discover_collection("explicit", filt, source=src2, repo=app.discovery, decoder=decoder, storage=app.storage, detector=_ClearDetector(), refresh=True)
    assert [c.kind for c in res2.changes] == [ChangeKind.MEDIAINFO_EDITED]

    # Refresh: Image replaced WITHOUT editing description
    f_img = replace(f_mi, image=replace(f_mi.image, sha1="v2"))
    src3 = _FixtureSource({("explicit:0", None): SearchPage(files=(f_img,))})
    res3 = discover_collection("explicit", filt, source=src3, repo=app.discovery, decoder=decoder, storage=app.storage, detector=_ClearDetector(), refresh=True)
    assert [c.kind for c in res3.changes] == [ChangeKind.IMAGE_REPLACED]

    # Refresh: Description edited WITHOUT replacing image
    f_desc = replace(f_img, page_rev_id=101, wikitext="edited wikitext")
    src4 = _FixtureSource({("explicit:0", None): SearchPage(files=(f_desc,))})
    res4 = discover_collection("explicit", filt, source=src4, repo=app.discovery, decoder=decoder, storage=app.storage, detector=_ClearDetector(), refresh=True)
    assert [c.kind for c in res4.changes] == [ChangeKind.DESCRIPTION_EDITED]

    # Expected absence for new category, then concurrent creation
    exp_absent = verify_expected_absent_category(app.discovery, _FixtureSource({}, categories={"Category:Planned": "absent"}), "Category:Planned")
    assert exp_absent.observed is CategoryExpectationStatus.CONFIRMED_ABSENT
    exp_created = verify_expected_absent_category(app.discovery, _FixtureSource({}, categories={"Category:Planned": "exists"}), "Category:Planned")
    assert exp_created.observed is CategoryExpectationStatus.CONCURRENTLY_CREATED
    assert app.discovery.category_expectation("Category:Planned").observed is CategoryExpectationStatus.CONCURRENTLY_CREATED


def test_commons_discovery_adapter_offline_fixture():
    calls = []
    payload = {
        "query": {
            "pages": [
                {
                    "pageid": 55,
                    "ns": 6,
                    "title": "File:Merlion.png",
                    "revisions": [{"revid": 550, "user": "Robertsky", "timestamp": "2026-01-01T00:00:00Z", "slots": {"main": {"content": "Merlion"}}}],
                    "imageinfo": [{"sha1": "abc", "size": 500, "width": 10, "height": 10, "mime": "image/png", "thumburl": UPLOAD_PREFIX + "m.png"}],
                    "coordinates": [{"lat": 1.2868, "lon": 103.8545}],
                    "categories": [{"title": "Category:Merlion"}],
                }
            ]
        }
    }

    def transport(req, timeout):
        assert req.full_url.startswith(ENDPOINT)
        assert "User:Robertsky" in req.get_header("User-agent")
        calls.append(req.full_url)
        return BytesIO(json.dumps(payload).encode())

    client = CommonsClient(transport=transport, sleep=lambda _: None)
    adapter = CommonsDiscoveryAdapter(client=client, media_transport=lambda req, timeout: BytesIO(_png()))
    filt = DiscoveryFilter(category="Category:Merlion")
    from sg_cats.domains.discovery.model import initial_shards

    page = adapter.search_page(initial_shards(filt)[0])
    assert len(page.files) == 1
    assert page.files[0].page_id == 55
    assert page.files[0].coordinates == GeoPoint(1.2868, 103.8545)
    assert adapter.fetch_thumbnail(page.files[0]).startswith(b"\x89PNG")
    assert len(calls) == 1
