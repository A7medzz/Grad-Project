# Stage 09 — Reporting and Simplified Public Experience

[Master checklist](../README.md) · [Architecture](../../architecture/system-architecture.md) · [Implementation plan](../implementation-plan.md)

**Phase:** Core reports P3; branch integration P4–P5; public experience P6  
**Status:** Planned  
**Prerequisite:** Saved investigations and accessible analysis/review services  
**Capability:** F08 and simplified access to the main investigation flow  
**Evaluation:** E15, U1, U2  
**Decisions:** DEC-11, DEC-12, DEC-13, DEC-15

## Choose

- [ ] Confirm the first export format, sections, language, and citation presentation.
- [ ] Define export retention, authorized downloads, and source-content restrictions.
- [ ] Choose public access policy and limits before enabling public submissions.
- [ ] If anonymous access is selected, define private anonymous ownership/session lifecycle.
- [ ] Decide whether audience analysis belongs in the public interface.

## Build

### 1. Workspace integration

- [ ] Connect saved documents, claims, evidence, comparisons, reactions, notes, and review history.
- [ ] Show changed inputs, stale analyses, unavailable sources, and superseded conclusions.
- [ ] Preserve edits/review records across reruns and sessions.
- [ ] Keep source conditions effective across every integrated view.

### 2. Report snapshots

- [ ] Select authorized sections and report language.
- [ ] Include claim revision, evidence, historical checks, AI suggestions, and human conclusions distinctly.
- [ ] Include comparison/reaction sections only when selected and available.
- [ ] Preserve sample denominators, collection windows, coverage, uncertainty, and review status.
- [ ] Check permitted source quotation/content before assembly.
- [ ] Create a snapshot with explicit input versions.
- [ ] Build HTML preview and the selected first export format.
- [ ] Test Arabic shaping, mixed-direction references, links, and original page locations.

### 3. Public workflow

- [ ] Apply the selected session/access/quota policy.
- [ ] Reuse direct claim, URL/text, and text-PDF submission.
- [ ] Ask for claim selection only when needed.
- [ ] Present relevant historical checks or evidence-backed provisional explanations.
- [ ] Explain review status, missing evidence, unavailable data, and extraction limits plainly.
- [ ] Reuse scoped chat where enabled.
- [ ] Keep submissions private by default; public use does not imply publication.
- [ ] Expose audience analysis only if its public presentation has been explicitly selected.

### 4. Delivery and lifecycle

- [ ] Recheck access at assembly and download.
- [ ] Avoid permanent public private-export URLs and exposed storage paths.
- [ ] Sanitize rendered content and links.
- [ ] Apply source removal and retention to exports, previews, caches, and temporary files.
- [ ] Provide bounded requests and understandable failure/retry states.

## API and Data

- [ ] Store report snapshots, input versions, selected sections, format/language, and export jobs.
- [ ] Implement `POST /investigations/{id}/reports`.
- [ ] Implement authorized report preview/download.
- [ ] Connect report selection/status, workspace history, and public submission/results screens.
- [ ] Preserve the same access rules across public and professional entry points.

## Check

- [ ] Exported citations resolve to the intended version or state permitted unavailability.
- [ ] Historical, AI, and reviewer assessments cannot be confused.
- [ ] Arabic/English previews/exports preserve readability and references.
- [ ] Reaction sections include correct sample definitions and limitations.
- [ ] Restricted source content is excluded from exports/caches.
- [ ] Other users cannot access private reports through IDs/jobs/downloads.
- [ ] Public users complete the simplified workflow within their own scope.
- [ ] Record E15 and representative U1/U2 observations.

## Completion Record

**Owner/reviewer:** Unassigned  
**Evidence:** Not recorded  
**Professional exit:** Reopen findings → select sections → preview → export cited review snapshot.  
**Public exit:** Submit → select claim where needed → inspect explanation and sources.

**Next:** [Stage 10 — Validation and Deployment](10-validation-and-deployment.md)
