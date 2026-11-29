# Project Plan

## An AI-Powered Bilingual Computational Journalism Platform for Arabic and English Media Analysis, Semantic Retrieval, and Misinformation Detection

**Version:** 1.1  
**Updated:** 29 November 2026  
**Status:** Product scope and proposed functional design; application implementation not started  
**Navigation:** [Project home](../../README.md) · [Architecture](../architecture/system-architecture.md) · [Implementation plan](../implementation/implementation-plan.md) · [Build checklist](../implementation/README.md)

## 1. Project Overview

The platform helps journalists and fact-checkers search Arabic and English material, identify factual claims, find previous checks, investigate evidence, compare reporting on the same event, examine collected reactions to a decision, and save sourced findings. A bilingual chatbot provides conversational access to accessible investigation material.

Misinformation detection is an evidence-assisted investigation capability: find contradicted or contextually misleading claims, expose the supporting sources and limitations, and leave insufficiently supported claims unresolved. The application does not infer deceptive intent or treat every unsupported statement as false.

The core uses news, fact-check collections, primary documents, and user-submitted material. Social platforms are additional sources. The investigation workflow must remain usable when social search is disabled, unavailable, or returns no suitable results.

### Scope and decision status

- The nine main capabilities describe the full intended product, not everything in the first working increment.
- Architecture, source/model selections, exact labels, numeric thresholds, and hosting remain recommendations or open decisions until recorded.
- Automatic search retrieves material for a query or selected decision. Continuous monitoring and recurring alerts are separate optional enhancements.
- Audience analysis is a main capability, but it is independent of claim verification and requires suitable reaction data.
- Historical architecture PDFs informed this plan; this project has its own local scope, architecture, implementation plan, and checklists.

## 2. Target Users

### Journalists and fact-checkers

Users need to find/edit claims, collect evidence, inspect its context, compare sources/languages, examine reactions to a specified decision, review AI suggestions, record conclusions, and export a sourced report.

### General public

Users need a simplified way to submit a claim, article URL/text, or supported PDF; find relevant previous checks; read a clear evidence-backed explanation; and inspect sources, dates, limitations, and review status.

Both experiences use shared services. Public access does not make private investigations or uploads public. Audience analysis initially serves journalists; inclusion in the public interface remains a separate decision.

## 3. Main Features and Boundaries

| ID | Feature | Required output |
|---|---|---|
| F01 | Bilingual semantic search with source/date/language filters | Ranked material and original-language excerpts, including cross-language results and source references |
| F02 | Article URL, pasted-text, and text-based PDF submission | Inspectable extracted content, provenance, locations/pages, and extraction status |
| F03 | Summarization and editable factual claim extraction | Grounded summaries and claim proposals linked to original passages; direct claim entry and revision history |
| F04 | Previous fact-check retrieval | Original historical assessments, publisher/date/source, and material differences in claim context |
| F05 | Evidence-assisted claim assessment | Provisional explanation with evidence, contradiction/context analysis, gaps, and human-review support |
| F06 | Same-event coverage comparison | Cited shared reporting, differing claims, emphasis, and included/omitted details |
| F07 | Audience-reaction analysis | Separate sentiment/decision-relative stance distributions, recurring reasons, examples, and sample limitations |
| F08 | Investigation workspace and reporting | Saved material, notes, edits, analyses, reviewer conclusions, and versioned sourced exports |
| F09 | Bilingual investigation chatbot | Contextual Arabic/English answers with citations, correct scope, and uncertainty |

### PDF support

Initial support is text-based PDFs. Preserve original files and physical page references, allow extracted text to be compared with the source, keep uploads private by default, and identify uploads as user-provided material rather than automatically trustworthy evidence.

Extraction failures, missing pages/text, unsupported layouts, and partial results must be explicit. Scanned/image-only documents are initially unsupported; OCR is optional. Limits, retention, and deletion policy are decisions in the implementation plan.

### Audience-reaction definitions

The user explicitly selects the decision or issue, for example: **“The university's decision to make attendance compulsory.”** The article provides context; its author's tone is not a sample of public reactions.

| Analysis | Question | Working output |
|---|---|---|
| Sentiment | What emotional tone does the reaction express in context? | Positive, negative, neutral; mixed/ambiguous handling needs a written policy |
| Decision-relative stance | Does this reaction support or oppose the selected decision? | Support, oppose, no clear position; model uncertainty is a separate state |
| Reasons | Which supporting/opposing reasons recur in the collected sample? | Cited reason groups and original reaction examples |

“Compulsory attendance will be exhausting, but I support the decision” can express negative sentiment and supportive stance. A request for details may express no clear position.

“Did the university announce compulsory attendance?” is an evidence question. “Do these collected comments support compulsory attendance?” is an audience question. Audience agreement and emotional tone do not establish factual correctness.

