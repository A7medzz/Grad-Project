# Master Build Checklist

**Project:** An AI-Powered Bilingual Computational Journalism Platform for Arabic and English Media Analysis, Semantic Retrieval, and Misinformation Detection  
**Current phase:** P0 — design and feasibility  
**Application implementation:** Not started  
**Navigation:** [Project home](../../README.md) · [Product plan](../product/project-plan.md) · [Architecture](../architecture/system-architecture.md) · [Implementation plan](implementation-plan.md)

Use this checklist to track the complete main build. Each linked stage contains design choices, data/API/UI work, processing behavior, and verification. An unchecked item is not completed work or a finalized selection.

The architecture and implementation plan recommend the technical direction. Record actual selections in implementation-plan section 13; mark work complete only when its stated evidence exists.

## Progress and Dependencies

| Stage | Phase | Main capabilities | Status |
|---|---|---|---|
| 01 — Technical design | P0 | Shared foundation | In progress |
| 02 — Application foundation | P1 | F08 foundation | Planned |
| 03 — Content intake | P1 | F02 | Planned |
| 04 — Search and previous checks | P2 | F01, F04 | Planned |
| 05 — Claim investigation | P3 | F03, F05, F08 | Planned |
| 06 — Coverage comparison | P4 | F06 | Planned |
| 07 — Audience reactions | P5 | F07 | Planned |
| 08 — Investigation chatbot | P3, extended P4–P5 | F09 | Planned |
| 09 — Reporting/public experience | P3, extended P4–P6 | F08 and public workflow | Planned |
| 10 — Validation/deployment | P6; checks throughout | F01–F09 | Planned |

Build foundation → intake → search first. Comparison and reactions are independent branches once their shared services exist. Chat/report work starts with investigation services and later incorporates branch results. Stage numbering is an organizational sequence, not a requirement to finish reactions before starting chat.

## 01. [Technical Design](stages/01-technical-design.md)

- [ ] Confirm stack/session integration and project/service boundaries.
- [ ] Define initial schema, keys, ownership, revisions, jobs, and events.
- [ ] Define API payloads, errors, pagination, limits, and cancellation/retry.
- [ ] Sketch the initial Arabic/English screens and citation viewer.
- [ ] Run SP1; begin SP2–SP5 as relevant access becomes available.

## 02. [Application Foundation](stages/02-application-foundation.md)

- [ ] Set up frontend/backend, migrations, dependencies, and local startup.
- [ ] Implement sessions, private investigation access, and CRUD.
- [ ] Build the bilingual shell and persistent notes.
- [ ] Implement jobs, outbox dispatch, progress events, and recovery.
- [ ] Add CI and focused automated checks.

## 03. [Content Intake and Provenance](stages/03-content-intake.md)

- [ ] Accept text, permitted article URLs, and text-based PDFs.
- [ ] Preserve originals, source metadata, versions, passages, and page references.
- [ ] Implement selected source connectors and duplicate grouping.
- [ ] Build processing/status and original/extracted inspection.
- [ ] Implement input failures, private file access, deletion, and refresh.

## 04. [Search and Previous Checks](stages/04-search-and-fact-checks.md)

- [ ] Compare Arabic-aware lexical and multilingual dense retrieval.
- [ ] Implement versioned indexes, fusion, optional measured reranking, and filters.
- [ ] Connect real core sources and preserve coverage/failure metadata.
- [ ] Retrieve historical checks with contextual differences and no-match handling.
- [ ] Measure E1/E2 in all relevant language directions.

## 05. [Claim Investigation and Human Review](stages/05-claim-investigation.md)

- [ ] Build grounded summaries, editable extracted claims, and direct claim entry.
- [ ] Retrieve evidence; separate question answerability from proposition support.
- [ ] Apply the agreed sufficiency/conflict/assessment protocol.
- [ ] Validate citation integrity and evaluate semantic support.
- [ ] Preserve human conclusions separately and compare fixed research baselines.

