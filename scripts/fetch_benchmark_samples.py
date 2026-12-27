"""Fetch real Commons thumbnails serially for offline Phase 3 sample fixtures.

Follows DECISIONS.md Commons request policy (User-Agent, serial requests, maxlag=5,
no redirects to untrusted hosts). Portrait/group/masking privacy fixtures remain synthetic
per ADR 0005 so identifiable people are not stored in Git.
"""
import json
from pathlib import Path
import struct
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

USER_AGENT = "Singapore categorisation tool. Run by User:Robertsky. Email: contact@robertsky.com"
API = "https://commons.wikimedia.org/w/api.php?"
ALLOWED_MEDIA_PREFIXES = ("https://upload.wikimedia.org/", "https://thumb.wikimedia.org/")

# Map example_id -> (category_to_search, index_in_category)
TARGETS = {
    "ex_lm_01": ("Category:Merlion Park", 0),
    "ex_lm_02": ("Category:Merlion Park", 1),
    "ex_hdb_01": ("Category:Toa Payoh", 0),
    "ex_shop_01": ("Category:Shophouses in Chinatown, Singapore", 0),
    "ex_road_01": ("Category:Orchard Road, Singapore", 0),
    "ex_rel_01": ("Category:Sri Mariamman Temple, Singapore", 0),
    "ex_sign_01": ("Category:Plaques in Singapore", 0),
    "ex_park_01": ("Category:Singapore Botanic Gardens", 0),
    "ex_sky_01": ("Category:Skylines of Singapore", 0),
    "ex_int_01": ("Category:Jewel Changi Airport", 0),
    "ex_amb_01": ("Category:Raffles Hotel", 0),
    "ex_unk_01": ("Category:Buildings in Singapore", 0),
    "priv_memorial_01": ("Category:Lim Bo Seng Memorial", 0),
}


def api_get(**params) -> dict:
    params.update(action="query", format="json", formatversion=2, maxlag=5)
    time.sleep(0.6)
    req = Request(API + urlencode(params), headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=30) as resp:
        return json.loads(resp.read(4 * 1024 * 1024))


def strip_jpeg_metadata(raw: bytes) -> bytes:
    """Keep only essential JPEG image segments (strip APP1 EXIF, APPx, COM, and trailing bytes)."""
    if not raw.startswith(b"\xff\xd8"):
        return raw
    out = bytearray(b"\xff\xd8")
    pos = 2
    while pos + 2 <= len(raw):
        if raw[pos] != 0xFF:
            break
        while pos < len(raw) and raw[pos] == 0xFF:
            pos += 1
        if pos >= len(raw):
            break
        marker = raw[pos]
        pos += 1
        if marker == 0xD9:  # EOI
            out.extend(b"\xff\xd9")
            break
        if marker == 0xDA:  # SOS -> rest until EOI is entropy-coded scan data
            eoi = raw.rfind(b"\xff\xd9", pos)
            if eoi == -1:
                out.extend(b"\xff\xda" + raw[pos:] + b"\xff\xd9")
            else:
                out.extend(b"\xff\xda" + raw[pos : eoi + 2])
            break
        if pos + 2 > len(raw):
            break
        seg_len = struct.unpack(">H", raw[pos : pos + 2])[0]
        seg = raw[pos : pos + seg_len]
        pos += seg_len
        # Drop APP1..APP15 (EXIF/XMP/IPTC) and COM (0xFE); keep JFIF APP0 (0xE0) and quantization/Huffman/SOF
        if marker == 0xFE or (0xE1 <= marker <= 0xEF):
            continue
        out.append(0xFF)
        out.append(marker)
        out.extend(seg)
    return bytes(out)


def fetch_category_files(cat_title: str, limit: int = 8) -> list[dict]:
    data = api_get(
        generator="categorymembers",
        gcmtitle=cat_title,
        gcmtype="file",
        gcmlimit=limit,
        prop="imageinfo|categories",
        iiprop="url|mime|sha1",
        iiurlwidth=320,
        clshow="!hidden",
        cllimit=50,
    )
    pages = sorted(data.get("query", {}).get("pages", []), key=lambda p: p.get("pageid", 0))
    usable = []
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        mime = ii.get("mime", "")
        thumb = ii.get("thumburl", "")
        if mime in ("image/jpeg", "image/png") and thumb.startswith(ALLOWED_MEDIA_PREFIXES):
            usable.append(p)
    return usable


def download_thumb(url: str) -> bytes:
    if not url.startswith(ALLOWED_MEDIA_PREFIXES):
        raise ValueError(f"Untrusted thumbnail URL: {url}")
    time.sleep(0.6)
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=30) as resp:
        return resp.read(4 * 1024 * 1024)


def main():
    import sys

    only = set(sys.argv[1:])
    root = Path("benchmarks/v1")
    img_dir = root / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    cache: dict[str, list[dict]] = {}

    for fname in ("sample_examples.json", "privacy_fixtures.json"):
        path = root / fname
        data = json.loads(path.read_text("utf-8"))
        for ex in data["examples"]:
            ex_id = ex["example_id"]
            if ex_id not in TARGETS or (only and ex_id not in only):
                continue
            cat_title, idx = TARGETS[ex_id]
            if cat_title not in cache:
                cache[cat_title] = fetch_category_files(cat_title)
            pages = cache[cat_title]
            if idx >= len(pages):
                print(f"WARN: no file at index {idx} for {ex_id} in {cat_title}")
                continue
            page = pages[idx]
            ii = page["imageinfo"][0]
            raw = download_thumb(ii["thumburl"])
            is_png = raw.startswith(b"\x89PNG")
            ext = ".png" if is_png else ".jpg"
            clean = raw if is_png else strip_jpeg_metadata(raw)
            # Remove old synthetic file if extension changed
            for old_ext in (".png", ".jpg", ".jpeg"):
                old_file = img_dir / (ex_id + old_ext)
                if old_file.exists() and old_ext != ext:
                    old_file.unlink()
            out_name = ex_id + ext
            (img_dir / out_name).write_bytes(clean)
            ex["page_id"] = int(page["pageid"])
            ex["file_title"] = page["title"]
            ex["image_file"] = out_name
            ex["existing_categories"] = [c["title"] for c in page.get("categories", [])[:5]]
            print(f"Fetched {ex_id}: {page['title']} (page_id={page['pageid']}, {len(clean)} bytes -> {out_name})")
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
