# Project handoff

The requested documentation update builds on trunk at 1f9da0a. README.md describes the existing crawler and planned review system. AGENTS.md contains the supplied shared instructions. DECISIONS.md preserves the crawler guide under the required capitalisation. Six files in doc/ now link to that spelling.

Both README examples passed against a fresh temporary copy of the crawler and seed after a sandbox permissions failure. Running python categories.py offline and python categories.py offline "Geography of Singapore" produced 410 categories and the documented example child. A Python check resolved 133 relative Markdown link targets against case-sensitive Git paths and the new files. No live crawl or unit suite was run for this documentation change.

Acceptance requires the documentation commit on origin/trunk. To verify publication after interruption, compare git rev-parse HEAD with git ls-remote origin refs/heads/trunk and check git status -sb. No application changes or deployment are planned in this task.
