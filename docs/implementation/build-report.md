# Build report — first workflow (F02 · F01 · F04)

**Branch:** `feature/p1-workspace-datasets` (based on `docs-replan`) · **Date:** 30 November 2026
**Scope:** content intake (F02), bilingual search (F01) and previous fact-checks (F04), running on the provided datasets.
**Design:** [UI design and Figma screenshots](../design/README.md)

Status words follow the project README: *implemented* = working code with tests; *validated* = measured on held-out
data with the numbers below. Nothing here claims F03/F05–F09, sign-in, or a hosted deployment.

---

## 1. What was created, in order

| # | Step | Output |
|---|---|---|
| 1 | Reviewed this repository (audit, implementation plan, stage checklists) and `System_Architecture_v2.pdf` | Feature list F01–F09 in build order; first build = P1 intake → P2 search/prior checks |
| 2 | UI design in Figma | Tokens (colour/spacing/radius), Button + Badge components, 4 screens (Documents EN, Search, Previous checks, Documents AR-RTL) — `docs/design/` |
| 3 | Web app `apps/web` | React 19 + Vite + TypeScript, Tailwind (logical properties), react-i18next (EN/AR with Arabic plural forms, RTL), TanStack Query, React Router |
| 4 | First dataset validation of the browser logic | `scripts/build_fixtures.py`, `apps/web/validation/` — found and fixed a URL-guard false positive, a pre-1900 date bug, whole-article citations, weak number detection |
| 5 | Dataset database | `scripts/load_datasets.py` → SQLite with FTS5 (BM25) + multilingual vectors |
| 6 | Backend | `core/` (nlp, intake, retrieval, services, store) and `apps/api` (FastAPI) — real URL fetching, PDF extraction, background jobs, search, fact-check matching |
| 7 | Tests and evaluation | `tests/test_api.py` (11 behaviour tests), `eval/run_backend_eval.py` (quality on held-out dataset queries), `scripts/smoke_test.py` (frontend ↔ API ↔ database) |
| 8 | Portability | `requirements.txt`, `scripts/setup.ps1|sh`, `scripts/start.ps1|sh`, data bundle + `scripts/fetch_data.py`, configurable API URL / CORS / ports |

### Fixed while testing on real data

- Arabic PDFs: presentation-form glyphs (ﺃﻋﻠﻨﺖ) mapped back to letters; geometric sorting removed because it reversed Arabic word order.
- Search showed several passages of one document → one best passage per document.
- "Same claim" required 3 matching slots → real claims often lack dates/entities; now: nothing contradicts and one informative slot agrees, or near-identical meaning.
- Vectors held as float16 made every similarity search ~25× slower (NumPy has no fast float16 matmul) → float32 in memory.
- The semantic index was reported "ready" when only a few private vectors existed → ready only when the dataset vectors are loaded.
- Fact-check candidates: a cosine-only threshold could not separate right from wrong (unrelated claims score 0.52–0.77 with this model) → combined rule, see §5.
- Copies of the same fact-check in AraFacts and SemEval → collapsed by claim text (not URL: one Africa Check article holds up to 90 different claims).

---

## 2. The database

Built from `Datasets & Embeddings/` (AraFacts, AraStance, SemEval-2025 Task 7, AVeriTeC). Arabic and English records only.

| Table | Source | Records |
|---|---|---|
| documents → passages (search corpus, F01) | AraStance news articles (all splits, de-duplicated by URL) | 2,352 articles |
| | AraFacts fact-check articles (2,563 of 6,222 rows are empty in the dataset) | 3,659 articles |
| | AVeriTeC evidence answers with source URLs (English) | 6,320 |
| | **Passages** | **58,103** |
| fact_checks (archive, F04) | AraFacts v2 — claim, publisher, date, original verdict wording, URL | 18,598 |
| | SemEval-2025 T7 fact-checks (ara + eng) with the dataset's English translation | 99,935 |
| | AVeriTeC — claim, verdict label, claim date | 3,568 |

Search = BM25 over normalised tokens (SQLite FTS5: passage text, translation, title) + cosine over
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384-d, CPU), fused with reciprocal-rank fusion (k = 60).
Unknown publication dates stay NULL. Provenance roles: `claim_source`, `candidate_evidence`, `previous_check`.

**Getting the data on another machine** — the database is ~350 MB, so it is not in git:

