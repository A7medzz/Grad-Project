# 0002 — F07 baselines: XLM-R sentiment + target-conditioned local-LLM stance; quoted reasons; LLM themes

Status: accepted for development · 2026-12-09 · Relates to stage 07 (E12, E13, E14), DEC-10, DEC-15

## Context
Stage 07 asks for separate sentiment and decision-relative stance baselines, grounded reasons, and reconciled
sample counts, on Arabic (incl. Egyptian dialect) and English posts, on one laptop (RTX 4060 8 GB, 16 GB RAM,
CPU-only torch in the venv, qwen2.5:7b already served by Ollama).

## Options considered
| Option | Separate baselines | Speed (160 posts) | Arabic dialect / sarcasm | Extra install |
|---|---|---|---|---|
| A. Hybrid: XLM-R sentiment + LLM stance | yes | sentiment ~5 s CPU, stance ~5–10 min | stance good, sentiment fair | 1.1 GB model + sentencepiece |
| B. LLM for both | no (same failure modes) | ~2x A | good | none |
| C. Small models only (XLM-R + mDeBERTa-xnli zero-shot stance) | yes | < 1 min | weak on dialect and sarcasm | 2 models |

## Decision
Option A (chosen by the product owner). Plus, from measurements on a 24-post hand-written sample:
- **Stance prompt v4**: the model first restates the intended meaning, then labels support / oppose /
  no_clear_position / cannot_tell; abstains below confidence 0.6; off-target kept apart. v1 labelled sarcasm as
  support and on-topic questions as off-target; v2+ fixed both.
- **Reasons are exact quotes** of the author's post (substring-checked). Paraphrased reasons (v2–v3) invented
  content in 15 of 31 cases, often copied from the prompt's own examples; quotes: 19 kept, 2 dropped.
- **Themes by one validated LLM call**, embedding grouping as fallback: MiniLM similarity on short dialect phrases
  was noise (synonyms 0.32, unrelated pair 0.53), so no threshold works.
- **Reaction relevance gate lowered** to cosine 0.10 (0.35 dropped 5 genuine short reactions of 22).

## Consequences
- Model confidence is poorly calibrated (mostly 0.8–0.95): abstention catches little; reviewer corrections and
  the E12/E13 pilot (`eval/run_reactions_eval.py`, ~300 annotated posts) are what make results trustworthy.
- Known errors on the sample: a supportive post misread as oppose; some theme names misstate their quotes
  (the UI always shows the quotes under each theme).
- Sentiment `mixed` / `uncertain` come from probability thresholds (0.30 / 0.50), to calibrate on E12.
