# ADR 0004 - Database profiles

**Status** Proposed. SQLite remains the development default. PostgreSQL with PostGIS is the recommended production target pending a workload trial.

[Architecture](../README.md) | [Delivery plan](../implementation.md)

## Decision and trade-offs

Use one authoritative transactional backend per deployment. Workers, the scheduler and review API must agree about job ownership, quota reservations, holds and approvals. Production can run on the same workstation.

- PostgreSQL supports [locking queue rows](https://www.postgresql.org/docs/current/sql-select.html) with SKIP LOCKED. Use it only for claiming available work. [PostGIS ST_DWithin](https://postgis.net/docs/ST_DWithin.html) supports indexed radius searches in metres on geography values. These match both key workloads. Budget for a database service, extension installation, backups and upgrades.
- MariaDB with InnoDB supports [spatial indexes](https://mariadb.com/docs/server/reference/sql-structure/geometry/spatial-index). Prefer it if existing operations make it cheaper to maintain and the same concurrency and geographic tests pass. Defer a second server adapter until needed.
- DuckDB is a candidate for offline benchmark and throughput analysis over filtered Parquet snapshots. Its [native file concurrency model](https://duckdb.org/docs/current/connect/concurrency) fits single-process writes better than independent API and worker writers. Add it only if reporting warrants another dependency. Reports cannot write back approvals.
- SQLite keeps local setup small. Run integration tests against real PostgreSQL from Phase 0 because SQLite cannot validate production locking or PostGIS behaviour.

## Production invariants

Use one PostgreSQL database with logical catalogue, category and geographic stores. Claim jobs in short transactions with expiring leases and ownership tokens. Commit before external calls. Reject stale completions, constrain duplicate results and reserve quota atomically. Recheck current holds and approved versions when recording an export. Keep network calls outside locks.

Initially import complete crawler snapshots into staging. Validate node and edge counts and links, then switch the active graph version atomically. Keep the previous version on failure. Record graph versions on proposals. Never replace editorial state during a refresh.

## Trial and cutover

Compare representative Singapore radius, polygon boundary and multilingual title fixtures across adapters. Exercise parallel workers, lease expiry, quota races and simultaneous review and revocation. Measure latency and throughput on pilot data. Verify backup restoration and failure recovery before selecting the production backend.

For existing data, pause writers, back up the source, migrate stable IDs and history, reconcile counts, relationships, pending jobs and approvals, then switch all clients together. Resume only after verification. Before new writes, rollback can restore the old configuration. After new writes, reconcile the delta first. Never silently fall back to SQLite.
