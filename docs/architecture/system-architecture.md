# System Architecture

## An AI-Powered Bilingual Computational Journalism Platform for Arabic and English Media Analysis, Semantic Retrieval, and Misinformation Detection

**Version:** 1.1 — standalone project architecture proposal  
**Date:** 29 November 2026  
**Implementation status:** Planned; this document does not describe a running application.  
**Companion:** [Implementation Plan](../implementation/implementation-plan.md)  
**Review:** [Architecture and Project Audit](../audits/architecture-audit.md)

This document supplies sections 1–6 of a coordinated architecture and delivery proposal. The companion supplies sections 7–15. They merge the current product plan, the original system architecture, and the useful engineering practices in the extended architecture plan.

The [project plan](../product/project-plan.md) defines product scope. The [master build checklist](../implementation/README.md) and its ten stages track implementation work. The [project README](../../README.md) is the entry point. All project-relative paths refer to this standalone project root, currently named `testing/`.

This proposal adds concrete recommendations; a recommendation is not an already-approved decision or a completed checklist item. Historical PDFs informed the merge, but the plan is self-contained and does not require those files.

## 1. Purpose, Scope, and Delivery Boundaries

### 1.1 What the project title means in the application

| Title element | Concrete capability | Evidence needed to demonstrate it |
|---|---|---|
| AI-powered | Grounded summaries, claim extraction, relevance ranking, evidence interpretation, reaction classification, and contextual chat | Task-specific evaluations against fixed baselines and human annotations |
| Bilingual Arabic and English | Both interface languages, original-language processing, mixed-direction rendering, and cross-language retrieval | Arabic/English functional checks and separate AR→AR, EN→EN, AR→EN, EN→AR retrieval results |
| Computational journalism and media analysis | Source inspection, same-event comparison, collected audience-reaction analysis, reviewer records, and sourced reports | Complete journalist workflows with inspectable passages and review history |
| Semantic retrieval | Ranked passage/document search and contextual matching of previous checks | Relevance judgments, ranking metrics, recall, and latency |
| Misinformation detection | Evidence-assisted identification of contradicted or contextually misleading factual claims, with unsupported claims explicitly left unresolved | Claim-level assessment quality, evidence adequacy, false-match analysis, and appropriate abstention |

In this design, misinformation detection is an evidence-based investigation capability. A historical match, emotional reaction, publisher agreement, or model score does not by itself establish falsity. The application does not infer deceptive intent. Findings carry their evidence scope, dates, limitations, and AI/reviewer status.

### 1.2 Main feature inventory

The full main product contains **nine capabilities**. The first working increment is smaller, but the architecture accounts for all nine.

| ID | Main capability | Domain modules | Delivery phase | Evaluation |
|---|---|---|---|---|
| F01 | Bilingual semantic search | `ingestion`, `nlp`, `retrieval`, `connectors` | P2 | E1 |
| F02 | URL, text, and text-based PDF submission | `ingestion`, `sources` | P1 | E8 |
| F03 | Summarization and editable claim extraction | `claims`, `workspace` | P3 | E3, E10 |
| F04 | Previous fact-check retrieval | `factchecks`, `retrieval` | P2 | E2 |
| F05 | Evidence-assisted claim assessment | `evidence`, `assessment`, `workflow` | P3 | E4, E5, E6 |
| F06 | Same-event coverage comparison | `coverage` | P4 | E7 |
| F07 | Audience-reaction analysis | `audience`, `connectors` | P5 | E11, E12, E13, E14 |
| F08 | Investigation workspace and reporting | `workspace`, `reports` | Workspace P1; reports P3; branch integration P4–P5 | E15, U1 |
| F09 | Bilingual investigation chatbot | `chat`, shared domain services | P3; branch integration P4–P5 | E9 |

The simplified public experience reuses these services and is completed in P6. F07 initially serves journalists; its inclusion in the public interface is a separate product decision.

