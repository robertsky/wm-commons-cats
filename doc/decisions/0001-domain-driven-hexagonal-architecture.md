# ADR 0001 — Domain-driven modular monolith with ports and adapters

**Status** Accepted for the target architecture. Implementation is incremental.

[Architecture](../README.md) · [Folder structure](../folder-structure.md) · [Roadmap](../implementation.md)

## Context

The Singapore category crawler is a Python script with a replaceable SQLite index. The planned application adds geographic discovery, image analysis, editorial review and exports. CLI commands, scheduled workers and a local web application must apply the same rules. Reviewers need to reproduce decisions without spending Gemini quota or modifying Commons.

Wikimedia content and model responses can be misleading or hostile. An observation, a proposed change and a human approval carry different authority. Publishing runs in an authenticated browser outside the Python application.

## Decision

Keep one repository and one modular Python application. Organise business rules by domain using Domain-Driven Design (DDD). Use hexagonal architecture to keep dependencies pointing towards the rules and the interfaces they require.

1. Each domain owns its terminology, value types, invariants and required interfaces. For example, categories describes ancestry, categorisation decides whether an ancestor is redundant, and review records a decision about a specific revision of a proposal.
2. Application use cases coordinate domains. FastAPI, CLI, scheduler and report import adapters invoke these same use cases. No entry point implements its own approval policy.
3. Define a port at the consuming boundary when a capability needs substitution or isolation. Outbound adapters implement it. Only the composition root, `bootstrap.py`, chooses concrete implementations. Domain and application modules never import adapters.
4. Keep the React UI and Commons userscript separately built. The importer exchanges versioned files with the application. Python has read-only Wikimedia integrations. The reviewer controls publication through the userscript and separate QuickStatements batches.
5. Use repositories for persistence, typed identifiers for Wikimedia entities and explicit state transitions for approvals and revocation. Introduce events or aggregates only when they simplify a concrete workflow. Defer microservices, event sourcing and distributed messaging.

## Alternatives considered

| Option | Trade-off for this application |
|---|---|
| Application-wide MVC layers | Simple for the first HTTP endpoints. A change to approval eligibility would span several technical folders and must also cover the CLI and scheduled jobs. |
| Feature folders alone | Clear ownership, but each feature could depend directly on SQLite or Gemini, making offline evaluation harder. |
| One global domain, ports and adapters tree | Clear dependency direction, but ownership of interfaces becomes harder to locate as editorial and geographic workflows grow. |

## Consequences and verification

The design adds interfaces, wiring and contract tests. Keep small domains flat and add a port only when a real consumer needs it. A provider swap should change adapter registration and its tests while preserving observation contracts. Use an in-memory repository and a fixture analyser to test a complete proposal without HTTP, SQLite or Gemini.

Enforce import direction and forbidden capabilities in architecture tests. Run the same approval and hold cases through each applicable entry point. Python imports alone cannot isolate a decoder or authenticate an export. Apply the [runtime security controls](../security.md) independently.

Preserve the [existing crawler contract](../../DECISIONS.md) during migration. A future change to dependency direction, publication authority or deployment boundaries should supersede this record with a new numbered ADR.
