# Singapore category index

Use Python 3.10+ and SQLite from the standard library. No service is required.
The root is https://commons.wikimedia.org/wiki/Category:Singapore.
Store a directed graph because categories may have multiple parents or cycles.
Nodes store namespace-prefixed titles and shortest depth from Singapore.
Edges store every observed parent and child pair. No files or articles are indexed.

## Run from this directory

- python categories.py offline "Geography of Singapore" lists direct children locally.
  Omit the title for Singapore. If missing, the database is built from seed.json.
  The seed comes from cached Commons category pages, covers only selected branches
  and has no freshness timestamp. Missing children do not establish a leaf.
- python categories.py ensure is the pre-run command. Future categorisation jobs
  should call categories.ensure() before opening the database. Stop on failure
  unless the operator explicitly chooses offline mode.
- python categories.py refresh forces a crawl or resumes an interrupted one.
- For periodic refresh, schedule python with the absolute path to categories.py
  followed by ensure in Windows Task Scheduler hourly. Use one writer at a time.
  No system schedule is installed.

Refresh when no full snapshot exists or more than 86400 seconds have elapsed
since completion. Use the Commons Action API categorymembers generator with
continuation, categoryinfo for skipping leaves, maxlag, serial requests and retries.
The User-Agent identifies Robertsky. Change it for other operators.
Breadth-first traversal expands each title at most once. There is no depth limit.
Scope checks limit cross-links. Large local branches can still be expensive.
A crawl observes changes over time, not a point-in-time export.
Commit progress to singapore.partial and replace singapore.sqlite only on success.
Close database readers before replacement on Windows. A failed refresh preserves
the previous snapshot. Run python -m unittest to check refresh behaviour.

## Geographic scope and cycles

Check every child before enqueueing. scope.py delegates to the category domain for explicit Singapore location
qualifiers and reviewed exact local titles in local.json, including neighbourhoods
from https://commons.wikimedia.org/wiki/Category:Places_in_Singapore.
Stop at foreign, wider regional and ambiguous titles. Nationality alone does
not establish location. This conservative title heuristic can miss local sites
or misclassify ambiguous names. Review SELECT parent, child FROM skipped
before extending local.json. Changes to local.json change the scope fingerprint automatically.
Bump the scope prefix in categories.py when changing rule semantics. SQLite user_version tracks the storage format.
The skipped table is for audit only. Only accepted edges appear in offline results.
A unique nodes.title and persistent done flag prevent re-expansion through cycles
and shared parents. For recursive SQLite reads use UNION on title alone to
deduplicate visits. Seed builds use a separate staging file.


## Commons request policy

Send the following User-Agent on every API request, including retries and pagination.

    Singapore categorisation tool. Run by User:Robertsky. Email: contact@robertsky.com

On HTTP 429 honour Retry-After in seconds or as an HTTP date. If missing or
invalid, wait 60, 120, 240 and 480 seconds between attempts. A fifth failure
stops the run and preserves the crawl checkpoint.

## Phase 1 category generations

The standard-library CLI and scheduler share a nonblocking OS lock per index. A second writer fails promptly. The lock file may remain after the OS releases the lock. Do not delete it to force entry. Close readers on Windows and retry a failed replacement. A compatible completed stage can be promoted without downloading again.

Version 2 graphs remain readable offline. Version 3 adds a generation ID, scope fingerprint, seed marker, bounded metadata and optional FTS5 trigram search. Legacy staging queues restart because their scope cannot be verified. Keep the last active database until replacement succeeds.

Catalogue migration 002 stores immutable graph generations separately from editorial state. Only completed current-scope graphs can be promoted. Use the pinned generation on graph-dependent jobs. Preserve old generations for reproducibility. See [Phase 1 notes](doc/category-index.md).

## Commit messages

Use Conventional Commits 1.0.0 as requested by the project owner to keep change types consistent in Git history. See [AGENTS.md](AGENTS.md).

## Phase 0 implementation

The crawler stays standard-library only. The separate `sg_cats` package runs the synthetic exercise on a trusted loopback interface without authentication. See [ADRs 0007–0009](doc/decisions/) for retention, authority and recovery. Keep SQLite and the PostgreSQL/PostGIS trial on one repository contract. Bundle the versioned SQL with the Python wheel so installed commands do not depend on a repository checkout. Keep PostgreSQL a trial and do not install a scheduler task or enable live AI or wiki edits during Phase 0.

## Wikimedia engineering guidance

Adapt upstream observations in [engineering-notes.md](engineering-notes.md) because the source targets English Wikipedia and Wikidata. Keep Commons requests serial and retain local retry and snapshot policy. Recheck endpoint-specific assumptions before relying on them.

## Phase 2 discovery and isolated ingestion

Catalogue migration 003 adds collections, resumable search checkpoints, independent file/image/MediaInfo/Wikidata version snapshots, deduplicated collection membership, snapshot change history and category absence expectations while keeping SQLite and PostgreSQL on one contract. Media decoding runs in a separate isolated Python subprocess (`-I`) with a stripped environment (no secrets or proxy variables), bounded byte/pixel/frame/time limits, guaranteed transient raw file deletion and fresh PNG re-encoding that strips metadata chunks and trailing bytes. Local privacy screening runs before any external clearance and fails closed to `local` or `hold` on detector failure, crowds, portraits or potential minors. Ingestion telemetry records only opaque IDs, durations and outcome codes.

## Phase 3 benchmark and evaluation

Identification and category abstention are scored independently. On unresolved cases a specific identity claim or listed identity negative is unwarranted, while generic categories retain normal precision and recall scoring. This preserves credit for supported observations without rewarding complete silence when categories are known.

Evaluation splits group by `cluster_id` so related locations, bursts and near-duplicates never cross between development and held-out sets. Frozen evaluation bundles bind split assignments, alias tables, corrections and reference snapshots into one digest and strip held-out images, derivatives and copied labels from reference retrieval. Blind evaluation strips existing categories before inference. Grouped-review eligibility requires the cluster-adjusted 95% Wilson precision lower bound to reach 99% per subject class; insufficient independent clusters keep review individual. Optional Langfuse experiment export is disabled by default, lazy-imports the SDK, excludes restricted cases, enforces allowlist redaction and swallows outages without altering local evaluation results. Offline adversarial security fixtures are scored separately from accuracy.
