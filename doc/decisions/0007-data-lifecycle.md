# ADR 0007 — Data classification, retention and transmission

**Status** Accepted for the target architecture. This refines [ADR 0005](0005-privacy-first-image-processing.md) and limits [ADR 0002](0002-optional-langfuse-observability.md) where data is restricted.

## Context

Exact evidence helps reviewers, but retaining every crop and raw response would preserve identifiers after the original purpose ends. Public source material is still untrusted. An approved observation can contain information unsuitable for an external verifier.

## Decision

Classify each artifact at creation. Unknown content starts restricted. Derived data inherits the strongest input restriction until a separate assessment clears a particular derivative for a named use. A hold overrides ordinary processing. Store opaque IDs in job, checkpoint and audit records. These are the initial local retention defaults. A policy change requires a version bump and revalidation.

| Class and examples | Steward and permitted use | Retention and deletion | Backup |
|---|---|---|---|
| Transient originals, unfiltered wikitext, EXIF, raw OCR, model replies, masks and crops | Ingestion or analysis worker, isolated local workspace | Parse in memory where possible. Delete on completion, cancellation or error. Sweep abandoned work before restart and daily | Exclude |
| Restricted evidence such as private captions or precise personal locations | Reviewer, local case only | Prefer a source revision and region coordinates. If indispensable, hold a minimal extract separately until case closure or 30 days, whichever comes first. Reacquire only after reassessment | Exclude |
| Cleared thumbnails and reusable non-person observations | Cache owner, eligible local analysis | Evict after 30 days or immediately on withdrawal, hold, source change or reclassification | Exclude |
| Verified non-person references and vectors | Knowledge curator, local retrieval | Retain while approved. Remove from retrieval immediately on revocation, then purge the image and vectors and invalidate dependants | Back up provenance only |
| Decision and operational records | Catalogue owner, recovery and audit | Keep versioned facts, source IDs, crop coordinates, policy decisions, attempts and necessary action history for the collection lifetime. Purge unnecessary text and identifiers on closure. Retain minimal publication IDs and outcomes until audit retirement | Encrypted rolling 30 days |
| Optional telemetry and analytical snapshots | Evaluation owner, approved metrics only | Expire within 30 days. Disable the sink if retention or filtering cannot be enforced | No secondary copies |
| Export files and reports | Reviewer, current publication stage | Remove local packages on completion, cancellation or expiry. Import only validated outcomes. Track detached copies separately | Exclude payloads |

The catalogue stores typed evidence and versioned decisions, not a raw transcript. Keep temporary material outside database backups, including diagnostic bundles. On restore, reconcile against the current revocation and deletion register before allowing reads, exports or retries. If that register is unavailable, hold restored work for review. Test expiry with a controlled clock. A hold is never a reason to retain raw media indefinitely.

## Destination rules

1. **Acquisition.** A configured Wikimedia read may request public files by ID or title before screening. Send only necessary query fields. Never forward local evidence to arbitrary links. Use local geographic data for sensitive coordinates.
2. **Inference.** Validate every fully assembled payload, including prompts, candidate labels, images, crops and verification evidence. Bind clearance to purpose, destination, exact payload digest, source version and policy. Recheck at dispatch. Changed inputs, expiry or missing status mean no send. Local-only cases may continue locally. A hold stops processing.
3. **Evaluation.** Restricted cases stay local. Optional exports contain only aggregate counts or durations with groups smaller than ten suppressed. For ordinary cases allow the reviewed fields in ADR 0002. Never export raw payloads or per-case restricted joins.
4. **Publication.** Release only the approved, necessary public fields under [ADR 0008](0008-editorial-authority.md). Exclude private evidence, raw model output and reviewer credentials.

## Consequences and verification

Recreate a crop only from the exact source revision and matching image hash. If unavailable, mark evidence unavailable, invalidate dependent pending decisions and request review. Reproduction can therefore be incomplete. Prefer this to silent replacement or keeping every original.

Test cleanup after a crash, expiry across backup restoration, a newly identifying crop, a name in a verification prompt, and a restricted trace. Inspect the recording transport and backup contents. Confirm that the originally cleared request cannot authorise a changed one.
