# Repository layout

[ADR 0007: data lifecycle](decisions/0007-data-lifecycle.md) | [ADR 0008: editorial authority](decisions/0008-editorial-authority.md) | [ADR 0009: job recovery](decisions/0009-durable-job-processing.md)

[ADR 0005: privacy and external AI](decisions/0005-privacy-first-image-processing.md) | [ADR 0006: biographical categorisation](decisions/0006-biographical-categorisation.md)

[ADR 0004: proposed production storage](decisions/0004-production-storage.md)

[ADR 0002: optional Langfuse](decisions/0002-optional-langfuse-observability.md) | [ADR 0003: LangGraph evaluation](decisions/0003-evaluate-langgraph-orchestration.md)

[ADR 0001](decisions/0001-domain-driven-hexagonal-architecture.md) · [Architecture](README.md) · [Phased delivery](implementation.md)

This is the target layout. Create directories as working features arrive. The current crawler and database remain at the repository root until their migration is tested.

```text
wm-commons-sg-cats/
├── src/sg_cats/
│   ├── __init__.py
│   ├── __main__.py                 # CLI entry
│   ├── bootstrap.py                # Construct and inject adapters
│   ├── domains/                    # Rules, types and domain-owned ports
│   ├── application/                # Use cases and job coordination
│   ├── adapters/
│   │   ├── inbound/                # api/, cli/, scheduler/, reports/
│   │   └── outbound/               # Provider, storage and media integrations
│   └── shared/                     # Stable identifiers, errors and value types
├── web/                            # Local React application
├── userscript/                     # Independently built Commons importer
├── contracts/v1/                   # JSON schemas and compatibility fixtures
├── config/                         # Reviewed defaults, seeds and policy
├── benchmarks/                     # Dataset definitions and splits
├── tests/                          # Python and cross-application checks
├── scripts/                        # Development and scheduled launch helpers
├── doc/decisions/                  # Numbered architectural decision records
├── var/                            # Local state excluded from Git
├── .env.example                    # Names and placeholders only
├── .gitignore
├── pyproject.toml
└── README.md
```

## Domain ownership

| Package under `domains/` | Owns |
|---|---|
| `categories` | Graph traversal, scope, aliases, redirects and category index queries |
| `discovery` | Collections, file identity, snapshot and deduplication rules |
| `geography` | Camera and subject locations, bearings, footprints and historical plausibility |
| `privacy` | Local classification, permitted processing, masking requirements, payload eligibility and retention |
| `biography` | Documentary identities, source independence, roles, homonyms and historical reconciliation |
| `vision` | Image and crop specifications, OCR regions and embedding inputs |
| `intelligence` | Observation schema, analysis requests, verification and quota policy |
| `evidence` | Source independence, contradictions and scoring |
| `categorisation` | Candidate selection, redundancy, protected categories and proposals |
| `knowledge` | Reference eligibility, corrections, provenance and revocation |
| `review` | Routing, grouping, human decisions and approval history |
| `category_creation` | Shared drafts, naming, parents and creation dependencies |
| `structured_data` | Commons and Wikidata claims, identity and duplicate checks |
| `security` | Hold states, permitted operations and audit requirements |
| `exports` | Approved action types, ordering, manifest and reconciliation rules |
| `evaluation` | Benchmark labels, metrics, regression and calibration |

Start each package with the rules it needs. For example, `domains/categorisation/redundancy.py` decides which broader assignments to flag. A graph query interface belongs in the consuming package's `ports.py`. Keep provider payloads, HTTP objects and SQL out of domain models. Share only stable types. Coordinate cross-domain work in `application/` to avoid circular imports.

## From a request to an observation