Phase and suite IDs are defined in the companion. The phase numbering replaces both PDFs' inconsistent schedules. E1–E9 preserve their main meanings; E10–E15 are deliberately redefined for current main-scope coverage.

### 1.3 Optional roadmap

Preserve the following as separately scoped future increments: user-submitted social posts, framing/persuasion analysis, event timelines, continuous topic monitoring and alerts, team collaboration, screenshot/scanned-PDF OCR, and a browser extension.

The extended PDF's questionnaire/poll import and study-segment comparison is an additional **proposed survey-analysis extension**, not a substitute for F07. It would need its own requirements, source records, comparable-question rules, and evaluation before promotion.

Initial submissions include text-based PDFs. Scanned or partly unreadable documents receive explicit extraction outcomes. Automatic social search is a supplemental source capability; continuous collection and alerting are separate optional features.

### 1.4 First working increment and core release

**First working increment, P1:**

> Sign in → create a private investigation → submit Arabic/English text, a permitted article URL, or a text-based PDF → follow processing → inspect extracted text → open the original passage/page → reopen the saved investigation.

**Core investigation release, P3:**

> Search/select material or enter a direct claim → inspect previous checks → collect evidence → inspect a provisional assessment or evidence gaps → record a reviewer conclusion → ask cited follow-ups → export a sourced report.

P4 and P5 add the remaining main analysis branches. Completing P3 alone does not complete the nine-capability product.

## 2. System Structure and Runtime Responsibilities

### 2.1 Modular monolith

Use one Python domain package with thin application entry points. The API, worker, and evaluation harness invoke the same domain services. A separate frontend consumes the API.

```mermaid
flowchart TD
    Users["Journalists, reviewers, and public users"] --> Web["React web app: Arabic, English, RTL"]
    Web --> API["FastAPI: sessions, authorization, JSON, SSE"]
    API --> Core["Shared core domain services"]
    API --> DB["PostgreSQL: records, jobs, events, checkpoints, vectors"]
    DB --> Dispatch["Committed job dispatch"]
    Dispatch --> Queue["Redis and arq"]
    Queue --> Worker["Background worker"]
    Worker --> Core
    Core --> DB
    Core --> Files["Private S3-compatible object storage"]
    Core --> Sources["Capability-based source connectors"]
    Core --> Models["Generation, embedding, reranking, classification adapters"]
    Eval["Evaluation harness"] --> Core
```

`core/` never imports from `apps/`. Domain services accept typed inputs, an authenticated access context, and replaceable infrastructure/model dependencies. Database and storage implementations live behind explicit interfaces; route handlers do not contain a second implementation of retrieval or assessment.

LangGraph coordinates the multi-step investigation, including checkpoints and human pauses. CRUD, file access, source parsing, and ordinary search remain direct service operations. A workflow framework is not required for every function.

### 2.2 Runtime boundaries

| Component | Owns | Contract |
|---|---|---|
| Web app | Forms, bilingual navigation, source inspection, review controls, result presentation | Renders backend state; does not make authorization or assessment decisions |
| API | Session identity, request validation, access checks, CRUD, job creation/status, result access, event streams | Fast requests return JSON; slow work returns a job reference |
| Worker | Extraction, indexing, generation, assessment, comparison, collection, report export | Rechecks access and input versions; persists outcomes before announcing completion |
| Domain services | Reusable feature behavior | Used by application entry points and evaluation under equivalent configurations |
| PostgreSQL | Authoritative application/job state, relationships, version references, event history, checkpoints | Queue messages and browser state are not the system of record |
| Object store | Original files, retained source artifacts, authorized exports | Opaque keys; access mediated by the application or short-lived scoped URLs |
| Model adapters | Capability-specific execution and resource accounting | Typed outputs, explicit model/configuration revisions, bounded execution |
| Source connectors | Discovery, fetch, optional context retrieval, refresh/removal checks | Advertised capabilities, source conditions, quotas, and explicit partial failures |

Private access is enforced before material reaches candidate results, rerankers, generation context, source viewers, chat tools, or report generation. Owner-specific object names alone are not authorization.

