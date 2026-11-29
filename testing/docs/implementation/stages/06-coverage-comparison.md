# Stage 06 — Same-Event Coverage Comparison

[Master checklist](../README.md) · [Architecture](../../architecture/system-architecture.md) · [Implementation plan](../implementation-plan.md)

**Phase:** P4  
**Status:** Planned  
**Prerequisite:** Shared intake/retrieval and suitable model interfaces; no completed claim assessment required  
**Integration dependency:** Stage 08/09 interfaces for chat/report inclusion  
**Capability:** F06  
**Evaluation:** E7; extended E9/E15

## Choose

- [ ] Define article-count limits and user-specified event/time context.
- [ ] Select the event matching, fact extraction/alignment, and comparison approach.
- [ ] Define output categories and translated-display policy.

## Build

### 1. Article selection and event checks

- [ ] Accept at least two selected articles with an explicit event.
- [ ] Check event entities, dates, publication times, and available context.
- [ ] Distinguish different events, successive developments, and incompatible time windows.
- [ ] Let the user review uncertain event matches.
- [ ] Flag inaccessible or incomplete article text.

### 2. Factual alignment

- [ ] Extract comparable entities, dates, quantities, factual claims, and attributed statements.
- [ ] Align corresponding details across languages while retaining original excerpts.
- [ ] Distinguish agreement, apparent contradiction, and single-source details.
- [ ] Check whether apparent disagreement is explained by time/context changes.
- [ ] Keep translated presentation separate from original source evidence.

### 3. Supported comparison

- [ ] Bind each observation to passage IDs and exact document versions.
- [ ] Summarize shared reporting, differing claims, emphasis, and included/omitted details.
- [ ] Describe omission only within the selected available texts.
- [ ] Avoid treating omission as denial or emphasis as proven bias/factual error.
- [ ] Report insufficient material and uncertainty rather than filling gaps.

### 4. Persistence and inspection

- [ ] Store event target/revision, selected versions, aligned facts, citations, and run configuration.
- [ ] Build article selection, event confirmation, and side-by-side excerpt views.
- [ ] Save notes/review separately from original generated output.
- [ ] Mark comparisons stale when article versions or event scope change.
- [ ] Expose authorized saved results to chat/reports when their interfaces exist.

## API and Data

- [ ] Implement `POST /investigations/{id}/comparisons`.
- [ ] Implement authorized result retrieval, for example `GET /comparisons/{id}`.
- [ ] Persist aligned observations, citations, limitation/review state, and input lineage.
- [ ] Connect selection, excerpts, comparison, and review controls.

## Check

- [ ] Test same-language and cross-language article pairs.
- [ ] Include changed numbers, quotations, dates, and successive updates.
- [ ] Flag different events and inadequate material.
- [ ] Verify attribution and semantic support for observations.
- [ ] Enforce private/source restrictions on saved excerpts.
- [ ] Measure same-event decisions separately from any benchmark similarity correlation.
- [ ] Record E7 and extended chat/report integration checks.

## Completion Record

**Owner/reviewer:** Unassigned  
**Evidence:** Not recorded  
**Exit flow:** Select articles → confirm event → inspect cited similarities/differences → review/save.

**Related:** [Stage 07 — Audience Reactions](07-audience-reactions.md) is another independent branch; [Stage 08](08-investigation-chatbot.md) and [Stage 09](09-reporting-and-public-experience.md) consume saved comparisons.
