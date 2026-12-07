# Implementation Plan

## An AI-Powered Bilingual Computational Journalism Platform for Arabic and English Media Analysis, Semantic Retrieval, and Misinformation Detection

**Version:** 1.1 — standalone delivery and evaluation proposal  
**Date:** 29 November 2026  
**Implementation status:** Planned; no implementation or model-performance claims are made.  
**Sections 1–6:** [System Architecture](../architecture/system-architecture.md)  
**Build tracking:** [Master checklist](README.md)  
**Review:** [Architecture and Project Audit](../audits/architecture-audit.md)

This companion supplies sections 7–15 of the architecture/delivery specification. It combines the original extended plan's engineering practices with the nine-capability [project plan](../product/project-plan.md) and ten-stage build checklist. Technology choices below are recommended defaults or candidates. The decision register states when confirmation or measurement is needed.

**Identifier convention:** F01–F09 are defined in the architecture. P0–P6 below are the new delivery phases, replacing both PDFs' phase numbering. E1–E9 retain their main task meanings; E10–E15 now cover the current main capabilities rather than the old optional-feature suites. DEC identifiers are new and do not inherit the old PDF's “decisions made” status.

## 7. Tools, Technology, and Feasibility

### 7.1 Recommended starting stack

| Area | Recommendation | Reason / validation needed |
|---|---|---|
| Languages | Python 3.12 starting candidate; TypeScript | Check supported dependency/runtime combinations and pin a tested set before P1 |
| Frontend | React + Vite, Tailwind logical properties, TanStack Query, react-i18next | Fits the interactive workspace; test Arabic/English and mixed-direction UI |
| API and persistence | FastAPI, Pydantic v2, SQLAlchemy 2, Alembic | Typed contracts, migrations, shared services |
| Sessions | Opaque server-managed sessions using secure HTTP-only cookies; maintained authentication integration | Decide identity integration, CSRF handling, and expiry in P0; reviewer policy before P3 |
| Database | PostgreSQL + pgvector | Relational provenance and passage vectors; verify extension/index support on the intended deployment |
| File storage | Private S3-compatible storage; MinIO is the local candidate | Check current distribution/support, credentials, authorized downloads, and hosted compatibility |
| Background jobs | Redis + arq; PostgreSQL job/event state and committed outbox | Long-running work, retry/recovery, progress delivery; validate library/runtime compatibility |
| Workflow | LangGraph with PostgreSQL checkpointing for investigations | Persist human pauses and bounded model steps; keep domain services independently callable |
| URL/PDF extraction | trafilatura and PyMuPDF candidates | Test representative Arabic/English layouts; review library license fit |
| Text preparation | Minimal Unicode normalization, language ID, duplicate grouping; CAMeL Tools where useful | Preserve original text and offsets; measure before adding heavy preprocessing |
| Dense retrieval | BGE-M3 as lead candidate; multilingual-E5 as comparison | Evaluate four language directions on the same project corpus |
| Lexical retrieval | Explicit Arabic-aware keyword baseline; evaluate BGE-M3 sparse retrieval | Default full-text configuration must not be assumed adequate for Arabic |
| Reranking | bge-reranker-v2-m3 candidate, restricted candidate count | Enable when measured quality improvement justifies latency and memory |
| Generation | Ollama with a compact bilingual instruct-model comparison | Exact checkpoint/quantization/context determined by local tests |
| Evidence interpretation | Documented prompted baseline, then task-trained multilingual/Arabic classifier if useful | AraStance and NLI are related but distinct tasks; evaluate retrieved passages as well as gold evidence |
| Reaction sentiment | Cardiff multilingual sentiment checkpoint; CAMeLBERT Arabic comparison | Validate actual source types, dialects, code-switching, and mixed cases |
| Reaction stance | Target-conditioned prompted or supervised baseline; MAWQIF/Mawqif-XT as candidate resources | A generic encoder or rumor-stance classifier is not automatically a decision-stance model |
| PDF viewer | react-pdf candidate | Verify page indices, text layers, original/extracted comparison, and Arabic rendering |
| Reports | Jinja2 HTML preview → Playwright/Chromium PDF | One readable sourced export first; Markdown/DOCX are later format options |
| Design | Figma or equivalent shared frames/tokens for first screens | Figma AI and connector write access are not assumed prerequisites |
| Tests and CI | pytest, focused property tests where useful, Playwright, GitHub Actions | Separate behavior/integration checks from model-quality evaluation |
| Reproducibility | Docker Compose, pinned dependencies, DVC, MLflow | Introduce data/experiment tooling with the first relevant experiments |
| Operational visibility | Structured logs and job metrics first; Prometheus/Grafana when needed | Keep private source text and secrets out of diagnostics by default |
| Hosting | Select API/worker, database, storage, and model runtimes explicitly | Cloudflare remains an edge/static-storage candidate, not the complete compute host |

Version numbers in the old PDFs are not automatically current selections. Record exact package/model revisions after compatibility checks rather than pinning old frontend/model versions solely because they appeared in a PDF.

### 7.2 Retrieval design choices to test

