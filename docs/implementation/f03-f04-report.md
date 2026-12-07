# Build report — F03 summaries & editable claims · F04 previous fact-checks (completion)

**Date:** 7 December 2026 · **Folder:** `Grad Project/Project` · **Plan:** `docs-replan` — stage 04 §4 (F04), stage 05 §1 (F03)
Status words: *implemented* = working code with tests; *measured* = numbers below from development data.
No human faithfulness ratings (E3/E10) exist yet, so no quality claim is made for F03.

---

## 1. Scope versus the plan

| Plan item | Status |
|---|---|
| F03 — source-grounded summaries with references | Implemented — every statement cites passage ids; uncited statements dropped; numbers absent from cited passages flagged |
| F03 — claims tied to original spans; opinion vs. factual | Implemented — exact document offsets; kind = factual / opinion / unverifiable (model labelling weak, §4) |
| F03 — direct claim entry independent of documents | Implemented |
| F03 — select / edit claims with revision history | Implemented — append-only `claim_revisions`, optimistic lock (409), notes, author ai/user |
| F03 — mark incompatible analyses stale | Implemented for previous-check runs (content hash of text + slots) |
| F03 — summary/extraction jobs for selected document versions | Implemented — `summary_runs` with state ≠ outcome, cancel, progress, method/model/prompt revision recorded |
| F04 — preserve original claim, publisher, date, wording, URL | Already present; kept |
| F04 — compare time/entities/quantities/negation/modality | Extended — modality now compared; see §3 |
| F04 — normalise equivalents before declaring a mismatch | Implemented — scaled numbers, AR/EN entity gazetteer, city→country, day/month dates, Arabic separators |
| F04 — same-claim / related-different / no-match outcomes | Implemented — explicit `no_match` run outcome |
| F04 — internal label separate from publisher wording | Implemented — `verdictLabel`; original wording still primary in UI |
| F04 — offer further investigation without copying a verdict | Prior checks attach to a claim revision; warning when slots differ. Evidence investigation itself is F05 (not built) |
| Stage 04/05 — `POST /fact-checks/search`, `POST /investigations/{id}/claims`, revision-protected `PATCH` | Implemented |

Not in scope / not built: F05 evidence & assessment, reviewer conclusions, sign-in, SSE (UI polls), human E3/E10 ratings.

## 2. What was built

**Backend (`core/`, `apps/api/main.py`)**

| File | Change |
|---|---|
| `core/llm.py` (new) | `generate_structured` adapter for local Ollama: JSON-schema output, temperature 0, `num_ctx` 8192 (Ollama default 4096 was too small), one retry, GPU lock, usage/latency recorded, availability check |
| `core/claims.py` (new) | Chunking (≤3,500 chars, ≤8 chunks/run), LLM or extractive generation, **grounding validator**, claims + revisions, runs, saved previous-check runs with stale detection |
| `core/store.py` | Tables `summary_runs`, `claims`, `claim_revisions`, `fact_check_runs` (cascade on investigation/document delete) |
| `core/nlp.py` | Entity gazetteer (≈45 AR/EN names, city→country), scaled quantities, day/month dates, negation polarity, Arabic hedging fix, modality comparison, replacement-based entity/quantity rules, topical floor for "same claim", verdict-label mapping |
| `core/services.py` | Server-side slots merged with user overrides; `verdictLabel`; lexical overlap passed to the match decision |
| `apps/api/main.py` | 12 new routes (below) |

New API: `GET /generator` · `POST /slots` · `POST /investigations/{id}/documents/{vid}/summary-runs` · `GET …/summary-runs[/{run}]` · `POST …/summary-runs/{run}/cancel` · `GET|POST /investigations/{id}/claims` · `GET|PATCH …/claims/{cid}` · `GET …/claims/{cid}/revisions` · `POST|GET …/claims/{cid}/prior-check-runs`. `POST /fact-checks/search` accepts `overrides` (legacy `slots` still works). All claim routes are scoped by investigation; another investigation's id returns 404.

**Frontend (`apps/web`)** — new *Claims* tab (F03): document picker, generator badge, run progress/cancel, summary with ¶/page citation chips (hover shows the passage), per-claim card (status, origin, kind, revision/author, source quote with offsets, grounding flags, slot chips), Select / Reject / Edit (text, kind, note) / History / Find previous checks, saved result with stale badge. *Previous checks* tab: server-detected slots, overrides only, modality row, internal label next to the original wording, "Save as investigation claim". Documents viewer links to the Claims tab. Full EN/AR strings with Arabic plural forms; RTL checked in the browser.

### Grounding validator (the core of F03)

```mermaid
flowchart LR
  P[Passages of one document version] --> C[Chunks ≤3.5k chars, local ids P1..Pn]
  C --> G{Ollama available?}
  G -- yes --> L[qwen2.5:7b JSON: summary + claims]
  G -- no / error --> E[Extractive baseline: verbatim sentences]
  L --> V[Validator]
  E --> V
  V -->|statement without valid passage id| D1[drop]
  V -->|quote not locatable exact → normalised → fuzzy ≥0.6| D2[drop claim]
  V -->|rewrite adds a number| R[keep source sentence]
  V -->|words not in source / summary number not in cited text| F[flag for reviewer]
  V --> S[(claims + revision 1, author=ai, status=proposed)]
  S --> U[User: select / edit / reject → new revisions]
  U --> PC[Previous-check run for exact revision → stale after text/slot edit]
```