| Responsibility | Target location |
|---|---|
| Receive a scheduled job | `adapters/inbound/scheduler/` |
| Load the snapshot, enforce limits and coordinate a single file | `application/analyse_image.py` |
| Define the analyser port and typed observations | `domains/intelligence/ports.py` and `models.py` |
| Decode bounded media in isolation | `adapters/outbound/media/` |
| Call Gemini and translate its response | `adapters/outbound/gemini/` including versioned prompts |
| Supply local alternatives | `adapters/outbound/ocr/` and `embeddings/` |
| Persist jobs and observations | `adapters/outbound/sqlite/` for development or proposed `adapters/outbound/postgresql/` for production |
| Bind production or fixture implementations | `bootstrap.py` or the test setup |

Other use cases include `discover_files.py`, `generate_proposals.py`, `review_proposals.py`, `prepare_export.py`, `reconcile_edits.py` and `run_benchmark.py`. Place read clients under `adapters/outbound/{commons,wikidata,onemap,openstreetmap}/` and file operations under `adapters/outbound/filesystem/`. Job coordination belongs to the application. The scheduler starts jobs and the configured catalogue stores durable job state.

## Privacy and biography modules

```text
src/sg_cats/
  domains/
    privacy/          classification.py, policies.py, eligibility.py, retention.py, ports.py
    biography/        identities.py, evidence.py, relationships.py, reconciliation.py, ports.py
  application/
    screen_image.py
    reconcile_subjects.py
  adapters/outbound/
    face_detection/
    person_detection/
    anonymisation/
    local_vision/
```

The privacy domain selects permitted operations. Adapters detect regions and create temporary derivatives locally. The Gemini adapter checks clearance before sending. Both workflow runners use the same screening use case. The biography domain consumes documentary evidence without facial matching. Store source and decision provenance in the catalogue. Keep temporary derivatives outside ordinary caches and reference indexes.

Add local screens under `web/src/features/privacy/` and `web/src/features/biography/`. Cover disclosure paths in `tests/security/privacy/` and role and identity rules in `tests/unit/biography/`. Keep synthetic privacy fixtures separate from ordinary accuracy benchmarks.

## Workflow and telemetry extensions

Keep existing application use cases at their documented paths. The two application ports coordinate multiple domains. Domain-owned ports continue to describe individual capabilities.

```text
src/sg_cats/
  application/
    workflows/
      ports.py             # Runner interface and restricted step callbacks
      state.py             # Snapshot identity and versioned progress
      transitions.py       # Deterministic branching and limits
      image_analysis.py    # Default Python runner
    observability/
      ports.py             # Telemetry sink and no-op default
      events.py            # Bounded event types
      redaction.py         # Allowlist before dispatch
  adapters/outbound/
    langfuse/              # Optional tracing, experiments and scores
    langgraph/             # Trial graph, node bindings and checkpoints
  bootstrap.py             # Select runners and sinks independently
```

Keep SDK imports inside their adapters with lazy wiring at startup. Use separate optional dependency groups in `pyproject.toml`. Keep local prompts versioned under the Gemini adapter and the benchmark definitions in `benchmarks/`. The trial uses `var/db/workflow.sqlite`. The catalogue remains authoritative. No Langfuse deployment is needed for local operation.

Add offline equivalence and fault tests under `tests/integration/workflows/`, capture sanitised test events under `tests/integration/observability/` and exercise malicious restore and disclosure cases in `tests/security/`. Check that the core imports neither SDK in `tests/architecture/`.

## Lifecycle, authority and recovery

Keep the following responsibilities in the existing feature packages. Paths are relative to `src/sg_cats/`.

| Location | Responsibility |
|---|---|
| `domains/privacy/retention.py`, `eligibility.py` | Classify artifacts, calculate expiry and validate destination-specific clearances |
| `application/cleanup.py`, `restore.py` | Startup and scheduled sweeps, deletion register and restore checks |
| `domains/security/authority.py`, `adapters/inbound/api/access.py` | Capability policy and loopback request checks. Defer OAuth and allowlist adapters to public deployment |
| `domains/review/approvals.py`, `targets.py` | Immutable decisions, dependency invalidation and per-wiki target preconditions |
| `domains/exports/stages.py` | Stage generations, expiry, manifest digests and pending dependencies |
| `application/jobs/` | Shared work keys, claims, attempt transitions, quota reservations and reconciliation |
| `adapters/outbound/{sqlite,postgresql}/` | Atomic repository operations, lease fencing and unique constraints |
| `application/refresh_categories.py`, `adapters/outbound/filesystem/` | Refresh coordination, writer lock and generation promotion |
| `domains/evaluation/splits.py` | Freeze held-out cohorts, aliases, reference versions and permitted inputs |