1. Begin with a small fixed project corpus and lexical/dense baselines.
2. Use normalized Arabic search text while keeping original source text for citations.
3. Compare candidate-list fusion, initially reciprocal-rank fusion, against each standalone retriever.
4. Evaluate BGE-M3 sparse output as a separate lexical-path candidate. Confirm tokenizer compatibility, index operators, supported nonzero counts, pruning, memory, and query behavior for the pinned pgvector version.
5. Evaluate reranking on a fixed candidate budget. Log retrieval, fusion, rerank, and end-to-end times separately.
6. Store vector model revision and index configuration. Rebuild/reindex when embedding semantics change.

Do not mix uncalibrated scores across unrelated models. Start with a simpler measured configuration if the full dense+sparse+reranker combination is too expensive.

### 7.3 Feasibility checks

These are planned short experiments, not work already performed.

| ID | Check | Recorded output | Blocks |
|---|---|---|---|
| SP1 | Development runtime and local services | CPU/RAM/GPU/disk inventory; Windows/container/GPU path; dependency compatibility; cold startup | P1 environment setup |
| SP2 | Bilingual generation and retrieval | Quality examples, peak VRAM/RAM, context limits, cold/warm latency, loading/unloading behavior | Final model configuration for P2/P3, not investigation CRUD |
| SP3 | Core content access | One usable route for Arabic/English news/primary documents and a historical-check collection; extraction outcomes and source conditions | Real-source P2 demonstration |
| SP4 | Reaction access | Bounded automatic discovery on selected decisions; relevant unique AR/EN reactions, parent-context availability, duplicates, failures, costs | F07 validation; does not block the core workflow |
| SP5 | Deployment topology | Where every service runs; network/session/file access; durable volumes; model runtime; estimated resource needs | Hosted deployment commitment |

The 8 GB GPU statement in the PDFs is a planning assumption. Measure it; do not promise simultaneous residency of generator, embedder, reranker, and all classifiers.

Recommended resource policy: one model-heavy slot initially, bounded contexts/candidate counts, explicit queueing, and scheduled batch indexing. CPU fallback or smaller models must be benchmarked rather than assumed fast enough. Free notebook GPU access for training is an option, not guaranteed capacity.

### 7.4 Initial content and reaction sources

- Select core news, primary-document, and previous-check routes first. Distinguish a dataset import from a live discovery connector.
- Use query-triggered collection. Streaming topic feeds and continuous monitoring belong to the optional roadmap.
- For reaction access, test a free-first candidate such as Bluesky or a permitted comment source. Inspect current access, Arabic usefulness, and context availability rather than choosing solely by API convenience.
- Threads, X, and third-party gateways remain candidates requiring capability/access checks. No subscription, spending cap, quoted rate limit, or top-up is implied by this document.
- Prioritize one functioning reaction route. Add more only when they improve coverage or provide needed context.
- Preserve source conditions through storage, refresh, deletion, examples, and exports. Collecting content does not automatically authorize training on it.

## 8. MLOps, Development, and Release Workflow

### 8.1 Reproducible experiment record

Each experiment should record:

- Code commit and relevant dependency/runtime profile.
- Dataset/corpus snapshot, split tag, source availability date, and annotation version.
- Embedding/generator/classifier revisions, quantization, and preprocessing configuration.
- Prompt versions, query policy, retrieval/rerank budgets, and assessment/sufficiency configuration.
- Seeds where supported, generation settings, and any nondeterminism limitations.
- Metrics by relevant language/target slice; latency, peak memory, request/token usage, and cost where applicable.

DVC stores authorized development/evaluation assets with suitable access controls. Private user uploads and restricted source content do not automatically become a DVC dataset or training data. MLflow stores experiment metadata and permitted artifacts; raw private content is omitted/redacted by default.

### 8.2 Split discipline and promotion

```text
Training / development → tuning → validation comparison → candidate registration
                                              │
                                  reproducible candidate release

Frozen final test → evaluation after model/configuration freeze → final report
```

- Use development/validation cases for prompts, thresholds, model selection, and ordinary regression gates.
- Keep final held-out cases separate. Repeatedly choosing a “champion” using final test results would turn that set into a development set.
- Group claim families, translations, close events, threads, and duplicate material before splitting. For audience stance, include genuinely held-out targets.
- Reviewer corrections enter a curated development pool only after quality, permission, and overlap checks. They are not automatically gold labels.
- Register immutable run configurations and model/prompt revisions. Deployment resolves a tested manifest; changing an MLflow alias alone must not silently change a running release.
- If a held-out test is inspected and used for fixes, disclose that and use a fresh untouched set for later claims.

### 8.3 Development checks

| Trigger | Checks |
|---|---|
| Each relevant change / pull request | Formatting, types, focused unit/contract tests, migrations where changed, accessible UI checks where changed |
| Workflow change | Graph routing with test doubles; authorization, revision, retry/cancel, and checkpoint behavior |
| Model/prompt/retrieval change | Real-model development evaluation on a fixed comparable subset; mock tests cannot measure model quality |
| Milestone demonstration | Feature end-to-end path, expected failures, recorded quality/resource results |
| Release candidate | Deployed configuration, recovery, private-access checks, full applicable validation suites |

