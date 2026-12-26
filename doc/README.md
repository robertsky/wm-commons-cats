# Singapore Commons Categoriser — architecture v2

[ADR 0007: data lifecycle](decisions/0007-data-lifecycle.md) | [ADR 0008: editorial authority](decisions/0008-editorial-authority.md) | [ADR 0009: job recovery](decisions/0009-durable-job-processing.md)

[ADR 0005: privacy and external AI](decisions/0005-privacy-first-image-processing.md) | [ADR 0006: biographical categorisation](decisions/0006-biographical-categorisation.md)

[ADR 0004: proposed production storage](decisions/0004-production-storage.md)

[ADR 0002: optional Langfuse](decisions/0002-optional-langfuse-observability.md) | [ADR 0003: LangGraph evaluation](decisions/0003-evaluate-langgraph-orchestration.md)

[ADR 0001](decisions/0001-domain-driven-hexagonal-architecture.md) | [Folder structure](folder-structure.md)

**Target architecture** · [Implementation phases and acceptance criteria](implementation.md) · [Security and prompt injection](security.md) · [Existing crawler decisions](../DECISIONS.md)

The local application discovers Commons photographs within a geographic area, identifies visible subjects and proposes edits. The reviewer decides what to publish. Only the Commons userscript and QuickStatements perform Wikimedia edits.

