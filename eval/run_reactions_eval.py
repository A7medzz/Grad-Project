"""F07 sentiment (E12) and decision-relative stance (E13) against human annotations -> eval/reports/reactions-eval.md

Annotation loop (the plan asks for about 300 pilot reactions across targets and languages, annotated independently):
    1. python -I eval/run_reactions_eval.py --export rea-xxxxxxxx [--export rea-yyyyyyyy ...]
       writes eval/data/reactions_pilot.jsonl: one line per analysed post with the decision, the text and its
       context, and EMPTY gold fields. Model labels are left out of that file on purpose, so annotators are not
       anchored by them.
    2. Two annotators fill "gold_sentiment" (positive|neutral|negative|mixed) and "gold_stance"
       (support|oppose|no_clear_position|off_target), each in their own copy; disagreements are resolved into
       the main file. "annotator_b_stance" / "annotator_b_sentiment" may be kept to report agreement.
    3. python -I eval/run_reactions_eval.py
       re-runs both baselines on the annotated texts (current prompt and models) and writes the report.

The texts are annotated as posts, not as public opinion. Collected posts must stay out of public repositories:
eval/data/ is git-ignored like data/."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import llm, reactions, store  # noqa: E402

DATA = ROOT / "eval" / "data" / "reactions_pilot.jsonl"
REPORT = ROOT / "eval" / "reports" / "reactions-eval.md"
SENT = ("positive", "neutral", "negative", "mixed")
STANCE = ("support", "oppose", "no_clear_position", "off_target")


def export(analysis_ids: list[str]) -> None:
    conn = store.connect()
    reactions.ensure_schema(conn)
    DATA.parent.mkdir(parents=True, exist_ok=True)
    existing = set()
    if DATA.exists():
        existing = {json.loads(l)["key"] for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()}
    added = 0
    with DATA.open("a", encoding="utf-8") as f:
        for aid in analysis_ids:
            a = conn.execute("SELECT * FROM reaction_analyses WHERE id = ?", (aid,)).fetchone()
            if not a:
                sys.exit(f"unknown analysis {aid}")
            rev = conn.execute("SELECT * FROM reaction_target_revisions WHERE target_id = ? AND revision = ?", (a["target_id"], a["target_revision"])).fetchone()
            for p in conn.execute("SELECT s.* FROM reaction_predictions r JOIN social_posts s ON s.run_id = ? AND s.post_id = r.post_id WHERE r.analysis_id = ?",
                                  (a["collection_run_id"], aid)):
                key = f"{rev['decision']}|{p['post_id']}"
                if key in existing:
                    continue
                parent, _ = reactions._parent_text(conn, a["collection_run_id"], p)
                quoted = json.loads(p["quoted_json"]) if p["quoted_json"] else None
                f.write(json.dumps({"key": key, "decision": rev["decision"], "context": rev["context"], "language": p["language"],
                                    "text": p["text"], "parent": parent, "quoted": (quoted or {}).get("text"),
                                    "gold_sentiment": "", "gold_stance": "", "note": ""}, ensure_ascii=False) + "\n")
                existing.add(key)
                added += 1
    print(f"{added} posts added to {DATA} (fill gold_sentiment and gold_stance)")


def prf(gold: list[str], pred: list[str], labels: tuple[str, ...]) -> dict:
    out = {}
    for l in labels:
        tp = sum(1 for g, p in zip(gold, pred) if g == l and p == l)
        fp = sum(1 for g, p in zip(gold, pred) if g != l and p == l)
        fn = sum(1 for g, p in zip(gold, pred) if g == l and p != l)
        pr = tp / (tp + fp) if tp + fp else 0.0
        rc = tp / (tp + fn) if tp + fn else 0.0
        out[l] = {"p": pr, "r": rc, "f1": 2 * pr * rc / (pr + rc) if pr + rc else 0.0, "n": sum(1 for g in gold if g == l)}
    present = [l for l in labels if out[l]["n"]]
    out["macro_f1"] = sum(out[l]["f1"] for l in present) / len(present) if present else 0.0
    out["accuracy"] = sum(1 for g, p in zip(gold, pred) if g == p) / len(gold) if gold else 0.0
    return out


def kappa(a: list[str], b: list[str]) -> float | None:
    pairs = [(x, y) for x, y in zip(a, b) if x and y]
    if len(pairs) < 10:
        return None
    po = sum(1 for x, y in pairs if x == y) / len(pairs)
    ca, cb = Counter(x for x, _ in pairs), Counter(y for _, y in pairs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / len(pairs) ** 2
    return (po - pe) / (1 - pe) if pe < 1 else None


def table(res: dict, labels: tuple[str, ...]) -> list[str]:
    rows = ["| label | n | precision | recall | F1 |", "|---|---:|---:|---:|---:|"]
    rows += [f"| {l} | {res[l]['n']} | {res[l]['p']:.2f} | {res[l]['r']:.2f} | {res[l]['f1']:.2f} |" for l in labels]
    rows.append(f"| **macro-F1** | | | | **{res['macro_f1']:.2f}** |")
    return rows


def evaluate() -> None:
    if not DATA.exists():
        sys.exit(f"{DATA} not found: export analyses first (--export)")
    items = [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]
    s_items = [i for i in items if i.get("gold_sentiment") in SENT]
    t_items = [i for i in items if i.get("gold_stance") in STANCE]
    if not s_items and not t_items:
        sys.exit("no annotated rows yet")
    lines = ["# F07 reactions evaluation (E12 sentiment, E13 stance)", "",
             f"Run {time.strftime('%Y-%m-%d %H:%M')} on {len(items)} exported posts: {len(s_items)} with gold sentiment, {len(t_items)} with gold stance.",
             f"Sentiment model `{reactions.SENTIMENT_MODEL}` (thresholds: top ≥ {reactions.SENTIMENT_MIN}, mixed ≥ {reactions.MIXED_MIN}).",
             f"Stance model `{llm.MODEL}`, prompt `{reactions.PROMPT_VERSION}`, abstains below confidence {reactions.STANCE_MIN_CONF}.",
             "Development data only: freeze prompts and thresholds before a held-out test (DEC-15).", ""]

    if s_items:
        scores = reactions.sentiment_scores([i["text"] for i in s_items])
        if scores is None:
            lines += ["## Sentiment", "", "Sentiment model unavailable.", ""]
        else:
            pred = [reactions.sentiment_label(s)[0] for s in scores]
            answered = [(i["gold_sentiment"], p) for i, p in zip(s_items, pred) if p != "uncertain"]
            res = prf([g for g, _ in answered], [p for _, p in answered], SENT)
            lines += ["## Sentiment (E12)", "", f"Abstained (uncertain): {pred.count('uncertain')} of {len(pred)}. Scores below are on answered posts.", ""]
            lines += table(res, SENT) + [""]
            for lang in sorted({i["language"] for i in s_items}):
                sub = [(i["gold_sentiment"], p) for i, p in zip(s_items, pred) if i["language"] == lang and p != "uncertain"]
                if sub:
                    lines.append(f"- {lang}: macro-F1 {prf([g for g, _ in sub], [p for _, p in sub], SENT)['macro_f1']:.2f} (n={len(sub)})")
            k = kappa([i["gold_sentiment"] for i in s_items], [i.get("annotator_b_sentiment", "") for i in s_items])
            lines += ["", f"Annotator agreement (Cohen's kappa): {k:.2f}" if k is not None else "Annotator agreement: not enough double-annotated rows.", ""]

    if t_items:
        if not llm.status()["available"]:
            lines += ["## Stance", "", "Local LLM unavailable.", ""]
        else:
            pred, flags, t0 = [], Counter(), time.time()
            for i in t_items:
                post = {"text": i["text"], "quoted_json": json.dumps({"text": i["quoted"]}) if i.get("quoted") else None}
                rev = {"decision": i["decision"], "context": i.get("context") or ""}
                try:
                    out, _ = llm.generate_structured(reactions.ST_SYSTEM, reactions.stance_prompt(rev, post, i.get("parent")), reactions.ST_SCHEMA, max_tokens=300)
                    st = reactions.interpret_stance(out, i["text"], False)
                    pred.append(st["stance"])
                    flags.update(k for k, v in st["flags"].items() if v)
                except llm.LLMError:
                    pred.append("failed")
            answered = [(i["gold_stance"], p) for i, p in zip(t_items, pred) if p not in ("uncertain", "failed")]
            res = prf([g for g, _ in answered], [p for _, p in answered], STANCE)
            n = len(t_items)
            lines += ["## Decision-relative stance (E13)", "",
                      f"Abstained: {pred.count('uncertain')} of {n}; failed calls: {pred.count('failed')}; {round((time.time() - t0) / n, 1)} s per post.", ""]
            lines += table(res, STANCE) + [""]
            # Sentiment is not stance: how often the gold labels disagree in direction, and how the model does there.
            hard = [(i, p) for i, p in zip(t_items, pred) if (i.get("gold_sentiment"), i["gold_stance"]) in (("negative", "support"), ("positive", "oppose"))]
            if hard:
                lines.append(f"- Tone and position disagree (negative-but-support, positive-but-oppose): {sum(1 for i, p in hard if p == i['gold_stance'])}/{len(hard)} correct.")
            confusion = Counter((i["gold_stance"], p) for i, p in zip(t_items, pred) if p != i["gold_stance"])
            if confusion:
                lines.append("- Most frequent errors (gold → model): " + ", ".join(f"{g} → {p} ×{c}" for (g, p), c in confusion.most_common(5)))
            lines.append("- Flags raised: " + (", ".join(f"{k} {v}" for k, v in flags.most_common()) or "none"))
            k = kappa([i["gold_stance"] for i in t_items], [i.get("annotator_b_stance", "") for i in t_items])
            lines += ["", f"Annotator agreement (Cohen's kappa): {k:.2f}" if k is not None else "Annotator agreement: not enough double-annotated rows.", ""]

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {REPORT}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", action="append", default=[], metavar="ANALYSIS_ID")
    args = ap.parse_args()
    export(args.export) if args.export else evaluate()