Treat this folder as the project root for application paths, commands, and documentation. Preserve existing version-control history; repository setup is a separate foundation task and does not require initializing a nested repository. Establish protected branches and review ownership when the team workflow is configured. A GPU self-hosted runner is optional; external pull requests must not be able to execute arbitrary work on a privileged workstation.

### 8.4 Deployment and recovery

Develop locally with documented environment profiles. Package frontend assets, API/worker containers, migrations, configuration manifests, and model revisions separately.

Before deployment, confirm:

1. API/worker and model execution locations, database extension support, private storage, and network routes.
2. Authentication origins/cookies, SSE proxy behavior, upload/download delivery, and runtime resource limits.
3. Secrets provisioning, backup/retention, and restoration of the database and files together.
4. Application rollback and a compatible schema migration strategy. Reverting an image tag alone cannot undo an incompatible migration.
5. Source-removal/deletion behavior after restoration.
6. Hosted/local quality comparison under fixed artifacts, plus latency and cost measurements.

An adapter change may require new capability tests; an embedding change requires a new index. A hosted model is not assumed better solely because its GPU is larger.

## 9. Evaluation and Research Plan

### 9.1 Evaluation suites

All sample sizes below are starting workload estimates. Final sets need label/language balance, grouped splits, annotation guidance, and an agreed achievable scope. No target in this section is an achieved result.

| Suite | Capability and proposed data | Main measurements |
|---|---|---|
| E1 | Semantic search: project news/document queries in all four language directions; MIRACL for same-language reference | nDCG@10, Recall@50, ranking gaps by direction, p50/p95 latency |
| E2 | Previous checks: permitted SemEval-2025 T7/AraFacts resources plus about 100 contextual near-matches and no-match cases | Success@10, MRR, same-claim match precision/recall, false-match and no-match behavior |
| E3 | Claim extraction: about 50 mixed Arabic/English articles and text PDFs | Faithfulness, factuality, clarity, missed/extra claims, correct source spans |
| E4 | Evidence interpretation: AraStance original task plus project proposition/passage pairs and cross-language cases | Per-class P/R/F1, macro-F1, uncertainty behavior, gold-versus-retrieved evidence performance |
| E5 | Assessment: AVeriTeC-compatible subset and about 60 Arabic project claims with reviewed evidence | Label accuracy/macro-F1, evidence adequacy, citation precision/coverage, unsupported assessments |
| E6 | Sufficiency: NoMIRACL-style answerability cases plus project missing/conflicting/outdated/copied evidence cases | Appropriate abstention, unnecessary abstention, selective risk/coverage, conflict handling |
| E7 | Comparison: available SemEval-2022 T8 pairs plus about 20 project comparisons | Same-event selection P/R/F1, fact alignment, excerpt faithfulness, unsupported differences |
| E8 | Intake: about 20 representative text PDFs plus text/URL cases and failure fixtures | Extraction quality, page/span correctness, original/normalized mapping, clear unsupported/partial outcomes |
| E9 | Chat: about 60 scripted multi-turn conversations across available feature records | Citation support/coverage, follow-up scope, appropriate uncertainty, stale/unavailable-source handling |
| E10 | Summaries: source documents reused from E3 with separate summary judgments | Faithfulness, important-point coverage, attribution, citation support |
| E11 | Reaction collection: annotated results for several explicit decisions, source windows, and languages | Target relevance, duplicate handling, context availability, source/language coverage, unavailable-source behavior |
| E12 | Sentiment: about 300 annotated pilot reactions across targets/languages, expanded if slices are too small | Per-class P/R/F1, macro-F1, mixed/sarcastic/dialect/code-switching errors, abstention |
| E13 | Decision-relative stance: the same annotated pilot where suitable, with held-out targets | Support/oppose/no-position per-class results, macro-F1, target consistency, conditional support, uncertainty |
| E14 | Reasons and aggregates: human-reviewed reaction groups and constructed count fixtures | Reason faithfulness/coverage, linked-example correctness, sample/count reconciliation |
| E15 | Workspace/reports: persisted and exported complete investigations | Version/citation/review preservation, edit/rerun/restart behavior, access restrictions, Arabic/English rendering |

**U1/U2:** formative journalist and public usability sessions, initially 5–8 participants each if recruitment permits. Measure task completion, evidence/sample comprehension, time, and observed confusion. Such small sessions identify usability problems; they do not establish population-wide effectiveness.

**H1:** hosted-versus-local comparison for all implemented main suites and operational journeys. Use the same artifacts where possible, predefined acceptable tolerances, and observed latency/cost. Do not require every noisy metric to improve. If the provider/model changes, report it as a system change rather than pure hosting parity.

### 9.2 Metric and target rules

Separate ranking success from claim-equivalence decisions: finding a related historical check in the top ten is not the same as correctly deciding that it applies.

Define denominators before evaluation:

- **Citation integrity:** references that resolve to the authorized exact version divided by emitted references.
- **Citation support precision:** supported generated-statement/citation links divided by judged links.
- **Citation coverage:** evidence-requiring generated statements with adequate citations divided by all evidence-requiring statements.
- **Correct abstention:** abstained cases among human-labeled insufficient-evidence cases.
- **Unnecessary abstention:** abstained cases among human-labeled sufficiently evidenced cases.
- **Unsupported assessment rate:** inadequately supported substantive assessments among issued substantive assessments; also report the count over all cases and the abstention rate.
- **Reaction macro-F1:** average of class-specific F1 values over a declared label set. “Macro-F1 per class” is not the correct name for per-class F1.