### 2.3 Job and workflow contracts

Recommended initial job states:

```text
queued → running → succeeded | failed | cancelled
running → waiting_for_user → queued
failed | cancelled → queued  (authorized retry, new attempt)
```

- Execution state and domain outcome are separate. A completed job can return `partial`, `insufficient_evidence`, or `unavailable_data` as an explicit result outcome. An inference timeout is a processing failure, not evidence that the claim itself is insufficiently supported. Preserve which connectors/stages failed when partial results are usable.
- `waiting_for_user` releases worker/GPU resources. It is a saved checkpoint, not an indefinitely running request.
- A retry creates a recorded attempt against the same job identity and idempotency scope. Completed side effects must not be duplicated.
- Job records include owner/investigation scope, operation, exact input revisions, configuration revision, idempotency key, attempts, progress, cancellation request, timestamps, and sanitized errors.
- Commit the job and an outbox entry together. A dispatcher retries enqueueing committed work; duplicate queue delivery must be harmless. This handles API/queue failure between database commit and enqueue.
- Persist progress events with monotonically increasing IDs. SSE reconnect resumes after the last received event; authorized status polling remains available.
- Human resume requires the correct user permission, run/checkpoint identity, and expected input revision. Concurrent claim edits invalidate incompatible resumes/results.
- Bound tool calls, query count, context length, execution time, and generation retries. Recommended initial verifier redraft budget: at most two attempts after the first draft, then an explicit unresolved outcome.
- Cancellation is cooperative: stop further work, avoid publishing late results as current, and clean up temporary artifacts. A cancelled run cannot overwrite reviewed work.
- The initial single model-heavy slot is shared by background jobs and interactive chat. API processes must not bypass it or independently load duplicate GPU models. All requests use the same admission/resource policy.

### 2.4 Source and model interfaces

Source adapters expose `capabilities`, `discover`, `fetch`, and, where supported, `fetch_context` and `refresh_status`. A result preserves source ID, canonical URL, published/retrieved times, original language, source role, access restrictions, context availability, and connector status. Unknown metadata remains unknown.

Use separate model interfaces:

| Interface | Required output |
|---|---|
| `generate_structured` | Validated typed result, model/prompt revision, usage, finish/error status |
| `embed_dense` | Vectors with dimensions, normalization policy, and model revision |
| `embed_sparse` | Token-ID weights, tokenizer/model revision, and pruning policy |
| `rerank` | Candidate IDs with comparable ranking scores and model revision |
| `classify_evidence` | Proposition-relative relationship and uncertainty metadata |
| `classify_reaction` | Separate sentiment and target-relative stance predictions |

OpenAI-compatible chat support does not imply compatible sparse embeddings, reranking, or classification. Hosting changes require adapter contract tests and quality checks; changing embedding models can require reindexing.

## 3. Functional Workflows

### 3.1 Intake, provenance, and bilingual search

1. Validate text, URL, or file and determine access scope.
2. Fetch permitted material or store the private upload; record source metadata and extraction status.
3. Preserve original text. Create search-normalized text separately, with mappings back to original locations.
4. Extract per-page PDF text and stable passage locations. Detect empty/partial extraction instead of reporting it as success.
5. Identify duplicates and source relationships without erasing provenance or merging private ownership scopes.
6. Index passages by document-version and model revision.
7. Search authorized material using lexical and multilingual dense retrieval; fuse rankings and optionally rerank.
8. Return ranked original-language excerpts with source/version references and connector coverage.

Arabic preprocessing must preserve meaning-bearing numbers, entities, quotations, and negation. Normalization cannot silently change the original text used for citations. Tune passage size/overlap on real Arabic and English material; approximately 300 tokens is an experiment setting, not a universal boundary.

Search supports all four query/document language directions. Query translations or variants retain entities, dates, and quantities. Date filters define behavior for unknown dates. Lexical Arabic tokenization must be evaluated explicitly.

