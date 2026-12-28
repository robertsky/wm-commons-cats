# Phase 3 benchmark comparison complete & adjudication in progress (48/106 recorded) - ready-for-handoff

Phase 3 benchmark code, all nine blind-vs-Commons comparison batches (486/486), adjudication queue, draft alias table, browser adjudication/alias UI and 48/106 saved adjudications are included in this checkpoint on `trunk`. Original data (`blind_assessments.json`, `blind_sources.json`, `blind_queue.json`) and Commons untouched. Updated review server on port 8766.

Adjudication progress in `benchmarks/v1/adjudications.json`: 48/106 recorded (47 approved, one deferred at position 308) — P1 blind conflicts 7/7, P2 collisions/negative matches 5/5, P3a Commons mis-categorisations 6/6 (all 7 incl. 397), P3b other reviews 30/30 recorded, P4 candidate additions 0/41, P5 GPS additions 0/17. Second pass 0/382. Alias table decisions (`benchmarks/v1/alias_table.json`) not yet started (21 verified redirects, 40 snapshot-verified normalisations, 26 unresolved recurring missing titles in `alias_table_draft.json`).

Cross-batch Python verification passed across all 486 unique positions, example IDs and page IDs, confirming unchanged `blind_assessments.json` SHA-256 (`d89dd3d33971b01c2784003454880eb29c40f278b930428c89fe31e07e6ceb86`) and `blind_sources.json` SHA-256 (`c8f63e36f3950640a5717b05c5b307fe4727436d1879df110c4dcbe470c6713b`), JSON round-trip, schema parity, local JPEG SHA-256, original SHA-1, revisions, source category visible membership and 54 PermanentLink rows per batch. Totals across 486 files: 142/805 applicable labels literally matched across 132 files; 260 missing applicable; 2 negative matches (14, 397); 2 positive-negative redirect collisions (21, 307); 2 alternative redirect collisions (4, 214). Findings: `context` 294, `vocabulary` 73, `candidate` 41, `review` 39, `match` 17, `alias` 15, `conflict` 7.

## Local GPS audit complete
At ee48dce on trunk, preserved the user’s local adjudications. Local-only report in var/gps/index.html and review.json. Commons metadata checked 2026-12-28 via fetch.py using the authorized project user-agent. All 486 source SHA-1s matched. Embedded pairs 166, Commons camera only 50, object only 4, neither 266. Checked 15 additional real photos separately. Three synthetic fixtures excluded. No Commons edits. Rebuild offline with .venv/Scripts/python.exe var/gps/audit.py then var/gps/report.py using the same interpreter. Source manifest hash matched, assessment hash matched with LF normalization. node var/gps/check.cjs passed seven filter checks.  Review flagged locations, especially 374, 243, 456 and the repeated generic pin, then compare 427 with 105 and 216. Keep GPS outside blind inputs.

## Adjudication interface

Changes in src/sg_cats/adapters/inbound/api.py, benchmarks/v1/adjudication_queue.json, benchmarks/README.md and tests/integration/test_benchmark_phase3.py. GPS audit remains local. Added 15 benchmark rows and two sample IDs with null positions, kept original priorities. All other comparison rows feed Remaining photos. Pre-existing user decisions unchanged. Live node var/gps/live.cjs passed map links, filters, previews and queue counts. All eight tests passed with .venv/Scripts/python.exe -m pytest tests/integration/test_benchmark_phase3.py -q, including all 486 image hashes. node var/gps/flow.cjs passed simulated completion and resume.

## Beach Road cluster
Positions 105, 216 and 427 share cluster_id cl_beach_road_parkroyal_bridge in benchmarks/v1/adjudication_queue.json. Preserve this field from the merged queue when promoting decisions. Both local API instances returned exactly these three IDs. assign_grouped_splits kept them together for three seeds (default held_out). No bundle frozen.

## Next concrete actions

1. Use the updated server at http://127.0.0.1:8766/benchmark#adjudication (restart with .venv/Scripts/python.exe -m sg_cats serve --port 8766 if needed). The original server on 8765 predates these changes. Review 58 pending priority items, then 382 remaining photos in #remaining. Resolve deferred 308 and review aliases.
2. Complete privacy review, cluster assignment (`cluster_id`) and promotion of adjudicated records into the frozen Phase 3 ground-truth bundle.
3. Keep Commons read-only until explicit editorial approval is given.

