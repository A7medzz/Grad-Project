"""Measure the real backend (SQLite BM25 + multilingual vectors + RRF) on dataset queries.

    python -I eval/run_backend_eval.py          (after scripts/load_datasets.py all)

Query sets (queries are never documents in the index):
  F01  AraStance dev+test claims → their related articles (Agree/Disagree/Discuss)        AR→AR
  F01  AVeriTeC dev claims → their evidence answers                                        EN→EN
  F04  SemEval dev posts (monolingual ara / eng) → previously fact-checked claims          AR→AR, EN→EN
  F04  SemEval Arabic dev posts given in English (dataset MT) → the Arabic fact-check      EN→AR
  F04  AraFacts descriptions (first sentence) → the archived claim                         AR→AR
Writes eval/reports/backend-validation.{md,json}."""
from __future__ import annotations

import ast
import csv
import hashlib
import json
import random
import re
import sys
import time
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
csv.field_size_limit(10**9)

import numpy as np  # noqa: E402

from core import services, store  # noqa: E402
from core.retrieval import fts_query, rrf  # noqa: E402

RAW = ROOT / "data" / "raw"
OUT = ROOT / "eval" / "reports"
rng = random.Random(7)


def lit(v):
    if not isinstance(v, str):
        return v
    try:
        return ast.literal_eval(v) if v else None
    except (ValueError, SyntaxError):
        return None


def norm_url(u):
    if not u:
        return None
    u = unquote(u.strip())
    m = re.match(r"https?://web\.archive\.org/web/\d+[^/]*/(.+)", u)
    return (m.group(1) if m else u).rstrip("/")


def sha(s):
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:16]


# ----------------------------------------------------------------- query sets
def arastance_queries():
    qs = []
    for split in ("dev", "test"):
        for line in open(RAW / f"arastance/arastance-main/data/{split}.jsonl", encoding="utf-8"):
            o = json.loads(line)
            urls, stances, bodies = lit(o["article_url"]) or [], lit(o["stance"]) or [], lit(o["article"]) or []
            rel = {f"arastance:{sha(norm_url(urls[i]) or str(bodies[i])[:200])}" for i in range(len(bodies)) if i < len(stances) and stances[i] != "Unrelated"}
            if rel:
                qs.append({"text": o["claim"], "relevant": rel})
    return qs


def averitec_queries(conn):
    data = json.load(open(RAW / "averitec/AVeriTeC-main/data/dev.json", encoding="utf-8"))
    qs = []
    for i, c in enumerate(data):
        rel = {r[0] for r in conn.execute("SELECT id FROM documents WHERE id LIKE ?", (f"averitec:dev-{i}-%",))}
        if rel:
            qs.append({"text": c["claim"], "relevant": rel})
    return qs


def semeval_queries():
    S = RAW / "semeval2025_task7/train_dev_sets"
    tasks = json.load(open(S / "tasks.json", encoding="utf-8"))
    gold = {}
    for r in csv.DictReader(open(S / "pairs_dev_monolingual.csv", encoding="utf-8")):
        gold.setdefault(r["post_id"], set()).add(f"semeval:{r['fact_check_id']}")
    posts = {}
    for r in csv.DictReader(open(S / "posts.csv", encoding="utf-8")):
        t = lit(r["text"])
        o = lit(r["ocr"]) or []
        src = t if t and t[0].strip() else (o[0] if o else None)
        if src:
            posts[r["post_id"]] = src
    out = {}
    for code, lang in (("ara", "ar"), ("eng", "en")):
        ids = [str(p) for p in tasks["monolingual"][code]["posts_dev"] if str(p) in gold and str(p) in posts]
        out[lang] = [{"text": posts[p][0][:1500], "relevant": gold[p]} for p in ids]
        if code == "ara":
            out["en→ar"] = [{"text": posts[p][1][:1500], "relevant": gold[p]} for p in ids]
    return out


def arafacts_queries():
    rows = [r for r in csv.DictReader(open(RAW / "arafacts/AraFacts-master/Dataset/AraFacts 2/AraFacts 2.csv", encoding="utf-8"))
            if r["claim"].strip() and len(r["description"]) > 80]
    rng.shuffle(rows)
    first = lambda s: re.split(r"(?<=[.!؟?])\s", re.sub(r"\s+", " ", s).strip())[0][:400]
    return [{"text": first(r["description"]), "relevant": {f"arafacts:{r['ClaimID']}"}} for r in rows[:300]]


