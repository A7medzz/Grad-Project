# Backend validation — real dataset database

Generated 2026-12-09T00:03:04Z by `eval/run_backend_eval.py`.

Database: 58,103 searchable passages from {'AVeriTeC': 6320, 'AraFacts': 3659, 'AraStance': 2352}; fact-check archive {'AVeriTeC': 3568, 'AraFacts': 18598, 'SemEval2025-T7': 99935};
semantic vectors: {'ready': True, 'passages': 58194, 'factChecks': 122101}.
Ranking: SQLite FTS5 BM25 + `paraphrase-multilingual-MiniLM-L12-v2` cosine, fused with RRF (k=60).
"Doc" metrics count a hit when any passage of a relevant document is in the top 10 distinct documents.

## F01 search (passages → documents)
| Set | Ranker | Queries | S@1 | S@10 | MRR@10 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| AraStance claim → related articles (AR→AR) | bm25 | 185 | 0.778 | 0.919 | 0.831 | 7.1 | 17.7 |
| AraStance claim → related articles (AR→AR) | dense | 185 | 0.551 | 0.827 | 0.658 | 65.4 | 100.0 |
| AraStance claim → related articles (AR→AR) | hybrid | 185 | 0.719 | 0.914 | 0.795 | 79.1 | 186.4 |
| AVeriTeC claim → evidence (EN→EN) | bm25 | 415 | 0.535 | 0.788 | 0.617 | 3.1 | 7.7 |
| AVeriTeC claim → evidence (EN→EN) | dense | 415 | 0.59 | 0.817 | 0.665 | 25.8 | 37.7 |
| AVeriTeC claim → evidence (EN→EN) | hybrid | 415 | 0.634 | 0.839 | 0.704 | 55.8 | 152.0 |

## F04 previous fact-checks
| Set | Ranker | Queries | S@1 | S@10 | MRR@10 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| SemEval post → fact-check (AR→AR) | bm25 | 78 | 0.038 | 0.679 | 0.311 | 4.9 | 14.6 |
| SemEval post → fact-check (AR→AR) | dense | 78 | 0.192 | 0.487 | 0.32 | 48.4 | 92.9 |
| SemEval post → fact-check (AR→AR) | hybrid | 78 | 0.051 | 0.692 | 0.3 | 108.7 | 504.8 |
| SemEval post → fact-check (EN→EN) | bm25 | 300 | 0.233 | 0.473 | 0.307 | 27.6 | 78.2 |
| SemEval post → fact-check (EN→EN) | dense | 300 | 0.173 | 0.457 | 0.262 | 129.5 | 238.4 |
| SemEval post → fact-check (EN→EN) | hybrid | 300 | 0.243 | 0.537 | 0.345 | 126.4 | 229.0 |
| SemEval Arabic post in English → Arabic fact-check (EN→AR) | bm25 | 78 | 0.526 | 0.654 | 0.568 | 21.2 | 67.2 |
| SemEval Arabic post in English → Arabic fact-check (EN→AR) | dense | 78 | 0.218 | 0.59 | 0.352 | 103.5 | 207.1 |
| SemEval Arabic post in English → Arabic fact-check (EN→AR) | hybrid | 78 | 0.436 | 0.692 | 0.53 | 116.4 | 243.1 |
| AraFacts description → claim (AR→AR) | bm25 | 300 | 0.593 | 0.793 | 0.661 | 20.3 | 38.6 |
| AraFacts description → claim (AR→AR) | dense | 300 | 0.36 | 0.677 | 0.481 | 122.4 | 180.1 |
| AraFacts description → claim (AR→AR) | hybrid | 300 | 0.61 | 0.813 | 0.675 | 98.4 | 136.8 |

### Similarity gate (FACT_CHECK_MIN_COSINE = 0.8)
Share of correct fact-checks kept vs. share of queries whose best *wrong* candidate would also be shown.

| Threshold | Correct kept | Best wrong shown |
|---|---|---|
| 0.4 | 0.996 | 0.998 |
| 0.45 | 0.996 | 0.995 |
| 0.5 | 0.98 | 0.984 |
| 0.55 | 0.949 | 0.928 |
| 0.6 | 0.85 | 0.862 |
| 0.65 | 0.81 | 0.771 |
| 0.7 | 0.708 | 0.633 |

Through the API service (gate + slot comparison + URL de-duplication): `{'queries': 378, 'goldShown': 0.571, 'avgShown': 5.43, 'p50_ms': 141.5}`

Caveats: SemEval EN side of EN→AR is the dataset's machine translation. Precision of "no previous check" for
claims that are truly absent from the archive is not measured here (no labelled negatives in these datasets).