News, primary documents, and historical checks serve different source roles. MIRACL and other benchmarks primarily support evaluation; they are not automatically the live journalism corpus. Source pilots choose actual initial collections.

### 3.2 Claim investigation

```mermaid
flowchart TD
    Content["Selected text, URL, or PDF"] --> Extract["Cited summary and claim proposals"]
    Direct["Direct factual claim"] --> Select["Select or edit claim revision"]
    Extract --> Select
    Select --> Slots["Context slots: entities, dates, quantities, negation"]
    Slots --> Prior["Prior-check search with contextual differences"]
    Prior --> Questions["Investigation questions or direct-claim baseline"]
    Questions --> Retrieve["Scoped bilingual evidence retrieval"]
    Retrieve --> Interpret["Answer relevance and proposition-relative evidence"]
    Interpret --> Sufficiency["Coverage, provenance, context, conflict, gaps"]
    Sufficiency --> Draft["Provisional assessment or explicit unresolved result"]
    Draft --> Verify["Citation integrity and semantic-support checks"]
    Verify --> Review["Human inspection and separate conclusion"]
    Review --> Save["Workspace, chat context, and report"]
```

Direct claims bypass content extraction. Finding a previous check is never a prerequisite for further evidence retrieval.

**Context-aware matching (A):** compare dates, units/quantities, entities, negation, and modality. Normalize equivalent expressions before declaring a mismatch. Missing slots are unknown, not automatically inconsistent. Distinguish likely same claim, related but materially different, and no suitable match; show contextual differences rather than copying the historical verdict.

**Question-based retrieval (B):** generate a bounded set of editable investigation questions, preserving the selected claim's scope. Search Arabic and English where enabled. Keep the direct-claim baseline available for experiments.

Three interpretation tasks remain distinct:

| Task | Input | Output |
|---|---|---|
| Question relevance/answerability | Question + passage/context | Whether and how the passage answers the question |
| Evidence relationship | Factual claim or explicit subclaim + passage/context | Supports, contradicts, or does not establish the proposition, with uncertainty |
| Audience stance | Selected decision + reaction/context | Support, oppose, or no clear position, with uncertainty |

An open-ended question is not itself a proposition to label as supported/refuted. Article stance labels are not automatically sentence-level entailment labels. Preserve the original dataset labels and document any task-specific mapping.

### 3.3 Sufficiency, assessment, and review

Recommended working assessment labels, pending a written annotation protocol:

| Label | Intended use |
|---|---|
| Supported | Adequate, context-matching evidence supports the selected factual proposition |
| Refuted | Adequate, context-matching evidence contradicts that proposition |
| Conflicting evidence | Material support and contradiction remain unresolved after context/source review |
| Insufficient evidence | Retrieved material does not justify the assessment within the declared scope |

These are project labels. Do not claim they are identical to AVeriTeC's label taxonomy; define a benchmark-specific mapping and preserve original labels.

The sufficiency report records answered/unanswered questions, temporal applicability, source provenance, duplicate groups, conflicts, and limitations. Conflict is not automatically collapsed into insufficiency. A single contradicting sentence or a majority of supporting articles is not a sufficient verdict rule. Source diversity helps diagnose copied reporting but does not prove correctness.

The generator drafts only against the available authorized evidence. Citation validation has two layers:

1. **Deterministic integrity:** the citation exists, belongs to the permitted retrieved/selected set, resolves to the correct immutable input version, and identifies the claimed span/page.
2. **Semantic support:** evaluated models and human review assess whether the passage supports the generated statement. This is fallible and measured separately.

If support fails, revise or remove the affected statement, not just its citation. Reassess the resulting explanation and use an unresolved outcome when the bounded retry budget is exhausted. Missing evidence or provider failure must not create a false verdict.

An `AISuggestion` records the generated explanation and model configuration. A `ReviewerConclusion` records a human action, rationale, and relevant claim/evidence versions. Model reruns never overwrite reviewer conclusions. A later human revision supersedes the earlier conclusion visibly.

