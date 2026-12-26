# Wikimedia engineering notes for Singapore categories

Adapted from [fuzheado/infobox-recommender engineering notes](https://github.com/fuzheado/infobox-recommender/blob/main/engineering-notes.md), Git blob `e54e847a6ad5b99c8af14bff23295ef5171d0466`. These are design and test guidelines. Confirm upstream observations against the target wiki when implementing a feature.

## Commons traversal

- Follow [the local request policy](DECISIONS.md) for every page, retry and continuation. Keep one writer and serial requests. If callers share a client, serialize dispatch so simultaneous wakeups cannot produce bursts. Honour Retry-After and preserve partial progress on exhaustion.
- Return the entire continuation object with the original query. Keep consuming responses while continuation exists, even after an empty results page. Test a parent whose last child arrives on a later page.
- Match results by page ID or normalized title. Account for normalization and redirect mappings before joining batches. Test shuffled replies, missing titles and a shared child under two parents.
- Keep observed titles distinct from redirect targets when counting nodes. Check flag presence because an empty string can represent true. Distinguish categories attached to a page from members of a category. A hidden-category filter for page metadata should never silently prune the graph.

## Enrichment queries

- Treat template limits as shared across a batch. Continue before declaring a template absent. Resolve aliases explicitly and test names outside the usual infobox prefix. Use exact template filters for known names.
- For multiple titles needing the latest revision, omit an explicit revision limit. Verify module parameters on the target wiki and capture API warnings in tests.
- For Wikidata, request individual claims selectively on large items. Consider entity claims for several properties. Convert result URIs to entity IDs before joining. Apply query limits per input and test that a common value cannot crowd out a rare one.

## Cache and evaluation

- Key reusable enrichment by wiki, entity, query options and schema version so regrouping batches preserves hits. Track retrieval time and revision where available. Invalidate incompatible entries when query meaning changes. Keep the existing snapshot expiry and staged replacement rules.
- Compare candidate changes against the same frozen inputs and reviewed labels. Record snapshot identity, scope version and evaluation set. If a live result differs, check the source revision and cache age before attributing the difference to code.
- Treat historical queue entries as leads for review. Check whether the category was already applied, changed or removed. Separate ambiguous labels from confirmed errors and include missed local categories as well as incorrect suggestions. A gap in the partial seed is unknown.
