import re
import json
from pathlib import Path

LOCAL = set(json.loads(Path(__file__).with_name("local.json").read_text()))


def in_scope(title):
    name = title.removeprefix("Category:").replace("_", " ").strip().rstrip("\u200e\u200f")
    if name in LOCAL or name in {"Templates related to Singapore", "PD-Singapore", "Singapore Comic Con", "Singapore Changi Airport in art"}:
        return True
    # Require an explicit local qualifier. A nationality alone is insufficient.
    if re.search(r"abroad|overseas|diaspora|international relations|foreign relations|"
                 r"outside Singapore|by country|by continent|by region|"
                 r"\b(?:and|between|from|to) Singapore$|[\u2013\u2014-]Singapore$",
                 name, re.I):
        return False
    name = re.sub(r" by [a-z]+$", "", name)
    return bool(re.search(r"(?:\b(?:in|of|at|over|about) Singapore|, Singapore|\(Singapore\))$", name)
                or re.fullmatch(r"Singapore (?:by media type|in art|\(text\)|River Cruise)", name)
                or name in {"Singapore", "Templates related to Singapore", "Wikivoyage banners of Singapore"})
