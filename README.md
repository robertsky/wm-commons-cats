# Singapore Commons Categoriser

The goal is to help Wikimedia Commons contributors find photographs taken in Singapore and suggest categories for the subjects visible in each image.

**Available today** is a Python crawler that builds a local SQLite index of [Category:Singapore](https://commons.wikimedia.org/wiki/Category:Singapore) and its subcategories. You can browse the index offline. Image analysis, review and publishing are still on the [roadmap](doc/implementation.md).

## Browse categories offline

Use Python 3.10 or newer. The crawler uses only the standard library. Run these commands from the repository root.

```sh
python categories.py offline
python categories.py offline "Geography of Singapore"
```

The first command lists the direct children of Singapore. The second lists the direct children of a specific category, including `Category:Bodies of water in Singapore` in the bundled sample.

If no database or crawl is present, the first offline query builds `singapore.sqlite` from [seed.json](seed.json). The seed covers selected branches and has no freshness timestamp. An empty result can mean the seed lacks that branch.

## Update the index from Commons

Before running a live crawl under another account, change `USER_AGENT` in [categories.py](categories.py) to identify the operator. Run one writer at a time and close database readers on Windows before replacing the snapshot.

| Command | Behaviour |
| --- | --- |
| `python categories.py ensure` | Refresh if the last full crawl is missing or more than 24 hours old. |
| `python categories.py refresh` | Force a crawl or resume an interrupted one. |
| `python -m unittest` | Run the crawler tests. |

A crawl saves progress in `singapore.partial` and replaces the previous database only after success. Categories can have several parents or form cycles, so the crawler stores a graph and expands each title at most once. [Scope rules](scope.py) and [reviewed local names](local.json) limit traversal. Ambiguous titles can be skipped. See the [crawler operating guide](DECISIONS.md) for scope changes, retries and scheduling.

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