- *Prebuilt bundle (recommended):* GitHub Release `data-2026-11-30` on `abdelhady1000/Grad-Project` —
  `platform-data-2026-11-30.zip` (193 MB, SHA-256 `272bf56b40c34464c550a6f3ef3cabe728ff0606ef88e3e348ea199a3cfc4aff`).
  It contains only the shared dataset index (no investigations, jobs, uploads or notes). `scripts/fetch_data.py`
  downloads it, verifies the archive and every file against `manifest.json`, installs `data/db/`, and caches the model.
- *Rebuild from the raw datasets* (committed in `data/raw/`, see [data/README.md](../../data/README.md)):
  `python -I scripts/load_datasets.py all` (records ~1 min, vectors ~45 min on CPU, resumable).
- *Re-package after changes:* `python -I scripts/package_data.py` → `dist/`.

Licences: AraFacts and AVeriTeC are CC BY-NC 4.0 (non-commercial, attribution); AraStance is research data;
SemEval-2025 Task 7 data is shared-task data — confirm its terms with the organisers before wider redistribution.

---

## 3. Install and run

Requirements: **Python 3.10–3.12**, **Node.js 20+**, ~2 GB free disk, 4 GB RAM. No GPU needed.

### Windows (PowerShell, from the repository root)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1     # .venv + requirements + npm install + data bundle + model
powershell -ExecutionPolicy Bypass -File scripts\start.ps1     # API :8000 + web :5173, then runs the smoke test
# other ports:  ... scripts\start.ps1 -ApiPort 8010 -WebPort 5180
```

### macOS / Linux

```bash
bash scripts/setup.sh        # installs the CPU build of torch on Linux (avoids ~2 GB of CUDA libraries)
bash scripts/start.sh        # API_PORT=8010 WEB_PORT=5180 bash scripts/start.sh for other ports
```

### Manually (two terminals)

```powershell
python -m venv .venv ; .venv\Scripts\activate ; pip install -r requirements.txt
python scripts\fetch_data.py                     # or: --file platform-data-2026-11-30.zip / --url <mirror>
python -m uvicorn apps.api.main:app --port 8000  # terminal 1, from the repository root
cd apps\web ; npm install ; npm run dev          # terminal 2 → http://localhost:5173
```

### How frontend ↔ backend are connected

| Setting | Where | Default |
|---|---|---|
| API URL used by the web app | `VITE_API_URL` in `apps/web/.env.development` or the environment | `http://localhost:8000` |
| Origins allowed by the API (CORS) | `PLATFORM_CORS_ORIGINS` (comma-separated) | `http://localhost:5173,http://127.0.0.1:5173` |
| Database / vectors / uploads | `PLATFORM_DB`, `PLATFORM_VECTORS`, `PLATFORM_UPLOADS` | `data/db/…`, `data/uploads` |
| Embedding device | `PLATFORM_DEVICE` (`cpu` or `cuda` with a CUDA torch build) | `cpu` |

The start scripts set both sides consistently and then run `scripts/smoke_test.py`, which fails loudly if the web
app is not pointed at this API, CORS rejects the web origin, or search / fact-checks / intake do not work.
For another device on the LAN: `npm run dev -- --host`, set `VITE_API_URL=http://<pc-ip>:8000`, add
`http://<pc-ip>:5173` to `PLATFORM_CORS_ORIGINS`, and start uvicorn with `--host 0.0.0.0`.

Troubleshooting: *"Found another Vite dev process"* — Vite allows one dev server per project folder; close the
other terminal or `Stop-Process -Id <PID>`. *"[Errno 10048]"* — port 8000 is taken by another API instance.
Yellow banner *"semantic index is still building"* — vectors missing; keyword search works meanwhile.

---

## 4. Using the app

1. **Sidebar** — investigations (private), *New investigation*, EN/ع switch (whole layout flips to RTL).
2. **Documents (F02)** — add *Text* (≤50k chars), *URL* (http/https; private, loopback and metadata addresses are
   blocked before connecting, after DNS and after every redirect) or *PDF* (≤20 MB, ≤200 pages, text-based).
   Jobs show queued / running / succeeded / failed / cancelled, separately from the outcome (ok, partial,
   unsupported, rejected, source error). The viewer shows source metadata, passages with page/paragraph and the exact
   citation (version, page, character offsets); *Open original* opens the stored PDF at the cited page.