# ----------------------------------------------------------------- runners
def metrics(ranked_lists, queries, latencies):
    s1 = s10 = mrr = 0.0
    for top, q in zip(ranked_lists, queries):
        hit = next((i for i, x in enumerate(top[:10]) if x in q["relevant"]), None)
        if hit == 0:
            s1 += 1
        if hit is not None:
            s10 += 1
            mrr += 1 / (hit + 1)
    n = max(1, len(queries))
    return {"queries": len(queries), "S@1": round(s1 / n, 3), "S@10": round(s10 / n, 3), "MRR@10": round(mrr / n, 3),
            "p50_ms": round(float(np.percentile(latencies, 50)), 1) if latencies else None,
            "p95_ms": round(float(np.percentile(latencies, 95)), 1) if latencies else None}


def passage_doc_ranker(conn, inv_id):
    def run(text, mode):
        res = services.search_passages(conn, inv_id, text, {"languages": ["ar", "en"], "includeUnknownDates": True, "scope": "all"}, k=50) if mode == "hybrid" else None
        docs = []
        if mode == "hybrid":
            for r in res["results"]:
                if r["document"]["id"] not in docs:
                    docs.append(r["document"]["id"])
            return docs
        rids = []
        if mode == "bm25":
            q = fts_query(text)
            rids = [r[0] for r in conn.execute("SELECT rowid FROM passages_fts WHERE passages_fts MATCH ? ORDER BY bm25(passages_fts, 1.0, 0.6, 0.4) LIMIT 50", (q,))] if q else []
        else:
            rids = [rid for rid, _ in services.ENGINE.passages.search(services.ENGINE.embed_query(text), 50)]
        for rid in rids:
            d = conn.execute("SELECT version_id FROM passages WHERE rid = ?", (rid,)).fetchone()[0]
            if d not in docs:
                docs.append(d)
        return docs
    return run


def fact_check_ranker(conn):
    def ids(rids):
        return [conn.execute("SELECT id FROM fact_checks WHERE rid = ?", (r,)).fetchone()[0] for r in rids]

    def run(text, mode):
        q = fts_query(text)
        lex = [r[0] for r in conn.execute("SELECT rowid FROM fact_checks_fts WHERE fact_checks_fts MATCH ? ORDER BY bm25(fact_checks_fts, 1.0, 0.8) LIMIT 100", (q,))] if q else []
        if mode == "bm25":
            return ids(lex[:10])
        sem = [rid for rid, _ in services.ENGINE.fact_checks.search(services.ENGINE.embed_query(text), 100)]
        if mode == "dense":
            return ids(sem[:10])
        return ids([rid for rid, _ in rrf(lex, sem)[:10]])
    return run


def evaluate(name, queries, run, modes=("bm25", "dense", "hybrid")):
    out = {}
    for mode in modes:
        lists, lat = [], []
        for q in queries:
            t0 = time.perf_counter()
            lists.append(run(q["text"], mode))
            lat.append((time.perf_counter() - t0) * 1000)
        out[mode] = metrics(lists, queries, lat)
    print(name, json.dumps(out))
    return out


def gate_calibration(conn, queries):
    """Cosine of the correct fact-check vs. the best wrong one, to choose FACT_CHECK_MIN_COSINE."""
    gold_cos, top_wrong = [], []
    for q in queries:
        qv = services.ENGINE.embed_query(q["text"]).astype(np.float32)
        hits = services.ENGINE.fact_checks.search(qv, 20)
        rid_ids = {rid: conn.execute("SELECT id FROM fact_checks WHERE rid = ?", (rid,)).fetchone()[0] for rid, _ in hits}
        g = [s for rid, s in hits if rid_ids[rid] in q["relevant"]]
        w = [s for rid, s in hits if rid_ids[rid] not in q["relevant"]]
        if g:
            gold_cos.append(max(g))
        if w:
            top_wrong.append(w[0])
    table = {}
    for tau in (0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7):
        table[str(tau)] = {"goldKept": round(float(np.mean(np.array(gold_cos) >= tau)), 3) if gold_cos else None,
                           "bestWrongShown": round(float(np.mean(np.array(top_wrong) >= tau)), 3) if top_wrong else None}
    return {"goldInTop20": len(gold_cos), "queries": len(queries), "byThreshold": table}


