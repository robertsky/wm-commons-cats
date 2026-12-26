from dataclasses import dataclass, field
from enum import Enum
from hashlib import sha256
import json
import math


class ChangeKind(Enum):
    INITIAL = "initial"
    IMAGE_REPLACED = "image_replaced"
    DESCRIPTION_EDITED = "description_edited"
    MEDIAINFO_EDITED = "mediainfo_edited"
    WIKIDATA_EDITED = "wikidata_edited"


class CategoryExpectationStatus(Enum):
    EXPECTED_ABSENT = "expected_absent"
    CONFIRMED_ABSENT = "confirmed_absent"
    CONCURRENTLY_CREATED = "concurrently_created"
    LOOKUP_FAILED = "lookup_failed"


@dataclass(frozen=True)
class GeoPoint:
    lat: float
    lon: float

    def __post_init__(self):
        if not (-90.0 <= self.lat <= 90.0) or not (-180.0 <= self.lon <= 180.0):
            raise ValueError("Invalid geographic coordinate")


@dataclass(frozen=True)
class BoundingBox:
    south: float
    west: float
    north: float
    east: float

    def __post_init__(self):
        if not (-90.0 <= self.south < self.north <= 90.0):
            raise ValueError("Invalid latitude bounds")
        if not (-180.0 <= self.west < self.east <= 180.0):
            raise ValueError("Invalid longitude bounds")

    def contains(self, point: GeoPoint) -> bool:
        return self.south <= point.lat <= self.north and self.west <= point.lon <= self.east

    def subdivide(self) -> tuple["BoundingBox", "BoundingBox", "BoundingBox", "BoundingBox"]:
        mid_lat = (self.south + self.north) / 2.0
        mid_lon = (self.west + self.east) / 2.0
        return (
            BoundingBox(self.south, self.west, mid_lat, mid_lon),
            BoundingBox(self.south, mid_lon, mid_lat, self.east),
            BoundingBox(mid_lat, self.west, self.north, mid_lon),
            BoundingBox(mid_lat, mid_lon, self.north, self.east),
        )

    @property
    def key(self) -> str:
        return f"bbox:{self.south:.6f},{self.west:.6f},{self.north:.6f},{self.east:.6f}"


@dataclass(frozen=True)
class RadiusFilter:
    center: GeoPoint
    radius_m: float

    def __post_init__(self):
        if self.radius_m <= 0 or self.radius_m > 100_000:
            raise ValueError("Radius must be between 0 and 100000 metres")

    def to_bbox(self) -> BoundingBox:
        dlat = self.radius_m / 111_320.0
        cos_lat = max(math.cos(math.radians(self.center.lat)), 1e-6)
        dlon = self.radius_m / (111_320.0 * cos_lat)
        return BoundingBox(
            max(-90.0, self.center.lat - dlat),
            max(-180.0, self.center.lon - dlon),
            min(90.0, self.center.lat + dlat),
            min(180.0, self.center.lon + dlon),
        )

    def contains(self, point: GeoPoint) -> bool:
        return haversine_m(self.center, point) <= self.radius_m


@dataclass(frozen=True)
class PolygonFilter:
    vertices: tuple[GeoPoint, ...]

    def __post_init__(self):
        if len(self.vertices) < 3:
            raise ValueError("Polygon requires at least 3 vertices")

    def to_bbox(self) -> BoundingBox:
        lats = [v.lat for v in self.vertices]
        lons = [v.lon for v in self.vertices]
        return BoundingBox(min(lats), min(lons), max(lats), max(lons))

    def contains(self, point: GeoPoint) -> bool:
        inside = False
        n = len(self.vertices)
        for i in range(n):
            a = self.vertices[i]
            b = self.vertices[(i + 1) % n]
            if ((a.lat > point.lat) != (b.lat > point.lat)):
                x_intersect = (b.lon - a.lon) * (point.lat - a.lat) / (b.lat - a.lat) + a.lon
                if point.lon < x_intersect:
                    inside = not inside
        return inside


@dataclass(frozen=True)
class DateRange:
    start: str | None = None
    end: str | None = None

    def matches(self, timestamp: str | None) -> bool:
        if timestamp is None:
            return self.start is None and self.end is None
        if self.start and timestamp < self.start:
            return False
        if self.end and timestamp > self.end:
            return False
        return True


@dataclass(frozen=True)
class DiscoveryFilter:
    polygon: PolygonFilter | None = None
    radius: RadiusFilter | None = None
    bbox: BoundingBox | None = None
    category: str | None = None
    uploader: str | None = None
    date_range: DateRange | None = None
    explicit_files: tuple[str, ...] = ()

    def __post_init__(self):
        spatial = sum(x is not None for x in (self.polygon, self.radius, self.bbox))
        if spatial > 1:
            raise ValueError("Specify at most one spatial filter per query")
        if not any((self.polygon, self.radius, self.bbox, self.category, self.uploader, self.explicit_files)):
            raise ValueError("Discovery filter requires at least one selector")

    @property
    def is_spatial(self) -> bool:
        return any((self.polygon, self.radius, self.bbox))

    def spatial_bbox(self) -> BoundingBox | None:
        if self.bbox is not None:
            return self.bbox
        if self.radius is not None:
            return self.radius.to_bbox()
        if self.polygon is not None:
            return self.polygon.to_bbox()
        return None

    def matches_record(self, record: "DiscoveredFile") -> bool:
        if self.uploader and record.uploader != self.uploader:
            return False
        if self.date_range and not self.date_range.matches(record.timestamp):
            return False
        if self.is_spatial:
            if record.coordinates is None:
                return False
            if self.bbox and not self.bbox.contains(record.coordinates):
                return False
            if self.radius and not self.radius.contains(record.coordinates):
                return False
            if self.polygon and not self.polygon.contains(record.coordinates):
                return False
        return True


