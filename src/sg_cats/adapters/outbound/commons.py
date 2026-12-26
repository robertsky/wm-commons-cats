from email.utils import parsedate_to_datetime
from http.client import HTTPException
import json
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, HTTPRedirectHandler, build_opener

from sg_cats.domains.categories.model import Category, Status, category, describe

USER_AGENT = "Singapore categorisation tool. Run by User:Robertsky. Email: contact@robertsky.com"
ENDPOINT = "https://commons.wikimedia.org/w/api.php?"
MAX_BYTES = 8 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def open_request(request, timeout):
    if not request.full_url.startswith(ENDPOINT):
        raise ValueError("Unexpected API destination")
    return build_opener(NoRedirect()).open(request, timeout=timeout)


def retry_delay(exc, attempt):
    headers = getattr(exc, "headers", None)
    value = (headers.get("Retry-After") or "").strip() if headers else ""
    fallback = (60 if getattr(exc, "code", None) == 429 else 5) * 2**attempt
    if value.isascii() and value.isdigit():
        return int(value)
    try:
        deadline = parsedate_to_datetime(value)
        if deadline.tzinfo is not None:
            return max(0, deadline.timestamp() - time.time())
    except (ValueError, TypeError, OverflowError, OSError):
        pass
    return fallback


class CommonsClient:
    def __init__(self, transport=open_request, sleep=time.sleep):
        self.transport = transport
        self.sleep = sleep

    def query(self, **params):
        params.setdefault("prop", "categoryinfo|pageprops|info|revisions")
        if "pageprops" in params["prop"]:
            params.setdefault("ppprop", "wikibase_item")
        if "revisions" in params["prop"]:
            params.setdefault("rvprop", "content")
            params.setdefault("rvslots", "main")
        params.update(action="query", format="json", formatversion=2, maxlag=5)
        request = Request(ENDPOINT + urlencode(params), headers={"User-Agent": USER_AGENT})
        for attempt in range(5):
            self.sleep(.5)
            try:
                with self.transport(request, timeout=45) as response:
                    raw = response.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise ValueError("Response too large")
                data = json.loads(raw)
                if "error" in data:
                    raise RuntimeError("Commons API error")
                if "warnings" in data or not isinstance(data, dict):
                    raise ValueError("Unexpected API response")
                return data
            except (OSError, HTTPException, RuntimeError, json.JSONDecodeError) as exc:
                if isinstance(exc, HTTPError):
                    exc.close()
                    if 300 <= exc.code < 400:
                        raise
                if attempt == 4:
                    raise
                self.sleep(retry_delay(exc, attempt))

    def children(self, title):
        continuation = {}
        seen = set()
        while True:
            data = self.query(generator="categorymembers", gcmtitle=category(title),
                              gcmtype="subcat", gcmlimit=50, **continuation)
            if "query" not in data and not ("batchcomplete" in data or "continue" in data):
                raise ValueError("Missing query results")
            for page in data.get("query", {}).get("pages", []):
                yield describe(page), page.get("categoryinfo", {}).get("subcats") == 0
            if "continue" not in data:
                return
            continuation = data["continue"]
            token = json.dumps(continuation, sort_keys=True)
            if not continuation or set(continuation) - {"continue", "gcmcontinue"} or token in seen:
                raise ValueError("Invalid continuation")
            seen.add(token)

    def lookup(self, title):
        title = category(title)
        try:
            result = self.query(titles=title, redirects=1)["query"]
            page, = result["pages"]
            if page["ns"] != 14 or page.get("invalid"):
                raise ValueError
            canonical = result.get("normalized", [{"to": title}])[-1]["to"]
            if result.get("redirects"):
                target = result["redirects"][-1]["to"]
                if not target.startswith("Category:") or page["title"] != target:
                    raise ValueError
                return Category(title, Status.REDIRECT, target=category(target))
            if page["title"] != canonical:
                raise ValueError
            if page.get("missing") is True:
                if page.get("categoryinfo", {}).get("size", 0):
                    return Category(title, Status.FAILED)
                return Category(title, Status.ABSENT)
            if not page.get("pageid"):
                raise ValueError
            return describe(page)
        except (OSError, HTTPException, RuntimeError, ValueError, KeyError, TypeError, IndexError, AttributeError):
            return Category(title, Status.FAILED)
