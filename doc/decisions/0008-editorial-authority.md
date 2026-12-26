# ADR 0008 — Authentication, authorisation and editorial authority

**Status** Accepted for the local proof of concept. Public access is deferred. Wikimedia OAuth with an account allowlist is the preferred future design.

## Context and decision

### Local workstation

Open the application directly without login, pairing, user registration or authentication sessions. Trust the single operator and processes on that workstation. Bind the UI and API only to explicit loopback addresses. Reject wildcard or LAN binds. Do not expose this mode through proxies, tunnels or port forwarding. Database selection is independent of deployment mode.

The local API assigns the audit label `local-operator` to interactive review actions. This records the trust context and cannot identify an individual. Any local process with access can act as the operator. Check Host, require the exact browser Origin and a custom same-origin header on mutations, disable cross-origin access and keep GET requests read-only. These controls protect against unwanted browser requests. They do not authenticate local processes.

### Future public server

Require a separately configured authenticated deployment before exposing any application data. The preferred approach is [Wikimedia OAuth](https://www.mediawiki.org/wiki/OAuth/For_Developers) for identity and a server-managed allowlist keyed by verified, stable account identifiers. Check membership on each protected request, including reads and downloads. Deny access on missing configuration, unknown identity or removal. Never fall back to local mode. Exempt only the minimal sign-in endpoints. Define HTTPS, callback validation, session lifecycle, CSRF protection and revocation tests before deployment. Request no editing privileges. Wikimedia publication continues through separate authenticated browser tools.

### Capabilities in both modes

| Principal | Permitted operations | Explicit limits |
|---|---|---|
| CLI and scheduler | Start collection, refresh, queue and evaluation jobs, inspect progress | Cannot approve, clear holds or release packages |
| Worker | Claim work, record observations, raise holds and submit proposals | No decision edits or publication |
| Local operator or authorised public reviewer | Decide individual actions, investigate holds, separately promote references and request export | Cannot override mandatory privacy restrictions or edit prior decisions |
| Export service | Revalidate and serialise the requested approved generation | Cannot create approvals or write to Wikimedia |
| Report importer | Record claimed results and request live verification | Cannot grant approval or mark unverified claims successful |
| Commons importer and QuickStatements operator | Preview and apply authorised actions in the intended wiki session | No backend credentials or authority over local decisions |

Check capabilities inside use cases, independent of entry point. SQLite development trusts the application processes with file access. It cannot enforce roles between direct file writers. Restrict filesystem access, keep decoders and models without catalogue access, and use separate least-privilege server roles in production. Protect against hostile content and untrusted browser requests. A compromised operator account is outside this trust model.

## Approval contract

Create immutable proposal revisions. Bind an approval to operator, timestamp, decision ID, exact typed action and target, proposal revision, subject and role where applicable, relevant source and evidence versions, graph dependencies, policy version and prerequisite actions. Group review produces individual records. [ADR 0006](0006-biographical-categorisation.md) excludes person-specific actions from group approval.

| Target | Preconditions checked again at publication |
|---|---|
| Existing file category edit | Commons page ID, canonical title, base revision and relevant image hash |
| New category | Commons namespace, normalised title, expected absence including redirects, approved parents and creation-only write. Record resulting page ID and revision after verification |
| Commons structured data | MediaInfo ID, associated file ID, entity revision or explicit missing entity state, expected statement state |
| Wikidata statement or sitelink | QID, entity revision and expected statement or sitelink state |

Compare expected versions transactionally at review and export. A new hold, subject change, withdrawn reference, changed relevant evidence, policy, target or prerequisite invalidates affected pending approvals and packages. An unrelated graph refresh alone need not revoke unchanged dependencies. Reject stale tabs. Preserve original history, create a new revision and require fresh approval. A verified expected creation satisfies its declared dependency. Unexpected outcomes require review.

## Detached publishing

Issue only currently eligible actions. Publish parents, children and file or statement changes in dependency order, generating a new stage only after live verification of prerequisites. Reject cycles. Export a local immutable manifest generation with stage ID, intended account and wiki, schema, action IDs, row counts, creation and expiry times and SHA-256 of each exact payload file. Compare bytes before parsing or normalising. The independent local record also displays the digest of the exact manifest bytes. Archive metadata is outside the comparison.

Expire each stage 24 hours after issue or earlier on cancellation, revocation or replacement. Before every start or resume the operator checks the active generation and manifest digest against the local UI. The importer checks file digests, account, targets, expiry and live diffs. For QuickStatements verify payload bytes locally, then confirm wiki, account, exact preview and row count. Require a verified preflight for current entity state. If a target or operation cannot be safely previewed and reconciled, keep it manual.

Offline tools cannot enforce later revocation or eliminate a race after preflight. Stop remaining work when notified, discard detached files, cancel queued batches where possible and reconcile in-flight edits individually. Never retry an uncertain action blindly. Distinguish applied, already present, failed, conflicting and unknown outcomes. A stronger immediate-revocation guarantee would require changing the disconnected design.

## Verification

Verify immediate local access without credentials, blocked remote binds and cross-origin mutations, denied worker and CLI actions, stale approvals, a hold racing export, a replaced manifest, partial creation and replay after expiry. Test operator comparison separately from importer checks. Preserve revision IDs for remediation.
