# Stage 04 — Bilingual Search and Previous Fact-Check Retrieval

[Master checklist](../README.md) · [Architecture](../../architecture/system-architecture.md) · [Implementation plan](../implementation-plan.md)

**Phase:** P2  
**Status:** Planned  
**Prerequisite:** Versioned intake and scoped passages from stage 03  
**Capabilities:** F01, F04  
**Evaluation:** E1, E2  
**Decisions/checks:** DEC-05, DEC-06, DEC-15; SP2/SP3

## Choose

- [ ] Select an embedding revision after compatibility, quality, and resource checks.
- [ ] Define passage size/overlap, candidate budgets, fusion, and optional reranking.
- [ ] Select real core news/primary-document/historical-check collections.
- [ ] Define result metadata, language/date filters, and unknown-date behavior.

## Build

### 1. Comparable baselines

- [ ] Prepare project relevance judgments in all four language directions.
- [ ] Include no-match and near-match cases with changed dates/entities/quantities/negation.
- [ ] Implement an Arabic-aware lexical baseline and candidate multilingual dense retrieval.
- [ ] Inspect tokenizer/normalization behavior instead of relying on default full-text settings.
- [ ] Use a common corpus/split and log model, preprocessing, and chunk settings.

### 2. Versioned indexing and retrieval

- [ ] Key index records/jobs by passage version and embedding/model revision.
- [ ] Implement candidate retrieval and documented fusion.
- [ ] Verify sparse-vector/tokenizer/index limits if using the sparse candidate.
- [ ] Add reranking only when measured gains justify cost.
- [ ] Apply access scope before candidate exposure and downstream model context.
- [ ] Preserve source/date/language filters and query target in variants.
- [ ] Record query, source coverage, candidate/rerank budgets, and result references.

### 3. Live discovery

- [ ] Combine indexed and permitted live material under a shared result contract.
- [ ] Send newly fetched material through intake before citing it.
- [ ] Distinguish empty relevant results from connector failure/partial access.
- [ ] Keep core retrieval usable when social connectors are disabled or unavailable.

### 4. Historical checks

- [ ] Preserve original claim, publisher, date, assessment wording, URL, and context.
- [ ] Rank semantic candidates and compare time/entities/quantities/negation/modality.
- [ ] Normalize equivalent expressions before declaring a mismatch; missing slots stay unknown.
- [ ] Separate same-claim, related-different, and no-match outcomes.
- [ ] Keep internal label mapping separate from original publisher wording.
- [ ] Offer further investigation without copying a historical verdict.

### 5. UI and contracts

- [ ] Implement scoped `POST /search` and `POST /fact-checks/search`.
- [ ] Show ranked original-language excerpts, filters, citations, and coverage.
- [ ] Show historical checks in a distinct view with contextual differences.
- [ ] Allow users to select material for investigation or comparison.
- [ ] Explain empty/partial/unavailable results within the declared scope.

## Check

- [ ] Measure AR→AR, EN→EN, AR→EN, and EN→AR separately.
- [ ] Record ranking, recall, match-decision quality, memory, latency, and cost.
- [ ] Test stale versions, unknown dates, duplicates, near-matches, and no matches.
- [ ] Confirm unauthorized material cannot affect visible results, counts, rerankers, or answers.
- [ ] Every excerpt resolves to the intended original version/location.
- [ ] Compare lexical, dense, and combined retrieval on the same cases.
- [ ] Keep final held-out examples separate from configuration selection.

## Completion Record

**Owner/reviewer:** Unassigned  
**Evidence:** Not recorded  
**Exit flow:** Cross-language search → cited result → valid prior match → misleading near-match → no-match.

**Next:** [Stage 05 — Claim Investigation](05-claim-investigation.md). Stages [06](06-coverage-comparison.md) and [07](07-audience-reactions.md) can use the shared retrieval foundation independently.