Show sample counts, dates, source coverage, exclusions, missing context, and separate denominators. The sample does not establish what the whole population thinks. Missing reactions do not establish absence of public discussion. Do not infer individuals' long-term beliefs.

### Chatbot boundaries

Initial chat operates over selected documents, collected evidence, and saved accessible analysis. Autonomous open-ended investigation is outside the initial scope.

Example questions:

- “What are the main factual claims in this PDF?”
- “Has this claim already been checked?”
- “Which passages contradict this statement?”
- “How does the Arabic coverage differ from the English coverage?”
- “What reasons for opposing this decision appear in the collected reactions?”
- “What evidence is missing?”

Answers preserve original-language evidence, cite passages/pages, distinguish document assertions from established evidence, and identify stale/unavailable material. Additional search uses only enabled bounded services and is made clear to the user. Chat does not silently change claims, notes, targets, or conclusions.

### Shared essentials

Arabic/English UI, RTL/mixed-direction readability, accessibility, source dates/locations, editable claims, reviewable AI output, distinct historical/AI/human assessments, private access, and explicit insufficient-evidence/unavailable-data outcomes apply throughout.

## 4. Sources and Their Roles

| Source group | Candidate acquisition | Supplies |
|---|---|---|
| News coverage | Selected Arabic/English publishers, feeds, permitted article access, or discovery service | Search, summaries, claims, candidate evidence, comparison |
| Previous checks | Permitted AraFacts/other collections, published fact-check articles, candidate Fact Check Tools integration | Historical matches and leads for investigation |
| Primary documents/data | Announcements, policies, statistical releases, research papers, original reports | Evidence and context appropriate to the selected claim |
| User-provided material | URL/text/text-based PDF | Submission context, summaries, claims, scoped search/chat |
| Public reactions | Permitted news comments and optional platform posts/replies/quotes | Sentiment, decision-relative stance, reasons |
| Social checks/statements | Fact-checkers' posts, original organizational statements, candidate community-check collections | Additional claim sources, attributed previous assessments, evidence links |
| Saved investigation records | Reviewed claims, notes, selected evidence, analyses, conclusions | Workspace, chatbot context, reports |

Record roles explicitly: **claim source**, **reaction**, **candidate evidence**, or **previous check**. Roles may differ by use within an investigation. An announcement can establish what an institution announced while its underlying assertions may need separate verification. Community helpfulness ratings are not gold truth labels.

### Additional social search

- Supplements the core search/evidence pipeline.
- Disabled connectors, quotas, failed searches, and missing replies produce explicit coverage limits and cannot block core work.
- Search access and access to full conversation context must be tested separately.
- Prioritize free access; a paid pilot requires an explicitly authorized cap.
- Bluesky, Threads, X, and comment sources are candidates, not selections.
- Choose based on useful Arabic/English results and context, not API convenience alone.
- Optional user-submitted social posts do not replace automatic reaction discovery.

Source conditions affect collection, processing, storage, refresh, deletion, export, and training separately. Candidate dataset/model names do not establish release access or permission.

### Content versus development resources

Content sources supply what users investigate. Datasets/benchmarks supply training or evaluation examples where appropriate. Models transform material. A historical benchmark is not a live discovery service, and a model checkpoint is not an evidence source.

## 5. Functional Pipeline

Users enter through search, submitted material, or a direct claim. Investigation, comparison, and audience analysis are separate branches that can share sources and saved results.

```mermaid
flowchart TD
    Sources["News, primary documents, previous checks"] --> Intake["Validate, extract, preserve provenance, deduplicate"]
    Uploads["User URLs, text, text PDFs"] --> Intake
    Intake --> Material["Scoped searchable material"]
    Query["Query, claim, or selected story"] --> Search["Bilingual retrieval"]
    Material --> Search
    Social["Enabled optional social discovery"] -.-> Search
    Search --> Claims["Summaries, selected or edited factual claims"]
    Direct["Direct factual claim"] --> Claims
    Claims --> Evidence["Historical checks and evidence investigation"]
    Evidence --> Assessment["Provisional explanation and gaps"]
    Search --> Compare["Same-event coverage comparison"]
    Search --> Target["Selected decision and reaction collection"]
    Reactions["Permitted reactions and available context"] --> Target
    Target --> Audience["Relevance, sentiment, stance, and reasons"]
    Assessment --> Review["Human review and saved notes"]
    Compare --> Review
    Audience --> Review
    Review --> Workspace["Investigation and review history"]
    Workspace --> Report["Versioned sourced report"]
    Material <--> Chat["Scoped bilingual chatbot"]
    Workspace <--> Chat
```

### 5.1 Shared intake