Report class counts, ambiguous/adjudicated items, annotation agreement, and confidence intervals where sample size permits. For retrieval recall, disclose incomplete relevance judgments. For reaction discovery, do not claim recall over all public discussion without a defensible reference collection.

Preserve useful proposed PDF targets as **calibration candidates**, not delivery promises:

| Area | Candidate target | Qualification |
|---|---|---|
| Retrieval | nDCG@10 ≥ 0.60; cross-language gap ≤ 0.10 | Compare matched query groups; define gap as absolute nDCG difference for the relevant paired directions |
| Prior matching | Success@10 ≥ 0.80; hard-negative false-match rate ≤ 0.10 | Requires distinct ranking and match-decision judgments |
| Claim extraction | At least 80% of rated claims score ≥ 4/5 for faithfulness | Also measure completeness so emitting very few claims cannot game the target |
| Assessment/chat | Citation support precision ≥ 0.90 | Pair with citation coverage and answer/abstention coverage |
| Sufficiency | Correct abstention ≥ 0.80; unnecessary abstention ≤ 0.15 | Use separately labeled positive/negative sufficiency sets |
| PDF citations | Page correctness ≥ 0.95 on the defined extraction evaluation | Citation-ID/version authorization remains an exact invariant |
| Reaction classification | Macro-F1 around 0.65 as a pilot discussion point | Set separate targets for sentiment/stance and language; inspect per-class and unseen-target results |
| Search latency | Warm-query p95 ≤ 2 seconds as an initial aspiration | Declare corpus size, hardware, concurrency, rerank budget, and excluded/included stages |

Choose actual release thresholds after development baselines and **before final held-out evaluation**. “Beat the published baseline” is insufficient unless dataset, split, label space, metric, and evaluation conditions match.

Programmatic invariants have exact expectations: no unresolved/unauthorized emitted citation IDs, no cross-user disclosure in the defined checks, and exact count reconciliation in deterministic fixtures. Passing a finite test suite does not guarantee zero errors on all future content.

### 9.3 Research comparison for B

**Question:** Does question-based bilingual retrieval improve useful evidence retrieval compared with direct-claim and same-language retrieval under a controlled budget?

| Experiment | Query formulation | Evidence languages |
|---|---|---|
| B-D-S | Direct factual claim | Same language as claim |
| B-D-B | Direct factual claim, with a documented query-variant policy | Arabic and English |
| B-Q-S | Generated investigation questions | Same language as claim |
| B-Q-B | Generated investigation questions, with the same variant policy | Arabic and English |

Hold the corpus snapshot, claims, retriever/reranker revisions, final evidence budget, downstream generator/prompt, and assessment rules fixed. Cap candidate unions and reranking work; record all query-generation and retrieval costs. Report both a budget-matched comparison and, if useful, an explicitly labeled quality-versus-cost curve.

If many question queries are used, include a direct-query expansion control with comparable query count where feasible. Otherwise acknowledge that more search calls may explain part of the gain.

Primary outcomes: useful-evidence recall/ranking and human-reviewed evidence adequacy. Secondary outcomes: assessment quality, abstention, latency, and cost. Define relevance judgments against a common pooled candidate set rather than labeling only the winning system's outputs.

Use claim/event-grouped paired analysis and confidence intervals. Small pilot sets support error analysis; they do not automatically justify statistically strong improvement claims.

Additional comparisons:

- **A:** slot-aware versus semantic-only historical matching on E2, with the same retrieval candidates.
- **C:** sufficiency gate versus a fixed baseline on E5/E6; retain necessary citation and access controls in both conditions.
- **LLM-only context:** useful for assessment/abstention comparison, but it cannot be expected to provide retrieved citations. Report its citation capability as not applicable rather than using it as every feature's baseline.

A/B/C remain candidate contributions. Implementing familiar techniques is not itself evidence of research novelty; complete a closest-work comparison before the final contribution claim.

### 9.4 Dataset/task safeguards

- MIRACL does not by itself establish cross-language performance. Build or inspect paired cross-language judgments.
- NoMIRACL tests answerability with retrieved passages; project cases are still needed for temporal, conflict, and source-independence sufficiency.
- AraStance's agree/disagree/discuss/unrelated article task must not silently become three-way passage NLI. Use documented mappings or separate task heads and evaluate transfer.
- AVeriTeC includes conflicting-evidence/cherry-picking semantics. Preserve original labels and document any mapping to the project's provisional labels.
- For AVeriTeC-derived evaluation, define a dated allowed evidence corpus and avoid answer leakage from fact-check verdict text. Distinguish prior-check retrieval from evidence verification.
- Keep benchmark-answer-bearing previous-check results out of question-generation and assessment inputs during evidence-verification experiments. If prior-check answers are allowed, label and evaluate that as a separate prior-check-assisted setting.
- Use gold-evidence assessment as a diagnostic and retrieved-evidence assessment as the end-to-end test. Report evidence coverage when corpus-only retrieval cannot reproduce an open-web benchmark.
- SemEval-2022 T8 similarity scoring and binary same-event decisions are different evaluations. Use correlation for the former and an explicitly annotated/thresholded task for the latter.
- MAWQIF/Mawqif-XT are candidates for target-relative stance. RumourEval's rumor-reply labels are not a direct replacement for decision-relative support/opposition.
- Do not tune on E5's final claims during a model bake-off. Designate development subsets explicitly.
- An E1 plan with 200 queries needs judgments across multiple query–passage candidates; 200 queries do not mean only 200 relevance judgments.

