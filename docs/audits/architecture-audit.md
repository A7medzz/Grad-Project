# Architecture and Project Audit

## An AI-Powered Bilingual Computational Journalism Platform for Arabic and English Media Analysis, Semantic Retrieval, and Misinformation Detection

**Audit date:** 29 November 2026  
**Reviewed proposal version:** 1.1 (standalone-root organization of the 1.0 merged design)  
**Audit type:** Document, architecture, scope, traceability, and research-method review  
**Reviewed outputs:** [System Architecture](../architecture/system-architecture.md), [Implementation Plan](../implementation/implementation-plan.md), and [Project Plan](../product/project-plan.md)

## 1. Executive Finding

**The merged design is a coherent direction for this project and a stronger basis for implementation than either original PDF alone.** It covers the current nine main capabilities, connects them to the ten existing build stages, and supplies a common architecture, delivery sequence, and evaluation scheme.

**The project is progressing in design clarity, not yet in demonstrated software capability.** The repository's current product status remains planning/implementation not started. This work created architecture and audit documents; it did not implement the application, benchmark models, validate source access, or demonstrate deployment.

Recommended next step: finish the narrow P0 decisions/contracts needed by the first flow, then implement **P1: private investigation creation and inspectable Arabic/English content intake**. Continue source/model feasibility work alongside it. Further expansion of the architecture is less valuable now than a tested first workflow.

### Overall assessment

| Area | Finding |
|---|---|
| Alignment with the exact project title | Good at design level; every title component maps to concrete functionality and evaluation |
| Coverage of current main features | All nine accounted for in architecture, delivery phases, and evaluation |
| Agreement between the two updated documents | Common numbering, feature IDs, phase dependencies, decision status, and evaluation definitions |
| Suitability of architecture | Modular monolith and shared services are a reasonable fit for the planned application |
| Implementation readiness | Enough direction to finalize P0; concrete API schemas, selected identity integration, limits, and dependency validation still needed |
| Research design | More defensible after separating B's two factors and defining leakage/split controls; novelty and improvement remain unproven |
| Technical feasibility | Plausible but conditional on actual model/resource, source, and integration tests |
| Schedule and full-scope feasibility | Cannot assess reliably without team ownership, available hours, deadline, and measured work |
| Product/model validation | Not performed; no claim of achieved accuracy, latency, usability, or production readiness |

## 2. Audit Basis and Method

### Sources compared

- [Project plan](../product/project-plan.md), including the nine main features, audience target, source boundaries, research candidates, and implementation status.
- [Master implementation checklist](../implementation/README.md) and all ten local stage documents.
- [System architecture](../architecture/system-architecture.md) and [implementation plan](../implementation/implementation-plan.md), reread after drafting and updated for this project root.
- Historical version 1.0 inputs: the original `System_Architecture.pdf`, `Architecture_Plan_Sections_7-15.pdf`, earlier README/stages, and paper/source-access reviews. Their task distinctions informed the review; they are not filesystem dependencies of this project.
- [Project entry point](../../README.md) and [documentation map](../README.md), added for the standalone-root organization.

### Checks performed

1. Compared the feature inventory and workflow semantics with the current product plan.
2. Traced main features to modules, data entities, phases, and evaluation suites.
3. Checked first-flow job, version, citation, permission, and lifecycle contracts.
4. Reviewed model/task compatibility and assumptions about local/hosted execution.
5. Reviewed research controls, annotation workload, metric denominators, and held-out evaluation.
6. Inspected phase dependencies, including chat/report integration for independent analysis branches.
7. Corrected document issues identified during the review.
8. Checked Markdown structure, local link targets, numbered sections, and identifier registries using a local script.

This is an author self-review supported by source comparison and structural checks. It is not an independent external audit, a runnable-system assessment, or fresh verification of every external provider/model release. Mermaid diagrams are included as source; renderer-level visual testing is outside the checks reported here.

## 3. What Was Combined and Improved

| Input | Material retained | Material corrected or re-scoped |
|---|---|---|
| Current README/stages | Main scope, independent workflows, source roles, target-relative reactions, lifecycle/access requirements, concrete build progression | Added technical recommendations and feature-to-phase/evaluation traceability |
| System PDF | Modular monolith, API/worker, shared evaluation code, checkpointed investigation, human review, provenance separation | Added missing F07; expanded versioning and runtime contracts; corrected task/verification assumptions |
| Extended PDF | Technology candidates, MLOps practices, phased demonstrations, responsibility and risk planning | Replaced 17-feature main scope, X-first dependency, questionnaire-centered audience design, late research emphasis, and overstated portability |