@dataclass(frozen=True)
class SearchShard:
    shard_key: str
    kind: str  # "geosearch", "category", "uploader", "explicit"
    params: dict
    depth: int = 0
    bbox: BoundingBox | None = None


@dataclass(frozen=True)
class ImageVersion:
    sha1: str
    size: int
    width: int
    height: int
    mime: str
    thumb_url: str | None = None


@dataclass(frozen=True)
class MediaInfoVersion:
    entity_id: str
    revision: int
    statements_digest: str
    statements: dict = field(default_factory=dict)


@dataclass(frozen=True)
class WikidataVersion:
    entity_id: str
    revision: int
    digest: str


@dataclass(frozen=True)
class DiscoveredFile:
    page_id: int
    title: str
    page_rev_id: int
    image: ImageVersion
    wikitext: str
    categories: tuple[str, ...] = ()
    uploader: str | None = None
    timestamp: str | None = None
    coordinates: GeoPoint | None = None
    mediainfo: MediaInfoVersion | None = None
    wikidata: WikidataVersion | None = None

    @property
    def opaque_id(self) -> str:
        return opaque_identifier("file", f"{self.page_id}:{self.page_rev_id}:{self.image.sha1}")


@dataclass(frozen=True)
class SnapshotChange:
    page_id: int
    kind: ChangeKind
    old_version: str | None
    new_version: str | None


@dataclass(frozen=True)
class CategoryExpectation:
    title: str
    expected: str = "absent"
    observed: CategoryExpectationStatus = CategoryExpectationStatus.EXPECTED_ABSENT
    page_id: int | None = None


@dataclass(frozen=True)
class CoverageReport:
    collection_id: str
    total_unique_files: int
    files_with_coordinates: int
    files_without_coordinates: int
    spatial_filter_applied: bool
    limitations: tuple[str, ...]


def haversine_m(a: GeoPoint, b: GeoPoint) -> float:
    radius = 6_371_000.0
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    dlat = math.radians(b.lat - a.lat)
    dlon = math.radians(b.lon - a.lon)
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * radius * math.asin(min(1.0, math.sqrt(h)))


def opaque_identifier(prefix: str, material: str) -> str:
    return f"{prefix}_{sha256(material.encode('utf-8')).hexdigest()[:16]}"


def canonical_digest(payload: object) -> str:
    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def initial_shards(filt: DiscoveryFilter) -> list[SearchShard]:
    if filt.explicit_files:
        return [SearchShard("explicit:0", "explicit", {"titles": list(filt.explicit_files)})]
    if filt.is_spatial:
        bbox = filt.spatial_bbox()
        assert bbox is not None
        return [SearchShard(bbox.key, "geosearch", {"bbox": [bbox.south, bbox.west, bbox.north, bbox.east]}, 0, bbox)]
    if filt.category:
        return [SearchShard(f"category:{opaque_identifier('cat', filt.category)}", "category", {"category": filt.category})]
    if filt.uploader:
        return [SearchShard(f"uploader:{opaque_identifier('usr', filt.uploader)}", "uploader", {"uploader": filt.uploader})]
    raise ValueError("Unsupported discovery filter")


def diff_versions(previous: DiscoveredFile | None, current: DiscoveredFile) -> list[SnapshotChange]:
    if previous is None:
        return [SnapshotChange(current.page_id, ChangeKind.INITIAL, None, current.opaque_id)]
    changes: list[SnapshotChange] = []
    if previous.image.sha1 != current.image.sha1:
        changes.append(SnapshotChange(current.page_id, ChangeKind.IMAGE_REPLACED, previous.image.sha1, current.image.sha1))
    if previous.page_rev_id != current.page_rev_id or previous.wikitext != current.wikitext:
        changes.append(
            SnapshotChange(
                current.page_id,
                ChangeKind.DESCRIPTION_EDITED,
                str(previous.page_rev_id),
                str(current.page_rev_id),
            )
        )
    prev_mi = (previous.mediainfo.revision, previous.mediainfo.statements_digest) if previous.mediainfo else None
    curr_mi = (current.mediainfo.revision, current.mediainfo.statements_digest) if current.mediainfo else None
    if prev_mi != curr_mi:
        changes.append(
            SnapshotChange(
                current.page_id,
                ChangeKind.MEDIAINFO_EDITED,
                f"{prev_mi[0]}:{prev_mi[1]}" if prev_mi else None,
                f"{curr_mi[0]}:{curr_mi[1]}" if curr_mi else None,
            )
        )
    prev_wd = (previous.wikidata.revision, previous.wikidata.digest) if previous.wikidata else None
    curr_wd = (current.wikidata.revision, current.wikidata.digest) if current.wikidata else None
    if prev_wd != curr_wd:
        changes.append(
            SnapshotChange(
                current.page_id,
                ChangeKind.WIKIDATA_EDITED,
                f"{prev_wd[0]}:{prev_wd[1]}" if prev_wd else None,
                f"{curr_wd[0]}:{curr_wd[1]}" if curr_wd else None,
            )
        )
    return changes


def evaluate_category_expectation(title: str, live_status: str, page_id: int | None = None) -> CategoryExpectation:
    if live_status == "absent":
        return CategoryExpectation(title, "absent", CategoryExpectationStatus.CONFIRMED_ABSENT, None)
    if live_status in ("exists", "redirect"):
        return CategoryExpectation(title, "absent", CategoryExpectationStatus.CONCURRENTLY_CREATED, page_id)
    return CategoryExpectation(title, "absent", CategoryExpectationStatus.LOOKUP_FAILED, None)
