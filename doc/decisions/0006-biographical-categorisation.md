# ADR 0006 — Evidence-based biographical categorisation and person identification

**Status** Accepted for the target architecture. Requires [ADR 0005](0005-privacy-first-image-processing.md).

[Architecture](../README.md) | [Security controls](../security.md#privacy-enforcement) | [Implementation](../implementation.md)

## Context

A name can refer to a sitter, photographer, artist, uploader, event participant or person commemorated by a monument. An archival caption can be copied into the filename, description and structured data. Counting these as independent sources can spread one error across Commons and Wikidata.

## Decision

Use local documentary reconciliation and individual human review for each person-specific action. Exclude biometric identification and appearance-based guesses. Do not infer sensitive attributes, nationality, gender identity, exact age or occupation from appearance, venue or event attendance.

1. Gather source captions, archive identifiers, local inscriptions, existing categories and MediaInfo. Preserve provenance and distinguish a quoted source from copies.
2. Classify the relationship before resolving a name. In a group portrait, evaluate each person separately. A participant list cannot establish who is in the frame. For paintings, statues and memorials, distinguish the object, maker, subject and commemorated person.
3. Compare aliases, homonyms, dates, roles and event context against locally available Wikidata records. Use the date of the original depiction where known. A later scan or photograph of a statue can postdate the person's death.
4. Require documentary evidence explicitly linking the subject to the work, an unambiguous entity match and resolution of contradictory evidence. Record alternatives and reasons. If any test fails, defer identity or use a supported generic category. Never force a QID.
5. Check the applicable Commons hierarchy and existing statements. A biography does not justify copying every occupation to the file. Missing person categories require a separate reviewed draft. Creation of new Wikidata person items is outside scope.

## Editorial authority

The reviewer sees the original locally, the cited evidence, relationship, alternatives, conflicts and exact proposed changes. Require separate decisions for a named category, a category draft, Commons depicts (P180), prominence and any Wikidata image (P18), Commons category (P373) or sitelink action. Follow [Commons depicts guidance](https://commons.wikimedia.org/wiki/Commons:Depicts) when evaluating prominence. Never infer approval of one action from another.

Bind each decision to file or draft, subject, role, supporting evidence version and target. Reject group approval for person-specific changes. Reopen affected decisions when evidence, identity, dependencies or target revisions change. Keep previously published edits traceable for correction.

## Consequences and tests

Expect slower review and more unidentified subjects. Measure incorrect identity links and abstentions separately. Exercise same-name people, copied captions, a named photographer with an unknown sitter, incomplete group captions, a memorial and a posthumous reproduction. Verify that a reviewer can approve one supported subject while leaving others unresolved, without releasing a held file.