The updated architecture supplies sections 1–6; the updated plan supplies sections 7–15. The latter now has a migration table explaining how old optional-feature suite IDs became main-feature suites.

The first deliverable is a working intake foundation, followed by a complete investigation release and then the remaining main branches. The full product still includes audience reactions and comparison.

## 4. Project-Title and Feature Alignment

### 4.1 Title coverage

| Project requirement | Evidence in the merged design | Remaining demonstration |
|---|---|---|
| AI-powered | Generation/classification/ranking interfaces and task-specific evaluations | Real-model baselines and meaningful comparisons |
| Arabic and English | Original text, RTL/mixed-direction UI, four retrieval directions, language-specific reaction analysis | Real Arabic/English extraction, retrieval, answers, reports, and usability results |
| Computational journalism | Investigation workspace, source/context inspection, reviewer records, reports | Journalist workflow with persistent evidence and understandable limitations |
| Media analysis | Cited same-event comparison and sentiment/stance/reasons over reactions | E7 and E11–E14 on representative material |
| Semantic retrieval | Lexical/dense baselines, multilingual candidates, fusion/reranking evaluation | E1/E2 with actual corpus/index configuration |
| Misinformation detection | Context-aware historical matching, evidence interpretation, provisional assessments, sufficiency, human review | E2/E4/E5/E6 showing appropriate conclusions and abstention |

The title does not require claiming automatic universal truth detection. The proposed evidence-assisted approach is academically and technically defensible if its results are measured. Unsupported claims remain unresolved; they are not automatically misinformation.

### 4.2 Main capability coverage

| Capability | Architecture location | Delivery / evaluation | Audit result |
|---|---|---|---|
| F01 Search | 3.1, 2.4 | P2 / E1 | Covered |
| F02 Submission | 3.1, 4.1, 5.1 | P1 / E8 | Covered |
| F03 Summaries/claims | 3.2, 4.2 | P3 / E3, E10 | Covered; summaries now have a separate evaluation |
| F04 Previous checks | 3.2, 4.2 | P2 / E2 | Covered; contextual applicability differs from retrieval rank |
| F05 Assessment | 3.2–3.3 | P3 / E4–E6 | Covered; protocol still requires final examples/rules |
| F06 Comparison | 3.4 | P4 / E7 | Covered as an independent branch |
| F07 Audience reactions | 3.5, 4.2 | P5 / E11–E14 | Covered; real automatic source remains a feasibility dependency |
| F08 Workspace/reports | 3.6, 4, 5 | P1/P3 with later integration / E15, U1 | Covered; versions and human conclusions persist separately |
| F09 Chat | 3.6 | P3 with later integration / E9 | Covered; tools share scope and services |

The ten existing stage checklists are mapped in architecture section 6.2. The simplified public experience is explicitly delivered in P6 rather than being mistaken for public visibility of private investigations.

## 5. Material Findings Addressed in the Documents

“Addressed” below means corrected in the proposed design. It does not mean implemented or runtime-tested.

