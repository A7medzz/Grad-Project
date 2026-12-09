"""F05 development evaluation (E5 assessment, E6 sufficiency) on AVeriTeC dev claims -> eval/reports/assessment-eval.md

    python -I eval/run_assessment_eval.py                    # 40 claims, heuristic method (no model, minutes)
    python -I eval/run_assessment_eval.py --method llm --n 16   # local LLM interpretation (~30-60 s per claim)

The full F05 pipeline runs on a COPY of the database (data/db/platform.sqlite is never written): each claim gets
its own investigation, questions, bilingual retrieval over the whole corpus, interpretation, sufficiency and the
label rule. AVeriTeC gold labels map to ours: Supported -> supported, Refuted -> refuted,
Not Enough Evidence -> insufficient, Conflicting Evidence/Cherrypicking -> conflicting.

Reported: per-class P/R/F1 and macro-F1 (E5), abstention behaviour (E6: insufficient when gold has a verdict =
unnecessary abstention; a verdict when gold is NEI = unsupported assessment), gold-evidence recall (whether the
claim's own AVeriTeC evidence answers were retrieved), statement checks, and latency. Development data only:
the dev split is used for tuning, so these numbers are not final test results (DEC-15).
Answer-bearing text: AVeriTeC fact-check verdicts are stored as previous checks and never count towards a label.
"""
from __future__ import annotations

import argparse
import os
import random
import shutil
import sqlite3
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLD = {"Supported": "supported", "Refuted": "refuted", "Not Enough Evidence": "insufficient",
        "Conflicting Evidence/Cherrypicking": "conflicting"}
