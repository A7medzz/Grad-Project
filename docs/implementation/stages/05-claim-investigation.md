# Stage 05 — Claim Investigation and Human Review

[Master checklist](../README.md) · [Architecture](../../architecture/system-architecture.md) · [Implementation plan](../implementation-plan.md)

**Phase:** P3  
**Status:** Planned  
**Prerequisite:** Scoped source/claim matching and evidence retrieval from stage 04  
**Capabilities:** F03, F05, F08  
**Evaluation:** E3, E4, E5, E6, E10, relevant E15  
**Decisions:** DEC-03 reviewer policy, DEC-06, DEC-07, DEC-08, DEC-15

## Choose

- [ ] Finalize assessment labels, conflict handling, and evidence-sufficiency examples.
- [ ] Select generation/interpretation baselines with structured cited output.
- [ ] Define reviewer eligibility, rationale, revisions, and superseded decisions.
- [ ] Define claim changes that invalidate previous searches and assessments.

## Build

### 1. Summaries and claims

- [ ] Generate source-grounded summaries with references.
- [ ] Propose factual claims tied to original spans; distinguish opinions/unverifiable wording.
- [ ] Support direct claim entry independently of document submission.
- [ ] Let users select/edit claims and preserve source relationship/revision history.
- [ ] Mark incompatible analyses stale after material scope/meaning changes.

### 2. Evidence investigation

- [ ] Search previous checks without making a match mandatory.
- [ ] Generate editable bounded investigation questions or use the direct-claim baseline.
- [ ] Retrieve evidence with meaning-preserving language variants.
- [ ] Let users attach/reject evidence and inspect available full context.
- [ ] Evaluate question answerability separately from factual proposition support/contradiction.
- [ ] Keep source reliability/provenance distinct from article agreement.
- [ ] Inspect time/entity/quantity differences, shared origins, and copied reporting.

### 3. Assessment and workflow

- [ ] Save question coverage, conflicts, temporal applicability, source groups, and gaps.
- [ ] Apply the agreed assessment protocol with explicit unresolved outcomes.
- [ ] Check citation existence, authorization, exact version, and location programmatically.
- [ ] Evaluate semantic support separately; bound redrafting and revise affected statements.
- [ ] Keep execution failure distinct from insufficient evidence.
- [ ] Record model/prompt/retrieval/configuration/input revisions and usage.
- [ ] Checkpoint user pauses without holding a worker/GPU slot.
- [ ] Authorize resume against the correct claim revision and checkpoint.

### 4. Human review and UI

- [ ] Provide claim editor, previous-check panel, evidence viewer, assessment/gaps, notes, and review controls.
- [ ] Save human conclusions separately from AI outputs and historical verdicts.
- [ ] Record reviewer identity, rationale, input references, and superseded decisions.
- [ ] Prevent reruns or stale concurrent jobs from overwriting human work.
- [ ] Reopen investigations with evidence/citations and review state intact.

## API and Data

- [ ] Store claim revisions, summaries, questions, evidence links, sufficiency reports, runs, and conclusions.
- [ ] Expose summary/extraction jobs for selected document versions.
- [ ] Implement `POST /investigations/{id}/claims` and revision-protected `PATCH /claims/{id}`.
- [ ] Expose evidence/assessment jobs for explicit claim revisions.
- [ ] Implement evidence selection, notes, authorized review actions, and history.

## Research and Verification

- [ ] Freeze the development baseline before adding the selected improvement.
- [ ] Compare B's direct/question and same-language/bilingual cells under controlled budgets.
- [ ] Keep answer-bearing prior-check text out of verification benchmark inputs.
- [ ] Preserve held-out cases for final evaluation.
- [ ] Measure summary/claim faithfulness, evidence adequacy, per-class results, citation support/coverage, and abstention.
- [ ] Test no-match, missing/conflicting/outdated/copied evidence, revision races, restart, and reviewer preservation.
- [ ] Record limitations rather than claiming novelty or improvement without evidence.

## Completion Record

**Owner/reviewer:** Unassigned  
**Evidence:** Not recorded  
**Exit flow:** Select/edit/directly enter claim → inspect evidence/gaps → review cited provisional result → save human conclusion.

**Next:** [Stage 08 — Chatbot](08-investigation-chatbot.md) and [Stage 09 — Reporting](09-reporting-and-public-experience.md) complete the core P3 flow. Comparison/reactions are independent branches.