| ID | Importance | Original issue | Resolution and location |
|---|---|---|---|
| A01 | High | One PDF covered eight main features; the other expanded to seventeen | Common F01–F09 inventory, architecture 1.2; optional roadmap 1.3 |
| A02 | High | Audience reactions were omitted or replaced by survey/poll impact analysis | Explicit decision-targeted collection, separate sentiment/stance, and reasons, architecture 3.5 |
| A03 | High | X-first paid/streaming collection could become a core dependency | Source-neutral contracts and bounded free-first pilot, plan 7.4/11 |
| A04 | High | Question–passage pairs were described as directly supported/refuted | Separate answerability, proposition-relative evidence, and audience stance, architecture 3.2 |
| A05 | High | Citation/NLI verification could be interpreted as guaranteed factual support | Deterministic integrity separated from fallible semantic checks, architecture 3.3; precision plus coverage, plan 9.2 |
| A06 | High | Citation/provenance model did not fully bind results to input revisions | Document/claim/target versions, analysis lineage, stale outcomes, snapshots, architecture 4 |
| A07 | High | “Everything runs on 8 GB” did not account for competing models | Resource measurement, shared model-heavy admission slot, bounded context/candidates, architecture 2.3/5.3 and plan 7.3 |
| A08 | High | Frozen final tests could become repeated promotion/tuning gates | Development/validation promotion and untouched final evaluation, plan 8.2 |
| A09 | High | B combined decomposition and language expansion without isolating effects | Four-cell comparison, query/candidate budgets and controls, plan 9.3 |
| A10 | High | Benchmark answers could leak through historical checks or evidence corpora | Dated allowed corpus, verdict-text controls, isolated prior-check-assisted setting, plan 9.4 |
| A11 | Medium | Processing failures could look like insufficient evidence | Execution status distinct from domain outcome; preserved partial-source failures, architecture 2.3 |
| A12 | Medium | Queue/API recovery, user pauses, and SSE replay were underspecified | Persistent jobs/events, outbox, idempotency, bounded retries, checkpointed resume, architecture 2.3 |
| A13 | Medium | Model hosting was presented as universally configuration-only | Capability-specific adapters, reindexing conditions, hosted comparison, architecture 2.4 and plan 8.4 |
| A14 | Medium | Reaction summaries, collection quality, and report preservation lacked complete evaluation | E10–E15 cover summaries, reaction pipeline, and persistence/report behavior, plan 9.1 |
| A15 | Medium | AraStance, NoMIRACL, AVeriTeC, and similarity benchmarks risked task conflation | Explicit original-task and mapping cautions, plan 9.4 |
| A16 | Medium | Optional branches appeared independent even though integration needs chat/report interfaces | Conditional integration dependencies shown, plan 11.1 |
| A17 | Medium | A 30-day retention policy, new repository, and assistant connectors were treated as settled | Decision register, existing repository layout, capability-dependent AI assistance, plan 10/12/13 |
| A18 | Medium | Returning an empty reaction result could be counted as full feature success | Distinguish graceful failure from a validated real collection route, architecture 3.5 and plan 11.2 |
| A19 | Medium | The proposal depended on a parent README and stage files outside its intended project root | Version 1.1 supplies a local project plan, master checklist, all ten stages, navigation, and root-contained links |

## 6. Remaining Findings and Required Evidence

These are open design/feasibility dependencies. They are not reasons to postpone every part of the foundation.

| ID | Priority | Remaining gap | Required next action / evidence | Needed by |
|---|---|---|---|---|
| O01 | High | Stack recommendations are not a tested dependency set | Confirm DEC-02, pin compatible runtimes/packages, run SP1 | P1 setup |
| O02 | High | Identity integration, concrete payloads, and schema details are unfinished | Choose session integration; write OpenAPI examples, initial relationships/migrations, input limits and concurrency cases | P1 feature implementation |
| O03 | High | Local model fit and Arabic quality unmeasured | SP2 report with actual hardware, model revisions, peak memory, cold/warm and queue latency, task examples | P2/P3 model selection |
| O04 | High | Initial real news/primary/fact-check corpus unselected | SP3 with working access, extraction, metadata, coverage, and applicable source conditions | P2 real-source demonstration |
| O05 | High | No validated automatic reaction source | SP4 with target-relevant Arabic/English samples and available context; record actual limitations | P5 validation; pilot begins early |
| O06 | High | Full schedule/effort feasibility unknown | Assign named owners, available hours, deadline, annotation capacity, and budget; estimate from pilots | Delivery commitment |
| O07 | High | Assessment and reaction annotation protocols not frozen | Label examples, disagreements/adjudication rules, sufficiency/conflict criteria, uncertainty and aggregate policy | P3/P5 evaluation |
| O08 | Medium | Quantitative targets and evaluation collections remain proposals | Pilot annotations, slice counts, fixed development baselines, final test freeze | Feature quality gates/final claims |
| O09 | Medium | Novelty is not established | Closest-work comparison and supervisor-confirmed primary research question | Main experimental investment |
| O10 | Medium | Retention/external processing/public-session choices open | Resolve DEC-11/DEC-13 with concrete lifecycle rules | Real user data / public release |
| O11 | Medium | Hosting, costs, restore, and migration behavior untested | SP5 topology, deployment manifest, backup/restore and rollback exercise | P6 hosted release |

The former O12 organization finding is closed by the owner's decision to treat `testing/` as the project root and the local documentation/checklist migration (A19). This selects the working location, not every recommended stack/model choice.

