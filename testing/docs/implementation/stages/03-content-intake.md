# Stage 03 — Content Intake and Provenance

[Master checklist](../README.md) · [Architecture](../../architecture/system-architecture.md) · [Implementation plan](../implementation-plan.md)

**Phase:** P1  
**Status:** Planned  
**Prerequisite:** Stage 02 persistence, sessions, jobs, and UI shell  
**Capability:** F02  
**Evaluation:** E8 and initial E15  
**Decisions:** DEC-04, DEC-05 as relevant, DEC-11

## Choose

- [ ] Confirm extraction libraries and test representative Arabic/English layouts.
- [ ] Set text/file/page/time limits and partial/unsupported document outcomes.
- [ ] Define private original-file delivery and source-specific storage/refresh rules.

## Build

### 1. Sources, documents, and versions

- [ ] Store source role, acquisition origin, access scope, canonical URL, and language.
- [ ] Preserve known publication dates and retrieval time; keep unknown metadata explicit.
- [ ] Add document versions, original files, extraction results, pages, and passages.
- [ ] Distinguish user-submitted content from independently fetched original material.
- [ ] Bind each file/passage to its source version.

### 2. Submission

- [ ] Implement bounded text submission.
- [ ] Implement permitted URL schemes, destination checks, redirect revalidation, and response/time limits.
- [ ] Block forbidden local/private/link-local/metadata-service destinations after resolution and redirects.
- [ ] Validate PDF content, size, and page count; use generated storage keys and bounded parsing.
- [ ] Return authorized job/document/version references without storage-path disclosure.

### 3. Extraction and viewer

- [ ] Extract accessible article text without implying paywalled content was retrieved.
- [ ] Extract PDF text per physical page and flag incomplete/empty results.
- [ ] Report image-only PDFs as unsupported initially.
- [ ] Preserve original text alongside normalized search text and offset mappings.
- [ ] Distinguish one-based physical PDF pages from optional printed page labels.
- [ ] Create stable passage/span references; web/text citations have no invented PDF page.
- [ ] Build original/extracted inspection and citation navigation.

### 4. Connectors and preparation

- [ ] Implement discovery/fetch/context capability contracts, quotas, conditions, and errors.
- [ ] Add selected core access routes and use the same intake path for fetched content.
- [ ] Detect canonical/exact/near-duplicates while preserving source and private scope.
- [ ] Avoid revealing the existence of another user's private duplicate.
- [ ] Keep extraction state separate from later indexing state.
- [ ] Preserve meaning-bearing Arabic wording, quantities, entities, and negation.

### 5. Lifecycle

- [ ] Make retries idempotent and partial failures explicit.
- [ ] Create distinguishable source versions and keep citations version-bound.
- [ ] Expose version changes for downstream stale-result handling.
- [ ] Implement deletion/refresh of files, text, and passages.
- [ ] Retain only permitted unavailable-source markers when content is removed.

## API and UI

- [ ] Implement `POST /investigations/{id}/documents` for text/URL/file inputs.
- [ ] Implement authorized document/version metadata.
- [ ] Implement `GET /documents/{id}/versions/{version_id}/passages`.
- [ ] Implement authorized version-specific original-file access.
- [ ] Connect submission, progress, extraction status, source metadata, and viewer screens.

## Check

- [ ] Representative Arabic/English text, URLs, and text PDFs are inspectable.
- [ ] Citation pages/spans resolve to the correct original version.
- [ ] Broken/forbidden URLs, huge/malformed files, and incomplete extraction have explicit outcomes.
- [ ] Duplicate submissions/retries do not create misleading independent-source counts.
- [ ] Private originals/passages/jobs cannot be accessed across users.
- [ ] Refresh/deletion covers extracted content as well as files.
- [ ] Record E8 and the P1 save/reopen checks.

## Completion Record

**Owner/reviewer:** Unassigned  
**Evidence:** Not recorded  
**Exit flow:** Submit content → inspect extraction → open original passage/page → reopen saved work.

**Next:** [Stage 04 — Search and Previous Checks](04-search-and-fact-checks.md)