### 9.5 Annotation and coverage plan

Prepare a written rubric before collecting substantial labels. Have two annotators independently label a meaningful overlap, initially at least 20% where feasible, and record agreement before adjudication. Native Arabic competence is needed for dialect, negation, and context cases.

Track annotation workload by unit: query–passage relevance, claim equivalence, claim–evidence relationship, assessment sufficiency, summary statements, target–reaction labels, or reason–example support. Use small development pilots to refine rubrics, then freeze final test annotations.

Three hundred reaction examples split over languages/classes/targets can leave very small slices. Report their sizes and expand or narrow claims accordingly. Corpus versions, thread/event grouping, and source overlap checks are part of the split artifact.

### 9.6 Migration from the PDF evaluation IDs

| Original extended-plan item | Updated treatment |
|---|---|
| E1–E9 | Retained main task meanings with clearer metrics and protocols |
| Old E10 framing/persuasion | Optional future suite; new E10 measures summaries |
| Old E11 timelines | Optional future suite; new E11 measures reaction collection |
| Old E12 alerts | Optional future suite; new E12 measures sentiment |
| Old E13 OCR | Optional future suite; new E13 measures decision-relative stance |
| Old E14 combined stance/sentiment | Split into new E12/E13; new E14 measures reasons/aggregates |
| Old E15 questionnaire import | Separate future survey extension; new E15 measures workspace/reports |
| L1 X-only live check | Source/domain checks integrated into E1/E2/E11; no required X dependency |
| H1 E1–E9-only hosting check | Expanded to all implemented main suites plus operational checks |

## 10. Proposed Repository Structure

All paths below are relative to the project root, currently `testing/`. The README and documentation tree exist now. Application, model, evaluation, and infrastructure directories are planned and should be created with their implementation phases.

```text
project-root/                 # Currently testing/
├── README.md
├── apps/
│   ├── api/                 # Routes, sessions, schemas, SSE
│   ├── worker/              # Jobs, dispatch, resource scheduling
│   └── web/                 # React, TypeScript, AR/EN
├── core/
│   ├── sources/             # Source identity, roles, conditions
│   ├── connectors/          # Discovery/fetch/context interfaces and adapters
│   ├── ingestion/           # Extraction, versions, passages, citations
│   ├── nlp/                 # Normalization, language ID, context slots, dedup
│   ├── retrieval/           # Indexing, lexical/dense search, fusion, reranking
│   ├── factchecks/          # Historical checks and contextual matching
│   ├── claims/              # Summaries, extraction, claim revisions
│   ├── evidence/            # Questions, interpretation, sufficiency
│   ├── assessment/          # Provisional labels, explanations, verification
│   ├── coverage/            # Event matching and cited comparisons
│   ├── audience/            # Targets, collection, sentiment, stance, reasons
│   ├── chat/                # Scoped read/search tools and answers
│   ├── workflow/            # Checkpoints, graph nodes, human resume
│   ├── workspace/           # Investigations, notes, review, lineage
│   ├── reports/             # Versioned report snapshots and export
│   └── providers/           # Capability-specific model interfaces
├── infrastructure/          # DB repositories, sessions, object-store adapters
├── migrations/
├── prompts/                 # Versioned bilingual prompt templates
├── loaders/                 # Dataset-specific imports and mappings
├── training/                # Optional task training scripts/notebooks
├── eval/
│   ├── suites/             # E1–E15, U1/U2 protocols, H1
│   ├── baselines/
│   ├── annotations/
│   └── reports/            # Generated metrics with run manifests
├── tests/                   # Domain, API, worker, integration tests
├── data/                    # Authorized DVC assets; not raw private uploads in Git
├── design/                  # First-flow sketches, tokens, Figma links if used
├── infra/                   # Compose, Dockerfiles, deployment configuration
├── docs/
│   ├── README.md            # Documentation map and maintenance rules
│   ├── product/
│   │   └── project-plan.md  # Product scope and functional requirements
│   ├── architecture/
│   │   └── system-architecture.md
│   ├── implementation/
│   │   ├── README.md       # Master checklist and progress
│   │   ├── implementation-plan.md
│   │   └── stages/         # 01–10 detailed checklists
│   └── audits/
│       └── architecture-audit.md
└── .github/workflows/
```

`infrastructure/` contains runtime adapters; `infra/` contains deployment configuration. Application entry points compose domain services and adapters. `core/` does not import the web apps or concrete infrastructure adapters. Create feature modules when their milestones begin, rather than prebuilding empty implementations for every future feature.

