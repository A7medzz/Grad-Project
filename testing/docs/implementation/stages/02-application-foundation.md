# Stage 02 — Application Foundation

[Master checklist](../README.md) · [Architecture](../../architecture/system-architecture.md) · [Implementation plan](../implementation-plan.md)

**Phase:** P1  
**Status:** Planned  
**Prerequisite:** Stage 01 first-flow contracts and environment decisions  
**Capability:** F08 foundation  
**Verification:** Initial E15 persistence checks and shared operational/access checks

## Build

### 1. Development environment

- [ ] Create the application directories specified by the confirmed design.
- [ ] Preserve existing version-control history; avoid an accidental nested repository.
- [ ] Pin supported dependency/runtime versions.
- [ ] Add configuration templates without real credentials.
- [ ] Document startup, migrations, formatting, typing, and focused test commands.
- [ ] Provide reproducible database/storage/queue/worker startup.
- [ ] Run relevant commands in CI.

### 2. Persistence and access

- [ ] Add migrations for identities/sessions, investigations, notes, jobs, attempts, and events.
- [ ] Implement the chosen session integration and server-side access scope.
- [ ] Create/list/open/rename/delete investigations with explicit lifecycle behavior.
- [ ] Save editable notes and revision history.
- [ ] Apply optimistic concurrency so late jobs cannot overwrite newer work.
- [ ] Reserve reviewer history for stage 05 rather than treating every edit as a conclusion.

### 3. Bilingual shell

- [ ] Implement Arabic/English localization, switching, RTL, and mixed-direction rendering.
- [ ] Build access screens, investigation list, and workspace shell.
- [ ] Establish reusable forms, navigation, citation placeholders, and status/error components.
- [ ] Include keyboard access, focus, readable contrast, and labels.

### 4. Jobs and service boundaries

- [ ] Persist job state and input/access revisions.
- [ ] Commit job creation and an outbox entry atomically; retry dispatch safely.
- [ ] Implement idempotent attempts, authorized retry, and cooperative cancellation.
- [ ] Persist progress events; support SSE reconnect and authorized status polling.
- [ ] Preserve domain outcomes separately from execution state.
- [ ] Recheck access before reading job inputs and before exposing results.
- [ ] Define source/model adapters and test doubles without duplicating core logic.
- [ ] Add health/readiness checks and logs that omit private content/secrets by default.

### 5. Session and lifecycle controls

- [ ] Configure origins, secure cookies, expiry/revocation, CSRF where applicable, and request limits.
- [ ] Keep credentials, private uploads, and private logs out of version control.
- [ ] Ensure guessed IDs do not bypass investigation/job access.
- [ ] Delete or revoke current investigation/job records consistently; extend to files in stage 03.

## API and UI

- [ ] Implement `GET/POST /investigations` and authorized detail/update/delete.
- [ ] Implement note persistence and revision-protected changes.
- [ ] Implement job status/events/retry/cancel endpoints.
- [ ] Connect the access flow, list/create/reopen screens, language switch, and statuses.
- [ ] Expose a minimal public health response without restricted diagnostics.

## Check

- [ ] Fresh startup and migrations work from documented commands.
- [ ] A user creates and reopens an investigation after restart.
- [ ] A second user cannot inspect or modify that investigation or its jobs.
- [ ] Arabic navigation preserves URLs, numerals, and mixed-direction text.
- [ ] Queue interruption/retry does not duplicate committed effects.
- [ ] Cancellation, invalid sessions, and revision conflicts have clear outcomes.
- [ ] Relevant formatting/types/tests pass.

## Completion Record

**Owner/reviewer:** Unassigned  
**Evidence:** Not recorded  
**Exit flow:** Start → sign in → switch language → create/reopen private investigation.

**Next:** [Stage 03 — Content Intake](03-content-intake.md)
