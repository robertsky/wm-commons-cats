# ADR 0002 — Adopt Langfuse for optional AI observability and evaluation

**Status** Accepted for optional use. Disabled by default. No hosting choice or external data transfer is authorised by this decision.

[ADR 0001](0001-domain-driven-hexagonal-architecture.md) · [Roadmap](../implementation.md) · [Security controls](../security.md#telemetry-and-workflow-recovery)

## Context

We need to compare prompt versions, identify stages responsible for errors and measure correct identifications per Gemini request. A reviewer should be able to investigate a regression without repeating paid or quota-limited work. Maintaining a custom trace and experiment viewer would add work to the local review application.

## Decision

Introduce an application-owned telemetry port with a no-op default. In Phase 3 add a Langfuse adapter for selected experiment summaries. In Phase 5 instrument analysis stages. Correlate stage timings, token counts, retries and later reviewer outcomes with opaque case and run IDs. Compare runs on the same frozen benchmark using dataset, prompt, model, evaluator and code versions. Track precision, recall, abstention and requests per image together. Store ground truth separately from reviewer acceptance.

Keep prompts, benchmark examples, evaluation results, quotas, security holds and approval history authoritative locally. Export only allowlisted fields after local filtering. Investigate a case by looking up its ID locally. Never send a full trace payload by default or let a remote score change eligibility.

## Alternatives and consequences

Local reports remain sufficient for offline use. Langfuse adds trace navigation and experiment comparison when enabled. Cloud use requires an explicit endpoint and disclosure review. Self-hosting adds services, maintenance and backup work. Neither deployment is required for the Python application. Use a bounded, best-effort exporter. Losing telemetry is preferable to delaying review or replaying model requests.

## Verification

Run the same fixtures with telemetry disabled, enabled and unreachable. Decisions, budgets and exports must match. Inspect captured outbound events for forbidden fields, including exception paths. A disabled installation must start without the SDK or any connection attempt. Verify a reviewer correction joins the intended run without exposing the photograph.

References include [experiment comparison](https://langfuse.com/docs/evaluation/experiments/compare-experiments), [client-side masking](https://langfuse.com/docs/observability/features/masking) and [self-hosting](https://langfuse.com/self-hosting).