def main():
    conn = store.connect()
    services.ENGINE.refresh(conn)
    if not services.ENGINE.dense_ready:
        sys.exit("vectors missing — run: python -I scripts/load_datasets.py vectors")
    inv = conn.execute("SELECT id FROM investigations LIMIT 1").fetchone()
    inv_id = inv[0] if inv else services.create_investigation(conn, "Evaluation")["id"]
    report = {"generatedAt": store.now(), "database": services.stats(conn), "gateThreshold": services.FACT_CHECK_MIN_COSINE}

    pr = passage_doc_ranker(conn, inv_id)
    report["F01_arastance"] = evaluate("F01 AraStance", arastance_queries(), pr)
    report["F01_averitec"] = evaluate("F01 AVeriTeC", averitec_queries(conn), pr)

    fr = fact_check_ranker(conn)
    sem = semeval_queries()
    report["F04_semeval_ar"] = evaluate("F04 SemEval AR", sem["ar"], fr)
    report["F04_semeval_en"] = evaluate("F04 SemEval EN", rng.sample(sem["en"], min(300, len(sem["en"]))), fr)
    report["F04_semeval_en_to_ar"] = evaluate("F04 SemEval EN→AR", sem["en→ar"], fr)
    af = arafacts_queries()
    report["F04_arafacts"] = evaluate("F04 AraFacts", af, fr)
    report["F04_gate"] = gate_calibration(conn, sem["ar"] + rng.sample(sem["en"], min(200, len(sem["en"]))) + af[:150])
    print("gate", json.dumps(report["F04_gate"]))

    # End-to-end check through the service the API calls (gate + slots + dedupe).
    # The service collapses copies of the same check across datasets, so a hit is the gold id OR the same claim text.
    e2e = []
    for q in sem["ar"] + af[:150] + rng.sample(sem["en"], min(150, len(sem["en"]))):
        gold_keys = {services.claim_key(r[0]) for r in conn.execute(f"SELECT claim FROM fact_checks WHERE id IN ({','.join('?' * len(q['relevant']))})", list(q["relevant"]))}
        t0 = time.perf_counter()
        res = services.search_fact_checks(conn, q["text"], None)
        found = any(m["factCheck"]["id"] in q["relevant"] or services.claim_key(m["factCheck"]["claim"]) in gold_keys for m in res)
        e2e.append({"found": found, "shown": len(res), "ms": (time.perf_counter() - t0) * 1000})
    report["F04_service"] = {"queries": len(e2e), "goldShown": round(sum(x["found"] for x in e2e) / len(e2e), 3),
                             "avgShown": round(sum(x["shown"] for x in e2e) / len(e2e), 2),
                             "p50_ms": round(float(np.percentile([x["ms"] for x in e2e], 50)), 1)}
    print("service", report["F04_service"])

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "backend-validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "backend-validation.md").write_text(to_md(report), encoding="utf-8")
    print("wrote", OUT / "backend-validation.md")


def to_md(r):
    def table(rows):
        lines = ["| Set | Ranker | Queries | S@1 | S@10 | MRR@10 | p50 ms | p95 ms |", "|---|---|---|---|---|---|---|---|"]
        for name, res in rows:
            for mode, m in res.items():
                lines.append(f"| {name} | {mode} | {m['queries']} | {m['S@1']} | {m['S@10']} | {m['MRR@10']} | {m['p50_ms']} | {m['p95_ms']} |")
        return "\n".join(lines)
    db = r["database"]
    gate = "\n".join(f"| {t} | {v['goldKept']} | {v['bestWrongShown']} |" for t, v in r["F04_gate"]["byThreshold"].items())
    return f"""# Backend validation — real dataset database

Generated {r['generatedAt']} by `eval/run_backend_eval.py`.

Database: {db['passages']:,} searchable passages from {db['documents']}; fact-check archive {db['factChecks']};
semantic vectors: {db['semanticIndex']}.
Ranking: SQLite FTS5 BM25 + `paraphrase-multilingual-MiniLM-L12-v2` cosine, fused with RRF (k=60).
"Doc" metrics count a hit when any passage of a relevant document is in the top 10 distinct documents.

## F01 search (passages → documents)
{table([('AraStance claim → related articles (AR→AR)', r['F01_arastance']), ('AVeriTeC claim → evidence (EN→EN)', r['F01_averitec'])])}

## F04 previous fact-checks
{table([('SemEval post → fact-check (AR→AR)', r['F04_semeval_ar']), ('SemEval post → fact-check (EN→EN)', r['F04_semeval_en']),
        ('SemEval Arabic post in English → Arabic fact-check (EN→AR)', r['F04_semeval_en_to_ar']), ('AraFacts description → claim (AR→AR)', r['F04_arafacts'])])}

### Similarity gate (FACT_CHECK_MIN_COSINE = {r['gateThreshold']})
Share of correct fact-checks kept vs. share of queries whose best *wrong* candidate would also be shown.

| Threshold | Correct kept | Best wrong shown |
|---|---|---|
{gate}

Through the API service (gate + slot comparison + URL de-duplication): `{r['F04_service']}`

Caveats: SemEval EN side of EN→AR is the dataset's machine translation. Precision of "no previous check" for
claims that are truly absent from the archive is not measured here (no labelled negatives in these datasets).
"""


if __name__ == "__main__":
    main()
