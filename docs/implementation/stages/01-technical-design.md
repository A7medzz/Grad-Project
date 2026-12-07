# Stage 01 — Technical Design

[Master checklist](../README.md) · [Architecture](../../architecture/system-architecture.md) · [Implementation plan](../implementation-plan.md)

**Phase:** P0  
**Status:** In progress — design proposals exist; choices and feasibility checks remain  
**Decisions:** DEC-02, DEC-03, DEC-04; later decisions at their needed-by points  
**Feasibility:** SP1 first; SP2–SP5 alongside the relevant design work

## Design

### 1. Stack and service boundaries

- [ ] Confirm frontend, backend, database, private storage, job, and session recommendations.
- [ ] Use this project root for paths and local commands.
- [ ] Define API, worker, frontend, domain, runtime-adapter, migration, and test directories.
- [ ] Specify shared services and keep `core/` independent of application entry points.
- [ ] Select maintained identity/session integration and initial owner permissions.
- [ ] Record tested runtime/dependency compatibility and the actual local environment.

### 2. Initial data model

- [ ] Define identity/session, investigation, note, source, document/version, file, page, passage, job/attempt, outbox, and event relationships.
- [ ] Specify field types, primary/foreign keys, ownership, timestamps, and unique constraints.
- [ ] Define optimistic revision checks and idempotency scope/payload behavior.
- [ ] Preserve physical PDF page indices, optional printed labels, original spans, and normalized-offset mappings.
- [ ] Define refresh/deletion effects and public-source versus private-submission scope.
- [ ] Reserve analysis/input lineage contracts; add full feature tables when needed.

### 3. First API and job contracts

- [ ] Specify request/response examples for investigation CRUD and notes.
- [ ] Specify text/URL/PDF submission, version metadata, passages, and authorized originals.
- [ ] Set text/file/page limits, supported layouts, fetch/parser timeouts, and partial-extraction behavior.
- [ ] Define queued/running/succeeded/failed/cancelled and later human-paused states.
- [ ] Separate execution failures from partial/insufficient/unavailable domain outcomes.
- [ ] Define committed job dispatch, idempotent retry, cancellation, and progress replay.
- [ ] Specify pagination, authorization errors, revision conflicts, and sanitized error envelopes.

### 4. First screens

- [ ] Sketch access, investigation list, and workspace shell.
- [ ] Sketch submission, progress/error states, and original/extracted document viewer.
- [ ] Show source metadata and clickable physical page/passage references.
- [ ] Use real Arabic/English content, mixed-direction citations, and keyboard navigation.
- [ ] Include loading, empty, partial, unsupported, failed, and access-denied states.

### 5. Replaceable integrations and feasibility

- [ ] Define source discovery/fetch/context capabilities, restrictions, quotas, and errors.
- [ ] Define separate generation, embedding, reranking, and classification interfaces.
- [ ] Specify a shared model-heavy resource policy for workers and chat.
- [ ] Choose a small permitted text/URL/PDF fixture set.
- [ ] Run SP1 and record actual hardware/container startup results.
- [ ] Begin SP2/SP3/SP4 where access permits; document SP5's topology requirements.
- [ ] Decide processing/retention conditions before real private data is stored or sent externally.

## Check

- [ ] Initial tables, payloads, screens, and errors are specific enough for P1.
- [ ] A citation can resolve to an exact original version/location.
- [ ] Ownership and revisions are enforceable across API, worker, and files.
- [ ] Foundation work can start without a final social provider, generator, or hosting purchase.
- [ ] Trace create investigation → submit → process → inspect → reopen across the design.

## Completion Record

**Owner/reviewer:** Unassigned  
**Evidence:** Not recorded  
**Remaining blockers:** Record selected DEC entries and SP1 results before completing this stage.

**Next:** [Stage 02 — Application Foundation](02-application-foundation.md)
