import json
from pathlib import Path
import sys

HOME = Path(__file__).resolve().parent
sys.path.insert(0, str(HOME / "src"))
from sg_cats.domains.categories.scope import in_scope as matches

LOCAL = frozenset(json.loads((HOME / "local.json").read_text(encoding="utf-8-sig")))


def in_scope(title):
    return matches(title, LOCAL)