An unavailable reaction source is a significant full-product risk. An unavailable social source is not a reason for the core claim-investigation workflow to fail. Both facts must remain visible.

The annotation counts inherited from the PDFs are manageable pilot starting points, not proof that every language/class/target slice will be large enough. Estimate human labeling effort separately from coding effort.

## 7. Readiness and Progress Assessment

| Work | Current evidence | Honest status |
|---|---|---|
| Product scope and task distinctions | README and reconciled F01–F09 inventory | Defined at planning level |
| Architecture and delivery design | Coordinated product, architecture, implementation, and stage documents | Drafted and self-reviewed |
| P0 decisions, exact schemas/API examples/screens | Recommendations and initial contracts exist; selections/sketches remain | In progress / incomplete |
| Environment and model/source feasibility | SP1–SP5 procedures defined; no results produced in this task | Planned |
| Application code, database, worker, UI | No application implemented by this work; README says implementation not started | Not started |
| Model/feature quality | Metrics/protocols proposed, no measured results | Not validated |
| Full product usability/deployment | Journeys and checks defined | Not validated |

**Are we going well?** Yes in terms of scope consistency, architecture, and research clarity. There is not enough evidence to say the project is on schedule or that the full product will fit the available resources. The next progress signal should be a small running workflow and measured feasibility results.

Avoid treating the presence of a detailed document, a benchmark name, or a candidate target as proof that the capability works.

## 8. Recommended Next Actions

### Immediate: close only the first-flow design gaps

1. Confirm the recommended foundation stack and initial session integration.
2. Finalize P1 relationships, field types, request/response examples, input limits, and job/revision behavior.
3. Sketch the first Arabic/English screens using representative source content.
4. Run SP1 and prepare permitted Arabic/English text, URL, and PDF fixtures.
5. Begin the bounded core-source, model, and reaction-access checks without making later choices block investigation CRUD.

### Next: implement and demonstrate P1

Acceptance evidence should show:

- A fresh local environment starts and migrations apply.
- An authenticated user creates and reopens a private investigation.
- Arabic/English text and supported URLs/PDFs produce inspectable extracted content.
- A passage citation opens the correct original location/page.
- Partial extraction, unsupported files, source errors, retry, and cancellation have clear outcomes.
- A second user cannot obtain the first user's investigation, passages, file, or job data.
- Restart/retry does not duplicate committed outputs or lose persisted work.

Then proceed to P2 retrieval with a fixed small corpus and measured baselines. Use observed failures to guide model and feature work.

## 9. Audit Conclusion and Verification Record

**Recommendation:** Use this organized document set as the working project plan for review and P0 finalization. It resolves the major conflicts in the original documents and preserves the full current product direction.

The most valuable next milestone is a **working, version-aware, private bilingual intake flow**, followed by search and evidence investigation. Comparison and reactions remain main features with explicit dependencies and evaluation.

Document verification checks cover:

- Exact project title in the product, architecture, implementation, and audit documents.
- Contiguous architecture/delivery sections 1–15.
- Nine unique main-feature definitions and fifteen unique main evaluation suites.
- Seven defined phases P0–P6 and seventeen decision entries.
- Feature-phase-suite reference consistency and links to all ten stage checklists.
- Existing local Markdown reference destinations contained within the project root.
- Balanced fenced blocks and consistent Markdown table column counts.

**Historical version 1.0 structural-check result: PASS.** The original three-document check confirmed 30 resolving local links, all ten stage-checklist links, 31 consistently structured tables, six balanced fenced blocks, the exact title in all three files, sections 1–15 across the two proposals, nine features, fifteen suites, seven phases, seventeen decisions, and valid feature-to-phase/suite references. Those counts describe the earlier layout, not the reorganized project.

**Version 1.1 organization and fresh structural-check result: PASS.** The standalone project contains 17 Markdown files with conventional names. All 110 local links resolve inside the project root; all ten stages are linked from both the architecture and master checklist. Checks confirmed 42 consistently structured tables, eight balanced fenced blocks, the exact project title in the five primary documents, matching nine-feature product/architecture inventories, sections 1–15, fifteen suites, seven phases, seventeen decisions, and valid stage/feature/phase/suite/decision references. No research or papers directories were added, and no local documentation link depends on the parent project.

These checks assess documentation structure and traceability. They do not exercise application behavior, authenticate providers, run models, verify external-link availability, or render the diagrams. Remaining empirical work is listed in section 6 rather than reported as passed.
