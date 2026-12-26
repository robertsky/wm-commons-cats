# Singapore Commons Categoriser

The goal is to help Wikimedia Commons contributors find photographs taken in Singapore and suggest categories for the subjects visible in each image.

The Python crawler builds a searchable SQLite graph of [Category:Singapore](https://commons.wikimedia.org/wiki/Category:Singapore) and its subcategories. You can inspect ancestry, audit skipped branches and verify individual titles on Commons. Phase 0 also includes a separate offline review exercise. Live image analysis, the full review workspace and publishing remain on the [roadmap](doc/implementation.md).

## Run the Phase 0 exercise

From the repository root in PowerShell, install once and start the loopback server.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test,postgresql]"
.\.venv\Scripts\python.exe -m sg_cats serve
```

Open [127.0.0.1:8765](http://127.0.0.1:8765), click **Run fixture** and approve or reject the synthetic proposal. Stop with Ctrl+C. Restarting preserves the decision. This trusts local processes and requires no login. Never expose it through a tunnel or proxy.

The fixture uses a fixed observation without a photograph, AI credentials or Wikimedia calls. The CLI commands `python -m sg_cats run` and `python -m sg_cats status` use the same catalogue when run with the virtual environment's interpreter. Set `SG_CATS_DB` to a new path to start a separate exercise. The default is `var/db/catalogue.sqlite` relative to the working directory. Leave the crawler's `singapore.sqlite` separate.

For the PostgreSQL trial set `SG_CATS_PROFILE=postgresql` and provide `SG_CATS_DSN` via the environment for a dedicated database with PostGIS enabled. Missing configuration fails without switching to SQLite. Do not use a live database.

Run `.\.venv\Scripts\python.exe -m pytest -q tests test_categories.py`. To include the PostgreSQL contracts, set `SG_CATS_TEST_DSN` to a disposable PostGIS database with permission to create test schemas and the default search path. Tests create and remove a unique schema per case. Without this variable the PostgreSQL cases skip. Neither optional AI SDK is needed.

## Browse categories offline

Use Python 3.10 or newer. The crawler uses only the standard library. Run these commands from the repository root.

```sh
python categories.py offline
python categories.py offline "Geography of Singapore"
```

The first command lists the direct children of Singapore. The second lists the direct children of a specific category, including `Category:Bodies of water in Singapore` in the bundled sample.

If no database or crawl is present, the first offline query builds `singapore.sqlite` from [seed.json](seed.json). The seed covers selected branches and has no freshness timestamp. An empty result can mean the seed lacks that branch.

## Explore and verify categories

Run these commands from the repository root after the first offline query. Only `live` contacts Commons.

```sh
python categories.py search "geography of Singapore"
python categories.py ancestors "Bodies of water in Singapore"
python categories.py descendants "Geography of Singapore"
python categories.py skipped
python categories.py lookup "Geography of Singapore"
python categories.py live "Geography of Singapore"
```

Search returns up to 50 literal title matches. Recursive queries return each reachable title once and omit the start title. The skipped report shows parent and rejected child pairs. See the [initial audit](doc/category-index.md).

The JSON lookup states are `exists`, `redirect`, `local_miss`, `absent` and `failed`. Only a live response can confirm absence. A local hit means the title was indexed. Legacy and seed indexes lack page details. A redirect target is a suggestion to check separately. A failed lookup must be retried or deferred.

## Update the index from Commons

Before running a live crawl under another account, change `USER_AGENT` in [categories.py](categories.py) to identify the operator. Run one writer at a time and close database readers on Windows before replacing the snapshot.

| Command | Behaviour |
| --- | --- |
| `python categories.py ensure` | Refresh if the last full crawl is missing or more than 24 hours old. |
| `python categories.py refresh` | Force a crawl or resume an interrupted one. |
| `.\.venv\Scripts\python.exe categories.py promote` | Import a completed current-scope graph into the configured catalogue and activate it transactionally. |
| `python -m unittest` | Run the crawler tests. |

A crawl saves progress in `singapore.partial` and replaces the previous database only after success. Use `--db PATH` for an alternative crawler snapshot. This is separate from the application catalogue selected by `SG_CATS_DB` or the PostgreSQL trial profile. Categories can have several parents or form cycles, so the crawler stores a graph and expands each title at most once. [Scope rules](src/sg_cats/domains/categories/scope.py) and [reviewed local names](local.json) limit traversal. Ambiguous titles can be skipped. See the [crawler operating guide](DECISIONS.md) for scope changes, retries and scheduling.

## Planned review workflow

1. Find photographs in a geographic area and gather location and file metadata.
2. Compare visible subjects, text and geographic evidence with candidate categories. Apply privacy checks before external processing and treat Commons content as untrusted input.
3. Show proposals and their evidence to a human reviewer. The reviewer decides what to publish through a Commons userscript or QuickStatements.

The planned local application assumes a trusted workstation. Public deployment is deferred and would require authenticated access.

## Design documents

- [Architecture and diagrams](doc/README.md)
- [Implementation phases and acceptance criteria](doc/implementation.md)
- [Security and prompt injection](doc/security.md)
- [Proposed folder structure](doc/folder-structure.md)
- [Architecture decision records](doc/decisions/)
- [Pre-Phase 0 review](doc/phase-0-review.md)
