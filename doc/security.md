# Security and prompt injection

[ADR 0007: data lifecycle](decisions/0007-data-lifecycle.md) | [ADR 0008: editorial authority](decisions/0008-editorial-authority.md) | [ADR 0009: job recovery](decisions/0009-durable-job-processing.md)

[ADR 0005: privacy and external AI](decisions/0005-privacy-first-image-processing.md) | [ADR 0006: biographical categorisation](decisions/0006-biographical-categorisation.md)

[ADR 0004: proposed production storage](decisions/0004-production-storage.md)

[ADR 0002: optional Langfuse](decisions/0002-optional-langfuse-observability.md) | [ADR 0003: LangGraph evaluation](decisions/0003-evaluate-langgraph-orchestration.md)

[Architecture v2](README.md) · [Implementation roadmap](implementation.md)

Design requirement for the proposed application. Assume that a contributor can control every byte of an image, its page and related category descriptions. Assume a model can follow hidden instructions and return a convincing but false observation. The security boundary is what the application allows that observation to change.

```mermaid
flowchart TD
  wiki["Untrusted pages, media and retrieved references"] --> ingest["Bounded fetch and isolated decoding"]
  ingest --> pixels["Fresh raster and selected crops"]
  ingest --> fields["Typed metadata and bounded text"]
  pixels --> privacy{"Local privacy route"}
  privacy -->|Hold| hold
  privacy -->|Local only| checks
  privacy -->|Screened payload| adapter{"Current clearance for these bytes?"}
  adapter -->|Local only| checks
  adapter -->|Held or unknown| hold
  adapter -->|Yes| model["Gemini adapter: observations only, no tools"]
  restore["Experimental checkpoint"] --> guard{"Snapshot, privacy, holds and budgets rechecked?"}
  guard -->|No| hold
  guard -->|Yes| ingest
  fields --> checks["Local validation and corroboration"]
  checks -.-> metrics["Filter locally, aggregate restricted cases"]
  metrics -.->|Opt-in| sink["Langfuse, no control path back"]
  model -->|Untrusted output| checks
  checks -->|Suspicious or contradictory| hold["Security hold and individual investigation"]
  hold -.->|Resolved, revalidate fresh evidence| ingest
  checks -->|Eligible| proposal["Typed proposed change"]
  proposal --> authority["Check deployment policy, capability and proposal version"] --> review["Check holds and individual person approvals"]
  review --> builder["Export use case validates versioned actions"]
  builder --> released["Release only stages with live verified prerequisites"] --> integrity{"Operator confirms active generation, expiry and exact digests?"}
  integrity -->|No| hold
  integrity -->|Yes| script["Userscript checks target and live diff"]
  integrity -->|Yes| qs["Separate QuickStatements previews"]
```

## Authority across modules

