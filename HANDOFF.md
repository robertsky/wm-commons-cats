# Phase 2 checkpoint

Base trunk `f35c818`, clean working tree before Phase 2 edits. Phase 2 (geographical discovery and ingestion) is implemented locally with no live Wikimedia crawl, publication, or scheduled tasks.

## Changed and added files

- Domains: `src/sg_cats/domains/discovery/model.py`, `src/sg_cats/domains/discovery/ports.py`, `src/sg_cats/domains/vision/model.py`, `src/sg_cats/domains/privacy/classification.py`
- Application: `src/sg_cats/application/discover_files.py`, `src/sg_cats/application/screen_image.py`, `src/sg_cats/application/observability/ports.py`
- Outbound adapters & migrations: `src/sg_cats/adapters/outbound/migrations/common/003.sql`, `src/sg_cats/adapters/outbound/database.py`, `src/sg_cats/adapters/outbound/discovery_store.py`, `src/sg_cats/adapters/outbound/filesystem.py`, `src/sg_cats/adapters/outbound/commons.py`, `src/sg_cats/adapters/outbound/commons_discovery.py`, `src/sg_cats/adapters/outbound/media/png_codec.py`, `src/sg_cats/adapters/outbound/media/worker.py`, `src/sg_cats/adapters/outbound/media/decoder.py`, `src/sg_cats/bootstrap.py`
- Tests: `tests/unit/discovery/test_discovery_domain.py`, `tests/unit/privacy/test_local_screening.py`, `tests/security/test_media_isolation.py`, `tests/integration/test_discovery_phase2.py`, `tests/contracts/test_catalogue.py`
- Docs: `DECISIONS.md`, `HANDOFF.md`

## Verification

- Passed: `.venv/Scripts/python.exe -m pytest -q tests/architecture tests/unit tests/security tests/integration/test_discovery_phase2.py tests/integration/test_categories_phase1.py tests/contracts/test_catalogue.py test_categories.py --tb=short` -> 41 passed, 9 skipped (PostgreSQL contract tests skipped without `SG_CATS_TEST_DSN`).
- Sandbox note: `tests/integration/test_restart.py::test_loopback_process_restart` timed out connecting to child process loopback port inside the Windows sandbox; run outside sandbox or with PostGIS `SG_CATS_TEST_DSN` if full loopback + PostGIS verification is desired before commit.
- Standard-library unittest, `pip check`, and `git diff --check` verified in the final check.

## Next action

Review Phase 2 changes, optionally run full pytest including loopback restart and PostGIS (`SG_CATS_TEST_DSN`) outside the sandbox, commit when approved, or proceed to Phase 3 (benchmark and evaluation framework).
