# Stage 10 — System Validation and Deployment

[Master checklist](../README.md) · [Architecture](../../architecture/system-architecture.md) · [Implementation plan](../implementation-plan.md)

**Phase:** P6; relevant feature checks run throughout earlier phases  
**Status:** Planned  
**Prerequisites:** Implemented main workflows and recorded feature-level development results  
**Capabilities:** F01–F09  
**Evaluation:** E1–E15, U1/U2, H1  
**Decisions/checks:** DEC-14, DEC-15, DEC-16; SP5

## Validate the Application

### 1. Complete journeys

- [ ] Test direct claims and article/text/PDF submissions through evidence/review/reporting.
- [ ] Test independent comparison and reaction branches.
- [ ] Test scoped bilingual chat over documents and available saved analyses.
- [ ] Validate professional workspaces and the simplified public workflow.
- [ ] Include Arabic/RTL, English, mixed-direction citations, keyboard navigation, and readable errors.

### 2. Final quality evaluation

- [ ] Freeze final model/configuration versions before held-out evaluation.
- [ ] Run all applicable main capability suites using their defined denominators.
- [ ] Report per-direction retrieval and per-language/target reaction results.
- [ ] Evaluate summaries, evidence adequacy, citation support/coverage, reasons, and report preservation.
- [ ] Compare the selected research improvement with fixed baselines on identical splits/budgets.
- [ ] Include diagnostic gold/retrieved evidence and informative ablations where applicable.
- [ ] Record annotation disagreement, slice sizes, failures, latency, memory, and cost.
- [ ] State which agreed thresholds are met and which remain unmet.

### 3. Operational and adverse conditions

- [ ] Exercise cross-user API/search/file/job/chat/report access attempts.
- [ ] Test forbidden URLs/redirects, oversized/malformed files, rendered-content injection, and adversarial source instructions.
- [ ] Verify sessions, secrets, origins, and dependency checks for the selected deployment.
- [ ] Test disabled connectors, quotas, missing replies, source removal, and model/provider failures.
- [ ] Test idempotent retries, cancellation, concurrent edits, stale results, and checkpoint recovery.
- [ ] Verify deletion/refresh across files, database, indexes, caches, outputs, and restoration.
- [ ] Demonstrate core investigation with social search disabled.
- [ ] Keep execution failure distinct from insufficient evidence and unavailable reaction outcomes.

## Deploy

- [ ] Select actual frontend/API/worker/model/database/storage runtimes and network routes.
- [ ] Package artifacts and document environment settings without secrets.
- [ ] Apply compatible production migrations and private service/storage configuration.
- [ ] Configure TLS, health/readiness, request/resource caps, and SSE behavior.
- [ ] Configure secrets, sanitized logs, and spending caps where paid services are enabled.
- [ ] Configure coordinated database/file backups and retention.
- [ ] Demonstrate restoration and compatible application/schema rollback.
- [ ] Ensure restored removed content is not exposed again.
- [ ] Run H1 with fixed artifacts where possible; disclose model/provider changes.

## Reproducibility and Delivery

- [ ] Document setup, startup, migrations, tests, evaluation, and deployment commands.
- [ ] Record model/source versions, conditions, attribution, and unavailable integrations.
- [ ] Keep demo fixtures distinguishable from private/restricted real material.
- [ ] Provide repeatable demonstrations when live services are unavailable.
- [ ] Update the root README and master/stage statuses from actual evidence.
- [ ] Prepare the demo script, known limitations, and measured results.

## Check

- [ ] Complete and operational journeys pass their defined checks.
- [ ] Each main capability has real implementation/quality evidence or an explicitly recorded unmet requirement.
- [ ] An empty reaction screen is not counted as a validated automatic reaction integration.
- [ ] Fresh deployment can be reproduced from documentation and required credentials.
- [ ] Backup recovery and critical failure recovery are demonstrated.
- [ ] UI/report claims match measured capability, uncertainty, and sample scope.
- [ ] Record findings from professional/public users and resulting changes.

## Completion Record

**Owner/reviewer:** Unassigned  
**Evidence:** Not recorded  
**Full exit flow:** Investigate → compare → analyse available reactions → ask cited follow-ups → export reviewed findings.  
**Failure demonstration:** Repeat core investigation with social search disabled and show an explicit insufficient-evidence case.

**After this stage:** Record achieved feature/evaluation status and any remaining limitations. Promote optional work only through DEC-17.