## Batch checkpoints (1-9)

- **Batch 9 (433-486, 2026-12-27 04:07 UTC):** 154 categories (4 redirects), 20/103 literal matches across 18 files, 37 missing. Review 443 (Waterfront View under Bedok HDB), candidates 452, 464, 466, 476, 478.
- **Batch 8 (379-432, 2026-12-27 04:05 UTC):** 122 categories (5 redirects), 21/91 literal matches across 21 files, 29 missing. Conflict 410 (Bayfront/Helix Bridge), Commons negative match 397 (Swissôtel under Marina Bay Sands), review 384 (Yishun Sapphire under HDB Hub), aliases 380, 409, 431, candidates 379, 411, 416, 421.
- **Batch 7 (325-378, 2026-12-27 04:03 UTC):** 137 categories (6 redirects), 18/93 literal matches across 17 files, 28 missing. Review 375, aliases 352, 355, 361, candidates 334, 347, 370, 371.
- **Batch 6 (271-324, 2026-12-27 04:01 UTC):** 137 categories (4 redirects), 15/90 literal matches across 14 files, 32 missing. Review Commons mis-categorisation 283 (Mandarin Oriental under Marina Bay Sands), pos-neg redirect collision 307 (`Aerial roots` -> `Pneumatophores`), candidates 271, 276, 282, 290, 313, 315.

- **Batch 5 (217-270, 2026-12-27 03:57 UTC):** 120 categories (7 redirects), 17/96 literal matches across 15 files, 24 missing. Review Commons-side 222, 261; aliases 224, 227, 240, 265; candidates 233, 246, 251, 255, 259.
- **Batch 4 (163-216, 2026-12-27 03:52 UTC):** 108 categories (6 redirects), 9/77 literal matches across 9 files, 27 missing. Review conflicts 163, 197, 208; redirect collision 214; Commons review 193; candidates 178, 187, 189, 195, 198, 209.
- **Batch 3 (109-162, 2026-12-27 03:47 UTC):** 146 categories (5 redirects), 11/88 literal matches across 11 files, 41 missing. Review 148 (stone vs wooden sculpture), alias 125, candidates 121, 137, 152, 157.
- **Batch 2 (55-108, 2026-12-27 03:43 UTC):** 129 categories, 16/88 literal matches across 14 files, 23 missing. Review conflict 96, candidates 62, 69, 94.
- **Batch 1 (1-54, 2026-12-27 03:40 UTC):** 15/79 literal matches across 13 files, 19 missing. Review conflicts 3, 14, redirect collisions 4, 21, viewpoint 27.

## Blind baseline

All nine batches of 54 are saved in benchmarks/v1/blind_assessments.json. All 486 records remain provisional image-only annotations. No pending blind batches. Queue, approved examples and source data unchanged.

Python validation passed for queue digest, 54 batch 9 JPEG hash prefixes, nonempty required fields, disjoint category lists, JSON round trip, all 486 unique IDs in queue order and unchanged previous 432 records. Batch 9 includes 41 uncertainty notes. Output SHA-256 d89dd3d33971b01c2784003454880eb29c40f278b930428c89fe31e07e6ceb86. The blind baseline remains provisional.

## Earlier checkpoint


Added 486 new opaque local thumbnails via scripts/collect_blind.py for Phase 3. User approved configured Commons User-Agent for this collection. Installed Pillow in .venv for isolated JPEG decoding. Screened contact sheets, replaced 81 rejected candidates. Pillow decode, EXIF checks, hashes, author/licence presence and file reconciliation passed. No pairs within 6 bits on an 81-bit difference hash across 500. Related views still need clustering.

Added Blind queue tab and API in src/sg_cats/adapters/inbound/api.py, integration tests in tests/integration/test_benchmark_phase3.py and benchmarks/README.md notes. JS syntax passed node --check. Full pytest command below passed 71 with 1 Starlette warning, 0 skipped on disposable PostGIS. pip check and git diff --check passed. No processes pending. benchmarks/v1/blind_queue.json is the blind input. Withhold benchmarks/v1/blind_sources.json and var/blind/ from assessors. Comparison, privacy review and clustering remain pending. No new ground truth or wiki edits.


## Changed and added files


