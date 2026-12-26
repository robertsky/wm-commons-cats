# Phase 1 category index

[CLI examples](../README.md#explore-and-verify-categories) | [Crawler operating rules](../DECISIONS.md) | [Recovery contract](decisions/0009-durable-job-processing.md)

## Data flow

The existing Python entry point loads the repository's reviewed local names. Both scheduled and CLI refreshes use the same application function. It takes the writer lock before checking freshness, then resumes a compatible breadth-first queue. Nodes, edges and skipped pairs commit one parent at a time. Validation checks SQLite integrity, the root, completed nodes, depths and edge endpoints before replacement.

The Commons client reads only the fixed Action API endpoint and rejects HTTP redirects. A category redirect is wiki data. Hard redirects come from the query result. Simple leading category redirect templates are recognised without executing wikitext. The description is a bounded English template excerpt or first line, not a rendered page. It can be empty. The Wikidata ID comes from page properties. None of these fields identifies a person or authorises an action.

The [MediaWiki revisions API](https://www.mediawiki.org/wiki/API:Revisions) is used to inspect category text. Subcategory pages are fetched in groups of up to 50 with continuation. Full text is parsed transiently. Links and instructions in the text are inert. Search uses a case-folded trigram index where available, with a literal scan for short queries, legacy graphs and SQLite builds without FTS5.

## Promotion and recovery

1. Use `python categories.py ensure` for a full, current snapshot. A first crawl may be lengthy. Offline seeding never qualifies for promotion.
2. Run `python categories.py promote` with the configured catalogue environment. The SQLite source stays read-only. Within a single catalogue transaction the importer copies the version, nodes, details, edges and skipped pairs, checks counts and switches the active pointer. A failed transaction leaves the previous pointer in place.
3. Use `Graph(path)` as a context manager to pin a crawler snapshot for short reads. For durable work, call `pin_work(app.graphs, work)` before enqueueing. Reuse the saved generation when resuming. New jobs can bind to a newer graph without changing earlier work keys. The synthetic Phase 0 exercise is graph-independent.

The importer retains earlier generations and does not prune history. The crawler and catalogue have separate commit points. If catalogue import fails after a successful crawl, retry promotion without forcing a new crawl.

## Initial skipped-branch audit

The 410-node local seed contained 39 skipped parent-child pairs. The scope policy remains unchanged. This is a seed audit, not a count of live Commons omissions.

| Examples | Disposition |
|---|---|
| Places in Singapore at night, Structures in Singapore at night, Views of Singapore by photographic technique | Likely local false negatives. Review these exact titles before extending the allowlist. |
| Singapore School Manila, Asia-Pacific Economic Cooperation, History of the Straits Settlements | Foreign or wider regional scope. Keep excluded. |
| Scientists from Singapore, Educators from Singapore, names of individuals | Association or nationality alone cannot establish where an image was taken. |
| Wikimedia projects, media types and local organisations | Check the individual branch and its descendants before expanding. |

Run `python categories.py skipped` after each full refresh to audit the current graph. Skipped edges never participate in ancestry queries.
