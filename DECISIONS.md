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

Check every child before enqueueing. scope.py accepts explicit Singapore location
qualifiers and reviewed exact local titles in local.json, including neighbourhoods
from https://commons.wikimedia.org/wiki/Category:Places_in_Singapore.
Stop at foreign, wider regional and ambiguous titles. Nationality alone does
not establish location. This conservative title heuristic can miss local sites
or misclassify ambiguous names. Review SELECT parent, child FROM skipped
before extending local.json. Start a fresh refresh after changing scope rules
and set a new PRAGMA user_version in categories.py to invalidate old queues.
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

## Commit messages

Use Conventional Commits 1.0.0 as requested by the project owner to keep change types consistent in Git history. See [AGENTS.md](AGENTS.md).

## Phase 0 implementation

The crawler stays standard-library only. The separate `sg_cats` package runs the synthetic exercise on a trusted loopback interface without authentication. See [ADRs 0007–0009](doc/decisions/) for retention, authority and recovery. Keep SQLite and the PostgreSQL/PostGIS trial on one repository contract. Bundle the versioned SQL with the Python wheel so installed commands do not depend on a repository checkout. Keep PostgreSQL a trial and do not install a scheduler task or enable live AI or wiki edits during Phase 0.