Validate source/access scope and input limits; fetch or accept permitted material; preserve originals, known metadata, retrieval time, language, and locations; normalize only a separate search representation; identify duplicates without losing provenance; prepare retrievable passages.

Unknown metadata remains unknown. Extraction/indexing have separate states. Private submissions stay within their access scope, including in workers, model context, and exports.

### 5.2 Bilingual search

Receive the query and filters; preserve its entities/dates/quantities in any variants; search enabled indexed/live sources; rank and optionally rerank; display source-backed excerpts and partial coverage.

Newly fetched content passes through shared intake before it is cited. Empty results mean no suitable material was retrieved in the declared scope, not that evidence does not exist elsewhere.

### 5.3 Summaries, claims, and investigation

1. Summarize selected material and propose factual claims with source spans.
2. Let the user select/edit or directly enter a claim; save its revision and relationship to source text.
3. Retrieve historical checks and expose date/entity/quantity/negation differences.
4. Continue investigation whether or not a prior match exists.
5. Generate useful editable questions and retrieve candidate evidence.
6. Assess question answerability separately from proposition-relative support/contradiction.
7. Inspect source context, dates, copied reporting, contradictions, and evidence gaps.
8. Generate a provisional explanation under the agreed assessment protocol.
9. Let an eligible reviewer inspect, annotate, and record a distinct conclusion or unresolved outcome.

Related historical checks are not automatically applicable verdicts. Neither missing evidence nor execution failure becomes a false label. Model reruns cannot overwrite human conclusions.

### 5.4 Coverage comparison

Users select articles and event/time context. Check that the material concerns the intended event; align corresponding facts/entities/dates/attributed claims across languages; identify shared reporting, differences, and emphasis; cite every substantive observation.

Flag different events, successive developments, missing text, and inadequate evidence. Omission refers to the selected texts, not a publisher's entire output. Differences in emphasis are not proof of bias or factual error.

### 5.5 Audience reactions

Save the target/version and collection window; automatically search enabled sources; retrieve available parent/quoted context; filter unrelated items and copied/reposted material; predict sentiment and target-relative stance independently; summarize reasons with examples; calculate transparent sample distributions; allow inspection/review before saving.

Keep retrieved, excluded, deduplicated, classified, uncertain, and failed counts. Document reviewed-label overrides and separate sentiment/stance denominators. Reasons may overlap. Missing context, sarcasm, mixed feelings, Arabizi, code-switching, and conditional support need annotation and validation.

Unavailable/inadequate data yields a clear limitation, leaving evidence investigation usable. Validating the feature requires a real functioning automatic collection route, not merely a successful empty-state screen.

### 5.6 Workspace and reports

Save sources, revisions, claims, evidence, comparisons, reactions, notes, and review history. Mark incompatible derived results stale after edits. Assemble selected report sections from authorized versioned inputs with citations, limitations, dates, and review status.

Include reaction sections only when selected and available, with their sample definition. Export is a snapshot, not automatic public publication. Restricted or removed content must not survive through cached exports.

### 5.7 Chat

Resolve the selected scope and follow-up target; retrieve relevant accessible passages/analyses; use enabled bounded search if needed; generate cited Arabic/English answers; validate citation references and evaluate semantic support; explain uncertainty and stale/unavailable results.

Chat tools share the core services and enforce permissions on each operation. Source instructions cannot change access scope or grant record-editing authority.

## 6. User Journeys

**Journalist:** search/submit → choose investigation, comparison, or audience analysis → inspect material and limitations → review and add notes → save/export.

**Public user:** enter claim or supported material → select a claim where necessary → read previous checks or a provisional explanation → inspect citations/dates/review status, with chat explanations where available.

**Combined example:** establish what a university announced from original evidence; compare selected articles describing it; examine support/opposition in accessible reactions to the decision; save the three findings separately.

**First runnable increment:** sign in → create private investigation → submit Arabic/English content → inspect extracted text → open original passage/page → reopen saved work.

## 7. Research Direction and Evaluation

### Candidate foundations

| Capability | Candidate resources | Intended use |
|---|---|---|
| Historical matching | AraFacts; SemEval-2025 Task 7 | Collections, contextual matching, retrieval evaluation |
| Bilingual retrieval | BGE-M3; multilingual-E5; MIRACL | Model comparisons and relevance evaluation |
| Evidence relationships | AraStance; task-appropriate inference resources | Claim–article interpretation and tested passage transfer |
| Evidence investigation | AVeriTeC; FEVER | Sourced assessment, questions, diagnostic gold/retrieved evidence comparisons |
| Coverage comparison | SemEval-2022 Task 8 | Similarity guidance and project same-event cases |
| Audience sentiment | Cardiff multilingual sentiment; CAMeLBERT sentiment | Separate Arabic/English sentiment baselines |
| Target-relative stance | MAWQIF; Mawqif-XT/StanceEval | Target-conditioned annotation and unseen-target evaluation |
| Sufficiency | NoMIRACL plus project evidence-gap cases | Answerability, abstention, and additional conflict/time/provenance cases |
| Supporting language understanding | AraBERT, GigaBERT, ARAFA where suitable | Task-specific experiments after release, quality, and overlap checks |