### 3.4 Same-event coverage comparison

Users select two or more articles and the intended event/time window. Compare event entities and timing before aligning facts. Keep original excerpts and translated display text distinct.

The result contains aligned facts, shared reporting, differing claims, and differences in emphasis or included detail. An omitted detail is absent from the selected texts, not necessarily from a publisher's entire coverage. A difference in emphasis alone does not establish misinformation or bias.

Flag unrelated events, successive developments, unavailable text, and uncertain alignment. Store the event target and document versions so later changes make the comparison visibly stale. This branch does not require a completed claim assessment.

### 3.5 Audience-reaction analysis

1. Save an explicit decision/issue target, its context/version, collection window, and enabled sources.
2. Automatically discover relevant reactions through at least one permitted connector; fetch available parent/quoted context within caps.
3. Record collection outcomes; separate unrelated, duplicate, inaccessible, and context-inadequate items.
4. Predict sentiment independently from target-conditioned support/opposition.
5. Preserve uncertainty, mixed/conditional cases, model versions, and reviewer changes.
6. Group recurring reasons with linked examples.
7. Display sample counts, denominators, coverage, dates, limitations, and review status.

Example: “Compulsory attendance will be exhausting, but I support the decision” can be negative sentiment and supportive stance. A request for details may express no clear position. Model uncertainty is a processing outcome, not the `no_clear_position` class.

Recommended initial presentation uses separately identified model and reviewed results. For any combined view, state the override rule and effective-label provenance. Keep distinct counts for retrieved items, excluded items, duplicate copies, eligible unique reactions, classified reactions, abstentions, and failures. Reconcile counts per processing stage; sentiment and stance can have different classified denominators.

Reasons can overlap; a reaction can support several reason groups. Explain the counting unit and why percentages may not sum to 100%. Repeated copies are not independent reactions, and multiple reactions from one account are not automatically distinct people.

No population-opinion or causal-impact inference follows from this convenience sample. Bootstrap intervals, if later used, describe uncertainty under stated sampling assumptions and do not repair selection bias.

Insufficient reactions produce an explicit unavailable/inadequate-data state. The claim-investigation branch continues. A graceful empty state is not proof that the reaction feature has been validated; demonstration of F07 requires a real functioning collection route.

### 3.6 Chat, workspace, reports, and public use

Chat exposes scoped tools such as `search_selected_material`, `find_prior_checks`, `get_evidence`, `get_comparison`, `get_reaction_analysis`, and `explain_assessment`. Tools use the same domain services and current user permissions.

Initial chat tools are read/search operations. Additional search is bounded and clearly indicated. Answers distinguish original source statements, historical assessments, AI analysis, and human conclusions. Unavailable or stale analyses are identified. Chat cannot silently edit saved claims, targets, notes, or conclusions.

Workspace records preserve sources, revisions, notes, analysis runs, review history, and selected branch results. Report assembly creates a snapshot of selected authorized versions, with citations, limitations, and review status. Reaction sections include their sample definition. Export is not public publication.

The simplified public flow accepts a direct claim or supported document, asks for claim selection only when necessary, and shows prior checks or a provisional explanation. Recommended development access is authenticated. Anonymous public sessions, their ownership model, quotas, and retention must be designed before enabling anonymous submissions.

## 4. Data Model and Lifecycle

### 4.1 Initial entities for P1

All IDs are opaque. Use timezone-aware timestamps. Enforce foreign keys and ownership through domain services and scoped queries. Revision tokens support optimistic concurrency.

