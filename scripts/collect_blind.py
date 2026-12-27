"""Serial Commons collection. Install the project test extra and Pillow first.

Run from the repository root. Resume with the same cache and source manifest.
Stage manually rejected page IDs in var/blind/exclude.json before refilling.
"""
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx
from fetch_benchmark_samples import API, USER_AGENT
from sg_cats.domains.evaluation.model import INITIAL_SUBJECT_MIX

ROOT = Path("benchmarks/v1")
CACHE = Path("var/blind")
SOURCES = ROOT / "blind_sources.json"
QUEUE = ROOT / "blind_queue.json"
POOLS = {
    "landmarks": "Merlion Park|Marina Bay Sands|Singapore Flyer|Esplanade - Theatres on the Bay|Raffles Hotel|Victoria Theatre and Concert Hall|The Fullerton Hotel Singapore|National Gallery Singapore",
    "ordinary_buildings_hdb": "|".join("Housing and Development Board flats in " + place for place in
        ["Toa Payoh", "Tampines", "Bedok", "Queenstown", "Ang Mo Kio", "Yishun", "Punggol", "Woodlands", "Bishan", "Sengkang"]),
    "shophouses": "Shophouses in Chinatown, Singapore|Shophouses in Singapore|Shophouses in Little India, Singapore|Shophouses in Kampong Glam|Shophouses in Geylang|Shophouses in Katong",
    "roads_infrastructure": "Orchard Road, Singapore|Bus stops in Singapore|Road markings in Singapore|Pedestrian crossings in Singapore|Esplanade Bridge|Streets in Singapore|North Bridge Road, Singapore",
    "religious_buildings": "Sri Mariamman Temple, Singapore|Buddha Tooth Relic Temple and Museum|Sultan Mosque, Singapore|St Andrew's Cathedral, Singapore|Thian Hock Keng|Sri Veeramakaliamman Temple|Armenian Church, Singapore",
    "signs_plaques_inscriptions": "Plaques in Singapore|Street signs in Singapore|Signs in Singapore|Information boards in Singapore|Road signs in Singapore",
    "parks_natural_features": "Singapore Botanic Gardens|East Coast Park|Fort Canning Park|Bishan-Ang Mo Kio Park|MacRitchie Reservoir|Gardens by the Bay",
    "skylines_distant": "Skylines of Singapore|Skylines of the Central Business District, Singapore|Panoramics of Marina Bay, Singapore|Night skylines in Singapore|Evening skylines in Singapore",
    "interiors": "Interior of the National Gallery Singapore|Interior of the Esplanade - Theatres on the Bay|Interior of Singapore Changi Airport|Interior of the National Museum of Singapore|The Rain Vortex|Interior of Capitol Piazza|Interior of ION Orchard|Interior of Sim Lim Square|Interior of Raffles City|Interior of HarbourFront Centre",
    "ambiguous_metadata": "Unidentified locations in Singapore",
    "unknown_subjects": "Unidentified buildings in Singapore|Unidentified plants in Singapore|Unidentified insects of Singapore|Unidentified locations in Singapore",
}
worker = """
from PIL import Image, ImageOps
import sys,io
im=Image.open(io.BytesIO(sys.stdin.buffer.read()),formats=['JPEG'])
assert 160 <= min(im.size) and max(im.size)<=2400 and im.width*im.height<=2000000
im=ImageOps.exif_transpose(im).convert('RGB')
im.thumbnail((640,640))
im.info.clear()
im.save(sys.stdout.buffer,'JPEG',quality=91)
"""


def save(path, data):
    tmp = path.with_suffix(".partial")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf8")
    for attempt in range(10):
        try:
            tmp.replace(path)
            break
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.25)


def get(client, url, params=None):
    for retry in range(5):
        try:
            with client.stream("GET", url, params=params) as r:
                if r.status_code == 200:
                    body = bytearray()
                    for chunk in r.iter_bytes():
                        body.extend(chunk)
                        if len(body) > 12_000_000:
                            raise ValueError("oversize response")
                    if not params:
                        return body
                    data = json.loads(body)
                    if "error" not in data:
                        return data
                    if data["error"]["code"] != "maxlag":
                        raise ValueError(data["error"])
                elif r.status_code != 429 and r.status_code < 500:
                    r.raise_for_status()
                header = r.headers.get("Retry-After", "")
                try:
                    delay = int(header) if header.isdigit() else max(0, parsedate_to_datetime(header).timestamp()-time.time())
                except (ValueError, TypeError, OverflowError):
                    delay = (60 if r.status_code == 429 else 5) * 2**retry
        except httpx.TransportError:
            delay = 2**retry
        if retry == 4:
            raise RuntimeError("retry limit, checkpoint retained")
        print("retry in", delay, flush=True)
        time.sleep(delay)