- Evaluation domain: `src/sg_cats/domains/evaluation/model.py`, `src/sg_cats/domains/evaluation/splits.py`, `src/sg_cats/domains/evaluation/metrics.py`, `src/sg_cats/domains/evaluation/security_suite.py`, `src/sg_cats/domains/evaluation/ports.py`
- Application & observability: `src/sg_cats/application/run_benchmark.py`, `src/sg_cats/application/observability/redaction.py`
- Adapters & bootstrap: `src/sg_cats/adapters/outbound/langfuse/exporter.py`, `src/sg_cats/adapters/outbound/benchmark_store.py`, `src/sg_cats/adapters/inbound/api.py`, `src/sg_cats/bootstrap.py`
- Repository benchmark definitions: `benchmarks/README.md`, `benchmarks/v1/sample_examples.json`, `benchmarks/v1/privacy_fixtures.json`, `benchmarks/v1/adversarial_fixtures.json`
- Tests: `tests/unit/evaluation/test_evaluation_domain.py`, `tests/integration/observability/test_langfuse_phase3.py`, `tests/security/test_adversarial_suite.py`, `tests/integration/test_benchmark_phase3.py`
- Docs: `DECISIONS.md`, `HANDOFF.md`

## Cluster candidate audit
Local-only var/clusters/index.html and proposals.json cover 501 photos and 125,250 pairs. Rebuild offline with .venv/Scripts/python.exe var/clusters/report.py. node var/clusters/verify.cjs passed eight filters and membership checks. Review the 58 pending proposals, especially 481/ex_sign_01 and 201/278. Avoid cl_national_gallery already used by airport sample. Beach Road unchanged. No running audit jobs.


## Cluster review live
On trunk ee48dce, 152 and 417 approved as cl_mbs_evening_crop in benchmarks/v1/cluster_decisions.json. Review remaining 58 via http://127.0.0.1:8766/benchmark#clusters. Portable suggestions in benchmarks/v1/cluster_proposals.json. API joins approved IDs to priority and remaining records. Adjudications untouched. Changes in src/sg_cats/adapters/inbound/api.py, cluster_review.py and cluster_review.js, pyproject.toml, benchmarks/README.md and tests/integration/test_cluster_review.py. Eight integration tests passed with pytest tests/integration/test_cluster_review.py tests/integration/test_benchmark_phase3.py -q -k "not blind_collection". node var/clusters/live.cjs verified live assignments and simulated edit, draft, approval and rejection. No browser visual check.


## Direct cluster editing
Adjudication and Remaining photos on port 8766 now create and extend approved groups through /benchmark/clusters/assign without saving photo labels. Manual groups and edits live in benchmarks/v1/cluster_decisions.json. Same code and test paths as above. Nine targeted tests passed including stale membership and fixed group protection. node var/clusters/assign_live.cjs exercises the live page scripts with simulated saves. Real decisions unchanged. No visual browser test.


## Inline cluster proposals
Adjudication and Remaining photos on 8766 show all proposals matching current membership. Decisions use the existing cluster API, with the shared editor moved into a dialog for edits. Changed src/sg_cats/adapters/inbound/api.py and cluster_review.js plus benchmarks/README.md. Nine targeted integration checks passed with the same pytest command above. node var/clusters/inline_live.cjs, live.cjs and assign_live.cjs passed against live data with simulated mutations. Both decision files retained their hashes. No browser visual check. Review the remaining proposals in context or via #clusters.


## Proposal badges and filtering
On port 8766, both right-hand lists now flag pending and draft cluster proposals and filter independently of photo review status. Changes in src/sg_cats/adapters/inbound/api.py, cluster_review.js and benchmarks/README.md. Nine targeted pytest tests and node var/clusters/{badges,inline_live,live,assign_live}.cjs passed using simulated writes. 42 priority and 166 remaining photos have open proposals at this checkpoint. Decision hashes unchanged. No browser visual check.

## Cluster photo navigation
On port 8766, inline proposal thumbnails jump by example ID across review queues and bundled samples. Back restores prior photos and filters. Per-tab sessionStorage retains navigation and per-photo form drafts through reloads. Save clears the submitted draft, discard restores initial fields, and blocked storage falls back to memory. Tested served scripts with simulated reload, navigation, isolation, late saves and discard. Nine integration tests passed. Decision files unchanged.

Resume at http://127.0.0.1:8766/benchmark#adjudication with P4 candidate additions. The review server remains running locally. Browser drafts and local GPS audits are outside Git.
