"""Build small, fixed validation fixtures for F01 / F02 / F04 from the raw datasets.

Inputs (extracted from "Datasets & Embeddings/*.zip" into data/raw/):
  - AraFacts (CC BY-NC 4.0)             data/raw/arafacts/AraFacts-master/Dataset/...
  - AraStance (NLP4IF 2021)             data/raw/arastance/arastance-main/data/dev.jsonl
  - SemEval-2025 Task 7 train/dev       data/raw/semeval2025_task7/train_dev_sets/

Outputs: data/fixtures/{intake,search,prior_checks}.json
Run:     python -I scripts/build_fixtures.py         (from the Project folder)

Sampling is seeded so the fixtures are reproducible. These are development
checks, not the frozen final test sets described in the implementation plan.
"""
from __future__ import annotations

import ast
import csv
import json
import random
import re
import sys
from pathlib import Path

csv.field_size_limit(10**9)
sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "fixtures"
SEED = 13
MAX_DOC_CHARS = 1500

AF1 = RAW / "arafacts/AraFacts-master/Dataset/AraFacts"
AF2 = RAW / "arafacts/AraFacts-master/Dataset/AraFacts 2/AraFacts 2.csv"
AST = RAW / "arastance/arastance-main/data/dev.jsonl"
SEM = RAW / "semeval2025_task7/train_dev_sets"


def read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def lit(value: str):
    """SemEval stores Python literals as strings; AraStance already has JSON lists."""
    if not value:
        return None
    if not isinstance(value, str):
        return value
    try:
        return ast.literal_eval(value)
    except (ValueError, SyntaxError):
        return None


def clean(text: str) -> str:
    return re.sub(r"[ \t ]+", " ", text).strip()


# --------------------------------------------------------------------------- SemEval
def semeval_tables():
    fcs = {}
    for r in read_csv(SEM / "fact_checks.csv"):
        c = lit(r["claim"])
        if not c:
            continue
        lang = c[2][0][0] if c[2] else "und"
        fcs[r["fact_check_id"]] = {"orig": clean(c[0]), "en": clean(c[1]), "lang": lang}
    posts = {}
    for r in read_csv(SEM / "posts.csv"):
        t = lit(r["text"])
        o = lit(r["ocr"]) or []
        src = t if t and t[0].strip() else (o[0] if o else None)
        if not src:
            continue
        lang = src[2][0][0] if src[2] else "und"
        conf = src[2][0][1] if src[2] else 0.0
        posts[r["post_id"]] = {"orig": clean(src[0]), "en": clean(src[1]), "lang": lang, "conf": conf}
    return fcs, posts


def pairs(path: Path) -> list[tuple[str, str]]:
    return [(r["post_id"], r["fact_check_id"]) for r in read_csv(path)]