| Entity | Essential fields and relationships |
|---|---|
| `User` / `Session` | Identity reference, roles, session expiry/revocation; recommended opaque server-managed session cookie |
| `Investigation` | Owner, title, preferred language, revision, timestamps, lifecycle state |
| `Note` | Investigation, author, text, revision, timestamps |
| `SourceRecord` | Canonical/source IDs, source role, acquisition origin, known publication/retrieval times, conditions/refresh policy |
| `Document` | Investigation/access scope, source record, current version pointer, lifecycle state |
| `DocumentVersion` | Document, version number, source/content hash, extraction configuration/status, immutable original extracted text reference |
| `StoredFile` | Access scope, document-version or report reference, object key, MIME type, byte count, checksum, retention state |
| `Page` | Document version, one-based physical PDF page index, optional printed page label, extraction status |
| `Passage` | Document version, optional page, original offsets/text reference, normalized text and offset mapping |
| `Job` / `JobAttempt` | Scope, operation, input versions, idempotency key, state, progress, attempts, result reference, sanitized error |
| `OutboxEvent` / `JobEvent` | Committed enqueue intent / persisted ordered progress events, delivery status and timestamps |

Unique constraints include `(document_id, version_number)`, `(document_version_id, physical_page_index)`, and `(access_scope, operation, idempotency_key)` for job creation. A repeated key with a different request payload is rejected.

Shared public-source material has a separately defined public access scope. Private submissions remain scoped even if they resemble a public document. Duplicate detection must not disclose another user's content or confirm its existence.

### 4.2 Feature entities added when needed

| Feature | Entities and required version bindings |
|---|---|
| Search and checks | `IndexRecord`, `SearchRun`, `SearchResult`, `FactCheck`, `FactCheckMatch`; passage/model/index revisions, original publisher verdict, matched claim context |
| Claims | `SummaryRun`, `Claim`, `ClaimRevision`, `Question`; original source span where applicable, editable target revision, origin |
| Evidence and assessment | `EvidenceLink`, `SufficiencyReport`, `AnalysisRun`, `AISuggestion`; claim revision, question/subclaim, passage version, source grouping, model/prompt/retrieval configuration |
| Human review | `ReviewerConclusion`, `ReviewRevision`; reviewer identity, rationale, exact claim/run/evidence references |
| Comparison | `EventTarget`, `ComparisonRun`, `AlignedObservation`; target revision, selected document versions, cited excerpts |
| Audience | `DecisionTarget`, `TargetRevision`, `CollectionRun`, `Reaction`, `ReactionContext`, `Exclusion`, `Prediction`, `ReasonGroup`, `ReactionReview`; collection/query/window, reaction/context revision, target revision, model run |
| Chat and reports | `Conversation`, `Message`, `MessageCitation`, `ReportSnapshot`; access scope, referenced source/analysis versions, export state |
| Audit and lineage | `AuditEvent`, `AnalysisInput`; actor/action/time and input-to-output references for staleness, deletion, and reproducibility |

Model prediction records and reviewer corrections are separate. Content-bearing records are subject to deletion/source conditions even when logically immutable during ordinary editing.

### 4.3 Citation contract

A citation resolves through a stable passage identifier to a document version, original span, source record, and optional physical PDF page index. Printed page labels are display metadata and may differ from the viewer's physical page.

Web pages and pasted text need passage/span locations, not invented PDF pages. Normalized-text offsets cannot be used directly against original text without a mapping. Report snapshots retain the input-version references they used.

If material must be removed, citations show an unavailable-source marker where permitted. Do not silently retarget an old citation to newer content.

### 4.4 Edits, retention, and removal

- Editing a claim or decision creates a revision; dependent analyses become stale when scope/meaning changes.
- Refreshing a source creates a distinguishable version. Existing analyses retain historical bindings and indicate freshness.
- A dependency record links outputs to input versions so stale/removed content can be traced across search, chat, comparisons, reactions, and reports.
- Deletion/refresh work covers files, extracted text, vector indexes, caches, temporary files, exported files, and content-bearing workflow checkpoints/traces.
- Audit events retain minimal action metadata, not an undeletable copy of restricted text.
- Backup retention and restore procedures must prevent removed material from becoming available again after recovery.
- Upload retention duration, source-specific exceptions, and anonymous-session retention remain decisions; the old PDF's 30-day proposal is not an approved policy.

## 5. API, User Interface, and Operational Contracts