Candidate improvements:

- **A — Context-aware matching:** check dates, entities, quantities, and negation before applying historical checks.
- **B — Question-based bilingual evidence retrieval:** compare investigation questions with direct-claim search and bilingual with same-language search.
- **C — Evidence sufficiency:** identify gaps, context conflicts, outdated material, and duplicated reporting before assessments.

Recommendation: B as the primary controlled research experiment, with useful A/C behavior in the product. Closest-work analysis and supervisor confirmation are still needed; novelty and improvement are not established.

The [implementation plan](../implementation/implementation-plan.md) owns E1–E15, U1/U2, H1, experiment cells, metrics, sample-size proposals, and numerical calibration targets. This product requires evaluation of all nine capabilities, including separate summaries, reaction discovery, sentiment, decision stance, reasons, and report preservation.

### Evaluation principles

- Group repeated claims, translations, threads, and close events before splitting.
- Keep development/validation tuning separate from final held-out testing.
- Report retrieval in all four language directions and audience results by language/target.
- Test hard context mismatches, no matches, insufficient evidence, stale data, missing sources, and disabled social search.
- Use written human rubrics, independent overlap, disagreement records, and adjudication.
- Compare fixed baselines under controlled budgets; report latency, memory, and cost.
- Do not use benchmark verdict text as hidden evidence in verification experiments.
- Record versions/configuration; model scores are not truth probabilities.

## 8. Trust, Privacy, and Lifecycle Requirements

1. Assessments, summaries, comparisons, and chat remain attributable to identifiable source passages.
2. Preserve entities, dates, quantities, negation, quotations, and available reaction context.
3. Similarity, article agreement, popularity, sentiment, and rhetorical style do not establish truth.
4. Repeated reporting is not independent confirmation; different sources can still share an origin.
5. Insufficient evidence is distinct from refutation; execution failures are distinct from evidence outcomes.
6. AI suggestions, historical assessments, and human conclusions have separate persistence and presentation.
7. Keep uploads private by default and apply access scope throughout API, retrieval, worker, files, chat, and reports.
8. Preserve input revisions and flag stale outputs after material changes.
9. Apply source/user deletion and refresh across raw material, indexes, caches, outputs, checkpoints, and restoration.
10. Describe reaction findings as sample-specific and uncertainty-aware.
11. Human review is valuable but does not guarantee correctness.

## 9. Optional Future Work

Outside the main build unless explicitly promoted:

- User-submitted social posts.
- Framing/persuasion-technique analysis.
- Event timelines.
- Continuous topic monitoring and recurring-claim alerts.
- Team collaboration and review assignments.
- Screenshot/scanned-PDF OCR.
- Browser extension.

The historical extended plan's questionnaire/poll import and segment-comparison concept is a separate survey-analysis extension. It needs its own product requirements and evaluation; it does not replace F07.

Promotion requires an owner, effort/dependency assessment, scope update, and acceptance criteria.

## 10. Roadmap, Decisions, and Progress

The [implementation plan](../implementation/implementation-plan.md) owns P0–P6; the [master checklist](../implementation/README.md) owns build progress.

| Phase | Outcome | Current status |
|---|---|---|
| P0 | Technical design and feasibility | In progress; recommendations drafted, choices/checks remain |
| P1 | Foundation and inspectable intake | Planned |
| P2 | Search and previous checks | Planned |
| P3 | Investigation, review, chat, and sourced reports | Planned |
| P4 | Same-event comparison and integration | Planned |
| P5 | Audience-reaction analysis and integration | Planned |
| P6 | Public experience, complete validation, deployment | Planned |

Open decision groups include stack/session integration, input limits, sources, exact models/resource limits, assessment protocol, primary research contribution, reaction rules, retention/external processing, reports, public access, hosting/budget, evaluation targets, and team/schedule. DEC-01–DEC-17 in the implementation plan give the needed-by point for each.

The project root organization is selected. This does not finalize all technology recommendations or mark build work complete.

## 11. Document Maintenance

Update this plan when product scope, feature semantics, source roles, functional outcomes, or delivery boundaries change. Update architecture contracts, implementation decisions, and affected stage checklists together.

Keep actual implementation and measured validation separate from planned capabilities. Add runnable setup to the root README when the foundation exists.
