# F05 / F06 / F07 report — assessment, coverage comparison, audience reactions

Branch `feature/p4-f05-f06-f07` · 2026-12-09 · Stages [05](stages/05-claim-investigation.md), [06](stages/06-coverage-comparison.md), [07](stages/07-audience-reactions.md)
Decisions: [0001 social connector](../decisions/0001-social-connector-twitterapi-io.md) · [0002 F07 baselines](../decisions/0002-f07-sentiment-and-stance-baselines.md)

**Status: built and tested, not yet validated.** Every stage item below is implemented with automated tests
(50 backend tests, web build/lint/validation green). The stage completion records need evaluation evidence that
does not exist yet: see *Open before validation*.

## Run

```powershell
python -m uvicorn apps.api.main:app --port 8000        # API (Project root, venv active)
cd apps\web; npm run dev                               # web, http://localhost:5173
```

Social sources: put the twitterapi.io key in `.env` (git-ignored, see `.env.example`) as `TWITTERAPI_IO_KEY=…`
and restart the API. Caps: `PLATFORM_SOCIAL_MAX_POSTS` (100), `PLATFORM_SOCIAL_MAX_CALLS` (12),
`PLATFORM_SOCIAL_DAILY_USD` (0.50). Billing: 15 credits per returned post, 100,000 credits = $1; a 402 means the
account has no credit. The F07 sentiment model (`cardiffnlp/twitter-xlm-roberta-base-sentiment`, ~1.1 GB) downloads
on first use and needs `sentencepiece` and `protobuf` (in `requirements.txt`).

## F05 — evidence-assisted assessment and human review (*Assessment* tab)

- Per explicit claim revision: questions (the claim itself always, plus up to 3 generated or typed). *Let me review
  the questions first* pauses the run after generation; the paused run holds no worker and resumes only on the
  same claim revision and text (409 otherwise).
- Retrieval per question in both languages, plus a translation of each question into the other language (local
  model); a translation that changes or drops a number is discarded.
- Passage relations by a heuristic and, when available, the local model, judged in batches of 6 (a single call
  for 16 passages was truncated in 4 of 7 runs). A model quote must be located in the passage or it is ignored.
- Sufficiency: question coverage (answered / addressed but unsettled / unanswered), independent source groups,
  copied reporting (embeddings, or word overlap without them), evidence older than the claim, conflicts.
- Provisional label by a written rule: supported / refuted need ≥ 2 independent groups; both sides → conflicting;
  otherwise insufficient. Published fact-checks are shown as context and never counted.
- Statements cite this run's evidence only; numbers absent from the cited text and statements citing only
  unsettled evidence are flagged.
- Accept/reject decisions are logged, serialised (concurrent reviewers cannot overwrite each other) and carried
  over to reruns on the same claim text. Deleted evidence documents make a run stale.
- Human conclusions (label, rationale, reviewer name) are separate records; a newer one supersedes; nothing is deleted.
- Runs interrupted by a server stop are marked interrupted at the next start (also F06 and F07 runs).

## F06 — same-event coverage comparison (*Compare* tab)

2–6 articles about one explicit event: event check (entities, dates, window, entity conflicts), facts aligned
across languages with exact passages, single-source details, emphasis, cited summary only with ≥ 2 usable articles.
If the automatic event check is wrong, choose *include* / *exclude* per article and rerun: a new linked run is
created and the earlier one is kept.

## F07 — audience reactions (*Reactions* tab)

- Decision target with revisions; editing it marks earlier analyses stale; re-analysing an existing collection costs nothing.
- Collection: search plus up to 60 replies of the most-replied posts (own budget, so copies cannot starve it);
  retweets and copied text are counted once; clearly unrelated posts are dropped (cosine < 0.10 for reactions).
- Sentiment (XLM-R) and decision-relative stance (local LLM, prompt `f07-stance-v4`) are separate; low confidence
  ("model unsure") is kept apart from a confident "no clear position" and from "not about this decision".
- Reasons are exact quotes of the post, grouped into themes by one validated model call (embedding grouping as
  fallback; MiniLM similarity on short dialect phrases was measured to be noise).
- Counts reconcile (retrieved → copies → unrelated → analysed → labelled); fewer than 20 labelled posts → counts
  only, no percentages. Reviewer corrections are separate rows; model labels are kept. Deleting a collection removes
  its posts and everything derived from them.

## Checks

```powershell
python -I -m unittest discover -s tests -v                  # 50 backend tests
python -I eval\run_assessment_eval.py [--method llm --n 16]  # F05 E5/E6 on AVeriTeC dev (runs on a DB copy)
python -I eval\run_reactions_eval.py --export rea-…          # F07: export analysed posts for annotation
python -I eval\run_reactions_eval.py                         # F07 E12/E13 on the annotated pilot
cd apps\web; npm run build; npm run lint; npm run validate
```

## Measured (development data only)

F05 on AVeriTeC dev claims (English), [eval/reports/assessment-eval.md](../../eval/reports/assessment-eval.md):

| | heuristic, 40 claims | local LLM (qwen2.5:7b), 16 claims |
|---|---|---|
| macro-F1 / accuracy | 0.16 / 0.23 | 0.31 / 0.38 |
| verdict-bearing claims labelled insufficient | 23 / 30 | 8 / 12 |
| verdict given when gold is Not Enough Evidence | 3 / 10 | 0 / 4 |
| claim's own gold evidence retrieved | 26 / 31 claims | 13 / 14 claims |
| latency per claim | 0.6 s | 54 s |

Retrieval is not the bottleneck; interpretation and the two-group rule are. Two likely next changes (not made):
pass the document title (for AVeriTeC, the question an answer responds to) to the interpretation prompt, and
review the two-group rule under DEC-07.

F07 on a 24-post hand-written sample (not an evaluation): stance 22/24 correct, counts reconcile, reasons 19/21 grounded.

## Open before validation

- F05: Arabic E5 cases (~60 reviewed project claims); E6 sufficiency set; larger LLM run.
- F06: E7 evaluation (same-language and cross-language pairs, successive updates, different events).
- F07: a real collection (the twitterapi.io account needs credit); E11–E14 pilot (~300 annotated posts, two annotators).
- All: sign-in and reviewer identity (stage 02); the reviewer name is free text until then.