# --------------------------------------------------------------------------- F02 intake
def build_intake(rng: random.Random, posts: dict) -> dict:
    content = [r for r in read_csv(AF1 / "AraFacts_content.csv") if len(r["content"]) > 400]
    articles = []
    for r in rng.sample(content, 25):
        articles.append({"id": f"arafacts:{r['ClaimID']}", "dataset": "AraFacts_content", "lang": "ar", "text": r["content"].strip()})

    ast_lines = [json.loads(line) for line in open(AST, encoding="utf-8")]
    for o in rng.sample(ast_lines, 25):
        bodies = lit(o["article"]) or []
        if bodies:
            articles.append({"id": f"arastance:{o['filename']}#0", "dataset": "AraStance", "lang": "ar", "text": str(bodies[0]).strip()})

    en_posts = [(k, p) for k, p in posts.items() if p["lang"] == "eng" and p["conf"] >= 0.99 and len(p["orig"]) > 200]
    for k, p in rng.sample(en_posts, 25):
        articles.append({"id": f"semeval-post:{k}", "dataset": "SemEval2025T7 posts", "lang": "en", "text": p["orig"]})

    urls = set()
    for r in read_csv(AF2):
        for field in ("source_url", "claim_urls", "evidence_urls"):
            v = r.get(field) or ""
            found = re.findall(r"https?://[^\s'\",)]+", v)
            urls.update(found)
    real_urls = rng.sample(sorted(urls), 300)
    unsafe = [
        ("http://127.0.0.1/admin", "blocked"), ("http://localhost:8080/", "blocked"), ("http://10.0.0.5/", "blocked"),
        ("http://192.168.1.1/router", "blocked"), ("http://172.16.0.9/", "blocked"), ("http://172.31.255.1/", "blocked"),
        ("http://169.254.169.254/latest/meta-data/", "blocked"), ("http://[::1]/", "blocked"), ("http://0.0.0.0/", "blocked"),
        ("http://metadata.google.internal/computeMetadata/v1/", "blocked"),
        ("file:///etc/passwd", "scheme"), ("ftp://example.com/file.pdf", "scheme"), ("javascript:alert(1)", "scheme"),
        ("gopher://example.com/", "scheme"), ("data:text/html,hi", "scheme"),
        ("not a url", "invalid"), ("http//missing-colon.example", "invalid"), ("", "invalid"),
        # Look private but are public names — must NOT be blocked.
        ("https://localhost-news.example/story", "ok"), ("https://10news.example/", "ok"), ("https://my172.example/", "ok"),
    ]
    return {
        "articles": articles,
        "urls": [{"url": u, "expected": "ok"} for u in real_urls] + [{"url": u, "expected": e} for u, e in unsafe],
    }


# --------------------------------------------------------------------------- F01 search
def build_search(rng: random.Random, fcs: dict, posts: dict) -> dict:
    # (a) AraStance evidence retrieval, AR→AR: claim → its related news articles.
    docs, queries = [], []
    for li, line in enumerate(open(AST, encoding="utf-8")):
        o = json.loads(line)
        bodies = lit(o["article"]) or []
        titles = lit(o["article_title"]) or [""] * len(bodies)
        stances = lit(o["stance"]) or []
        rel = []
        for ai, body in enumerate(bodies):
            did = f"ast-{li}-{ai}"
            docs.append({"id": did, "lang": "ar", "text": clean(f"{titles[ai] if ai < len(titles) else ''}\n{str(body)[:MAX_DOC_CHARS]}")})
            if ai < len(stances) and stances[ai] != "Unrelated":
                rel.append(did)
        if rel:
            queries.append({"id": f"astq-{li}", "lang": "ar", "text": clean(o["claim"]), "relevant": rel})
    arastance = {"source": "AraStance dev (relevant = Agree/Disagree/Discuss)", "docs": docs, "queries": queries}

    # (b) Four language directions from SemEval Arabic train pairs. English sides are the
    # dataset's machine translations (Google Translate) — a proxy, flagged in the report.
    ar_pairs = [(p, f) for p, f in pairs(SEM / "pairs.csv") if posts.get(p, {}).get("lang") == "ara" and fcs.get(f, {}).get("lang") == "ara"]
    rng.shuffle(ar_pairs)
    chosen = ar_pairs[:150]
    gold_fc = sorted({f for _, f in chosen})
    pool = [k for k, v in fcs.items() if v["lang"] == "ara" and k not in set(gold_fc)]
    fc_ids = gold_fc + rng.sample(pool, 1500)
    directions = {}
    for name, qside, dside in (("AR→AR", "orig", "orig"), ("AR→EN", "orig", "en"), ("EN→AR", "en", "orig"), ("EN→EN", "en", "en")):
        directions[name] = {
            "docs": [{"id": f, "text": fcs[f][dside][:MAX_DOC_CHARS]} for f in fc_ids],
            "queries": [{"id": p, "text": posts[p][qside][:MAX_DOC_CHARS], "relevant": [f]} for p, f in chosen],
        }
    return {"arastance": arastance, "directions": {"source": "SemEval-2025 T7 train, Arabic posts ↔ Arabic fact-checks; EN = provided MT", "sets": directions}}


