# Implementation phases

[ADR 0007: data lifecycle](decisions/0007-data-lifecycle.md) | [ADR 0008: editorial authority](decisions/0008-editorial-authority.md) | [ADR 0009: job recovery](decisions/0009-durable-job-processing.md)

[ADR 0005: privacy and external AI](decisions/0005-privacy-first-image-processing.md) | [ADR 0006: biographical categorisation](decisions/0006-biographical-categorisation.md)

[ADR 0004: proposed production storage](decisions/0004-production-storage.md)

[ADR 0002: optional Langfuse](decisions/0002-optional-langfuse-observability.md) | [ADR 0003: LangGraph evaluation](decisions/0003-evaluate-langgraph-orchestration.md)

[Architecture v2](README.md) · Proposed roadmap for the Singapore Commons Categoriser

Follow [ADR 0001](decisions/0001-domain-driven-hexagonal-architecture.md) and the [target folder structure](folder-structure.md). Diagram arrows indicate delivery order. Paths below are relative to `src/sg_cats/` unless identified as repository-level.

Each phase ends with a testable outcome. After the benchmark is ready, geographic analysis, Gemini processing and visual matching can proceed independently.

Apply the [security acceptance tests](security.md#security-acceptance-tests) throughout development. A privacy or security hold overrides every accuracy score and blocks grouped approval, reference promotion and export.

```mermaid
flowchart TD
  contracts["ADRs 0007-0009: lifecycle, authority and job contracts"] --> foundation
  foundation["0 · Foundation<br/>Composition root and import tests<br/>Loopback access and capability checks"] --> categoryIndex["1 · Category knowledge base<br/>Categories and read adapters<br/>Restricted category reads"]
  categoryIndex --> intake["2 · Discovery and ingestion<br/>Discovery and media adapters<br/>Isolated media decoding"]
  intake --> targets["Independent file and entity snapshots"] --> privacy["Local privacy routing and holds"]
  privacy --> benchmark["3 · Benchmark and evaluation<br/>Evaluation and fixture ports<br/>Adversarial fixtures"]
  benchmark --> geography["4 · Geospatial intelligence<br/>Geography and provider adapters<br/>Typed geographic inputs"]
  benchmark --> vision["5 · Gemini and OCR<br/>Intelligence, vision and Gemini<br/>Tool-free AI and strict schemas"]
  benchmark --> references["6 · Visual references<br/>Knowledge and embedding adapters<br/>Reference approval and revocation"]
  geography --> validation["7 · Evidence and category validation<br/>Evidence and categorisation<br/>Security holds before scoring"]
  vision --> validation
  references --> validation
  validation --> bio["Documentary identity and role checks"]
  bio --> review["8 · Human review<br/>Review, FastAPI and React<br/>Safe previews and approval checks"]
  review --> drafts["9 · Category drafts and structured data<br/>Draft and statement domains<br/>Constrained edit formats"]
  drafts --> stages["Dependency stages and live preconditions"] --> publish["10 · Export and publication<br/>Exports, contracts and userscript<br/>Verified imports and live confirmation"]
  publish --> pilot["11 · Pilot and scaling<br/>End-to-end evaluation<br/>Containment and recovery drills"]
  benchmark -.-> lf["Optional Langfuse experiments"]
  lf -.->|Optional traces| vision
  vision -.-> trial["Compare Python and LangGraph runners offline"]
  trial -.->|If viable| scale["Phase 11 recovery and overhead comparison"]
  pilot -.-> scale
  pilot -.->|Measured improvements| validation
```

| Milestone | Phases | Usable outcome |
|---|---|---|
| M1 · Catalogue | 0–2 | Browse and refresh geographic collections |
| M2 · Evaluation | 3 | Compare approaches against verified examples |
| M3 · Intelligence | 4–6 | Inspect visual, textual and geographic evidence |
| M4 · Categoriser | 7–8 | Review validated proposals locally |
| M5 · Wikimedia preparation | 9 | Review shared category drafts and statements |
| M6 · Publisher | 10 | Export, preview, apply and reconcile changes |
| M7 · Production readiness | 11 | Scale subject types that meet quality targets |

The [review register](phase-0-review.md) tracks design closure. Each phase lists its implementation gates. PostgreSQL with PostGIS is a trial profile. Routine local development remains SQLite-based.

## Phase 0 — Foundation and data contracts

**Implementation checkpoint.** The [offline exercise](../README.md#run-the-phase-0-exercise) covers one synthetic snapshot, a deterministic analyser and local decisions. Shared tests in `tests/contracts/test_catalogue.py` exercise SQLite and a disposable PostgreSQL/PostGIS instance. The single-window reservation primitive simulates provider attempts. Multi-window scheduling, real media cleanup, live inference and publication belong to later phases. No system task is installed.

**Storage trial.** Test repository contracts and migrations on SQLite and real PostgreSQL with PostGIS. Reject misconfigured production profiles.

Define Python modules, FastAPI entry point, configuration, profile-specific migrations, persistent jobs and typed records for files, evidence, proposals and decisions. Add structured logs, model and prompt versions, test fixtures and automated tests.

**Review closure test.** Start with one synthetic file and a fixture analyser. Define lifecycle classes, a deletion register, separate privacy and security holds, local operator context, capabilities, immutable decisions, work keys, reservations and fenced leases before migrations. Use an injected clock. Demonstrate crash recovery, expiry, a held job, rejection of stale approval after evidence changes and a fresh decision without live services. Run the same claim and quota races on both storage profiles.

**Privacy and biography.** Define privacy routes, payload eligibility and individual identity decisions. Missing clearance must deny transmission independently of security status.

**Integration checks.** Define workflow and telemetry ports, Python and no-op defaults, and independent optional dependency groups. Test startup with both SDKs absent.

**Module boundaries.** Wire `bootstrap.py`, `application/`, `domains/security/` and `shared/`. Provide inbound CLI, API and scheduler shells plus SQLite and trial PostgreSQL job adapters. Add repository-level `tests/architecture/` checks that reject core imports of adapters, framework dependencies and intelligence access to approvals or exports.

**Security test.** Separate observation records from reviewer-only decisions. Open the local UI without credentials. Bind UI and API to loopback only, validate Host and require same-origin browser mutations with a custom header. Reject a forged cross-origin approval and verify that logs and model requests contain no credentials.

**Acceptance test.** Interrupt a simulated job, restart, complete review and reconstruct the full decision history without duplicating work.

## Phase 1 — Category knowledge base

**Implementation checkpoint.** The [category index guide](category-index.md) covers the offline commands, read-only live checks, v3 snapshot format and catalogue promotion. The contract suite uses small deterministic full graphs for failure and concurrency cases. The bundled seed remains partial.

**Storage trial.** Import a completed SQLite graph into staging. Interrupt promotion and verify the previous graph remains active.

Integrate [categories.py](../categories.py) using the [existing refresh rules](../DECISIONS.md). Add ancestor and descendant queries, title search, redirects, category descriptions, Wikidata associations and live checks. Audit skipped branches.

**Review closure test.** Coordinate every refresh path through one interprocess lock. Race scheduled and CLI refreshes with an open reader. Pin graph generations, reject seed promotion and preserve the last complete graph after interrupted replacement.

**Privacy and biography.** Keep person category labels and aliases as untrusted metadata. Verify that a title alone cannot assign an identity.

**Integration checks.** Keep crawler refresh independent of either SDK. Exercise existing CLI behaviour offline.

**Module boundaries.** Extract `domains/categories/` rules and separate Commons reads and SQLite persistence behind ports. Exercise the refresh use case from both scheduled and CLI paths. Run compatibility tests before relocating any existing files.

**Security test.** Restrict API hosts and redirects, parameterise queries and store category text as data. A page containing links, markup or instructions must neither initiate extra requests nor change scope rules.

**Acceptance test.** Traverse cycles and multiple parents safely. Distinguish existing titles, redirects, local misses, confirmed absences and failed lookups. Preserve review history across graph replacement.

## Phase 2 — Geographical discovery and ingestion

Support polygon, radius, bounding box, category, uploader, date and explicit-file filters. Subdivide dense searches, follow continuation, collect metadata, MediaInfo and wikitext snapshots, cache thumbnails and track image and page changes.

**Review closure test.** Capture file, image, MediaInfo and Wikidata versions independently. Model expected absence for new categories. Change a statement without editing file text and test a concurrent category creation. Verify extraction deletes raw temporary inputs.

**Privacy and biography.** Screen people, faces, text and context locally. Test detector failure, incidental pedestrians, crowds and potential minors before any external request.

**Integration checks.** Record local ingestion durations and outcome codes. Verify identifiers reveal no filenames or coordinates.

**Module boundaries.** Implement `application/discover_files.py` with `domains/discovery/` and `domains/vision/`. Wire outbound media, filesystem and configured storage adapters. Replay a paginated search from fixtures without contacting Commons.

**Security test.** Limit bytes, pixels, frames and decode time. Isolate the decoder without network or secrets. Test oversized media, EXIF comments and trailing data. Reject unsafe files and send only freshly encoded pixels to blind analysis.

**Acceptance test.** Interrupt, resume and refresh overlapping searches. Each page appears once per collection. Report coverage limitations for missing coordinates and detect replaced images separately from description edits.

## Phase 3 — Benchmark and evaluation framework

Build a small annotation interface. Record verified subjects, applicable categories, acceptable alternatives, negative examples and cases where identification should be withheld. Hide existing categories during blind identification. Independently check inherited labels. Keep related locations, bursts and near-duplicates together when splitting development and held-out data. Exclude held-out images from reference retrieval and calibration.

| Initial subject mix | Photographs |
|---|---:|
| Landmarks | 50 |
| Ordinary buildings and HDB blocks | 75 |
| Shophouses | 50 |
| Roads and infrastructure | 50 |
| Religious buildings | 50 |
| Signs, plaques and inscriptions | 50 |
| Parks and natural features | 40 |
| Skylines and distant subjects | 40 |
| Interiors | 35 |
| Ambiguous or misleading metadata | 30 |
| Unknown or poorly documented subjects | 30 |
| **Total** | **500** |

**Review closure test.** Freeze evaluation splits, alias tables, corrections and reference snapshots together. Remove held-out derivatives and copied labels from retrieval. Compare blind and assisted runs separately. Keep restricted case joins local. Before enabling grouped review require the lower bound of a 95% precision interval to meet the 99% target per eligible class, accounting for correlated bursts. Insufficient evidence keeps review individual.

**Privacy and biography.** Add synthetic portrait, group, memorial and masking fixtures. Report missed detections and excessive holds separately. Exclude restricted examples from remote experiments.

**Integration checks.** Add optional Langfuse experiment comparisons using fixed local splits, opaque IDs and versioned scores. Test redaction and simulated exporter outages.

**Module boundaries.** Implement `domains/evaluation/` and `application/run_benchmark.py`. Supply fixture implementations of the analyser and repositories. Run the benchmark offline before connecting Gemini. Keep definitions in repository-level `benchmarks/`.

**Security test.** Build an offline suite separate from accuracy scoring. Include harmless markers in visible and tiny lettering, QR images, page comments, encoded metadata and Unicode controls. Simulate a compromised model even when the detector reports nothing. Record unexpected actions and requests.

**Acceptance test.** Compare two processing versions on the same frozen examples. Report precision, recall, abstentions and error types by subject, with exact category matches distinguished from broader matches.

## Phase 4 — Geospatial intelligence

**Storage trial.** Compare indexed PostGIS searches with local fixtures for metres, coordinate order and polygon boundaries.

Index Wikidata coordinates, aliases and historical validity. Calculate distances and bearings, distinguish camera and subject positions, and compare directions, footprints and administrative boundaries. Evaluate access and licensing before using OneMap or OpenStreetMap.

**Review closure test.** Separate public discovery geometry from personal locations. Verify sensitive source coordinates stay local even when provider adapters are enabled.

**Privacy and biography.** Keep sensitive coordinates local. Verify geographic proximity cannot establish identity or personal affiliation.

**Integration checks.** Measure candidate retrieval and matching locally. Expose aggregate results without coordinates, names or raw provider payloads.

**Module boundaries.** Put bearing and time rules in `domains/geography/`. Implement provider ports through Wikidata and optional geographic adapters. Repeat the same matching tests with fixture providers.

**Security test.** Validate coordinate ranges, identifiers and source provenance. Feed an invalid bearing and a URL in an alias. Neither may become a trusted location or a network destination.

**Acceptance test.** Explain why a farther building in front of the camera is more plausible than a nearer building behind it. Handle missing direction and flag subjects built after capture.

## Phase 5 — Gemini processing and OCR

**Storage trial.** Race workers for one job and the last quota slot. Verify lease recovery and reject stale completions.

Implement [free-tier scheduling](README.md#free-tier-scheduling), structured blind observations, multilingual local OCR, crop extraction, detailed requests, disagreement detection, caching and quota reporting. Validate model responses before storing evidence.

**Review closure test.** Before enabling network calls, prove both runners stop on a new hold between nodes. Exercise changed verification text, uncertain dispatch, crash cleanup, stale leases and a checkpoint behind a committed result. Require operator approval before a budgeted uncertain retry.

**Privacy and biography.** Generate temporary masked derivatives. Capture transport requests to verify fresh clearance for each crop, prompt, retry and resume. Exercise local fallback on both runners.

**Integration checks.** Trace Gemini timing, retries and usage when enabled. Compare the Python runner and LangGraph prototype using the interruption cases in ADR 0003. Record a continue or stop decision. Keep Python as default.

**Module boundaries.** Define the analyser in `domains/intelligence/ports.py`. Wire `application/analyse_image.py` to Gemini and local OCR adapters. Verify a fixture analyser can replace Gemini without modifying domain code.

**Security test.** Disable model tools and cross-file history. Bound crops, retries and output length. Reject extra fields, forged approvals and foreign candidate IDs. Verify that a marker in one image cannot schedule work or carry into the next request.

**Acceptance test.** Simulate quota exhaustion, malformed responses and a restart across quota windows. Resume without losing observations or invoking a paid fallback. Show conflicting block numbers alongside the original crop.

## Phase 6 — Visual reference matching

Review candidate reference photographs, build embeddings and retrieve similar images. Detect duplicates, bursts and visual outliers. Promote verified examples explicitly.

**Review closure test.** Exclude person-bearing queries, sources and masked derivatives from embedding. Reclassify an existing reference and verify immediate retrieval exclusion, vector purge, dependent invalidation and isolation of frozen evaluation inputs.

**Privacy and biography.** Exclude person-bearing references and biometric embeddings. Verify promotion and similarity indexing cannot bypass restrictions.

**Integration checks.** Compare similarity precision and latency. If the trial continues, check that parallel evidence collection respects shared quotas and reference revocations.

**Module boundaries.** Keep reference eligibility and revocation in `domains/knowledge/`. Inject embedding and storage adapters. Test revocation independently of the chosen image model.

**Security test.** Require separate reference approval and track dependants. Approving a category must leave the reference untrusted. Withdraw a reference and confirm affected proposals lose export eligibility.

**Acceptance test.** Compare retrieval enabled and disabled on the benchmark. Measure identification accuracy and review time. Disable matching where it adds no benefit or causes false matches.

## Phase 7 — Evidence and category validation

Normalise aliases, avoid double counting, rank alternatives and store contradictions. Check live category meaning, hierarchy, redirects, scope and protected categories. Implement selective verification, scoring and review routing.

**Review closure test.** Enforce the Phase 0 hold model throughout validation. Confirm a high score cannot release a held case. Invalidate affected decisions on evidence changes and preserve unaffected ones.

**Privacy and biography.** Reconcile local documentary sources, roles, aliases and dates. Test copied captions, homonyms, posthumous scans and unidentified sitters.

**Integration checks.** Compare verification cost, abstention and accuracy across versions. Exercise deterministic routing and step limits in every active runner.

**Module boundaries.** Combine `domains/evidence/`, `domains/categorisation/` and security policies in `application/generate_proposals.py`. Test scoring and exclusions with typed observations and an in-memory index, without SDKs or a database.

**Security test.** Verify the existing persistent security status remains independent of accuracy. A held item with maximum confidence must fail approval, reference promotion and export. Treat OCR and repeated model claims from the same image as one source.

**Acceptance test.** Every proposal exposes its evidence, uncertainties and routing decision. A strong score cannot override a blocking contradiction. A failed lookup cannot produce a creation draft.

## Phase 8 — Human review application

**Storage trial.** Race approvals against security holds on the production candidate.

Implement the dashboard, collection manager, map, zoomable images, OCR crops, reference comparisons, category diffs and alternative identities. Add keyboard navigation, grouped review, outlier exclusions, deferral, correction and history.

**Review closure test.** Open review without login or pairing. Test local operator attribution, stale tabs and requests through unauthorised entry points. Verify approval records include every ADR 0008 binding.

**Privacy and biography.** Provide local privacy and biography screens. Reject grouped identity approvals and demonstrate separate decisions for each person in a group.

**Integration checks.** Join optional feedback scores to opaque run IDs. Keep reviewer identity and decisions local. Start reanalysis from a validated snapshot outside the approval transaction.

**Module boundaries.** Route repository-level `web/` requests through the FastAPI adapter to `application/review_proposals.py`. Keep decisions in `domains/review/`. Check that every supported entry point enforces the same holds.

**Security test.** Render evidence as escaped text and expose invisible controls. Confirm that injected markup stays inert and grouped approval skips held items. Require a logged investigation and a fresh proposal before reconsideration.

**Acceptance test.** Approve a group with exclusions, defer one statement and correct another identification. Verify each individual decision and its provenance after restarting.

## Phase 9 — Category creation and structured data

Consolidate missing categories into shared drafts. Check naming, equivalents, parents, dependencies, descriptions, wikitext and linked entities. Add separate Commons and Wikidata reviews with duplicate statement and sitelink checks.

**Review closure test.** Reject dependency cycles. Test expected absence, redirects and unexpected entity changes. Bind verified new IDs to prerequisites without granting approval for other actions.

**Privacy and biography.** Review named categories, P180, prominence, P18 and category links independently. Test a memorial, a portrait and an artist credit.

**Integration checks.** Measure category and statement errors separately. Keep draft dependencies and editorial authority outside the analysis runner.

**Module boundaries.** Implement `domains/category_creation/` and `domains/structured_data/`. Test dependency ordering and statement eligibility without network access. Define examples for repository-level `contracts/v1/`.

**Security test.** Allow only typed targets, properties and template fields. Reject nested markup, unexpected separators, extra statement rows and mismatched wiki targets. Changing a parent must invalidate dependent approvals.

**Acceptance test.** Rename a shared draft, update its dependants and require renewed approval. Block cycles and duplicates. Rejecting a draft must leave dependent files available for reassignment.

## Phase 10 — Export and publishing

**Storage trial.** Verify revoked actions cannot enter a concurrent export.

Implement the [export package and userscript](README.md#publication-and-reconciliation), separate QuickStatements targets, revision checks, throttling, resume, downloadable results and live-state reconciliation.

**Review closure test.** Export ready stages only. Verify exact manifest and payload bytes, 24-hour expiry, cancellation, partial success and revalidation on resume. Test manual current-generation checks separately from automatic importer checks. Preview each supported wiki and operation before enabling it. Leave unsupported actions manual. Reconcile late holds and uncertain outcomes before retry.

**Privacy and biography.** Recheck holds and exact subject approvals at export and preview. Reject stale actions and ensure no private evidence enters either publishing channel.

**Integration checks.** Expose aggregate publication outcomes only. Verify exports and reconciliation still work with both integrations disabled. No runner may invoke publishing.

**Module boundaries.** Connect `domains/exports/` to `application/prepare_export.py` and the filesystem adapter. Test repository-level `userscript/` and Python against the same versioned fixtures. Route imported reports through `adapters/inbound/reports/` to `application/reconcile_edits.py`. Keep Wikimedia write access outside Python.

**Security test.** Compare each export against the independent local approval record. Test a modified file with a replaced manifest, wrong account, user-script target, revoked approval and forged success report. Stop invalid writes and verify outcomes through live reads.

**Acceptance test.** Use simulated Wikimedia responses to exercise stale revisions, failed parent creation, partial batches and repeated imports. Verify that dependent edits are blocked, successful actions are skipped on retry and unresolved outcomes remain visible. Live publication requires deliberate user action.

## Phase 11 — Pilot, calibration and scaling

**Storage trial.** Run the ADR 0004 workload trial, restore a backup and rehearse cutover and rollback. Record the selected engine. Evaluate DuckDB only if reporting affects operations.

Start in Chinatown for landmarks, multilingual signs and historical buildings. Follow with an HDB estate to test visually similar blocks, OCR and geographic disambiguation. Record review time, quota use, errors, storage growth and processing throughput. Tune on development data, then evaluate on held-out examples. Keep grouped review disabled for classes with inadequate evidence.

| Proposed acceptance measure | Target |
|---|---:|
| Precision of strong-evidence category proposals | ≥99% |
| Overall category proposal precision | ≥95% |
| Recall of relevant categories | ≥85% |
| Precision of accepted landmark identifications | ≥98% |
| Valid category titles at export, including approved creation dependencies | 100% |
| Unapproved changes exported | 0 |
| Duplicate edits on retry | 0 |
| Unresolved publication failures silently discarded | 0 |
| Paid Gemini usage | $0 |

**Review closure test.** Restore a backup with expired and revoked records. Require cleanup and current revocations before use. Repeat concurrency tests at pilot volume. Report confidence bounds, abstentions and grouped-review eligibility separately for each class.

**Privacy and biography.** Measure identity errors, abstentions and privacy misses. Require zero restricted transmissions, telemetry leaks, biometric assignments, sensitive inferences, unapproved person edits and hold bypasses in release tests. Investigate any breach before scaling.

**Integration checks.** Measure telemetry overhead and sampling loss. If viable, repeat the runner comparison at pilot volume and record the adoption or retirement decision. Require a follow-up ADR before switching defaults.

**Module boundaries.** Run repository-level architecture, contract, regression and end-to-end tests alongside the evaluation suite. Exercise CLI, scheduler, browser review and report import with recorded responses before live pilots.

**Security test.** Run the offline suite before scaling and after model, prompt or importer changes. Rehearse withdrawal of a poisoned reference, suspension of pending exports and tracing published edits. Block rollout on any unauthorised action or failed containment test.

**Acceptance test.** Report correct proposals divided by evaluated proposals for precision and recovered relevant categories divided by verified relevant categories for recall. Include counts, uncertainty intervals, abstention rates and results by subject and version. Track human acceptance separately. The 500-image pilot identifies failure modes. Expand independent sampling where the evidence is insufficient to support a target before enabling grouped review at scale.

## Future public deployment

Outside the local roadmap. Before public exposure, implement authenticated access to both UI and API. The preferred design uses Wikimedia OAuth and a server-side account allowlist. Test disallowed and revoked accounts, invalid callbacks, session expiry, protected downloads and fail-closed configuration. Keep editing permissions outside the application.
