import argparse
import json
import logging
from sg_cats.adapters.outbound.fixture import SAMPLE
from sg_cats.shared.records import Conflict
from .scheduler import tick


def main():
    from sg_cats.bootstrap import build
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["run", "status", "serve"])
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("Choose a port between 1024 and 65535")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    app = build()
    if args.command == "serve":
        import uvicorn
        from .api import create_api
        uvicorn.run(create_api(app, args.port), host="127.0.0.1", port=args.port,
                    proxy_headers=False, access_log=False)
        return
    if args.command == "run":
        tick(app)
    try:
        snapshot = app.jobs.snapshot(SAMPLE.key)
    except Conflict:
        snapshot = {"state": "empty", "history": []}
    print(json.dumps(snapshot, indent=2))