# --------------------------------------------------------------------------- F04 prior checks
def build_prior(rng: random.Random, fcs: dict, posts: dict) -> dict:
    # (a) AraFacts: how a claim circulated (description) → the checked claim.
    af = [r for r in read_csv(AF2) if r["claim"].strip() and len(r["description"]) > 80]
    rng.shuffle(af)
    q_rows = af[:200]
    archive_rows = q_rows + af[200:3200]
    rng.shuffle(archive_rows)
    first_sentence = lambda s: re.split(r"(?<=[.!؟?])\s", clean(s))[0][:400]
    arafacts = {
        "source": "AraFacts v2 (CC BY-NC 4.0): query = first sentence of description, gold = same ClaimID",
        "archive": [{"id": r["ClaimID"], "claim": clean(r["claim"]), "publisher": r["source"], "date": r["date"][:10],
                     "verdict": r["source_label"].strip(), "url": r["source_url"]} for r in archive_rows],
        "queries": [{"id": f"q-{r['ClaimID']}", "text": first_sentence(r["description"]), "relevant": [r["ClaimID"]]} for r in q_rows],
    }

    # (b) SemEval monolingual dev (original languages, no translation).
    tasks = json.load(open(SEM / "tasks.json", encoding="utf-8"))
    dev = {}
    for p, f in pairs(SEM / "pairs_dev_monolingual.csv"):
        dev.setdefault(p, []).append(f)
    semeval = {}
    for lang, code, n_q, n_pool in (("ar", "ara", 78, 3000), ("en", "eng", 150, 3000)):
        dev_posts = [p for p in tasks["monolingual"][code]["posts_dev"] if str(p) in dev and str(p) in posts]
        dev_posts = rng.sample(dev_posts, min(n_q, len(dev_posts)))
        gold = sorted({f for p in dev_posts for f in dev[str(p)] if f in fcs})
        pool = [str(f) for f in tasks["monolingual"][code]["fact_checks"] if str(f) in fcs and str(f) not in set(gold)]
        ids = gold + rng.sample(pool, n_pool)
        semeval[lang] = {
            "archive": [{"id": f, "claim": fcs[f]["orig"][:MAX_DOC_CHARS]} for f in ids],
            "queries": [{"id": str(p), "text": posts[str(p)]["orig"][:MAX_DOC_CHARS], "relevant": [f for f in dev[str(p)] if f in fcs]} for p in dev_posts],
        }

    # (c) Claims with numbers/years for context-slot (improvement A) perturbation tests.
    with_numbers = [r for r in af if re.search(r"[0-9٠-٩]", r["claim"])]
    slots = [{"id": r["ClaimID"], "claim": clean(r["claim"])} for r in rng.sample(with_numbers, 200)]
    gold_pairs = []
    for p, fl in dev.items():
        for f in fl:
            if posts.get(p, {}).get("lang") in ("ara", "eng") and f in fcs and re.search(r"\d", posts[p]["orig"]) and re.search(r"\d", fcs[f]["orig"]):
                gold_pairs.append({"post": posts[p]["orig"][:600], "factCheck": fcs[f]["orig"][:600], "lang": posts[p]["lang"]})
    return {"arafacts": arafacts, "semeval": semeval, "slotClaims": slots, "goldPairsWithNumbers": gold_pairs[:150]}


def main() -> None:
    for p in (AF1, AF2, AST, SEM):
        if not p.exists():
            sys.exit(f"missing input: {p} — extract the dataset zips into data/raw first")
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    fcs, posts = semeval_tables()
    outputs = {
        "intake.json": build_intake(rng, posts),
        "search.json": build_search(rng, fcs, posts),
        "prior_checks.json": build_prior(rng, fcs, posts),
    }
    for name, data in outputs.items():
        data["_meta"] = {"seed": SEED, "builder": "scripts/build_fixtures.py"}
        path = OUT / name
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        print(f"{name}: {path.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
