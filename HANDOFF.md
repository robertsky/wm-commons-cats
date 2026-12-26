# Phase 0 checkpoint

Base trunk 8a09d81. No tracked edits on entry. Git cannot inspect pre-existing tmp7fi55kb5/. Phase 0 foundation implemented. User requested commit and push to origin/trunk. Verify with git ls-remote origin refs/heads/trunk. User wants login-free local operation and PostgreSQL/PostGIS as a trial. Existing crawler and index unchanged.

New pyproject.toml, src/sg_cats and tests implement the synthetic analyser, lifecycle, clearance, persistent queue and decisions, API, scheduler tick and CLI. README.md has run instructions. Updated .gitignore, DECISIONS.md, doc/README.md, doc/implementation.md and doc/folder-structure.md. Prior Mermaid handoff predates this task.

Verified final code with .venv/Scripts/python.exe -m pytest -q tests test_categories.py using SG_CATS_TEST_DSN for disposable postgis/postgis:16-3.5 with locally scoped credentials. 24 passed, including SQLite and real PostGIS races, stale decisions, loopback HTTP process restart and crawler regressions. Docker test container sgcats-phase0-8a09 stopped and removal confirmed. Installed final wheel into ignored .venv and ran python -m sg_cats status, run, run from a temporary directory. Empty then one proposal twice. Neither optional SDK installed. pip check passed. Documentation-only edits followed. No server or task left running.

Limits: synthetic observation only, one simulated quota window, no actual provider dispatch or publication. No browser visual inspection. Next start Phase 1 category knowledge base when requested, preserving crawler command compatibility and graph refresh safety. Use editable install for ongoing development. No live Wikimedia mutations authorised.