Keep transient data under `var/tmp/` and time-limited extracts under `var/restricted/`, outside backups. Store only eligible material in caches. Protect the deletion and revocation register separately from restorable snapshots. Add shared adapter scenarios under `tests/contracts/repositories/`, clock and crash tests under `tests/integration/recovery/` and access and disclosure tests under `tests/security/`.

## Browser applications and contracts

- `web/src/app/` owns routing and layout. Group screens under `web/src/features/` by collection, review, quarantine, categories, structured data, knowledge, evaluation and exports. Keep reusable UI and API clients in `web/src/shared/`. The UI requests decisions through FastAPI.
- `userscript/src/` owns import validation, integrity checks, preview, MediaWiki edits and reporting. Build `userscript/dist/sg-cats.js` independently. Maintain separate tests, release metadata and installation instructions. No direct backend connection or Gemini credentials.
- `contracts/v1/` defines the staged manifest with generation, exact payload digests, expiry and target-specific preconditions, category creation, file changes, allowed Commons actions and execution reports. Keep valid and invalid examples alongside schemas. Validate the same examples in Python and TypeScript. Record target-specific QuickStatements examples separately. Reject unknown versions.

## Data and tests

Phase 0 shares `adapters/outbound/catalogue.py` and selects the database dialect in `adapters/outbound/database.py`. Package SQL in `adapters/outbound/migrations/{common,sqlite,postgresql}/` so the installed CLI can migrate outside the source tree. Split engine packages when their implementations diverge. Run common repository contracts against both, plus production-only locking and PostGIS tests. Select one adapter at startup. Reserve `adapters/outbound/duckdb/` for optional snapshot reporting. Server data directories are managed outside the repository.

Keep reviewed configuration in `config/` under `categories/`, `geography/`, `policies/` and `processing/`. Exclude `var/` from Git before use. Store databases in `var/db/` and separate `cache/`, `models/`, `references/`, `quarantine/`, `exports/`, `reports/`, `logs/` and `backups/` beneath `var/`. Keep credentials outside the repository. A separate folder alone provides no access control.

Organise `tests/unit/` by domain and `tests/integration/` by adapter. Use `tests/architecture/` for import rules, `tests/contracts/` for interoperability, `tests/security/` for containment, `tests/regression/` for frozen cases and `tests/end_to_end/` for complete workflows. Keep small offline samples in `tests/fixtures/`. Each browser application runs its own tests.

## Existing crawler migration

Phase 1 retains the two root compatibility modules. The domain now owns scope and category records. The refresh use case coordinates the Commons, SQLite graph and catalogue adapters. See the [index guide](category-index.md). Source seed files and the existing database have not moved.

| Current path | Planned destination |
|---|---|
| `categories.py` | Split graph rules into `domains/categories/`, refresh orchestration into `application/`, HTTP and storage into outbound adapters, commands into `adapters/inbound/cli/` |
| `scope.py` | `src/sg_cats/domains/categories/scope.py` |
| `test_categories.py` | Domain unit tests and refresh integration tests |
| `seed.json`, `local.json` | `config/categories/` |
| `singapore.sqlite` | `var/db/singapore.sqlite` after explicit data migration |
| [DECISIONS.md](../DECISIONS.md) | Retain as the crawler operating guide while existing commands are supported |

First capture existing behaviour in tests. Keep `python categories.py` and `categories.ensure()` compatible during migration. Check scheduled invocations, relative paths, interrupted crawl recovery, offline mode and atomic replacement on Windows. Avoid silently opening a new empty database when an existing index is present.