## 3. F04 — measured (perturbed archive claims, `eval/run_claims_eval.py`)

300 AraFacts (AR) + 300 AVeriTeC (EN) archived claims, each changed in one slot. Correct = unchanged → "same claim";
changed → "related — different claim". *Old* = the matcher before this work (`Grad-Project-repo/core/nlp.py`).

| Change | n | new | old |
|---|---|---|---|
| none (should stay "same") | 600 | **63.3%** | 30.2% |
| negation added | 600 | **100.0%** | 96.5% |
| hedging added | 600 | **98.8%** | 69.8% |
| country replaced | 111 | **77.5%** | 70.3% |
| year changed | 55 | 100.0% | 100.0% |
| number changed | 131 | **95.4%** | 91.6% |
| AR↔EN equivalents not called contradictions (6 pairs) | 6 | **100%** | 66.7% |

Bugs found by this evaluation and fixed: entity "any overlap = match" missed replacements; day+month without a year
ignored; 1500–1899 parsed as years ("1503 people"); "قد + past verb" treated as hedging; presence-based negation
(double negatives); only the primary number compared. **Pre-existing bug found in the end-to-end run:** an unrelated
archive claim sharing one number ("48 hours", cosine 0.01) was labelled *same claim*. Fixed with a topical floor
(cosine ≥ 0.50 — keeps 98% of correct checks per the existing gate calibration — or ≥ 50% shared words without vectors).

"Unchanged" is measured without the similarity signal (slots only); with retrieval, identical claims also pass via
cosine ≥ 0.85. Remaining country misses come from claims that still name the original country elsewhere.

## 4. F03 — measured (12 dataset documents, 6 AR AraStance + 6 EN AVeriTeC, RTX 4060 laptop)

| Measure | extractive baseline | qwen2.5:7b |
|---|---|---|
| claims kept / proposed | 69 / 69 | 59 / 61 (**96.7%** located; AR 94.4%, EN 100%) |
| quote match exact / normalised / fuzzy | 69 / 0 / 0 | 34 / 1 / 24 |
| rewrites rejected (introduced a number) | 0 | 6 |
| claims with words not in source (flagged) | 0 | 40 / 59 (AR 31/34, EN 9/25) |
| summary statements with numbers not in cited text | 0 | 2 / 42 |
| claim kinds factual / opinion / unverifiable | 69 / 0 / 0 | 58 / 1 / 0 |
| latency | <0.1 s / doc | **15.4 s / chunk**, 18 s / doc |
| LLM failures → baseline fallback | — | 0 chunks |

Final code; full output in `eval/reports/claims-validation.md`. "Words not in source" counts whole words as written,
so Arabic decontextualisation (a name replacing a pronoun, a different conjugation) is flagged often — it is a
reviewer hint, not an error count.

**End-to-end (real API + Ollama, copy of the database):** Arabic PUBG rumour → 3 cited summary statements and
3 claims, all spans exact against the original text, opinion sentence classified as opinion; selecting the claim and
searching found the AraFacts check (`زائف`, internal "false") as *same claim*; editing 24 → 48 hours marked the saved
result stale and the re-run returned only *related — different claim* (quantity 48 vs 24 differs). Rerunning
extraction added 0 claims (3 already present).

## 5. Checks

| Check | Result |
|---|---|
| Backend tests `tests/test_api.py` | **21/21** (11 existing + 10 new: normalisation, labels, overrides, topical floor, validator, stub-LLM run + exact spans + rerun + scoping, extractive run, revisions/409/stale, explicit no-match, cascade delete) |
| Web `tsc -b`, `oxlint`, `vite build` | pass, 0 warnings |
| Web validation `npm run validate` | 9/9 |
| Browser (production build on :5180) | Claims tab EN + AR/RTL, run progress → done, prior-check panel |
| Smoke test | API checks pass; its "web points at API" check only works with the dev server (not run: your dev server held the Vite lock) |

## 6. Known limits

- Claim-type labelling: the model calls almost everything factual (58/59). Treat "opinion" as unreliable.
- 41% of model quotes are only fuzzy-located; the UI shows the real source sentence and a warning.
- Throughput: one GPU, ~16 s per chunk; runs are capped at 8 chunks (~28k chars) → long PDFs return `partial`.
- Entity slot is a gazetteer (≈45 names), not NER; people and most organisations are not detected.
- Faithfulness/coverage (E3/E10) need human ratings; the numbers above are integrity checks only.
- Previous-check stale tracking covers claim edits; document versions are immutable so summaries do not go stale.

## 7. Run it

```powershell
ollama pull qwen2.5:7b                                   # optional; without it the extractive baseline runs
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
# Claims tab → pick a document → "Summarise & extract claims"
python -I -m unittest discover -s tests -v
python -I eval\run_claims_eval.py                         # --docs 0 for the F04 part only (~10 s)
```
Design decision recorded as ADR 0001 (local generator + grounding validator) in the coach memory.