def pool(client, name):
    params = dict(action="query", format="json", formatversion=2, maxlag=5,
                  generator="categorymembers", gcmtitle="Category:"+name, gcmtype="file",
                  gcmlimit=50, prop="imageinfo|info", iiprop="url|mime|sha1|timestamp|extmetadata",
                  iiextmetadatafilter="Artist|LicenseShortName|LicenseUrl|ImageDescription", iiurlwidth=500)
    key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
    path = CACHE / (key+".json")
    state = json.loads(path.read_bytes()) if path.exists() else {"pages": [], "continue": {}}
    while state["continue"] is not None and len(state["pages"]) < 100:
        data = get(client, API, params | state["continue"])
        for page in data.get("query", {}).get("pages", []):
            ii = (page.get("imageinfo") or [{}])[0]
            if not page.get("lastrevid") or ii.get("mime") != "image/jpeg" or not ii.get("thumburl"):
                continue
            meta = ii.get("extmetadata", {})
            state["pages"].append(dict(page_id=page["pageid"], file_title=page["title"],
                revision=page["lastrevid"], source_category=name, sha1=ii["sha1"],
                timestamp=ii["timestamp"], thumbnail=ii["thumburl"],
                metadata={k: v["value"] for k,v in meta.items()}))
        state["continue"] = data.get("continue")
        state["retrieved_at"] = datetime.now(timezone.utc).isoformat()
        save(path,state)
    print(name, len(state["pages"]), flush=True)
    return [p | {"retrieved_at":state["retrieved_at"]} for p in state["pages"]]


def main():
    CACHE.mkdir(parents=True,exist_ok=True)
    old = json.loads((ROOT/"sample_examples.json").read_bytes())["examples"]
    rows = json.loads(SOURCES.read_bytes()) if SOURCES.exists() else []
    exclusions = CACHE/"exclude.json"
    rejected = set(json.loads(exclusions.read_bytes())) if exclusions.exists() else set()
    # Only move local derivatives that still match the collector's checkpoint.
    for row in rows:
        if row["page_id"] in rejected:
            path = ROOT/"images"/(row["example_id"]+".jpg")
            if path.exists():
                if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
                    raise ValueError("modified thumbnail")
                path.replace(CACHE/path.name)
    rows = [row for row in rows if row["page_id"] not in rejected]
    target = Counter({k.value:v for k,v in INITIAL_SUBJECT_MIX.items()})
    target.subtract(e["subject_type"] for e in old+rows)
    seen = {e["page_id"] for e in old+rows} | rejected
    hashes = {e["sha1"] for e in rows}
    with httpx.Client(headers={"User-Agent":USER_AGENT}, timeout=30) as client:
        for kind,names in POOLS.items():
            if target[kind]<=0:
                continue
            groups=[]
            for name in names.split("|"):
                pages = pool(client,name)
                random.Random(name).shuffle(pages)
                groups.append(pages)
            while target[kind]>0 and any(groups):
                for group in groups:
                    if not group or not target[kind]:
                        continue
                    page=group.pop()
                    url=page["thumbnail"]
                    if page["page_id"] in seen or page["sha1"] in hashes:
                        continue
                    if page["file_title"].startswith("File:At East Coast Park, Singapore 2023"):
                        continue
                    if not all(page["metadata"].get(k) for k in ("Artist", "LicenseShortName")):
                        continue
                    if not re.match(r"^https://(upload|thumb)\.wikimedia\.org/",url):
                        continue
                    if re.search(r"\b(map|logo|portrait|diagram|plan|selfie|drawing|illustration|postcard)\b",page["file_title"],re.I):
                        continue
                    try:
                        raw=get(client,url)
                        result=subprocess.run([sys.executable,"-I","-c",worker],input=raw,
                            capture_output=True,timeout=10,env={k:os.environ[k] for k in ("SYSTEMROOT","WINDIR") if k in os.environ})
                    except (httpx.HTTPStatusError,subprocess.TimeoutExpired,ValueError) as err:
                        print(type(err).__name__,page["page_id"],flush=True)
                        continue
                    if result.returncode or not result.stdout.startswith(b"\xff\xd8"):
                        print("rejected",page["page_id"],flush=True)
                        continue
                    digest=hashlib.sha256(result.stdout).hexdigest()
                    key="blind_"+digest[:16]
                    if any(e["example_id"]==key for e in rows):
                        continue
                    (ROOT/"images"/(key+".jpg")).write_bytes(result.stdout)
                    rows.append(page | dict(subject_type=kind,example_id=key,sha256=digest))
                    seen.add(page["page_id"])
                    hashes.add(page["sha1"])
                    target[kind]-=1
                    save(SOURCES,rows)
                    if len(rows)%10==0:
                        print("saved",len(rows),kind,flush=True)
            print("remaining",kind,target[kind],flush=True)
    save(SOURCES,rows)
    if any(target.values()):
        raise SystemExit(str(target))
    save(QUEUE,{"version":"v1","pending":[dict(example_id=k,image_file=k+".jpg",restricted=True,
        inherited_label_checked=False) for k in sorted(r["example_id"] for r in rows)]})


if __name__ == "__main__":
    main()
