"""Backwards-compatible standard-library commands for the Singapore index."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
import time

from scope import HOME, LOCAL, in_scope
from sg_cats.adapters.outbound.category_index import Graph, SQLiteIndex
from sg_cats.adapters.outbound.commons import (
    CommonsClient, USER_AGENT, open_request as urlopen, retry_delay,
)
from sg_cats.application.refresh_categories import build as build_graph, refresh
from sg_cats.domains.categories.model import ROOT, category

DB = HOME / "singapore.sqlite"
SCOPE = "v3:" + sha256(json.dumps(sorted(LOCAL)).encode()).hexdigest()


def index(path):
    return SQLiteIndex(path, in_scope, SCOPE)


def client():
    return CommonsClient(urlopen, time.sleep)


def children(title):
    for item, leaf in client().children(title):
        yield item.title, leaf


def build(path, fetch=children, seed=False):
    build_graph(index(path), client().children if fetch is children else fetch, seed)


def completed(path):
    return index(path).completed()


def ensure(path=DB, force=False, fetch=children):
    source = client()
    if fetch is not children:
        source.children = fetch
    refresh(index(path), source, force)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["ensure", "refresh", "offline", "seed",
                        "ancestors", "descendants", "search", "skipped", "lookup", "live", "promote"])
    parser.add_argument("category", nargs="?", default=ROOT)
    parser.add_argument("--db", type=Path, default=DB)
    args = parser.parse_args()
    path = args.db
    if args.command == "promote":
        from sg_cats.bootstrap import Settings
        from sg_cats.adapters.outbound.database import Database
        from sg_cats.adapters.outbound.graph_store import GraphStore
        settings = Settings.environment()
        with index(path).writer():
            store = GraphStore(Database(settings.profile, settings.location))
            print(store.promote(path, SCOPE))
        return
    if args.command == "live":
        print(json.dumps(vars(client().lookup(args.category))))
        return
    if args.command == "seed" or (args.command == "offline" and not path.exists()):
        data = json.loads((HOME / "seed.json").read_text(encoding="utf-8-sig"))
        try:
            build(path, lambda t: [("Category:"+c, c not in data) for c in data.get(t[9:], [])], True)
        except FileExistsError as exc:
            parser.error(str(exc))
    elif args.command in ("refresh", "ensure"):
        ensure(path, force=args.command == "refresh")
    if not path.exists():
        parser.error("Run offline or ensure first")
    with Graph(path) as graph:
        if args.command == "lookup":
            print(json.dumps(vars(graph.lookup(args.category))))
            return
        if args.command == "skipped":
            for parent, child in graph.skipped(-1):
                print(parent, child, sep=" -> ")
            return
        if args.command == "search":
            for title in graph.search(args.category):
                print(title)
            return
        print("Last full refresh: " + time.ctime(graph.completed) if graph.completed else "Partial cached seed only")
        title = category(args.category)
        print(graph.con.execute("SELECT count(*) FROM nodes").fetchone()[0], "categories")
        print(title)
        direction = args.command if args.command in ("ancestors", "descendants") else "children"
        for child in graph.related(title, direction):
            print(child)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
        sys.exit(f"Category index: {exc}")