## 11. Implementation Plan and Exit Criteria

### 11.1 Dependency order

```mermaid
flowchart TD
    P0["P0: Design and feasibility"] --> P1["P1: Foundation and intake"]
    P1 --> P2["P2: Search and previous checks"]
    P2 --> P3["P3: Core investigation, chat, reports"]
    P2 --> P4["P4: Coverage comparison"]
    P2 --> P5["P5: Audience reactions"]
    P0 --> Access["Early reaction-source pilot"]
    Access --> P5
    P3 --> P6["P6: Public experience, full validation, deployment"]
    P4 --> P6
    P5 --> P6
    P3 -. "chat/report integration interfaces" .-> P4
    P3 -. "chat/report integration interfaces" .-> P5
```

P4/P5 can proceed independently once their shared intake/retrieval/model interfaces exist. Integrating their results into chat/reports also requires the P3 interfaces. This is a dependency option, not a claim that enough people are available to work in parallel.

### 11.2 Phase deliverables

| Phase | Existing checklist stages | Deliverables | Exit demonstration |
|---|---|---|---|
| P0 — Design and feasibility | 01 | Confirm initial stack/session design; initial schema/API/job contracts and first screens; SP1; start SP2–SP5 and annotation rubrics | Trace the first workflow through tables, endpoints, screens, and errors; identify actual blockers |
| P1 — Foundation and intake | 02–03 | App shell, auth/ownership, investigation CRUD, notes, migrations, jobs/events, text/URL/PDF intake, source/version records, viewer, CI | First working increment: save/reopen a private investigation, inspect original/extracted material, resolve a PDF page; demonstrate failure/retry and cross-user isolation; record E8 and initial E15 checks |
| P2 — Search and previous checks | 04 | Core corpus/connectors, indexing, lexical/dense baselines, filters, contextual prior-check matching, E1/E2 | Cross-language search, valid historical match, misleading near-match, no-match, and disabled-social cases with measured baselines |
| P3 — Core investigation release | 05, 08, core 09 | Summary/claim revisions, evidence questions, interpretation, sufficiency, provisional assessment, human conclusion, scoped chat, first PDF report | Full claim-to-reviewed-report flow; E3/E4/E5/E6/E9/E10/E15 development results; direct claim and insufficient-evidence cases |
| P4 — Coverage comparison | 06, extensions to 08–09 | Event targeting, fact alignment, cited comparison, saved output, chat/report integration | Compare Arabic/English articles; reject different-event/insufficient-text cases; E7 results |
| P5 — Audience reactions | 07, extensions to 08–09 | Functioning bounded automatic source, target revisions, filtering/context/dedup, separate classifiers, reasons, aggregates, review, integration | Real decision-to-reaction-analysis flow with sample denominators and E11–E14 results; empty sources leave core investigation usable |
| P6 — Full product validation and deployment | Complete 09–10 | Simplified public flow, U1/U2, final held-out evaluation, H1, deployment, restore/recovery, documentation and demo | Complete all main workflows; demonstrate unavailable-source states and recovery; report achieved and unmet thresholds |

Testing accompanies each phase. P6 completes system-level validation; it is not the first time privacy, failure behavior, or quality is checked.

The first local demonstration is P1. The first end-to-end investigation release is P3. The complete main-product release requires P4, P5, and P6 as well. A blocked reaction source must be reported as an unmet F07 dependency rather than silently redefining full completion.

### 11.3 Research and annotation alongside delivery

- P0/P1: prepare rubrics, small representative material, split/grouping rules, and a closest-work comparison.
- P2: freeze lexical/dense baselines, annotate pooled relevance and historical near-matches, record retrieval configuration.
- P3: implement controlled B experiment cells; collect assessment/sufficiency judgments and compare real-model development results.
- P4/P5: evaluate branch-specific quality; audience analysis is a product capability unless a separate research claim is explicitly approved.
- P6: freeze the final system, run untouched final tests, report limitations and useful ablations.

### 11.4 Immediate work package

1. Record DEC-01–DEC-04 recommendations and choose the initial identity integration.
2. Formalize P1 tables, keys, relationships, and job/event transitions from architecture sections 2/4.
3. Write request/response examples and error cases for the first API surface in architecture section 5.
4. Sketch access/list, investigation, submission/status, and document-viewer screens in Arabic and English.
5. Run SP1 and select a small permitted intake fixture set; begin SP2/SP3/SP4 where access permits.
6. Implement the P1 workflow and attach its test/demo evidence to the existing stage checklist.

Team size, ownership, available hours, deadlines, and hosting budget are still unknown. Estimate phase durations after assigning owners and measuring the feasibility work. No completion date or full-scope feasibility guarantee is justified yet.

## 12. Ownership and Working Responsibilities

### 12.1 Recommended human ownership

| Workstream | Accountable responsibilities |
|---|---|
| Architecture/backend owner | Contracts, schema/versioning, auth, jobs, lifecycle, review/report persistence |
| Data/retrieval owner | Core connectors, corpus snapshots, extraction, indexing, matching, retrieval experiments |
| AI/evaluation owner | Annotation protocols, model comparisons, evidence interpretation, experiment design, reporting |
| Frontend/product owner | Bilingual screens, viewer/citations, workflow integration, usability preparation |
| Audience feature owner | Source feasibility, target/reaction protocol, collection/classification/reasons, aggregate correctness |

