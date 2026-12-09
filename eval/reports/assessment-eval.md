# F05 assessment evaluation (E5 / E6, development)

Run 2026-12-09 20:46 · 16 AVeriTeC dev claims (seed 13, stratified) · method `llm` (`qwen2.5:7b`) · semantic index on · run method `llm`

Development numbers only (the dev split is used for tuning). English claims only: Arabic E5 cases still need the ~60 reviewed project claims.

## Labels (E5)

| label | n | precision | recall | F1 |
|---|---:|---:|---:|---:|
| supported | 4 | 0.00 | 0.00 | 0.00 |
| refuted | 4 | 1.00 | 0.25 | 0.40 |
| conflicting | 4 | 0.50 | 0.25 | 0.33 |
| insufficient | 4 | 0.33 | 1.00 | 0.50 |
| **macro-F1** | | | | **0.31** |

Accuracy 0.38. Failed runs: 0.

Confusion (gold → predicted): insufficient → insufficient ×4, refuted → insufficient ×3, supported → insufficient ×3, conflicting → insufficient ×2, conflicting → supported ×1, supported → conflicting ×1, conflicting → conflicting ×1, refuted → refuted ×1

## Sufficiency and abstention (E6)

- Unnecessary abstention (gold has a verdict, we said insufficient): 8/12
- Unsupported assessment (gold Not Enough Evidence, we gave a verdict): 0/4
- Most frequent gaps: unanswered_questions 11, no_relevant_evidence 2, conflict 2, model_heuristic_disagree 1

## Evidence and citations

- Gold evidence retrieved (claim's own AVeriTeC answers among the run's evidence): 13/14 claims; 22/28 documents
- Gold evidence judged decisive (supports/contradicts): 9 documents
- Statements: 27; with numbers not in the cited source: 3; citing only unsettled evidence: 11
- Latency: median 54.2 s per claim

## Reading these numbers

- The label rule needs two independent source groups. AVeriTeC evidence answers are short and come from few sites, so the
  rule abstains often by design; compare abstention against gold NEI before changing thresholds.
- Retrieval runs over the whole corpus, so evidence for other claims competes with the gold answers.