### 5.1 First API surface

Routes below are proposed contracts, to be formalized with OpenAPI and examples during P0/P1.

| Endpoint | Request/result | Behavior |
|---|---|---|
| `GET/POST /investigations` | Cursor-paginated list / title and language → investigation ID/revision | Authenticated owner scope |
| `GET/PATCH/DELETE /investigations/{id}` | Detail / expected revision and changes / deletion request | Revision conflict is explicit; deletion cleans dependent records asynchronously where necessary |
| `POST /investigations/{id}/documents` | Discriminated text/URL JSON, or multipart PDF plus metadata | Returns `202` with document, version, and job IDs |
| `GET /documents/{id}` | Metadata, current version, extraction/indexing statuses | No private storage paths |
| `GET /documents/{id}/versions/{version_id}/passages` | Cursor-paginated version-bound passages | Original source/page references preserved |
| `GET /documents/{id}/versions/{version_id}/file` | Authorized original file stream or scoped expiring URL | Content access checked on delivery |
| `GET /jobs/{id}` | State, progress, input revisions, result/error | User can inspect only authorized jobs |
| `GET /jobs/{id}/events` | SSE event stream | Authenticated; replay by event ID |
| `POST /jobs/{id}/retry` | Expected failed/cancelled state → recorded new attempt | Idempotent side effects |
| `POST /jobs/{id}/cancel` | Cancellation request | Reports requested versus completed cancellation |
| `POST /jobs/{id}/resume` | Expected checkpoint/revision and permitted user action | Applicable to later human-paused workflows |
| `GET /health` | Minimal service status | No private diagnostics |

Later contracts cover `/search`, `/fact-checks/search`, claims/revisions, evidence and assessment jobs, conclusions, comparisons, reaction collections/reviews, conversations/messages, and report snapshots. Each endpoint must specify access scope and input revisions rather than relying on implicit “latest” state.

Use one error envelope: `code`, safe `message`, `retryable`, permitted field details, and `correlation_id`. Define validation, unsupported input, inaccessible source, quota/provider failure, revision conflict, and unavailable-data outcomes. Use consistent non-disclosing responses for inaccessible private identifiers.

### 5.2 Initial screens and states

| Screen | Required content |
|---|---|
| Access and investigation list | Sign-in/session state, create/rename/reopen, language switch |
| Investigation shell | Documents, claims/findings, notes, and processing state; later branch/chat/report navigation |
| Submission panel | Text/URL/file input, supported formats and configured limits |
| Processing view | Queued/running/progress, partial extraction, failure details, permitted retry/cancel |
| Document viewer | Original and extracted text, source metadata, page navigation, citation destination |
| Claim/review workspace, later | Editable revision, prior checks, evidence, provisional result, gaps, reviewer history |

Design the first screens with real Arabic and mixed-direction citations. Use logical layout properties, bidi isolation for URLs/numbers, keyboard navigation, meaningful focus, and accessible form labels. Figma is useful for this work but all future screens need not be designed before intake starts.

### 5.3 Resource and deployment assumptions

The PDFs describe an **8 GB GPU**; that is a planning assumption to verify alongside CPU RAM, disk, GPU compatibility, and actual runtime configuration.

Start with one model-heavy execution slot. Batch indexing outside interactive sessions where practical. Bound context and reranking candidates; unload/swap models or use measured CPU execution when simultaneous residency exceeds available memory. Record cold/warm behavior and queue wait separately from inference latency.

Local Compose runs the application services. Document whether Ollama runs on the host or in a supported GPU container and how workers reach it. A Windows development machine needs a tested container/GPU path, not an assumed Linux-only recipe.

Deployable frontend assets, API/worker containers, persistent storage, and model execution are separate artifacts. Cloudflare Pages can host static frontend assets; it does not host the proposed PostgreSQL and ordinary Python worker containers. A tunnel provides connectivity, not database persistence or GPU compute. Validate the hosting topology before the final deployment milestone.

