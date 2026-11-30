# Validation report — development fixtures

Generated 2026-11-30T00:48:04.806Z by `apps/web/validation/validation.test.ts` on fixtures from `scripts/build_fixtures.py` (seed 13).
These are development checks of the browser mock, not frozen final tests.

## F02 content intake
- Passages: {"articles":74,"passages":307,"avgPerArticle":4.149,"medianChars":257,"maxChars":1546,"overLimit":0.016}
- Language ID: {"accuracy":1,"byDataset":{"AraFacts_content":{"n":25,"correct":25},"AraStance":{"n":24,"correct":24},"SemEval2025T7 posts":{"n":25,"correct":25}}}
- URL guard: {"cases":321,"realSourceUrls":303,"unsafeCases":18,"mismatches":0}

## F01 bilingual search
| AraStance | ranker | S@1 | S@10 | R@10 | MRR@10 | ms/query |
|---|---|---|---|---|---|---|
| AR→AR claim→article (98 q / 569 docs) | mockOverlap | 0.663 | 0.888 | 0.821 | 0.75 | 0.524 |
| AR→AR claim→article (98 q / 569 docs) | bm25 | 0.735 | 0.908 | 0.876 | 0.803 | 0.556 |

| SemEval direction | ranker | S@1 | S@10 | R@10 | MRR@10 | ms/query |
|---|---|---|---|---|---|---|
| AR→AR (150 q / 1644 docs) | mockOverlap | 0.767 | 0.867 | 0.867 | 0.799 | 1.317 |
| AR→AR (150 q / 1644 docs) | bm25 | 0.74 | 0.867 | 0.867 | 0.784 | 1.178 |
| AR→EN (150 q / 1644 docs) | mockOverlap | 0.08 | 0.133 | 0.133 | 0.098 | 1.091 |
| AR→EN (150 q / 1644 docs) | bm25 | 0.08 | 0.14 | 0.14 | 0.102 | 1.072 |
| EN→AR (150 q / 1644 docs) | mockOverlap | 0.033 | 0.107 | 0.107 | 0.054 | 1.185 |
| EN→AR (150 q / 1644 docs) | bm25 | 0.027 | 0.1 | 0.1 | 0.046 | 1.082 |
| EN→EN (150 q / 1644 docs) | mockOverlap | 0.647 | 0.773 | 0.773 | 0.689 | 1.614 |
| EN→EN (150 q / 1644 docs) | bm25 | 0.707 | 0.813 | 0.813 | 0.751 | 1.437 |

## F04 previous fact-checks
| Retrieval | ranker | S@1 | S@10 | R@10 | MRR@10 | ms/query |
|---|---|---|---|---|---|---|
| AraFacts description→claim (200 q / 3200 docs) | mockOverlap | 0.755 | 0.89 | 0.89 | 0.802 | 2.538 |
| AraFacts description→claim (200 q / 3200 docs) | bm25 | 0.81 | 0.905 | 0.905 | 0.847 | 5.885 |
| SemEval AR post→fact-check (78 q / 3077 docs) | mockOverlap | 0.692 | 0.808 | 0.808 | 0.726 | 8.118 |
| SemEval AR post→fact-check (78 q / 3077 docs) | bm25 | 0.718 | 0.833 | 0.833 | 0.757 | 6.014 |
| SemEval EN post→fact-check (150 q / 3191 docs) | mockOverlap | 0.327 | 0.473 | 0.449 | 0.374 | 8.392 |
| SemEval EN post→fact-check (150 q / 3191 docs) | bm25 | 0.46 | 0.6 | 0.576 | 0.51 | 9.02 |

Context slots: `{"claims":200,"dateDetected":0.265,"quantityDetected":0.665,"numberChangeFlagged":{"cases":200,"rate":0.825},"negationAddedFlagged":{"cases":186,"rate":1},"falseAlarmsOnTrueMatches":{"pairs":104,"rate":0.481,"bySlot":{"negation":32,"quantity":28,"date":4}}}`

Examples of misses and false alarms are in `validation-dev.json`.