LABELS = ("supported", "refuted", "conflicting", "insufficient")
REPORT = ROOT / "eval" / "reports" / "assessment-eval.md"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=40, help="claims, stratified over the four gold labels")
    ap.add_argument("--method", choices=("heuristic", "llm"), default="heuristic")
    ap.add_argument("--seed", type=int, default=13)
    args = ap.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="assess-eval-"))
    src = ROOT / "data" / "db" / "platform.sqlite"
    print(f"copying the database to {tmp} …", flush=True)
    s, d = sqlite3.connect(src), sqlite3.connect(tmp / "eval.sqlite")
    s.backup(d); s.close(); d.close()
    os.environ["PLATFORM_DB"] = str(tmp / "eval.sqlite")
    os.environ["PLATFORM_UPLOADS"] = str(tmp / "uploads")
    if args.method == "heuristic":
        os.environ["PLATFORM_LLM"] = "off"
    sys.path.insert(0, str(ROOT))

    from core import assessment, claims, llm, services, store  # noqa: E402  (after PLATFORM_DB is set)

    conn = store.db()
    services.ENGINE.refresh(conn)
    if args.method == "llm" and not llm.status()["available"]:
        sys.exit("local LLM unavailable: start Ollama or use --method heuristic")
    rng = random.Random(args.seed)
    by_label: dict[str, list] = {}
    for r in conn.execute("SELECT id, claim, claim_date, verdict_original FROM fact_checks WHERE id LIKE 'averitec:dev:%'"):
        if r["verdict_original"] in GOLD:
            by_label.setdefault(GOLD[r["verdict_original"]], []).append(dict(r))
    sample = []
    for lab in LABELS:
        pool = by_label.get(lab, [])
        sample += rng.sample(pool, min(len(pool), max(1, args.n // 4)))
    rng.shuffle(sample)
    print(f"{len(sample)} claims ({Counter(GOLD[x['verdict_original']] for x in sample)}), method={args.method}, "
          f"semantic index={'on' if services.ENGINE.dense_ready else 'off'}", flush=True)

    rows = []
    for k, item in enumerate(sample, 1):
        gold = GOLD[item["verdict_original"]]
        inv = services.create_investigation(conn, f"eval {item['id']}")["id"]
        c = claims.create_claim(conn, inv, item["claim"])
        t0 = time.time()
        run = assessment.start_run(conn, inv, c["id"], c["revision"])
        while True:
            r = assessment.get_run(conn, run["id"], inv)
            if r["state"] not in ("queued", "running"):
                break
            time.sleep(0.2)
        dt = time.time() - t0
        n = item["id"].split(":")[-1]
        gold_docs = {x[0] for x in conn.execute("SELECT id FROM documents WHERE id LIKE ?", (f"averitec:dev-{n}-%",))}
        got = {e["versionId"] for e in r["evidence"]}
        eff = {e["versionId"]: (e.get("modelRelation") or e["relation"]) for e in r["evidence"]}
        rows.append({"id": item["id"], "gold": gold, "pred": r["label"] if r["state"] == "succeeded" else "failed", "state": r["state"],
                     "seconds": dt, "goldDocs": len(gold_docs), "goldRetrieved": len(gold_docs & got),
                     "goldDecisive": sum(1 for v in gold_docs & got if eff.get(v) in ("supports", "contradicts")),
                     "gaps": r["sufficiency"].get("gaps", []), "statements": len(r["explanation"]),
                     "unsupportedNumbers": sum(1 for st in r["explanation"] if st.get("numbersNotInSource")),
                     "unsettledCites": sum(1 for st in r["explanation"] if st.get("citesOnlyUnsettled")),
                     "method": r["method"]})
        print(f"[{k}/{len(sample)}] gold={gold:12} pred={rows[-1]['pred']:12} gold-evidence {rows[-1]['goldRetrieved']}/{len(gold_docs)} {dt:.1f}s", flush=True)

    write_report(rows, args, services.ENGINE.dense_ready, llm.MODEL if args.method == "llm" else None)
    shutil.rmtree(tmp, ignore_errors=True)


def prf(rows, labels):
    out = {}
    for l in labels:
        tp = sum(1 for r in rows if r["gold"] == l and r["pred"] == l)
        fp = sum(1 for r in rows if r["gold"] != l and r["pred"] == l)
        fn = sum(1 for r in rows if r["gold"] == l and r["pred"] != l)
        p = tp / (tp + fp) if tp + fp else 0.0
        rc = tp / (tp + fn) if tp + fn else 0.0
        out[l] = (p, rc, 2 * p * rc / (p + rc) if p + rc else 0.0, sum(1 for r in rows if r["gold"] == l))
    return out


def write_report(rows, args, dense, model) -> None:
    res = prf(rows, LABELS)
    macro = sum(v[2] for v in res.values()) / len(LABELS)
    acc = sum(1 for r in rows if r["gold"] == r["pred"]) / len(rows)
    verdict_gold = [r for r in rows if r["gold"] != "insufficient"]
    nei_gold = [r for r in rows if r["gold"] == "insufficient"]
    with_gold = [r for r in rows if r["goldDocs"]]
    conf = Counter((r["gold"], r["pred"]) for r in rows)
    gaps = Counter(g for r in rows for g in r["gaps"])
    lines = ["# F05 assessment evaluation (E5 / E6, development)", "",
             f"Run {time.strftime('%Y-%m-%d %H:%M')} · {len(rows)} AVeriTeC dev claims (seed {args.seed}, stratified) · method `{args.method}`"
             + (f" (`{model}`)" if model else "") + f" · semantic index {'on' if dense else 'off'} · run method `{Counter(r['method'] for r in rows).most_common(1)[0][0] if rows else ''}`", "",
             "Development numbers only (the dev split is used for tuning). English claims only: Arabic E5 cases still need the ~60 reviewed project claims.", "",
             "## Labels (E5)", "", "| label | n | precision | recall | F1 |", "|---|---:|---:|---:|---:|"]
    lines += [f"| {l} | {res[l][3]} | {res[l][0]:.2f} | {res[l][1]:.2f} | {res[l][2]:.2f} |" for l in LABELS]
    lines += [f"| **macro-F1** | | | | **{macro:.2f}** |", "", f"Accuracy {acc:.2f}. Failed runs: {sum(1 for r in rows if r['state'] != 'succeeded')}.", "",
              "Confusion (gold → predicted): " + ", ".join(f"{g} → {p} ×{c}" for (g, p), c in conf.most_common()), "",
              "## Sufficiency and abstention (E6)", "",
              f"- Unnecessary abstention (gold has a verdict, we said insufficient): {sum(1 for r in verdict_gold if r['pred'] == 'insufficient')}/{len(verdict_gold)}",
              f"- Unsupported assessment (gold Not Enough Evidence, we gave a verdict): {sum(1 for r in nei_gold if r['pred'] not in ('insufficient', 'failed'))}/{len(nei_gold)}",
              f"- Most frequent gaps: " + ", ".join(f"{g} {c}" for g, c in gaps.most_common(6)), "",
              "## Evidence and citations", "",
              f"- Gold evidence retrieved (claim's own AVeriTeC answers among the run's evidence): {sum(1 for r in with_gold if r['goldRetrieved'])}/{len(with_gold)} claims;"
              f" {sum(r['goldRetrieved'] for r in with_gold)}/{sum(r['goldDocs'] for r in with_gold)} documents",
              f"- Gold evidence judged decisive (supports/contradicts): {sum(r['goldDecisive'] for r in with_gold)} documents",
              f"- Statements: {sum(r['statements'] for r in rows)}; with numbers not in the cited source: {sum(r['unsupportedNumbers'] for r in rows)};"
              f" citing only unsettled evidence: {sum(r['unsettledCites'] for r in rows)}",
              f"- Latency: median {sorted(r['seconds'] for r in rows)[len(rows) // 2]:.1f} s per claim", "",
              "## Reading these numbers", "",
              "- The label rule needs two independent source groups. AVeriTeC evidence answers are short and come from few sites, so the",
              "  rule abstains often by design; compare abstention against gold NEI before changing thresholds.",
              "- Retrieval runs over the whole corpus, so evidence for other claims competes with the gold answers.",
              ]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {REPORT}")


if __name__ == "__main__":
    main()