These are responsibilities, not an assumption of five team members. Combine roles where necessary and record a named reviewer for critical interfaces. Scheduling parallel branches requires actual capacity.

### 12.2 AI-assisted work

An assistant can help draft code, migrations, model adapters, evaluation scripts, annotation sheets, documentation, and review proposed changes. Actual ability to run models, access accounts, or manipulate design/hosting resources depends on the available environment and tools.

Team members own product decisions, accounts/credentials, source choices, dataset access, gold annotations, supervisor agreement, and interpretation of results. Human review and testing are still needed for generated code and research text. An assistant's self-review is not independent validation.

### 12.3 Review evidence

Each phase closes with a runnable demonstration, relevant test results, model-quality measurements where applicable, unresolved issues, and updated status. Use `planned`, `in progress`, `implemented`, and `validated` consistently with the project README.

Record the actual dataset/model/source version and review date. A checked planning item must not imply a passed implementation test.

## 13. Decisions and Recommended Defaults

**Status meanings:** “Current scope” comes from the project README/user title. “Recommended” is this merged proposal's preferred approach. “Open” needs selection or measurement. No historical PDF decision is carried forward as approved merely because it had a D-number.

| ID | Decision | Recommendation / current status | Needed by |
|---|---|---|---|
| DEC-01 | Product boundary | Current scope: F01–F09; title uses evidence-assisted misinformation detection; optional extensions stay separately scoped | Established scope for this proposal |
| DEC-02 | Architecture and stack | Recommended: modular monolith, React/Vite, FastAPI, PostgreSQL/pgvector, private S3-compatible storage, Redis/arq | P0/P1 |
| DEC-03 | Identity and review rights | Recommended: authenticated development, server-managed sessions; name identity integration and authorized reviewer policy | Sessions before P1; reviewer policy before P3 |
| DEC-04 | Intake limits | Open: byte/page/text limits, supported layouts, fetch/parser timeouts, partial-extraction policy | Before P1 real intake |
| DEC-05 | Core sources | Open: initial AR/EN news/primary documents and historical-check collections after SP3 | P1/P2 real-source use |
| DEC-06 | Models and local resource profile | Recommended candidates in section 7; exact revisions/quantization/context after SP1/SP2 | Embeddings before P2 index; generator/classifiers before their features |
| DEC-07 | Assessment protocol | Recommended four working labels; finalize sufficiency/conflict rules, task mappings, annotation examples | Before P3 quality evaluation |
| DEC-08 | Research contribution | Recommend B primary; A/C basic product behavior and optional ablations; confirm closest-work comparison | Before main experiment investment |
| DEC-09 | Reaction source | Open after free-first SP4; no selected social provider or authorized paid spend | Before P5 validation |
| DEC-10 | Reaction annotation and aggregates | Open: mixed/conditional cases, abstention, minimal usable sample/context, model/reviewed aggregate policy | Before P5 annotation freeze/UI acceptance |
| DEC-11 | Retention and external processing | Open: upload/source/export/checkpoint/backup retention; recommended local model processing initially | Before storing real user data or sending it externally |
| DEC-12 | Reports | Recommend HTML preview + PDF first; agree sections, citation format, and source-content rules | P3 |
| DEC-13 | Public access | Open: anonymous versus authenticated; anonymous ownership/session/quota policy if enabled | P6 public experience |
| DEC-14 | Hosting and budget | Open after SP5; Cloudflare candidate for selected edge/static/storage roles | Before hosted release |
| DEC-15 | Evaluation thresholds | Candidate values in section 9; calibrate on development, freeze before final tests | Each feature's validation protocol |
| DEC-16 | Team, schedule, and supervisor requirements | Open: named owners, hours, deadlines, rubric/report requirements | Before credible duration estimates |
| DEC-17 | Optional feature promotion | Requires explicit scope, owner, dependencies, effort, and evaluation update | Only if promoted |

Do not make all decisions prerequisites for P1. Only the decisions relevant to a feature block that feature. Source-access pilots, model evaluation, and hosting choices can progress alongside the foundation.

## 14. Risks, Mitigations, and Residual Limits

