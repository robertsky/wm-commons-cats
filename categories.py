from scope import in_scope
import argparse
from email.utils import parsedate_to_datetime
import json
import os
from pathlib import Path
import sqlite3
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

HOME = Path(__file__).resolve().parent
DB = HOME / "singapore.sqlite"
ROOT = "Category:Singapore"
USER_AGENT = "Singapore categorisation tool. Run by User:Robertsky. Email: contact@robertsky.com"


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


def children(title):
    params = dict(action="query", format="json", formatversion=2,
                  generator="categorymembers", gcmtitle=title, gcmtype="subcat",
                  gcmlimit=500, prop="categoryinfo", maxlag=5)
    while True:
        url = "https://commons.wikimedia.org/w/api.php?" + urlencode(params)
        req = Request(url, headers={"User-Agent": USER_AGENT})
        for attempt in range(5):
            time.sleep(0.5)
            try:
                with urlopen(req, timeout=45) as response:
                    data = json.load(response)
                if "error" in data:
                    raise RuntimeError(data["error"])
                if "warnings" in data:
                    raise ValueError(data["warnings"])
                break
            except (OSError, RuntimeError, json.JSONDecodeError) as exc:
                if isinstance(exc, HTTPError):
                    exc.close()
                if attempt == 4:
                    raise
                time.sleep(retry_delay(exc, attempt))
        for page in data.get("query", {}).get("pages", []):
            yield page["title"], page.get("categoryinfo", {}).get("subcats") == 0
        if "continue" not in data:
            return
        params.update(data["continue"])


def build(path, fetch=children, seed=False):
    stage = path.with_suffix(".seed.partial" if seed else ".partial")
    con = sqlite3.connect(stage)
    try:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS nodes(title TEXT PRIMARY KEY, depth INTEGER, done INTEGER);
        CREATE INDEX IF NOT EXISTS queue ON nodes(done, depth);
        CREATE TABLE IF NOT EXISTS edges(parent TEXT, child TEXT, PRIMARY KEY(parent, child));
        CREATE INDEX IF NOT EXISTS reverse_edges ON edges(child);
        CREATE TABLE IF NOT EXISTS skipped(parent TEXT, child TEXT, PRIMARY KEY(parent,child));
        CREATE TABLE IF NOT EXISTS metadata(completed REAL);
        """)
        if con.execute("PRAGMA user_version").fetchone()[0] != 2:
            with con:
                con.execute("DELETE FROM nodes")
                con.execute("DELETE FROM edges")
                con.execute("PRAGMA user_version=2")
        with con:
            con.execute("INSERT OR IGNORE INTO nodes VALUES (?,0,0)", (ROOT,))
        while row := con.execute("SELECT title,depth FROM nodes WHERE done=0 ORDER BY depth LIMIT 1").fetchone():
            title, depth = row
            items = list(fetch(title))
            with con:
                for child, leaf in items:
                    if not in_scope(child):
                        con.execute("INSERT OR IGNORE INTO skipped VALUES (?,?)", (title, child))
                        continue
                    con.execute("INSERT OR IGNORE INTO nodes VALUES (?,?,?)", (child, depth+1, leaf))
                    con.execute("INSERT OR IGNORE INTO edges VALUES (?,?)", (title, child))
                con.execute("UPDATE nodes SET done=1 WHERE title=?", (title,))
        with con:
            con.execute("DELETE FROM metadata")
            con.execute("INSERT INTO metadata VALUES (?)", (None if seed else time.time(),))
    finally:
        con.close()
    os.replace(stage, path)


def completed(path):
    if not path.exists():
        return None
    con = sqlite3.connect(path)
    try:
        if con.execute("PRAGMA user_version").fetchone()[0] != 2:
            return None
        return con.execute("SELECT completed FROM metadata").fetchone()[0]
    finally:
        con.close()


def ensure(path=DB, force=False, fetch=children):
    stamp = completed(path)
    if force or stamp is None or time.time()-stamp > 86400:
        build(path, fetch)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["ensure", "refresh", "offline", "seed"])
    parser.add_argument("category", nargs="?", default=ROOT)
    args = parser.parse_args()
    if args.command == "seed" or (args.command == "offline" and not DB.exists()):
        if DB.exists() or DB.with_suffix(".partial").exists():
            parser.error("Refusing to overwrite a snapshot or pending crawl")
        data = json.loads((HOME / "seed.json").read_text(encoding="utf-8-sig"))
        build(DB, lambda t: [("Category:"+c, c not in data) for c in data.get(t[9:], [])], True)
    elif args.command != "offline":
        ensure(force=args.command == "refresh")
    stamp = completed(DB)
    print("Last full refresh: " + time.ctime(stamp) if stamp else "Partial cached seed only")
    con = sqlite3.connect(DB)
    title = "Category:" + args.category.removeprefix("Category:").replace("_", " ")
    print(con.execute("SELECT count(*) FROM nodes").fetchone()[0], "categories")
    print(title)
    for child, in con.execute("SELECT child FROM edges WHERE parent=? ORDER BY child", (title,)):
        print(child)
    con.close()


if __name__ == "__main__":
    main()

