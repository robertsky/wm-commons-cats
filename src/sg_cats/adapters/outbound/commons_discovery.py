from urllib.request import Request

from sg_cats.adapters.outbound.commons import CommonsClient, ENDPOINT, MAX_BYTES, USER_AGENT, open_request
from sg_cats.domains.categories.model import Status
from sg_cats.domains.discovery.model import (
    CategoryExpectation,
    DiscoveredFile,
    GeoPoint,
    ImageVersion,
    MediaInfoVersion,
    SearchShard,
    WikidataVersion,
    canonical_digest,
    evaluate_category_expectation,
)
from sg_cats.domains.discovery.ports import SearchPage

UPLOAD_PREFIX = "https://upload.wikimedia.org/"
ALLOWED_MEDIA_PREFIXES = ("https://upload.wikimedia.org/", "https://thumb.wikimedia.org/")


def _open_media(request, timeout):
    if not request.full_url.startswith(ALLOWED_MEDIA_PREFIXES):
        raise ValueError("Unexpected media destination")
    return open_request.__globals__["build_opener"](open_request.__globals__["NoRedirect"]()).open(
        request, timeout=timeout
    )


def parse_commons_file(page: dict) -> DiscoveredFile | None:
    if page.get("missing") is True or page.get("invalid") is True:
        return None
    if page.get("ns") not in (6, None):
        return None
    page_id = int(page["pageid"])
    title = page["title"]
    revs = page.get("revisions") or []
    rev = revs[0] if revs else {}
    page_rev_id = int(rev.get("revid") or page.get("lastrevid") or 0)
    wikitext = rev.get("slots", {}).get("main", {}).get("content", "")
    imageinfo = (page.get("imageinfo") or [{}])[0]
    image = ImageVersion(
        sha1=str(imageinfo.get("sha1") or ""),
        size=int(imageinfo.get("size") or 0),
        width=int(imageinfo.get("width") or 0),
        height=int(imageinfo.get("height") or 0),
        mime=str(imageinfo.get("mime") or "application/octet-stream"),
        thumb_url=imageinfo.get("thumburl"),
    )
    coords_list = page.get("coordinates") or []
    coords = None
    if coords_list:
        c0 = coords_list[0]
        if "lat" in c0 and "lon" in c0:
            coords = GeoPoint(float(c0["lat"]), float(c0["lon"]))
    categories = tuple(c["title"] for c in (page.get("categories") or []) if "title" in c)
    mediainfo = None
    mi_raw = page.get("mediainfo")
    if isinstance(mi_raw, dict):
        statements = mi_raw.get("statements") or {}
        mediainfo = MediaInfoVersion(
            entity_id=str(mi_raw.get("id") or f"M{page_id}"),
            revision=int(mi_raw.get("lastrevid") or 0),
            statements_digest=canonical_digest(statements),
            statements=statements,
        )
    wikidata = None
    wd_raw = page.get("wikidata")
    if isinstance(wd_raw, dict) and wd_raw.get("id"):
        wikidata = WikidataVersion(
            entity_id=str(wd_raw["id"]),
            revision=int(wd_raw.get("lastrevid") or 0),
            digest=canonical_digest(wd_raw.get("claims") or {}),
        )
    return DiscoveredFile(
        page_id=page_id,
        title=title,
        page_rev_id=page_rev_id,
        image=image,
        wikitext=wikitext,
        categories=categories,
        uploader=imageinfo.get("user") or rev.get("user"),
        timestamp=imageinfo.get("timestamp") or rev.get("timestamp"),
        coordinates=coords,
        mediainfo=mediainfo,
        wikidata=wikidata,
    )


class CommonsDiscoveryAdapter:
    """Serial, policy-compliant Commons discovery adapter."""

    def __init__(self, client: CommonsClient | None = None, media_transport=_open_media, dense_limit: int = 50):
        self.client = client or CommonsClient()
        self.media_transport = media_transport
        self.dense_limit = dense_limit

    def search_page(self, shard: SearchShard, continuation: dict | None = None) -> SearchPage:
        params: dict = {
            "prop": "info|revisions|imageinfo|coordinates|categories",
            "iiprop": "sha1|size|mime|url|user|timestamp",
            "iiurlwidth": 640,
            "rvprop": "ids|content|user|timestamp",
            "rvslots": "main",
            "cllimit": "max",
        }
        if shard.kind == "geosearch":
            south, west, north, east = shard.params["bbox"]
            params.update(generator="geosearch", ggsbbox=f"{north}|{west}|{south}|{east}",
                          ggsnamespace=6, ggslimit=self.dense_limit)
        elif shard.kind == "category":
            params.update(generator="categorymembers", gcmtitle=shard.params["category"],
                          gcmtype="file", gcmlimit=self.dense_limit)
        elif shard.kind == "uploader":
            params.update(generator="allimages", gaistart="", gaiuser=shard.params["uploader"],
                          gailimit=self.dense_limit)
        elif shard.kind == "explicit":
            params.update(titles="|".join(shard.params["titles"]))
        else:
            raise ValueError(f"Unsupported shard kind: {shard.kind}")
        if continuation:
            params.update(continuation)

        data = self.client.query(**params)
        pages = data.get("query", {}).get("pages", [])
        files = tuple(f for p in pages if (f := parse_commons_file(p)) is not None)
        cont = data.get("continue")
        dense = shard.kind == "geosearch" and (len(files) >= self.dense_limit or cont is not None)
        return SearchPage(files=files, continuation=cont, dense=dense)

    def fetch_thumbnail(self, file: DiscoveredFile) -> bytes:
        url = file.image.thumb_url
        if not url or not url.startswith(ALLOWED_MEDIA_PREFIXES):
            raise ValueError("Missing or untrusted thumbnail URL")
        req = Request(url, headers={"User-Agent": USER_AGENT})
        with self.media_transport(req, timeout=45) as resp:
            raw = resp.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Thumbnail exceeds byte limit")
        return raw

    def check_category(self, title: str) -> CategoryExpectation:
        result = self.client.lookup(title)
        if result.status is Status.ABSENT:
            return evaluate_category_expectation(result.title, "absent")
        if result.status in (Status.EXISTS, Status.REDIRECT):
            return evaluate_category_expectation(result.title, result.status.value)
        return evaluate_category_expectation(result.title, "failed")
