# Phase 1 checkpoint

Base trunk 2f94841, previously clean except inaccessible pre-existing tmp7fi55kb5/. Phase 1 implemented locally. User requested commit and push to origin/trunk. Verify with git ls-remote origin refs/heads/trunk. No Wikimedia publication, schedule or full crawl requested. Preserve the existing root 410-category seed and reviewed scope.

Changed categories.py, scope.py and src/sg_cats category domain, refresh use case, Commons and SQLite adapters, scheduler, bootstrap, records, database migration 002 and generation store. New tests/integration/test_categories_phase1.py plus tests/contracts/test_catalogue.py. See README.md, DECISIONS.md, doc/category-index.md and updated doc architecture, roadmap and layout.

Before refactoring, python -m unittest passed 5 and python categories.py offline "Geography of Singapore" showed 12 children. Both passed again after extraction. Final code passed .venv/Scripts/python.exe -m pytest -q tests test_categories.py --tb=short with SG_CATS_TEST_DSN targeting a disposable real postgis/postgis:16-3.5 instance, 35 passed including old catalogue upgrade, pinned jobs, rollback, scope, locking, metadata and offline CLI. Earlier Windows output encoding failure fixed. pip install --no-deps -e . and pip check passed inside .venv. git diff --check and local Markdown path and heading checks passed. Docker sgcats-p1-2f94841 removed, no pending processes.

Sandbox blocked Commons. Approved read-only python categories.py live "Geography of Singapore" returned Q6964837 and first live children page succeeded. No broad crawl or live publication. Audited python -X utf8 categories.py skipped (39 seed edges). Simple leading template redirects and bounded descriptions only. Storage trials used synthetic completed graphs. Next phase is geographical discovery when requested. Do not promote partial seed.

## Engineering notes applied

Phase 1 committed at d9849fc on trunk. Applied engineering.patch after Phase 1 as requested. AGENTS.md and DECISIONS.md now reference new engineering-notes.md. User requested commit and push of these four documentation files to origin/trunk. git apply --check before application, git apply --reverse --check afterward, git diff --check and Python local Markdown path checks passed. No runtime tests for documentation only. No pending processes or further integration needed. Verify delivery with git ls-remote origin refs/heads/trunk against git rev-parse HEAD.