### 5.4 Enforcement and failure behavior

| Requirement | Enforcement point | Planned check |
|---|---|---|
| Private material remains scoped | API/services, database queries, worker inputs, model context, files, reports | Two-user cross-scope tests |
| Input versions remain attributable | Revision checks, analysis lineage, citation resolver | Edit/restart/concurrent-run cases |
| Missing evidence stays explicit | Sufficiency/assessment contract and UI | Answerable and unanswerable cases |
| Source instructions cannot grant privileges | Server-side scoped tools and validated operations | Adversarial source content |
| URL/file intake is bounded | Network destination/redirect checks, parser limits, timeouts | Forbidden destinations, oversized/malformed inputs |
| Human conclusions survive reruns | Separate persistence and authorized human actions | Rerun and concurrent-review cases |
| Social failure does not stop investigation | Connector result contract and independent branches | Disabled/quota/unavailable-source journeys |
| Job recovery is reliable | Committed outbox, idempotent attempts, persistent events/checkpoints | Queue interruption, restart, reconnect, cancel |

These checks come directly from the existing implementation stages. Their presence in this design does not mean they have passed.

## 6. Research Design, Traceability, and Design Readiness

### 6.1 Recommended research focus

Recommend **B: question-based bilingual evidence retrieval** as the primary experimental contribution, subject to supervisor agreement and review of the closest related systems. Context checks (A) and explicit sufficiency behavior (C) are useful product capabilities; they need not all become separately optimized thesis contributions.

Compare direct-claim versus question-based retrieval and same-language versus bilingual retrieval separately. Keep corpus, model revisions, candidate/reranking budgets, and downstream assessment behavior controlled. The companion defines the experiment cells and metrics.

Dataset reuse is task-specific: AraStance for claim–article relationships, AVeriTeC for evidence-aware investigation, MIRACL for same-language retrieval, project-built paired cases for cross-language retrieval, and target-conditioned reaction resources for audience stance. Inspect actual releases and splits before use.

### 6.2 Existing stage checklist mapping

| Existing stage | Architecture coverage | Companion phase |
|---|---|---|
| [01 — Design](../implementation/stages/01-technical-design.md) | Sections 1–6, initial contracts and feasibility decisions | P0 |
| [02 — Foundation](../implementation/stages/02-application-foundation.md) | Sections 2, 4.1, 5 | P1 |
| [03 — Intake](../implementation/stages/03-content-intake.md) | Sections 3.1, 4, 5 | P1 |
| [04 — Search/checks](../implementation/stages/04-search-and-fact-checks.md) | Sections 3.1–3.2, 4.2 | P2 |
| [05 — Investigation](../implementation/stages/05-claim-investigation.md) | Sections 3.2–3.3, 4.2–4.4 | P3 |
| [06 — Comparison](../implementation/stages/06-coverage-comparison.md) | Section 3.4 | P4 |
| [07 — Reactions](../implementation/stages/07-audience-reactions.md) | Section 3.5 | P5 |
| [08 — Chat](../implementation/stages/08-investigation-chatbot.md) | Section 3.6 | P3, extended P4–P5 |
| [09 — Reporting/public](../implementation/stages/09-reporting-and-public-experience.md) | Sections 3.6, 4.3–4.4, 5 | P3, extended P4–P6 |
| [10 — Validation/deployment](../implementation/stages/10-validation-and-deployment.md) | Sections 5.3–5.4 and companion evaluation/deployment plan | P6, checks throughout |

### 6.3 Next design checkpoint

Before foundation implementation, record the core stack/session decisions, formalize the initial table relationships and API examples, set intake limits, and sketch the first screens. Source and model feasibility checks run alongside this work.

The application foundation can proceed without a final social provider, a final generator checkpoint, all research thresholds, or a complete hosting purchase. Each later feature has its own prerequisite decisions in companion section 13.

The next measurable project milestone is the P1 working increment in section 1.4. Documentation improves readiness; implementation and validation remain separate work.
