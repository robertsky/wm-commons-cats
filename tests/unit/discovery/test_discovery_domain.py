from dataclasses import replace
import pytest

from sg_cats.domains.discovery.model import (
    BoundingBox,
    CategoryExpectationStatus,
    ChangeKind,
    DateRange,
    DiscoveredFile,
    DiscoveryFilter,
    GeoPoint,
    ImageVersion,
    MediaInfoVersion,
    PolygonFilter,
    RadiusFilter,
    WikidataVersion,
    canonical_digest,
    diff_versions,
    evaluate_category_expectation,
)


def _sample_file(**overrides) -> DiscoveredFile:
    base = DiscoveredFile(
        page_id=101,
        title="File:Chinatown_Shophouse.png",
        page_rev_id=1001,
        image=ImageVersion("sha1-aaa", 1024, 64, 64, "image/png", "https://upload.wikimedia.org/thumb.png"),
        wikitext="{{Information|description=Chinatown}}",
        categories=("Category:Chinatown, Singapore",),
        uploader="Robertsky",
        timestamp="2026-05-01T08:00:00Z",
        coordinates=GeoPoint(1.2834, 103.8439),
        mediainfo=MediaInfoVersion("M101", 5001, canonical_digest({"P180": ["Q1"]}), {"P180": ["Q1"]}),
        wikidata=WikidataVersion("Q1", 9001, canonical_digest({"labels": {"en": "Chinatown"}})),
    )
    return replace(base, **overrides)


def test_filter_validation_and_matching():
    with pytest.raises(ValueError):
        DiscoveryFilter()
    with pytest.raises(ValueError):
        DiscoveryFilter(
            bbox=BoundingBox(1.2, 103.8, 1.3, 103.9),
            radius=RadiusFilter(GeoPoint(1.28, 103.84), 500),
        )

    f = _sample_file()
    poly = PolygonFilter((
        GeoPoint(1.280, 103.840),
        GeoPoint(1.280, 103.850),
        GeoPoint(1.290, 103.850),
        GeoPoint(1.290, 103.840),
    ))
    assert DiscoveryFilter(polygon=poly).matches_record(f)
    assert not DiscoveryFilter(polygon=poly).matches_record(replace(f, coordinates=GeoPoint(1.35, 103.90)))
    assert not DiscoveryFilter(polygon=poly).matches_record(replace(f, coordinates=None))

    rad = RadiusFilter(GeoPoint(1.2834, 103.8439), 200)
    assert DiscoveryFilter(radius=rad).matches_record(f)
    assert not DiscoveryFilter(radius=rad).matches_record(replace(f, coordinates=GeoPoint(1.30, 103.84)))

    filt = DiscoveryFilter(
        category="Category:Chinatown, Singapore",
        uploader="Robertsky",
        date_range=DateRange("2026-01-01T00:00:00Z", "2026-12-31T23:59:59Z"),
    )
    assert filt.matches_record(f)
    assert not filt.matches_record(replace(f, uploader="OtherUser"))
    assert not filt.matches_record(replace(f, timestamp="2025-01-01T00:00:00Z"))


def test_bbox_subdivision():
    box = BoundingBox(1.2, 103.8, 1.4, 104.0)
    quads = box.subdivide()
    assert len(quads) == 4
    assert len({q.key for q in quads}) == 4
    assert any(q.contains(GeoPoint(1.25, 103.85)) for q in quads)
    assert any(q.contains(GeoPoint(1.35, 103.95)) for q in quads)


def test_independent_version_diffing():
    f0 = _sample_file()
    assert [c.kind for c in diff_versions(None, f0)] == [ChangeKind.INITIAL]

    # Change MediaInfo statement without editing file text or image
    new_mi = MediaInfoVersion("M101", 5002, canonical_digest({"P180": ["Q1", "Q2"]}), {"P180": ["Q1", "Q2"]})
    f_mi = replace(f0, mediainfo=new_mi)
    assert [c.kind for c in diff_versions(f0, f_mi)] == [ChangeKind.MEDIAINFO_EDITED]

    # Replace image without editing description
    f_img = replace(f0, image=replace(f0.image, sha1="sha1-bbb"))
    assert [c.kind for c in diff_versions(f0, f_img)] == [ChangeKind.IMAGE_REPLACED]

    # Edit description without replacing image
    f_desc = replace(f0, page_rev_id=1002, wikitext="Updated description")
    assert [c.kind for c in diff_versions(f0, f_desc)] == [ChangeKind.DESCRIPTION_EDITED]

    # Edit Wikidata entity independently
    f_wd = replace(f0, wikidata=WikidataVersion("Q1", 9002, "new-digest"))
    assert [c.kind for c in diff_versions(f0, f_wd)] == [ChangeKind.WIKIDATA_EDITED]


def test_category_expectation_concurrent_creation():
    absent = evaluate_category_expectation("Category:New_HDB_Block", "absent")
    assert absent.observed is CategoryExpectationStatus.CONFIRMED_ABSENT

    created = evaluate_category_expectation("Category:New_HDB_Block", "exists", page_id=777)
    assert created.observed is CategoryExpectationStatus.CONCURRENTLY_CREATED
    assert created.page_id == 777

    failed = evaluate_category_expectation("Category:New_HDB_Block", "failed")
    assert failed.observed is CategoryExpectationStatus.LOOKUP_FAILED
