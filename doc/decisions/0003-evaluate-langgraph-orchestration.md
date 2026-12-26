# ADR 0003 — Evaluate LangGraph for stateful image processing

**Status** Evaluation authorised for Phase 5. Production adoption remains undecided.

[ADR 0001](0001-domain-driven-hexagonal-architecture.md) · [ADR 0002](0002-optional-langfuse-observability.md) · [Roadmap](../implementation.md) · [Recovery controls](../security.md#telemetry-and-workflow-recovery)

## Context

An image may need OCR, geographic matching, crops and verification across multiple quota windows. We need to resume safely after failures. A second persistence system may duplicate the existing SQLite queue and complicate recovery.

## Decision

Keep a deterministic Python runner as the baseline. Prototype a LangGraph adapter behind the same application workflow port. Run one isolated workflow per file snapshot and analysis version. Use explicit transitions and bounded steps. Both runners call the same narrow analysis operations, including the same quota checks before every Gemini attempt. Keep direct Google SDK integration. No autonomous tool selection or additional agent framework is required.

The scheduler owns job admission and wake-up times. On quota exhaustion, persist progress and return control to the queue. The catalogue owns jobs, request accounting, evidence and proposals. A separate local checkpoint store may retain resumable execution progress. Validate restored state against the catalogue. End the workflow after persisting proposals or recording a hold or deferral. Human review, approval, exports and publication remain outside the runner.

## Experiment and decision criteria

Compare both runners on identical recorded inputs. Include straightforward images, crop escalation, parallel evidence, contradictions, revoked references and quota pauses. Inject interruption before dispatch, after dispatch but before persistence, and after persistence but before checkpointing. Distinguish known completed calls from uncertain attempts. Do not claim exactly-once execution of external requests.

Require identical proposal eligibility and holds, isolated state, bounded retries, no repeated completed calls and no duplicate proposals. Measure recovery time, repeated work, latency, checkpoint size, write contention and maintenance complexity. Compare without Langfuse first so the experiment is reproducible offline.

Review results in Phase 5 and repeat at pilot volume in Phase 11 if the prototype remains viable. Adopt only through a follow-up ADR documenting a demonstrated recovery or maintenance benefit and acceptable overhead. Otherwise retain the baseline and remove the experimental dependency. Either runner must pass the same security and contract tests.

References include [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence) and [checkpointed tasks](https://docs.langchain.com/oss/python/langgraph/functional-api).
