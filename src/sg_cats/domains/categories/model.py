from dataclasses import dataclass
from enum import Enum
import re


ROOT = "Category:Singapore"


def category(value):
    name = " ".join(value.replace("_", " ").split())
    name = re.sub("^Category:", "", name, flags=re.I).strip()
    if not name or len(name.encode()) > 255 or re.search(r"[\[\]{}|#<>\x00]", name):
        raise ValueError("Expected a single category title")
    return "Category:" + name


class Status(str, Enum):
    EXISTS = "exists"
    REDIRECT = "redirect"
    LOCAL_MISS = "local_miss"
    ABSENT = "absent"
    FAILED = "failed"


@dataclass(frozen=True)
class Category:
    title: str
    status: Status = Status.EXISTS
    description: str = ""
    wikidata: str | None = None
    target: str | None = None


def describe(page):
    """Extract bounded display data. Never expand templates or follow embedded links."""
    title = category(page["title"])
    if page.get("ns") != 14 or page.get("invalid") or page.get("missing"):
        raise ValueError("Unexpected category page")
    qid = page.get("pageprops", {}).get("wikibase_item")
    if not isinstance(qid, str) or not re.fullmatch(r"Q[1-9]\d*", qid):
        qid = None
    revision = (page.get("revisions") or [{}])[0]
    text = revision.get("slots", {}).get("main", {}).get("content", "")[:8192]
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S).strip()
    soft = re.match(r"\{\{\s*(?:category[ _]+redirect|catredirect)\s*\|\s*(?:1\s*=\s*)?([^|{}\n]+)[|}]", text, re.I)
    english = re.search(r"\{\{\s*en\s*\|\s*(?:1\s*=\s*)?([^{}]+)\}\}", text, re.I)
    lead = english[1] if english else text.partition("\n")[0]
    if lead.startswith(("{{", "[[Category:", "#REDIRECT")):
        lead = ""
    target = None
    if soft:
        try:
            target = category(soft[1])
        except ValueError:
            pass
    status = Status.REDIRECT if soft or page.get("redirect") else Status.EXISTS
    return Category(title, status, lead.strip()[:500], qid, target)
