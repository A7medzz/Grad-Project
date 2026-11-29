# Stage 08 — Bilingual Investigation Chatbot

[Master checklist](../README.md) · [Architecture](../../architecture/system-architecture.md) · [Implementation plan](../implementation-plan.md)

**Phase:** P3; comparison/reaction integration during P4–P5  
**Status:** Planned  
**Prerequisite:** Accessible document/search/investigation services; branch analysis only when available  
**Capability:** F09  
**Evaluation:** E9  
**Decisions:** DEC-06, DEC-11, DEC-15

## Choose

- [ ] Select generator/provider and private-data processing configuration.
- [ ] Set context/token/time/tool budgets and conversation retention.
- [ ] Define response streaming, selected scope, and additional-search behavior.

## Build

### 1. Conversation scope

- [ ] Let users see/select the investigation and documents in scope.
- [ ] Preserve follow-up target, language preference, and scope changes.
- [ ] Store history under investigation access and retention rules.
- [ ] Keep notes/reviewer conclusions distinct from chat content.

### 2. Shared services and tools

- [ ] Retrieve only authorized passages and saved analyses.
- [ ] Reuse search, historical checks, evidence, comparison, and audience services.
- [ ] Include provenance, dates, exact versions, and review status.
- [ ] Answer branch questions only when relevant saved records exist.
- [ ] Make additional search explicit and use only enabled bounded capabilities.
- [ ] Report unavailable connectors/material rather than inventing results.
- [ ] Use the shared model-heavy admission policy; do not bypass GPU scheduling.

### 3. Grounded responses

- [ ] Cite exact passage/page references.
- [ ] Distinguish document statements, historical verdicts, provisional results, and human conclusions.
- [ ] Identify stale results, conflicts, missing evidence, and processing failures accurately.
- [ ] Describe audience reasons only as collected-sample findings.
- [ ] Generate Arabic/English answers while preserving original-language evidence.
- [ ] Validate citation integrity and separately evaluate semantic support/coverage.

### 4. Model actions

- [ ] Treat source instructions as data, not operational authority.
- [ ] Limit initial tools to validated read/search operations.
- [ ] Recheck access scope at each tool call.
- [ ] Prevent silent changes to claims, targets, notes, or conclusions.
- [ ] Apply context/tool/time budgets and content-redacted diagnostics.

### 5. Chat UI

- [ ] Build scope indicator, messages, citations, stream/job state, and retry.
- [ ] Preserve Arabic/English mixing, URLs, numerals, and readable RTL.
- [ ] Identify partial/interrupted/unsupported answers.
- [ ] Handle truncation without substituting a different investigation.

## API and Data

- [ ] Store scope, messages, retrieved references, enabled tools, and model runs.
- [ ] Implement conversation creation and authorized message submission.
- [ ] Implement authorized history and answer delivery/reconnect behavior.
- [ ] Connect selected-material controls, citations, and coverage states.

## Check

- [ ] Ask about PDF claims, prior checks, contradiction, gaps, and available branch results.
- [ ] Test follow-ups and scope changes in both languages.
- [ ] Missing material yields an honest limitation.
- [ ] Source instructions cannot expose another investigation or invoke unauthorized changes.
- [ ] Verify versioned citations, source deletion, stale records, retries, and interrupted streams.
- [ ] Measure E9 citation support/coverage, faithfulness, uncertainty, context, latency, and cost.

## Completion Record

**Owner/reviewer:** Unassigned  
**Evidence:** Not recorded  
**Exit flow:** Select material → ask in Arabic/English → inspect citations → follow up → handle missing evidence.

**Next:** [Stage 09 — Reporting and Public Experience](09-reporting-and-public-experience.md)