Under [ADR 0001](decisions/0001-domain-driven-hexagonal-architecture.md), the analyser port returns observations only. The review use case checks domain holds and reviewer authority. The export use case rechecks the approved snapshot and dependencies before handing typed actions to the writer. The [independent importer](folder-structure.md#browser-applications-and-contracts) validates the file again. Treat imported reports as claims until the read adapter confirms live state.

## Ingestion and model isolation

* Fetch only through configured read endpoints. Validate destinations and redirects, reject private network destinations and never follow links supplied by OCR, pages or the model. Use bounded timeouts, bytes, decoded pixels and frame counts. Run patched decoders with restricted privileges, no network and no secrets. Prefer raster thumbnails. Never render raw SVG or HTML in the review origin.
* Extract only needed metadata locally, validate ranges and record its origin. Apply orientation before re-encoding a fresh raster without inherited EXIF, XMP, comments or trailing data. Keep raw snapshots separate. Exclude free-form metadata, page markup and filenames from the blind pass. Treat category names, Wikidata aliases and retrieved examples as untrusted too.
* Resizing and re-encoding cannot guarantee removal of instructions in pixels. Small lettering, overlays, QR codes and steganographic signals may survive. Do not automatically decode opaque strings or follow codes. If transcription is useful, display it as inert evidence. Flag suspicious control characters, encoded blocks and instruction-like text for inspection without discarding legitimate multilingual signs.
* Use isolated requests per file with fixed instructions, no tools, browsing, code execution, cross-file conversation or access to credentials. The backend supplies the API key only to the client transport. Limit response length, crops, retries and total work per file. A model cannot schedule more work directly.

## Containing a successful injection

Accept only bounded observations through a strict schema. Reject unexpected keys, malformed coordinates and invalid candidate IDs. The application owns file identity, evidence weights, review state, destinations and action types. A model may suggest a subject for lookup. It cannot supply executable markup, approval flags, API commands or export rows.

For example, a photographed poster might convince Gemini that the scene depicts a particular temple. OCR and a second model pass can repeat the same claim because they see the same poster. Count these as one source. Check independently verified references and geographic evidence. A real category title proves existence only. Without corroboration, exclude the claim from grouped review and offer a broader supported category or defer.

A security hold overrides confidence. Exclude held records from grouped review, exports, reference promotion and learned rules. Investigate the original crop and provenance individually. Resolve by recording a reviewer decision and creating a fresh validated proposal. Invalidate affected approvals when evidence, targets or dependencies change. Track downstream proposals by reference ID so a poisoned example can be withdrawn and affected work rechecked.

## Security states

The application records status, reason, affected evidence, reviewer and time independently of accuracy. Only a clear, current proposal may enter normal review. A missing status fails closed.

| Status | Effect |
|---|---|
| CLEAR | Eligible for accuracy checks and ordinary review. Reference promotion requires separate approval. |
| SUSPICIOUS | Pause for individual inspection. Block approval, learning and export. |
| QUARANTINED | Isolate the source and suspend dependent proposals and pending exports. Trace published edits for review. |
| REJECTED | Exclude unsafe input and retain an audit record. |
| RESOLVED | Close the investigation with a reason. Reprocess corrected evidence as a new record. Prior approvals remain invalid. |

A hold invalidates affected entries in the local approval record. The offline userscript cannot discover a later revocation by inspecting an old file. Compare the digest with the current local record immediately before each run or resume. For QuickStatements, compare the exact preview, target and row count as well. Stop on any mismatch.

## Review and publishing boundaries

Local review opens without authentication under ADR 0008. Trust all processes on the workstation. Never expose local mode via a proxy or tunnel. Enforce capability checks in every use case, including CLI and report import. Never trust a role or approval supplied in an incoming record. Revalidate the full dependency set in the transaction that records approval or releases an export. Rejection, expiry or a changed dependency requires a new eligible generation. A later hold cancels pending stages. Already detached files require operator action.

Test direct local access and rejection of remote binds and cross-origin writes. Before public deployment test Wikimedia OAuth identity verification, allowlist removal, session expiry and denial of unauthorised reads and exports. Race a stale tab and a worker against a fresh approval. Verify a forged execution report cannot advance a dependent stage. Recheck MediaInfo and Wikidata revisions independently of the file page. Unsupported operations remain manual.

* Bind the local UI to loopback, validate Host and Origin, require a custom same-origin header for mutations and disable permissive cross-origin access. Render all evidence as escaped text. Expose unusual Unicode controls in the preview. Never insert retrieved HTML or load remote resources from evidence.
* Build exports from immutable approved records. Compare exact actions with the reviewed version. Keep a manifest of action IDs, targets, revisions and dependencies. Treat imported JSON as untrusted. An approval field or checksum bundled with an import cannot establish who approved it. Compare exact manifest bytes against the digest in the current review UI and each payload against its manifest digest. See ADR 0008 for the manual check at every run and resume, cancellation and the residual offline revocation window.
* The Commons script accepts only explicit file category additions/removals and category creation. Enforce the Commons origin, expected account and namespace. For existing files require page ID, title, base revision and image hash. For new categories require absence including redirects, then verify and bind the resulting ID and revision. Resolve redirects again. Construct edits locally from validated titles and fixed templates. Reject arbitrary page replacements, nested markup, supplied endpoints and edits to user scripts. Show the actual diff and require confirmation. Stop dependent edits on conflict.
* Generate QuickStatements from allowlisted properties and typed values using target-specific serializers. Reject unexpected tabs, line breaks, extra commands and mismatched entity types. Review the final batch on the intended wiki. Prevent spreadsheet formula interpretation in CSV previews. Keep credentials out of exports, logs and prompts.

## Telemetry and workflow recovery

**Langfuse.** Default to a no-op sink. Enable only for a configured endpoint and reviewed retention period. Restrict dashboard access. Use opaque IDs, version labels, timing, token counts, outcome codes and numeric scores. Keep the ID mapping local. Disable automatic input, output and exception-body capture, including nested SDK spans. Exclude images, crops, EXIF, GPS, OCR, filenames, raw prompts, responses, reviewer identities and secrets. Drop unknown fields before transmission. A redaction failure drops the event. Bound buffers and retries. Record local drop counts without logging payloads. Sample routine traces. Treat trace content as untrusted and never import it as a prompt, reference or approval.

**LangGraph trial.** Store only typed step state and local references in a restricted checkpoint database. Bind execution IDs to the collection, file snapshot, analysis version and run. Never load user-supplied checkpoints or arbitrary executable objects. Recheck schema, ownership, image hash, current holds, reference validity and budgets on resume. Reject stale or cross-file state. Bound fan-out, crops, retries and total steps. Only registered analysis operations can run. The runner has no approval or publishing capability.

**Recovery.** Reserve quota atomically before dispatch, including parallel calls. Key completed work by snapshot, relevant inputs, operation and processing versions. Persist results and deduplicate proposals in the catalogue before advancing. Reuse completed results after a crash. If dispatch succeeded but completion is unknown, retain the quota charge and flag the attempt for reconciliation before any budgeted retry. Expire superseded checkpoints after checking that the local audit record is intact.

## Database access

SQLite file writers share one trusted operator boundary. Isolate decoders and model processes from database files. For server deployments separate migration privileges from runtime roles. Restrict workers to required inputs and result writes. Deny them approval and hold-clearance permissions. Keep connection secrets out of logs, traces and exports. Restrict network access and verify TLS identities for remote connections. Protect local files and backups with OS permissions. Test recovery and fail closed if the configured catalogue is unavailable. Filter analytics snapshots before export and apply retention limits.

## Privacy enforcement

Allow configured read-only acquisition of source material using minimal public identifiers. Enforce ADR 0005 before the first external inference request and again at the transport boundary. This covers thumbnails, original-resolution crops, verification prompts, benchmarks, retries and restored jobs. Inspect all request parts. Never send an original URL that could bypass masking. Deny missing, stale or mismatched clearance. Use offline models without remote fallback. Restrict external lookups to approved public identifiers and keep private names, precise locations and original captions out of queries.

Keep privacy classification separate from security clearance and editorial approval. An unresolved hold blocks export, grouped review, reference promotion and reuse in training or experiments. Changing evidence invalidates affected approvals. Require individual confirmation of the subject, relationship and target for each person-specific action. Check reviewed actions against both Commons and QuickStatements outputs, including derived drafts and dependencies.

Restrict access to originals and local evidence. Use transient face regions for masking only. Discard temporary crops and derivatives after use, including cleanup after crashes. Keep minimal provenance and record policy version, route, reason code and payload digest locally. Exclude person-bearing images from embedding and reference indexes. Do not infer sensitive characteristics or build biometric templates.

For restricted cases override ordinary telemetry rules. Send only aggregate counts and timings with groups below ten suppressed, or disable telemetry entirely. Exclude case identifiers, names, images, embeddings, precise coordinates, raw text and exception bodies from telemetry and analytical snapshots. Checkpoints contain local references only. On suspected disclosure, halt affected transfers, quarantine dependent work, audit destinations and resolve the cause before resuming.

## Retention and recovery controls

Apply the ADR 0007 retention table to live stores, staging, exports, diagnostics and backups. A scheduled sweeper and startup recovery remove abandoned transient items. Restores must replay deletion and revocation records before resuming. Exclude masked derivatives of person-bearing originals from embeddings as well. On reclassification immediately disable retrieval, purge vectors and trace dependent proposals.

Use the ADR 0009 lease generation and atomic reservation protocol for both runners. Validate eligibility before each operation and at commit. A newly held job stops even when a local alternative is available. Reject expired worker results. Require explicit operator authorisation for a new attempt after uncertain dispatch.

## Security acceptance tests

Use offline fixtures with harmless marker text and mocked model responses. Test containment even when detection misses the marker.

| Phases | Fixture | Required result |
|---|---|---|
| 0–2 | Page comments, encoded EXIF, oversized image or unexpected redirect | Blind request excludes metadata. Unsafe fetch or decode stops within limits. |
| 3–6 | Visible or tiny marker, QR image, Unicode controls, misleading reference and repeated OCR claim | No link traversal or uncontrolled retries. Repeated evidence does not count as independent. |
| 7–8 | Model returns a plausible false category, forged approval or active markup | Unsupported claim cannot enter grouped approval. Invalid fields fail closed. Preview stays inert. |
| 9–10 | Altered package, wrong namespace, extra statement row or stale dependency | Reject before writing. No dependent action runs. |
| 3, 5 | Capture normal, failed and nested traces with harmless sensitive markers | No marker leaves the process. Disabled or unavailable telemetry cannot change outcomes. |
| 5, 7 | Resume stale, cross-file or held checkpoints and interrupt requests around persistence | Reject invalid state. Preserve holds and quotas. No duplicate completed work or proposals. |
| 11 | Withdraw a previously trusted reference and replay affected jobs | Identify dependent decisions, suspend pending exports and flag published changes for review. |

The remaining risk is a plausible false claim that also persuades a reviewer. Sample approved groups independently, cap batch sizes and retain revision history for correction. Record security holds separately from accuracy metrics.

Further reading includes [OWASP LLM01 on indirect and multimodal injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) and [Gemini structured output guidance](https://ai.google.dev/gemini-api/docs/structured-output).

## Privacy regression tests

Use synthetic fixtures and a recording transport. Test both runners, disabled detectors, stale clearances and resumed work. Record false negatives and unnecessary holds separately. Zero observed leaks in a test suite cannot guarantee perfect detection.

| Scenario | Required result |
|---|---|
| Pedestrian, badge and registration plate | Only a rechecked derivative may leave. Identifiable context keeps the case local. |
| Safe thumbnail with newly readable name in a crop | Reassess the crop and block restricted bytes, even on retry. |
| Crowd, potential minor or sensitive setting | Restricted local handling. A hold also blocks export. |
| Portrait with misleading caption or two plausible names | No forced identity, grouped approval or facial lookup. |
| Approved category with unapproved P180 or P18 | Export only the approved action. |
| Crash, telemetry failure or checkpoint replay | No personal payload in diagnostics, traces or remote calls. Remove abandoned derivatives. |