| Risk | Effect | Design response / evidence required |
|---|---|---|
| Full scope exceeds available team/time | Nine main capabilities become shallow or unfinished | P1/P3 working increments; assign owners and estimate after pilots; report incomplete capabilities honestly |
| GPU/RAM contention | Slow or failing generation/indexing | SP1/SP2 measurements, bounded model slot/context/candidates, measured smaller-model/CPU paths |
| Weak Arabic or cross-language performance | Bilingual claim unsupported by results | Original-language processing, paired relevance cases, per-direction/dialect analysis |
| No usable reaction source | F07 cannot be demonstrated | Early SP4, bounded alternative-source evaluation, explicit unmet feature status; core remains independent |
| Source/API capability changes | Missing context, quota failures, broken parsing | Capability contracts, recorded partial failures, fixtures, refresh/source conditions |
| Evidence corpus too narrow | Excessive abstention or misleading benchmark comparison | Measure corpus coverage; separate gold/retrieved evidence diagnostics; expand permitted sources based on observed gaps |
| Benchmark or fact-check leakage | Inflated research scores | Grouped splits, dated evidence corpus, verdict-text exclusion for verification evaluation, separate prior-check task |
| Confusing relevance, stance, entailment, and truth | Incorrect assessments | Separate contracts, original label preservation, task-specific annotation/evaluation |
| Invalid or semantically weak citations | Misleading explanations | Exact reference/version checks plus measured semantic support and bounded redrafting |
| Version races or duplicate jobs | Stale results overwrite current findings | Input revisions, idempotency, outbox, checkpoints, concurrency checks, preserved reviewer state |
| Private content persists in derived stores | Incomplete deletion or scope exposure | Lineage across indexes/chat/reports/checkpoints/traces; deletion and restore checks |
| Convenience samples look representative | Audience results overclaim public opinion | Explicit counts/coverage, target/context filtering, sample-only language, no unsupported causal inference |
| Annotation workload underestimated | Research delayed or unreliable | Pilot rubrics, pooled judgments, overlap/adjudication, per-slice counts and a realistic workload estimate |
| Provider portability overstated | Hosting migration changes behavior | Capability adapters, reindexing when required, artifact manifests, hosted quality/resource checks |
| Deployment rollback overlooks schema/data | Recovery fails | Compatible migrations, coordinated database/file backups, restore and rollback exercise |
| Architecture keeps growing before delivery | More planning without usable progress | Freeze P1 contracts, implement the first workflow, revise later interfaces from measured needs |

No dataset/model/provider claim in this proposal replaces a current compatibility/access test. The audit identifies which risks are addressed at design level and which still require empirical evidence.

## 15. References and Merge Record

### 15.1 Project sources reviewed

1. [Project plan](../product/project-plan.md): nine capabilities, workflows, source boundaries, research candidates, evaluation, and status.
2. [Master build checklist](README.md): ten detailed implementation stages and shared requirements.
3. [System architecture](../architecture/system-architecture.md): shared runtime, workflows, provenance, interfaces, and traceability.
4. Historical merge inputs: `System_Architecture.pdf`, `Architecture_Plan_Sections_7-15.pdf`, the earlier project README/stages, and the earlier paper/source-access reviews. These inputs informed version 1.0; their files are not required by this standalone plan.

Literature files and collected papers are maintained separately by the project owner. The research method and evaluation protocol needed for implementation remain documented here.

### 15.2 Technical and research references for implementation checks

- [BGE-M3 model card](https://huggingface.co/BAAI/bge-m3) and [multilingual-E5 model card](https://huggingface.co/intfloat/multilingual-e5-large).
- [pgvector documentation](https://github.com/pgvector/pgvector) for actual vector/index capabilities.
- [LangGraph documentation](https://docs.langchain.com/oss/python/langgraph/overview).
- [MLflow documentation](https://mlflow.org/docs/latest/) and [DVC documentation](https://dvc.org/doc).
- [AraStance paper](https://aclanthology.org/2021.nlp4if-1.9/) and [dataset repository](https://github.com/Tariq60/arastance).
- [AVeriTeC paper](https://arxiv.org/abs/2305.13117) and [dataset/baseline repository](https://github.com/MichSchli/AVeriTeC).
- [MAWQIF paper](https://aclanthology.org/2022.wanlp-1.16/) and [StanceEval 2026 overview](https://aclanthology.org/2026.arabicnlp-sharedtasks.65/).
- [Cardiff multilingual sentiment model](https://huggingface.co/cardiffnlp/twitter-xlm-roberta-base-sentiment) and [CAMeLBERT sentiment model](https://huggingface.co/CAMeL-Lab/bert-base-arabic-camelbert-da-sentiment).

External links are implementation references, not evidence of a fresh authenticated access test or a verified installed dependency set.

### 15.3 What the merge changes

| Source contribution | Treatment |
|---|---|
| Current nine-capability scope and independent branches | Retained as the product boundary |
| System PDF's modular monolith/API/worker/shared evaluation code | Retained and expanded with revision/job/interface contracts |
| System PDF's missing audience feature | Added throughout architecture, data, API roadmap, phases, and evaluation |
| Extended PDF's operational and experimental discipline | Retained with staged tooling and development/final-test separation |
| Extended PDF's 17-feature scope and survey import | Kept as separately scoped future work rather than main-build prerequisites |
| X-first paid/streaming collection | Replaced with bounded, source-neutral, free-first feasibility selection |
| Figma/Cloudflare and assistant connector assumptions | Converted to candidates and capability checks |
| “Everything fits 8 GB” and “hosting is only configuration” | Replaced with explicit resource and adapter/deployment validation |
| Inconsistent phases, feature counts, suite IDs, and references | Replaced with one documented numbering and traceability scheme |
| Missing source/claim revisions and lifecycle details | Added from the implementation checklists |

The next deliverable is a demonstrated P1 foundation/intake flow. This document set is the proposed design for reaching it, followed by measured expansion to the full project. Use lowercase kebab-case for documentation filenames, `README.md` for folder entry points, and numbered names for the ten stage checklists.
