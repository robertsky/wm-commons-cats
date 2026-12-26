# Pre-Phase 0 architecture review

[ADR 0007: data lifecycle](decisions/0007-data-lifecycle.md) | [ADR 0008: editorial authority](decisions/0008-editorial-authority.md) | [ADR 0009: job recovery](decisions/0009-durable-job-processing.md)

**Disposition** All nine findings are resolved in the target design. Phase 0 can begin with the synthetic workflow. Implementation and operational verification remain pending. The original findings below document the earlier design and are retained for traceability. The accepted ADRs and [roadmap](implementation.md) govern implementation.

## Resolution register

| Finding | Adopted resolution | Verification phase |
|---|---|---|
| F01 Retention | ADR 0007 separates transient evidence, durable provenance and destination-specific release | 0, 2, 5, 11 |
| F02 Authority | ADR 0008 trusts the local workstation, defers public authentication and defines capability limits and immutable approvals | 0, 8 |
| F03 Recovery | ADR 0009 defines work identity, fenced claims, quota and uncertain attempts | 0, 5 |
| F04 Crawler | ADR 0009 specifies interprocess refresh ownership and graph generations | 1 |
| F05 Targets | ADR 0008 defines independent target versions and expected absence | 2, 9 |
| F06 Benchmark | Freeze references and corrections, separate blind and assisted evaluation, restrict telemetry and gate group review by uncertainty | 3, 11 |
| F07 Holds | Persistent holds precede transport. Recheck at every step, dispatch and commit | 0, 5, 7 |
| F08 Embeddings | Exclude person-bearing inputs and derivatives, revoke existing vectors and dependants | 6 |
| F09 Detached publication | ADR 0008 stages dependants after verification and accepts a documented offline revocation window | 9, 10 |

Scope covers the [architecture](README.md), [layout](folder-structure.md), [security model](security.md), [roadmap](implementation.md), ADRs 0001–0006 and the [current crawler](../categories.py). Findings concern the design. No production system or database was tested.

## Decisions that affect Phase 0

### 1. High — Data retention and outbound permissions conflict