The repository includes the [Phase 1 category index](category-index.md) and the [Phase 0 fixture workflow](../README.md#run-the-phase-0-exercise). The diagrams describe the target system. Live image processing, full review and publishing remain planned.

The [pre-Phase 0 review](phase-0-review.md) maps all nine findings to decisions and delivery tests. Architecture decisions describe intended behaviour. See the Phase 0 and Phase 1 checkpoints for the implemented subset.

## Code dependencies

The Python backend is a domain-driven modular monolith. Arrows here mean **imports or implements**. Inbound adapters call use cases, while outbound adapters implement interfaces owned by the core. The composition root selects implementations at startup.

```mermaid
flowchart TB
  root["bootstrap.py"] --> inbound["Inbound adapters: FastAPI, CLI, scheduler, reports"]
  root --> outbound["Outbound adapters: Gemini, OCR, Wikimedia reads, database drivers, files"]
  root --> app
  subgraph core["Python application core"]
    app["Application use cases and job coordination"] --> rules["Domains: privacy, biography, evidence, security, categorisation, review and exports"]
    app --> ports["Domain-owned ports: local detectors, masking, analyser, index, repositories and export writer"]
    rules --> types["Domain models and shared identifiers"]
    ports --> types
  end
  app --> optional["Application ports: workflow runner and telemetry"]
  root --> runners["Python runner or experimental LangGraph adapter"]
  root --> sinks["No-op sink or optional Langfuse adapter"]
  runners -->|Implements| optional
  sinks -->|Implements| optional
  inbound --> app
  outbound -->|Implements| ports
```

For example, the scheduler calls the image analysis use case. That use case receives an analyser through the intelligence domain's port. Switching from a Gemini adapter to a fixture changes the wiring. The evidence and review rules stay the same. The [folder guide](folder-structure.md) maps each responsibility to its package.

## System architecture

Arrows below show **runtime data flow**. The use cases coordinate the workers and review sessions. The detailed workflows retain the security checks at each boundary.

Treat external content and every model response as untrusted, even after re-encoding or schema validation. The model can describe evidence. Only local code can propose typed actions, and only a reviewer can approve them. Security holds take precedence over confidence throughout the workflow.

```mermaid
flowchart TB
  subgraph sources["1 · Untrusted external sources"]
    commons["Commons files, categories and MediaInfo"]
    places["Wikidata and optional OneMap / OpenStreetMap"]
  end
  subgraph ingestion["2 · Acquisition"]
    read["Outbound read adapters: host, redirect and size limits"]
    decode["Isolated decoding, fresh rasters and typed metadata"]
    crawl["Single refresh owner and pinned graph versions"]
    fetch["Geographic discovery, metadata and reference photos"]
    collect["Entity and boundary collection"]
  end
  subgraph storage["3 · Storage by deployment"]
    categoryIndex[("Category graph")]
    db[("Authoritative catalogue")]
    images["Raster cache and separately approved references"]
    geo[("Geographic index")]
  end
  subgraph analysis["4 · Image intelligence"]
    jobs["Scheduler adapter to analysis use case and quota checks"]
    vision["Analyser port to Gemini and OCR adapters, no model tools"]
    context["Geography, history and visual similarity"]
  end
  subgraph validation["5 · Accuracy checks"]
    schema{"Bounded observation schema valid?"}
    clear{"Security checks clear?"}
    hold["Security hold: investigate individually"]
    reconcile["Reconcile evidence and rank possible identities"]
    validate["Check category meaning, hierarchy and live availability"]
    score["Challenge uncertain claims, detect conflicts and score each change"]
  end
  subgraph proposals["6 · Proposals"]
    changes["File changes and shared category drafts"]
    claims["Commons and Wikidata statements"]
  end
  subgraph review["7 · Editorial review"]
    route["React and FastAPI: escaped evidence and exact changes"]
    decision["Review use case: approve, correct, reject or defer"]
  end
  subgraph publication["8 · Publication"]
    export["Recheck holds and approvals, serialise typed actions"]
    script["Verify digest, account, targets and live diff"]
    qs["Validate and preview each wiki batch"]
    verify["Import results and verify live state"]
  end
  subgraph evaluation["9 · Quality assurance"]
    gold["Human-verified benchmark"]
    metrics["Measure errors, calibrate and report"]
  end
  commons --> read
  places --> read
  read --> crawl --> categoryIndex
  read --> fetch --> decode
  decode -->|Minimal snapshot and provenance| db
  decode -->|Transient workspace| images
  read --> collect --> geo
  db --> jobs --> runner["Python workflow by default, LangGraph in trials"]
  runner --> privacy{"Local privacy screening"}
  privacy -->|Hold| hold
  privacy -->|Local evidence| context
  privacy -->|Portrait| bio["Documentary identity and role checks"] --> reconcile
  privacy -->|Eligible payload| dispatch{"Adapter rechecks exact request"}
  dispatch -->|Clear| vision
  dispatch -->|Local only| context
  dispatch -->|Held or unknown| hold
  runner -.->|Trial only| checkpoints[("workflow.sqlite")]
  runner -.-> events["Allowlisted events and local redaction"]
  metrics -.-> events
  events -.->|Explicit opt-in| traces["Langfuse traces and experiment comparisons"]
  images --> privacy
  geo --> context
  vision --> schema
  schema -->|Invalid| hold
  schema -->|Valid| reconcile
  context --> reconcile --> validate
  categoryIndex --> validate
  read -->|Live lookup| validate
  validate --> clear
  clear -->|No| hold
  hold -.->|Resolved, fresh evidence| jobs
  clear -->|Yes| score
  score --> changes --> route
  score --> claims --> route
  route --> auth["Reviewer context and current proposal revision"] --> kind{"Person-specific action?"}
  kind -->|Yes| individual["Individual evidence and role review"] --> decision
  kind -->|No| decision
  decision -->|Approved only| export
  export --> contract["Versioned Commons action file"] --> script
  script --> report["Report import adapter"] --> verify
  export -->|Only released stages| qs --> verify
  verify -.-> db
  decision -.->|Decision history only| db
  decision -.->|Separate reference approval| promote["Recheck holds and provenance"]
  promote -->|Eligible only| images
  hold -.->|Revoke affected approvals| db
  gold --> metrics
  decision -.-> metrics
  verify -.-> metrics
  metrics -.->|Reviewed calibration| score
```

## Workflow recovery and observability

The two adapters are independent. The normal installation uses the Python runner and sends no telemetry. The following diagram shows one image job. Every Gemini call, including verification and retries, follows the same admission path.

```mermaid
flowchart TD
  queue["Local queue admits a file snapshot"] --> run["Python runner or Phase 5 LangGraph trial"]
  run --> claim["Claim or renew fenced lease"] --> check{"Current lease, inputs, holds and progress valid?"}
  checkpoint[("Trial checkpoint IDs and step")] -.-> check
  check -->|No| stop["Stop and reconcile locally"]
  check -->|Yes| step{"Next operation"}
  step -->|Permitted local evidence| local["OCR, geography or eligible references"]
  step -->|Locally screened and eligible| quota{"Quota and step budget available?"}
  quota -->|Quota exhausted| pause["Persist next eligible time and release worker"]
  pause -.->|Scheduler resumes| queue
  quota -->|Step limit reached| stop
  quota -->|Yes| reserve["Reserve quota and record attempt"] --> eligibility{"Exact payload still cleared at dispatch?"}
  eligibility -->|No| stop
  eligibility -->|Yes| providerRequest["Commit intent, recheck at transport and dispatch"]
  providerRequest -->|Uncertain| unknown["Keep charge and reconcile before retry"]
  providerRequest -->|Known transient failure| pause
  local --> save["Fenced transaction checks holds and commits result with progress"]
  providerRequest -->|Validated response| save
  save -.->|Trial only| checkpoint
  save -->|Recheck before next operation| check
  step -->|Complete| out["Commit unique proposals under current lease and holds"]
  save -.-> filter["Filter bounded metrics locally"]
  out -.-> filter
  filter -.->|Enabled only| lf["Langfuse"]
```

A telemetry outage cannot delay the queue or trigger reanalysis. A checkpoint cannot authorise a decision. See the [recovery rules](security.md#telemetry-and-workflow-recovery).

## Runtime and data ownership

The table below names development files. Production would keep the same logical repositories in one PostgreSQL database. SQLite crawler files can remain staging inputs. Experimental workflow checkpoints remain disposable.

```mermaid
flowchart LR
  clients["API, CLI and workers"] --> ports["Repository ports"]
  ports --> select{"One configured profile"}
  select -->|Development| local[("SQLite files")]
  select -->|Proposed production| server[("PostgreSQL with PostGIS")]
  crawler["Complete crawler snapshot"] --> stage["Stage and verify graph version"] --> server
  server -.->|Optional filtered snapshot| analytics["DuckDB offline reporting"]
```

Run a React and TypeScript review interface on localhost with a Python FastAPI backend. Windows Task Scheduler starts resumable workers independently of the review interface. The selected catalogue holds job state. Store model files separately from cleared caches and expiring exports. Regenerate review crops on demand from the exact source and discard after use. Keep the Gemini key local and exclude credentials from exports.

| Development store | Contents and lifetime |
|---|---|
| singapore.sqlite | Replaceable category graph, parent and child edges, skipped branches and refresh state. Run `categories.ensure()` under the shared refresh lock before opening it. Pin the completed generation for the job. Close readers before replacement on Windows. Stop on refresh failure unless the operator selects offline mode. |
| catalogue.sqlite | Collections, files, metadata snapshots, jobs, observations, candidate identities, evidence, proposals, shared drafts, approvals, verified corrections, benchmarks, export actions and results. Retain across graph refreshes. |
| workflow.sqlite | Experimental LangGraph progress only. Reconcile with catalogue.sqlite before resuming. |
| geography.sqlite | Wikidata entities, aliases, coordinates, building footprints, boundaries, historical validity and an RTree spatial index. Record source and retrieval date. |
| Visual reference store | Reference images, embeddings and verified subject links. Keep unverified examples separate. |
| Filesystem cache | Cleared thumbnails and model files only. Separate transient decoding, restricted extracts and expiring exports according to ADR 0007. |

In development use SQLite FTS5 for title search, Shapely and PyProj for geometry, Leaflet for maps, Pillow for crops and mwparserfromhell for wikitext. Benchmark PaddleOCR against Tesseract and DINOv2 against CLIP. Start with NumPy similarity search and consider FAISS if retrieval becomes slow. Local OCR and embeddings should be optional on CPU-only machines.

### Discovery and provenance

Combine polygons, bounding boxes or radii with category, uploader, date and explicit file filters. Subdivide dense searches, follow continuation and deduplicate by Commons page ID. Report gaps in coverage, especially files without coordinates. Follow the [Commons request policy](../DECISIONS.md#commons-request-policy).

Capture stable wiki and page identifiers, image hash and independently versioned file, MediaInfo and Wikidata state. Extract only permitted typed facts from wikitext and EXIF. Keep camera and subject coordinates distinct. Preserve source versions, region coordinates, model and prompt versions, evidence provenance, validation results and decisions under ADR 0007. Reacquire matching originals when needed. Never substitute another image for missing evidence.

A changed image requires fresh analysis. Metadata-only changes can reuse eligible pixel observations after rechecking affected decisions. Track target-specific preconditions, including expected absence for category creation, under ADR 0008.

## Privacy and biographical review

Screen each image locally before external analysis. A local-only route still permits safe editorial work. A privacy hold suspends that work pending investigation. Neither runner can override a hold.

```mermaid
flowchart TD
  screen["Local face, person, context and text screening"] --> route{"Most restrictive applicable route"}
  route -->|Sensitive| hold["Restricted privacy investigation"]
  route -->|Uncertain| offline["Local analysis or manual review"]
  route -->|Incidental identifiers| mask["Create temporary masked derivative"]
  mask --> recheck{"Identity removed from image and context?"}
  recheck -->|No or uncertain| offline
  recheck -->|Yes| gate
  route -->|Screened standard image| gate{"Adapter verifies exact outbound payload"}
  gate -->|Local only| offline
  gate -->|Held or unknown| hold
  gate -->|Clear| remote["Gemini observation"]
  route -->|Portrait or named subject| sources["Local captions, inscriptions and archival evidence"]
  sources --> role["Distinguish depicted person, creator and commemorated person"]
  role --> match{"Documented role and unique Wikidata match?"}
  match -->|No| unknown["Defer identity or suggest generic category"]
  match -->|Yes| person["Review each named category and statement individually"]
  person --> final["Recheck holds and exact approvals before export"]
```

For example, a scan dated 2025 of a nineteenth-century portrait may credit a photographer and name a sitter. Compare the sitter with the original portrait date. Keep the scan date and creator role separate. A verified sitter category does not establish that this file should become the person's Wikidata image.

## Processing and accuracy

```mermaid
flowchart TD
  file["Untrusted photograph and snapshot"] --> clean["Bounded decode, re-encode and separate typed fields"]
  clean --> allowed{"Local screening and adapter clearance?"}
  allowed -->|Privacy hold| locked
  allowed -->|Cleared pixels only| blind["Describe visible features without candidate names"]
  allowed -->|Local evidence including local-only cases| local["OCR, geography, history and verified visual matches"]
  blind --> valid{"Valid observation schema?"}
  valid -->|No| locked
  valid -->|Yes| small{"Small or uncertain text?"}
  small -->|Yes| crop["Recheck each crop locally before any external OCR"]
  small -->|No| inspect
  merge["Reconcile evidence and compare identities"]
  crop --> inspect["Validate every model response and inspect OCR and metadata"]
  inspect -->|Invalid or suspicious| locked["Security hold blocks scoring and export"]
  inspect -->|Eligible| merge
  local --> inspect
  merge --> conflict{"Unresolved contradiction?"}
  conflict -->|Yes| hold["Quarantine"]
  conflict -->|No| known{"Specific identity supported?"}
  known -->|No| broad["Use a supported broader subject or defer"]
  known -->|Yes| find["Retrieve candidate categories"]
  broad -->|Supported| find
  find --> check["Inspect meaning, parents, redirects and live status"]
  check -->|Exists| change["Propose file change"]
  check -->|Confirmed missing| draft["Draft category and parents"]
  check -->|Lookup failed| retry["Defer and retry"]
  change --> challenge["Verify locally or repeat eligibility checks before external verification"]
  draft --> challenge
  challenge --> security{"Verification output valid and security clear?"}
  security -->|No| locked
  security -->|Yes| gate{"Blocking conflict after verification?"}
  gate -->|Yes| hold
  gate -->|No| rank["Score each proposal and route for review"]
```

1. **Observe first.** Only after privacy clearance, give Gemini the screened derivative without existing categories, filenames or candidate identities. Request structured observations, visible text, bounding boxes and uncertainties. Treat text in images and metadata as evidence only.
2. **Read small text.** Use local OCR. Compare with Gemini only on separately cleared crops. Show uncertain characters and the temporary crop locally within the retention limits. Handle English, Chinese variants, Malay, Tamil, street abbreviations and HDB block numbers.
3. **Check place and time.** Compare candidate distance, bearing, footprint, camera direction and field of view where available. A nearby building may be behind the photographer. Distinguish views of a subject from views taken from it. Check construction, demolition and renamed entities against capture dates. Verify access and licensing before enabling optional geographic sources.
4. **Compare identities.** Retrieve aliases, nearby entities and verified visual neighbours. Record alternatives and contradictions. Avoid counting copied descriptions and filenames twice. Similar façades or consecutive frames alone cannot establish identity. Allow an unknown result.
5. **Validate categories.** Inspect descriptions, sample members, parents, subcategories, templates and linked entities. Follow redirects and check equivalent titles. The graph has cycles, multiple parents and incomplete branches. A local miss never justifies creation. Check live Commons first, including immediately before publication.
6. **Preserve context.** Prefer the most specific applicable category within each subject dimension. An ancestor can still represent another subject. Preserve unrelated categories, sort keys, photographer, maintenance, licence and template-generated categories. Review removals separately. See [Commons category guidance](https://commons.wikimedia.org/wiki/Commons:Categories).
7. **Challenge proposals.** Use local verification by default. For external verification, clear the entire newly assembled request with its derivative, allowed candidate fields and minimal evidence. Exclude the first rationale. Prioritise removals, creations, Wikidata edits, ambiguous identities, large groups and random samples. Repeated calls to the same model can share errors.

### Free-tier scheduling

Use the Google Gen AI SDK with an unbilled AI Studio project, ordinary requests and a configurable Flash-Lite model. Check [project limits](https://aistudio.google.com/rate-limit) before scheduling. Track request and token budgets by minute and day. Start with one concurrent request. Persist retry times, back off on rate limits and resume after quota resets. Disable paid fallback.

| Initial share of requests | Work |
|---:|---|
| 65% | Blind visual analysis |
| 15% | Detailed crops and OCR checks |
| 10% | Additional verification |
| 5% | Random quality samples |
| 5% | Retries |

Redistribute unused capacity and prioritise pending reviews. Cache by image hash, relevant inputs and processing version. Local work can continue while Gemini waits.

## Application access

```mermaid
flowchart LR
  mode{"Deployment mode"}
  mode -->|Local POC| local["Loopback only, no login"]
  mode -->|Future public server| oauth["Wikimedia OAuth sign-in"]
  oauth --> allowed{"Verified account on allowlist?"}
  allowed -->|No or unknown| deny["Deny access"]
  allowed -->|Yes| review["Review and explicit approvals"]
  local --> review
  review --> files["Approved exports"]
  files --> wiki["Separate authenticated Wikimedia publishing"]
```

Local mode trusts the workstation and opens directly. Public mode is a future proposal, independent of database choice. See [ADR 0008](decisions/0008-editorial-authority.md) for the two trust models.

## Editorial workflow

Apply privacy and security holds before routing. Regardless of score, exclude person-specific actions from grouped approval. The local biography view presents sources, roles and alternative identities alongside separate controls for categories, prominence and statements. Keep restricted evidence out of exports.

Check [security status](security.md#security-states) before scoring and again before approval, promotion and export. Display text inertly and show unusual controls. Never allow a group action to clear a hold. Keep credentials out of prompts and logs. Check Host, Origin and a same-origin request header for local mutations.

Score individual changes. Initial experimental weights are visual identification 25, signage 20, geography 15, reference similarity 15, metadata 10, entity reconciliation 10 and sequence consistency 5. These points are provisional, not probabilities. Calibrate by subject type using held-out examples.

| Evidence | Default routing |
|---|---|
| 90–100 | Grouped review if the subject class meets measured precision targets |
| 75–89 | Individual review |
| 50–74 | Detailed evidence review |
| Below 50 | Manual identification or defer |
| Any blocking contradiction | Quarantine regardless of score |

Require dedicated review for category creation, removals, Wikidata changes, uncertain historical identities and large dependent groups. A group decision records one decision per affected proposal. Show outliers first. Allow exclusions, corrections, rejection, deferral and reanalysis.

The dashboard shows queue progress, quotas, backlog and publication results. Collection and review screens combine maps, zoomable images, OCR crops, reference photographs, competing identities and exact category differences. Category management groups shared drafts by proposed title with descriptions, parents, linked items, wikitext and dependent files. Renaming propagates to dependants and invalidates affected approvals. Rejection returns dependants for reassignment.

Review structured data separately. Start with Commons depicts (P180) on MediaInfo IDs. Require direct evidence for camera or subject coordinates. Check existing statements and sitelinks before proposing Wikidata Commons category (P373), representative image (P18) or coordinate (P625) changes. Identifying a building alone does not justify changing its representative image.

## Publication and reconciliation

```mermaid
flowchart TD
  approve["Approved decisions"] --> preflight["Recheck privacy and security holds, individual approvals, dependencies and snapshots"]
  preflight -->|Incomplete| review["Return affected actions to review"]
  preflight -->|Ready| stage{"All prerequisites verified live?"}
  stage -->|Pending| wait["Withhold dependent actions"]
  stage -->|Yes| bundle["Issue expiring stage and manifest for eligible actions only"]
  bundle --> operator{"Current local generation and exact file digests confirmed?"}
  operator -->|No| review
  operator -->|Commons JSON| script{"Account, namespace and target preconditions valid?"}
  script -->|No| review
  script -->|Yes| diff{"Current live diff confirmed?"}
  diff -->|No| review
  diff -->|Yes| files["Create eligible categories or edit existing files"]
  operator -->|One wiki TSV| batch{"Exact rows, entity state and account verified?"}
  batch -->|No| review
  batch -->|Yes| qs["Confirm supported QuickStatements preview"]
  files --> result["Import execution reports and batch outcomes"]
  qs --> result
  result --> reports["Validate result IDs against manifest and query live state"] --> live{"Expected live state present?"}
  live -->|Yes| done["Record verified outcomes and resulting IDs"]
  done -.->|Reassess pending dependants| preflight
  live -->|No| review
```

Compare the exact manifest digest with the current review UI and each payload digest with the verified manifest. Check for revoked approvals before use. Detached exports cannot recall themselves. Discard stale copies and regenerate after any change. The userscript accepts only category additions, removals and category creation. Build wikitext locally from validated fields. Reject arbitrary commands, endpoints, page replacements and extra statement rows. See [publishing controls](security.md#review-and-publishing-boundaries).

Each stage includes `manifest.json`, a minimal `review-summary.csv`, instructions and only eligible payloads from `commons-changes.json`, `commons-sdc.tsv` and `wikidata.tsv`. Apply the exact-byte checks, 24-hour expiry and operator cancellation procedure in ADR 0008. Record unique action IDs, dependencies, expected revisions and approved payloads. Withhold dependent statements until category creation succeeds. Reject dependency cycles.

Install the importer through Commons `Special:MyPage/common.js`. Use the logged-in account and `mw.Api`. Parse data only, preview diffs, require confirmation, use creation-only protection and check revisions. Skip stale pages and already-applied changes. Preserve unrelated wikitext. Support throttling, pause, resume and downloadable results with before and after revision IDs. Never transfer browser cookies to Python.

Track approval, export, publication and live verification separately. Keep unresolved actions visible. Promote eligible corrections and non-person references only after dedicated review. Keep held-out data separate. Report reviewer acceptance separately from benchmark precision, recall and abstention. See the [pilot and release targets](implementation.md#phase-11--pilot-calibration-and-scaling).
