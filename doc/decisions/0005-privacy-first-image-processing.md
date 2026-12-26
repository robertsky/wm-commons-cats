# ADR 0005 — Privacy-first image processing and external AI eligibility

**Status** Accepted for the target architecture. Applies to ingestion, experiments, retries and production.

[Architecture](../README.md) | [Security controls](../security.md#privacy-enforcement) | [ADR 0006](0006-biographical-categorisation.md)

## Context

Public availability and a free licence do not establish that personal information can be transmitted to an AI service. The [Gemini API terms for unpaid services](https://ai.google.dev/gemini-api/terms) restrict submission of personal information. Commons distinguishes taking, uploading and reusing a photograph in its [guidance on identifiable people](https://commons.wikimedia.org/wiki/Commons:Photographs_of_identifiable_people). Apply a conservative project policy even when provider terms differ. Recheck applicable terms before enabling a provider.

## Decision

Screen locally after isolated decoding and before any external inference. Use person and face detection, local OCR, context and metadata checks. Detection locates regions for protection. Do not create facial templates, compare identities by appearance or maintain a face gallery.

| Route | Trigger | Permitted processing |
|---|---|---|
| Standard | Complete screening finds no personal information | Submit only the screened, metadata-free representation and approved request fields |
| Derivative | Incidental people or identifiers can be removed | Crop or mask locally, then independently recheck the complete derivative and its context |
| Biography | Portrait, named participant, artwork or archival subject | Keep identification local and follow ADR 0006 |
| Local only | Crowd, uncertain result, incomplete screening or unavailable detector | Use offline tools or manual review. Never fall back to a cloud model |
| Privacy hold | Possible minors in a sensitive context, suspected exposure or other sensitive circumstances | Restrict access and suspend normal processing, promotion and export pending investigation |

Sensitive circumstances take precedence over every route. Route potential minors to restricted local review without estimating exact age. Do not assume a face mask removes identity when clothing, captions, badges or location still reveal it. Preserve the original Commons file. Clear only the exact outgoing payload, never an entire source file or collection.

The privacy domain owns eligibility. The outbound adapter independently enforces it immediately before each transmission. Bind the result to source revision and hash, payload digest, destination, purpose and policy version. A changed crop, prompt, provider, policy or resumed job requires a fresh check. Missing or stale clearance blocks transmission. Human approval to categorise a photograph grants no permission to transmit it.

## Consequences and tests

Local screening adds cost and can miss people. Maintain a manual path and test missed detections as well as unnecessary holds. A street scene may yield a useful building crop. A portrait with an obscured face remains a biographical case when a caption identifies the subject.

Use a recording transport with synthetic fixtures. Confirm zero restricted transmissions on every request path and verify that only the cleared derivative leaves the workstation. Test telemetry, reference promotion, caches and checkpoint recovery independently. Investigate any disclosure before resuming affected processing.
