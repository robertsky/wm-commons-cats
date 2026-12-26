# ADR 0009 — Durable job processing, concurrency and recovery

**Status** Accepted for the target architecture. Applies to the default runner and the [LangGraph trial](0003-evaluate-langgraph-orchestration.md). [ADR 0004](0004-production-storage.md) remains proposed.

## Context and decision

Separate collection membership from reusable analysis. The catalogue is authoritative for jobs, leases, attempts, reservations, evidence and editorial records. Checkpoints are disposable hints. Use short transactions, fenced ownership and idempotent writes. Never hold a transaction across a model call, human review or filesystem export.

| Record | Identity and invariant |
|---|---|
| File and snapshot | Wiki and page ID identify the file. Record image hash, page and entity revisions independently. Multiple collections may reference one snapshot |
| Work and job | Unique work key over operation, relevant snapshot inputs, purpose, policy, model, prompt, processing and reference versions. Include collection-specific rules if they affect results. One active job per key |
| Attempt | Unique attempt ID, job, step, lease generation, request fingerprint and dispatch status. A retry creates a new attempt |
| Proposal and action | Deduplicate by source work, target and normalised change. Preserve separate immutable proposal revisions, decisions and publication action IDs under [ADR 0008](0008-editorial-authority.md) |

Reuse only eligible results. A file description change can leave pixel observations valid while invalidating derived proposals. A security or privacy hold overrides cache hits, checkpoints and pending writes.

## State transitions

```mermaid
stateDiagram-v2
    [*] --> Ready
    Ready --> Claimed : Atomic claim
    Claimed --> Waiting : Quota unavailable
    Waiting --> Ready : Due and eligible
    Claimed --> Ready : Lease lost before dispatch
    Claimed --> Reserved : Reserve provider budget
    Reserved --> Ready : Proven unsent and released
    Reserved --> InFlight : Commit dispatch intent
    InFlight --> Unknown : Lost reply or lease
    Unknown --> Reconciling
    Reconciling --> Committed : Verified result
    Reconciling --> Waiting : Authorised budgeted retry
    InFlight --> Waiting : Known retryable failure
    InFlight --> Failed : Permanent failure or limit
    InFlight --> Committed : Valid result
    Claimed --> Committed : Local result
    Committed --> Ready : Next eligible step
    Committed --> Complete : Final result
    Complete --> [*]
```

From any unfinished state a hold or cancellation stops normal work and fences the current owner. Record unresolved attempts separately even when the job is held or cancelled. Release a hold only through investigation and start revalidated work with a new generation. A hold after completion revokes affected downstream eligibility. Failed jobs require explicit resubmission after correction.

1. **Claim.** Use database time, a bounded lease, increasing generation and worker ID. Claim one due eligible job in a short SQLite immediate transaction with a conditional update, or row locks with skip-locked selection in the PostgreSQL trial. Heartbeat before one third of the lease elapses. Renew only if the token is current and unexpired. A failed renewal stops further work.
2. **Reserve.** Atomically check job eligibility, attempt limits and all provider project, model and shared request/token windows. Reserve conservatively against configured limits and reset times. If exhausted, persist next eligible time and release the lease. Never treat a restart as a reset.
3. **Dispatch.** Recheck holds, lease and [exact payload clearance](0007-data-lifecycle.md). Persist dispatch intent before network I/O. Check clearance again at transport. Release a reservation only for proven unsent work. After possible transmission count the attempt against its original budget even on timeout. Record actual usage when known.
4. **Commit.** Match worker, generation, unexpired lease, current inputs and eligibility in the write transaction. Atomically persist validated result, deduplication key, attempt outcome and next state. Recheck authority at each subsequent step. Store optional checkpoint references only after commit. Reject stale completions.
5. **Recover.** Reclaim expired unsent leases. For ambiguous dispatch, fence the old owner and reconcile available evidence under a fresh claim. Do not retry automatically. Require explicit operator authorisation for an uncertain retry, with a new reservation. Route known transient failures through bounded backoff with jitter and provider retry guidance. Stop at the configured attempt or step limit. Preserve the crawler's [existing retry contract](../../DECISIONS.md#commons-request-policy).

## Graph refresh

All CLI and scheduled refresh paths must share a per-index interprocess writer lock. Recheck freshness under the lock. Build or resume a compatible staging generation and validate completion, scope version, counts and links. A seed is offline-only. Keep the previous full generation on interruption. Pin a graph generation per job. Before Windows replacement drain readers or defer promotion. Revalidate pinned dependencies before resuming on a newer generation. In the production trial atomically switch the active generation after import. Never replace editorial data.

## Verification

Run identical repository tests on SQLite and real PostgreSQL with PostGIS in the trial profile. Race two workers for one job and for one remaining quota slot. Simulate a lost heartbeat, crash on both sides of dispatch and commit, hold between steps, stale checkpoint, overlapping collections and two refresh callers with an open reader. Require no duplicate committed results, proposals or lost reservations. External requests cannot be guaranteed exactly once.
