# Stage 07 — Audience-Reaction Analysis

[Master checklist](../README.md) · [Architecture](../../architecture/system-architecture.md) · [Implementation plan](../implementation-plan.md)

**Phase:** P5; source feasibility begins during P0  
**Status:** Planned  
**Prerequisites:** Shared intake/retrieval/model interfaces and a usable reaction source  
**Integration dependency:** Stage 08/09 interfaces for chat/report inclusion  
**Capability:** F07  
**Evaluation:** E11, E12, E13, E14; extended E9/E15  
**Decisions/checks:** DEC-09, DEC-10, DEC-11, DEC-15; SP4

## Choose and Test Access

- [ ] Test a permitted automatic source for Arabic/English usefulness and context availability.
- [ ] Record collection, processing, storage, refresh/deletion, export, and training conditions separately.
- [ ] Select separate sentiment and target-conditioned stance baselines.
- [ ] Define collection/resource caps, minimal usable data/context, and uncertainty policy.
- [ ] Define whether dashboards show model labels, reviewed labels, or explicitly combined results.

No social provider is selected. Use a bounded free-first pilot; paid access needs a separately authorized cap. Source failure must not block the core investigation.

## Build

### 1. Decision target

- [ ] Ask users to select the decision/issue and collection window.
- [ ] Store wording, context, entities, language, and target revision.
- [ ] Keep support/opposition distinct from whether an announcement is genuine.
- [ ] Define support/oppose/no-clear-position separately from uncertain/abstained states.
- [ ] Write mixed sentiment, conditional support, sarcasm, quotation, and missing-context rules.

### 2. Automatic collection and filtering

- [ ] Generate bounded Arabic/English query variants without changing the target.
- [ ] Search enabled connectors with explicit result/time/resource caps.
- [ ] Store query/window/source IDs, links, retrieved/context versions, and outcomes.
- [ ] Retrieve parent/quoted/reply context only where available and permitted.
- [ ] Report missing context, quotas, inaccessible replies, and partial failures.
- [ ] Identify unrelated and duplicate/reposted material; retain exclusion reasons.
- [ ] Preserve original author position separately from quoted text.
- [ ] Do not substitute optional user-submitted posts for automatic discovery.

### 3. Sentiment and stance

- [ ] Evaluate candidate sentiment models on actual collected Arabic/English text.
- [ ] Build a documented target-conditioned stance baseline.
- [ ] Annotate a development pilot independently and resolve disagreements.
- [ ] Test unfamiliar decisions, dialects, Arabizi, code-switching, sarcasm, negation, and conditional support.
- [ ] Preserve original language; translation can be a comparison, not the sole Arabic path.
- [ ] Record model/preprocessing/target versions, uncertainty, and reviewer corrections.

### 4. Reasons and sample aggregates

- [ ] Link every reason to relevant original reaction examples.
- [ ] Define grouping/counting units and avoid treating copied text as independent recurrence.
- [ ] Allow multiple reasons per reaction; explain overlapping percentages.
- [ ] Reconcile retrieved, excluded, duplicate, eligible, classified, uncertain, and failed counts.
- [ ] Use separate sentiment/stance denominators where coverage differs.
- [ ] Show source/date/window/context limits and sample-only language.
- [ ] Provide inadequate-data outcomes under the agreed acceptance rules.
- [ ] Keep effective reviewed-label overrides explicit in any combined aggregate.

### 5. Inspection and persistence

- [ ] Build target/source/window controls, collection status, distributions, reasons, and original-reaction views.
- [ ] Separate low confidence from confident no-clear-position predictions.
- [ ] Preserve original model outputs when recording human changes.
- [ ] Save collection/target/model versions for chat/reports.
- [ ] Propagate source refresh/deletion to raw text, examples, derived results, caches, and exports.

## API and Data

- [ ] Store targets/revisions, collection runs, reactions/context, exclusions, predictions, reasons, and reviews.
- [ ] Implement `POST /investigations/{id}/reaction-collections`.
- [ ] Implement authorized sample/result access and reviewer corrections.
- [ ] Connect collection controls, sample dashboard, reaction inspector, and review UI.

## Check

- [ ] Negative sentiment can coexist with support; questions need not imply opposition.
- [ ] Wrong targets, quoted disagreement, copies, and missing parents are handled explicitly.
- [ ] Counts/denominators reconcile and reasons remain grounded.
- [ ] Measure retrieval relevance, separate classifier metrics, reason quality, latency, and cost.
- [ ] Group threads/translations/events and evaluate unseen targets.
- [ ] Show honest unavailable/inadequate-data states and preserve core investigation.
- [ ] Demonstrate a real automatic collection route before marking F07 validated.

## Completion Record

**Owner/reviewer:** Unassigned  
**Evidence:** Not recorded  
**Exit flow:** Specify decision → collect → inspect sentiment/stance/reasons → review/save sample findings.

**Integration:** [Stage 08 — Chatbot](08-investigation-chatbot.md) and [Stage 09 — Reporting](09-reporting-and-public-experience.md).