## 06. [Coverage Comparison](stages/06-coverage-comparison.md)

- [ ] Select articles and confirm event/time context.
- [ ] Align facts and claims across languages with original excerpts.
- [ ] Show supported similarities, differences, and emphasis.
- [ ] Save/review comparisons and invalidate stale outputs.
- [ ] Measure E7 and integrate accessible results into chat/reports.

## 07. [Audience-Reaction Analysis](stages/07-audience-reactions.md)

- [ ] Validate at least one permitted automatic collection route.
- [ ] Store explicit decision targets, collection windows, and context.
- [ ] Filter unrelated/duplicate material and classify sentiment/stance separately.
- [ ] Produce cited reasons and reconcilable sample distributions.
- [ ] Measure E11–E14 and integrate reviewed sample findings.

Source-access checks begin early. Unavailable social/reaction sources cannot block the core investigation; a real collection route is still required to validate F07.

## 08. [Bilingual Investigation Chatbot](stages/08-investigation-chatbot.md)

- [ ] Build scoped bilingual conversations over accessible material.
- [ ] Reuse shared retrieval/evidence/comparison/reaction services.
- [ ] Generate cited answers with uncertainty and follow-up continuity.
- [ ] Enforce read/search tools, resource budgets, and user-controlled records.
- [ ] Measure E9, including unavailable material and adversarial source text.

## 09. [Reporting and Public Experience](stages/09-reporting-and-public-experience.md)

- [ ] Integrate workspace findings, notes, source versions, and review history.
- [ ] Build section selection, preview, and the first sourced export format.
- [ ] Include citations, limitations, review status, and sample definitions.
- [ ] Build the simplified claim/document submission and explanation flow.
- [ ] Measure E15/U1/U2 and enforce private report/public-session access.

## 10. [Validation and Deployment](stages/10-validation-and-deployment.md)

- [ ] Complete end-to-end professional/public journeys and branch checks.
- [ ] Run frozen final quality evaluations and report measured limitations.
- [ ] Test permissions, revisions, provider failures, restart, retry, and deletion.
- [ ] Deploy the service/model/storage topology and run H1.
- [ ] Demonstrate backup restoration, rollback, and reproducible setup.

## Shared Requirements

- [ ] Arabic, English, RTL, mixed-direction readability, and keyboard access.
- [ ] Original text and source/version/date/page provenance.
- [ ] Scope enforcement in API, retrieval, worker, model context, chat, files, and exports.
- [ ] Safe URL/file/rendered-content handling and bounded model/tool execution.
- [ ] Separate job execution status from domain outcomes.
- [ ] Preserve edits/revisions and identify stale analyses.
- [ ] Distinct historical verdicts, AI suggestions, and human conclusions.
- [ ] Clear loading, empty, partial, unsupported, unavailable, and failed states.
- [ ] Lifecycle rules cover derived content, traces/checkpoints, exports, and restore.
- [ ] Sample-only audience language and correct denominators.
- [ ] Feature checks accompany development.

## Research Work Alongside the Build

- [ ] Confirm the primary contribution and closest-work comparison.
- [ ] Prepare annotation rubrics, overlap/adjudication, and grouped splits.
- [ ] Keep development/validation tuning separate from held-out final tests.
- [ ] Compare B's query-formulation and language factors under controlled budgets.
- [ ] Record corpus/model/prompt/configuration revisions and costs.
- [ ] Report errors, slice sizes, uncertainty, latency, and limits.

Research requirements are part of development; literature assets are maintained separately by the owner.

## Optional Future Work

User-submitted social posts, framing/persuasion, timelines, monitoring/alerts, team collaboration, OCR, and a browser extension remain optional. Survey/poll import is a separate proposed extension. Promote features explicitly through DEC-17.

## Completion Evidence

For each completed stage, record the owner/reviewer, relevant commit or artifact, demonstrated flow, test results, evaluated configuration, and remaining limitations in that stage's completion record. A design review can complete a design task; it cannot complete an application behavior test.