3. **Search (F01)** — one query over all datasets plus this investigation's own documents (never another
   investigation's). Filters: Arabic / English, include unknown dates, this investigation only. Each result shows
   dataset, source role, keyword rank and semantic score, source link and *Use in investigation*.
4. **Previous checks (F04)** — type a claim; context slots (date, quantity, entity, negation, modality) are detected
   and editable. *Find previous checks* lists archive candidates as *same claim* or *related — different claim*
   with a slot-by-slot table and the publisher's verdict in its original wording. A missing match is not evidence.

Try in Search: `سورية: 56 قتيلاً في انفجار سيارتين مفخختين في جرمانا` · `غرق مركب إيراني محمل بالدينار الكويتي المزور.` ·
`water and fire coming out of a spring in Mecca` (English query, Arabic results).
Try in Previous checks: the three example chips (an exact AraFacts claim, the same claim with a changed number, an AVeriTeC claim).

---

## 5. Measured results (held-out dataset queries, full database)

Full tables: [`eval/reports/backend-validation.md`](../../eval/reports/backend-validation.md). S@10 = share of queries with a
correct item in the top 10.

| Feature | Query set | Keyword | Semantic | **Hybrid (used)** |
|---|---|---|---|---|
| F01 | AraStance claim → related articles (AR→AR, 185 q) | 0.919 | 0.827 | **0.914** |
| F01 | AVeriTeC claim → evidence (EN→EN, 415 q) | 0.788 | 0.817 | **0.839** |
| F04 | AraFacts description → archived claim (AR→AR, 300 q) | 0.793 | 0.677 | **0.813** |
| F04 | SemEval post → fact-check (AR→AR, 78 q) | 0.679 | 0.487 | **0.692** |
| F04 | SemEval post → fact-check (EN→EN, 300 q) | 0.473 | 0.457 | **0.537** |
| F04 | SemEval Arabic post given in English → Arabic fact-check (EN→AR, 78 q) | 0.654 | 0.590 | **0.692** |

Latency (CPU, warm): search 150–500 ms end to end; fact-check search 40–350 ms.

**Fact-check gate.** With this embedding model, cosine similarity alone does not separate correct from wrong
candidates. Calibrated on 305 correct and 3,955 wrong candidates, a candidate is shown when ≥ 15% of the claim's
content words (and at least 2) occur in it — including the dataset's English translation — or when cosine ≥ 0.80.
Before the 2-word minimum was added, this rule kept ~81% of correct matches and removed about half of the wrong
ones (the minimum was added afterwards and not yet re-measured). Five unrelated test claims now return 0–6 candidates,
which are topical neighbours (e.g. phone-battery myths for a phone-battery claim), not matches; the three example claims
behave as expected (same claim / related — different claim / same claim). The "no previous check" state is a hint,
not a guarantee.

**Behaviour checks:** 11/11 backend tests, 9/9 dataset validation checks, 10/10 smoke-test checks (also with alternate
ports and a clean virtual environment created only from `requirements.txt`), web type-check, lint and build.

---

## 6. Known limits and next steps

- No sign-in yet: all investigations belong to one local user. Sessions, CSRF and rate limits are Stage 02 work.
- Job progress is polled every ~1 s; SSE is planned. Workers are threads in the API process, not arq/Redis yet.
- Script-rendered pages (e.g. misbar.com) ship only the article opening in their HTML → stored as *partial*.
- Scanned PDFs are reported *unsupported* (no OCR).
- SemEval social posts are noisy: correct fact-checks rarely rank first (S@1 ≈ 0.05 AR, 0.24 EN).
- Next: BGE-M3 + reranker (DEC-06) for cross-language precision and a better no-match signal; PostgreSQL + pgvector;
  labelled "no match" claims to measure the empty state; claim extraction (F03) so slots apply to one claim, not a whole post.

## 7. Repository map (new parts)

```
apps/api/main.py            FastAPI routes
apps/web/                   React app (src/features/{intake,search,factchecks}, src/i18n, validation/)
core/                       nlp.py · intake.py · retrieval.py · services.py · store.py
scripts/                    setup.* · start.* · fetch_data.py · package_data.py · load_datasets.py · build_fixtures.py · smoke_test.py
tests/test_api.py           backend behaviour tests
eval/                       run_backend_eval.py + reports/
docs/design/                Figma screenshots
requirements.txt            pinned Python dependencies
data/                       raw/ + fixtures/ committed; db/ and uploads/ git-ignored
logs/                       build logs of the first session
```