[Architecture](README.md#discovery-and-provenance) requires preserving crops and original metadata. [Privacy enforcement](security.md#privacy-enforcement) requires deleting temporary derivatives and keeping minimal provenance. The architecture also gives the verifier the photograph and evidence after screening only the first request. A locally detected name or a newly readable crop can enter a later request. The security text says to screen before the first external request, although discovery must fetch the image first.

**Decision needed.** Define an allowed-data table by destination and purpose. Distinguish read-only acquisition, local evidence, external inference, telemetry, backups and publication. Give each artifact a retention rule, deletion trigger and owner. Store region coordinates and input versions for reproducible crops where permitted. If the same source is unavailable, mark the evidence unavailable. Never reconstruct it from a different revision silently. Apply [ADR 0005](decisions/0005-privacy-first-image-processing.md) to the complete final payload on every dispatch.

**Test.** A permitted thumbnail is followed by a restricted crop, OCR text and a retry after restart. The recording transport sees only the original approved payload. Temporary files disappear after recovery and the local audit still identifies the decision.

### 2. High — Reviewer identity and approval validity lack a common contract

[Phase 0](implementation.md#phase-0--foundation-and-data-contracts) calls for rejecting forged approvals. [Security](security.md#review-and-publishing-boundaries) specifies browser request protections, but does not define how a trusted reviewer session starts, which CLI operations are authorised, or how worker writes are isolated on SQLite. A loopback request is insufficient evidence of reviewer authority. [ADR 0006](decisions/0006-biographical-categorisation.md) binds identity decisions to evidence versions, but general actions need equivalent protection.

**Decision needed.** Document the single-operator trust assumption, session bootstrap and expiry, and a capability matrix for reviewer, worker, scheduler, CLI and report importer. Distinguish application checks from database permissions. A worker with direct write access to the same SQLite file shares the local trust boundary. Isolate untrusted decoders from that file. Define immutable proposal revisions and approvals bound to the actor, exact action, source revisions, relevant evidence, policy and dependencies. Define which changes invalidate each approval.

**Test.** A worker or report cannot approve. A stale browser tab cannot approve a superseded proposal. A hold committed before export prevents inclusion. A hold after export invalidates the local record and starts the detached-file procedure below.

### 3. High — Restart and concurrency guarantees need one executable specification

[ADR 0003](decisions/0003-evaluate-langgraph-orchestration.md) defines replay goals and [ADR 0004](decisions/0004-production-storage.md) proposes production leases. The Phase 0 restart test does not specify the SQLite equivalent, job uniqueness across overlapping collections, or state transitions after a worker loses its lease. The recovery diagram loops from a persisted result to the next step without a visible hold check.

**Decision needed.** Separate file identity, analysis version, job, attempt, proposal revision and publication action. Keep collection membership separate from reusable work. Specify claim, heartbeat, expiry, retry, unknown outcome, completion and cancellation. Require a current lease token and current eligibility at writes. Persist result and job advancement atomically. Scope quota reservations to the configured provider budget and reset window. Keep the catalogue authoritative over checkpoints. Define the PostgreSQL trial as a test profile while the production decision remains open.

**Test.** Run the same repository suite on SQLite and trial PostgreSQL. Two workers race for the last slot. A lease expires during a request. A late result cannot overwrite a newer attempt or bypass a hold. An ambiguous dispatch remains charged pending reconciliation. A crash after result commit does not repeat completed work.

## Resolve before the affected phases

| Priority and deadline | Finding and evidence | Recommended acceptance check |
|---|---|---|
| High · Phase 1 | [Crawler guidance](../DECISIONS.md) requires one writer and closed readers during replacement. [ADR 0001](decisions/0001-domain-driven-hexagonal-architecture.md) adds multiple entry points. The existing ensure function checks freshness and calls build without a shared writer lock. | Assign refresh ownership across CLI and scheduler. Pin jobs to a graph generation. Start two refreshes with a reader open and verify a single writer, recoverable staging and no partial seed promoted as complete. |
| High · Phase 2 | [Provenance](README.md#discovery-and-provenance) records the file page revision and image hash, but downstream edits span MediaInfo, Wikidata and proposed category pages that do not yet have IDs. [Importer rules](security.md#review-and-publishing-boundaries) require an ID and revision for all actions. | Define per-target snapshots. Use expected absence plus canonical title for creation and bind the returned ID after success. Test unchanged file text alongside changed statements, an intervening category creation and a redirected target. |
| Medium · Phase 3 | [Benchmark design](implementation.md#phase-3--benchmark-and-evaluation-framework) separates related images but does not specify how to prevent labels leaking through existing categories, approved aliases and later references. [ADR 0002](decisions/0002-optional-langfuse-observability.md) allows case IDs while restricted telemetry permits aggregates only. | Freeze reference and correction sets as well as images. Separate blind identification from assisted categorisation. Report per-class sample counts, uncertainty and eligibility thresholds. Keep restricted case joins local. |
| High · Phase 5 | The [system diagram](README.md#system-architecture) routes a denied request into context analysis. The [security diagram](security.md) routes it to validation. Neither distinguishes an ordinary local-only case from a new blocking hold at dispatch. Phase 7 introduces hold persistence after Phase 5 introduces external calls. | Persist holds before enabling any transport. Exercise both runners with a hold arriving between two nodes. Permit local-only work only when allowed. A hold stops normal processing, promotion and export. |
| Medium · Phase 6 | [Privacy enforcement](security.md#privacy-enforcement) excludes person-bearing images from indexes. The [reference workflow](implementation.md#phase-6--visual-reference-matching) leaves query embeddings and already-indexed images after reclassification ambiguous. | Specify whether masked derivatives can be embedded. Default to exclusion pending clearance. Test reclassification removes affected vectors from retrieval and invalidates dependent proposals. |
| High · Phase 10 | [Detached publishing](README.md#publication-and-reconciliation) withholds dependent statements, but the diagram emits both batches before creation. The [userscript](folder-structure.md#browser-applications-and-contracts) has no connection to the current approval record. | Use staged manifests and the publication procedure below. Simulate partial success, a stale batch and replay of a downloaded file. |

### Detached publication and revocation

An independently checked digest can establish that the reviewer selected the expected file. An old file and its old digest cannot reveal a later hold. A QuickStatements batch already submitted cannot be controlled by the offline importer. The Phase 10 test must distinguish automated rejection from operator checks.

1. Export only actions whose prerequisites are satisfied. Publish category creation first where needed. Verify live outcomes before generating dependent statement files.
2. Define whether each digest covers archive bytes or exact individual file bytes. Bind file, target wiki, action IDs, count and approval generation in the current local manifest. Define expiry, cancellation and resume behaviour.
3. Require comparison with the current local record at each run or resume. Document the remaining interval after confirmation. If immediate enforcement is mandatory, reconsider the disconnected importer in a separate ADR.
4. Test the actual supported QuickStatements targets and operations using previews before promising parity. Reconcile each action against live state and distinguish already present, applied, failed and uncertain outcomes.

## Suggested first milestone

Use one synthetic file, a fixture analyser and a simulated reviewer. Demonstrate a crash, restart, evidence change, rejected stale approval and successful fresh decision through the same use cases. No external AI calls, live edits, Langfuse deployment or LangGraph dependency are needed. Keep the existing crawler unchanged during this exercise.
