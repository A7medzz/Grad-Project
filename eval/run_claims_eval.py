"""F03/F04 validation on the real database → eval/reports/claims-validation.md

    python -I eval/run_claims_eval.py              # F04 context decisions + F03 on 12 documents (local LLM + baseline)
    python -I eval/run_claims_eval.py --docs 0     # F04 only (no model needed, ~10 s)

Part A (F04, context-aware matching): archived claims are perturbed in one context slot (number, year,
negation, country, hedging). A correct matcher labels the original check "related — different claim" for a
perturbed claim and "same claim" for the unperturbed one. Compared against the previous matcher
(Grad-Project-repo/core/nlp.py, if present) on the same cases.

Part B (F03): runs chunking → generation → grounding validation on real dataset documents without writing to the
database. These are automatic integrity measurements (located spans, rejected rewrites, unsupported numbers,
latency), NOT the human faithfulness/coverage ratings E3/E10 require. Development data only.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import random
import re
import sqlite3
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import claims, llm, nlp, store  # noqa: E402

REPORT = ROOT / "eval" / "reports" / "claims-validation.md"
OLD_NLP = ROOT.parent / "Grad-Project-repo" / "core" / "nlp.py"
AR_COUNTRIES = ["مصر", "السعودية", "العراق", "سوريا", "لبنان", "الأردن", "المغرب", "الجزائر", "تونس", "ليبيا", "السودان", "اليمن", "قطر", "الكويت", "تركيا", "إيران"]
EN_COUNTRIES = ["Egypt", "Saudi Arabia", "Iraq", "Syria", "Lebanon", "Jordan", "Morocco", "India", "China", "Russia", "Ukraine", "France", "Germany", "Iran", "Turkey", "Nigeria"]


def load_old_nlp():
    if not OLD_NLP.exists():
        return None
    spec = importlib.util.spec_from_file_location("old_nlp", OLD_NLP)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ Part A
def perturb(claim: str, lang: str, rng: random.Random) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    nums = [m for m in re.finditer(r"(?<![\d.,])\d{1,6}(?![\d.,])", claim) if not re.fullmatch(r"(1[5-9]|20)\d{2}", m.group())]
    if nums:
        m = nums[0]
        out["quantity"] = claim[:m.start()] + str(int(m.group()) * 2 + 3) + claim[m.end():]
    years = list(re.finditer(r"(?<!\d)(19[5-9]\d|20[0-2]\d)(?!\d)", claim))
    if years:
        m = years[0]
        out["year"] = claim[:m.start()] + str(int(m.group()) - 3) + claim[m.end():]
    out["negation"] = ("ليس صحيحاً أن " + claim) if lang == "ar" else ("It is not true that " + claim[0].lower() + claim[1:])
    countries = AR_COUNTRIES if lang == "ar" else EN_COUNTRIES
    for c in countries:
        if re.search(rf"(?<!\w){re.escape(c)}(?!\w)", claim):
            other = rng.choice([x for x in countries if x != c])
            out["country"] = re.sub(rf"(?<!\w){re.escape(c)}(?!\w)", other, claim, count=1)
            break
    out["hedged"] = ("ربما " + claim) if lang == "ar" else ("It might be that " + claim[0].lower() + claim[1:])
    return out


def decide(mod, ours: str, theirs: str) -> str:
    return mod.match_kind(mod.compare_slots(mod.extract_slots(ours), mod.extract_slots(theirs)))


def part_a(conn, n: int, seed: int = 7) -> dict:
    rng = random.Random(seed)
    old = load_old_nlp()
    rows = []
    for ds, lang in (("AraFacts", "ar"), ("AVeriTeC", "en")):
        rs = conn.execute("SELECT claim FROM fact_checks WHERE dataset = ? AND length(claim) BETWEEN 30 AND 300", (ds,)).fetchall()
        rows += [(r[0], lang, ds) for r in rng.sample(rs, min(n, len(rs)))]
    cases: dict[str, list] = {}
    for claim, lang, ds in rows:
        cases.setdefault("unchanged", []).append((claim, claim, "same_claim", lang))
        for kind, text in perturb(claim, lang, rng).items():
            if text and text != claim:
                cases.setdefault(kind, []).append((text, claim, "related_different", lang))
    out = {}
    for kind, items in cases.items():
        row = {"cases": len(items)}
        for name, mod in (("new", nlp), ("old", old)):
            if mod is None:
                continue
            correct = sum(decide(mod, a, b) == exp for a, b, exp, _ in items)
            row[name] = correct / len(items)
            for lang in ("ar", "en"):
                sub = [x for x in items if x[3] == lang]
                if sub:
                    row[f"{name}_{lang}"] = sum(decide(mod, a, b) == exp for a, b, exp, _ in sub) / len(sub)
        out[kind] = row
    # Entity equivalence across languages/forms must not create false contradictions.
    eq = [("فيضانات في مصر", "Floods hit Egypt"), ("قصف على غزة", "Strikes on Palestine"), ("1.5 million jobs", "1,500,000 وظيفة"),
          ("وزارة الصحة المصرية", "Egypt's health ministry"), ("2٫5 مليار دولار", "2.5 billion dollars"), ("منظمة الصحة العالمية تحذر", "WHO warns")]
    out["_equivalents"] = {name: sum(decide(m, a, b) == "same_claim" or all(c["status"] != "differs" for c in m.compare_slots(m.extract_slots(a), m.extract_slots(b)))
                                     for a, b in eq) / len(eq) for name, m in (("new", nlp), ("old", old)) if m}
    return out


# ------------------------------------------------------------------ Part B
def sample_docs(conn, n: int, seed: int = 11) -> list[tuple[str, str, str]]:
    rng = random.Random(seed)
    picks = []
    for ds, lang in (("AraStance", "ar"), ("AVeriTeC", "en")):
        rs = conn.execute("SELECT id, title FROM documents WHERE dataset = ? AND investigation_id IS NULL AND length(original_text) BETWEEN 1200 AND 9000",
                          (ds,)).fetchall()
        picks += [(r[0], r[1], lang) for r in rng.sample(rs, min(n // 2, len(rs)))]
    return picks


def run_doc(conn, vid: str, use_llm: bool) -> dict:
    rows = conn.execute("SELECT * FROM passages WHERE version_id = ? ORDER BY rid", (vid,)).fetchall()
    passages = [{"id": r["id"], "page": r["page"], "paragraph": r["paragraph"], "charStart": r["char_start"], "text": r["text"]} for r in rows]
    chunks = claims.chunk_passages(passages)[:claims.MAX_CHUNKS]
    raw_claims = raw_statements = 0
    st_all, cl_all, counts, methods, t0, toks = [], [], {"statementsDropped": 0, "claimsDropped": 0, "rewritesRejected": 0}, [], time.time(), 0
    for ch in chunks:
        raw, usage, m = claims.generate(ch, use_llm)
        methods.append(m); toks += usage.get("outputTokens") or 0
        raw_claims += len((raw.get("claims") or [])[:claims.MAX_CLAIMS_PER_CHUNK]); raw_statements += len(raw.get("summary") or [])
        st, cl, cnt = claims.validate(raw, ch)
        st_all += st; cl_all += cl
        for k in counts:
            counts[k] += cnt[k]
    return {"seconds": time.time() - t0, "chunks": len(chunks), "rawClaims": raw_claims, "rawStatements": raw_statements,
            "statements": st_all, "claims": cl_all, "methods": methods, "outputTokens": toks, **counts}


def summarise(results: list[dict]) -> dict:
    allc = [c for r in results for c in r["claims"]]
    alls = [s for r in results for s in r["statements"]]
    raw_c = sum(r["rawClaims"] for r in results)
    raw_s = sum(r["rawStatements"] for r in results)
    match = {k: sum(c["grounding"]["quoteMatch"] == k for c in allc) for k in ("exact", "normalized", "fuzzy")}
    return {
        "documents": len(results),
        "claimsRaw": raw_c, "claimsKept": len(allc), "claimsLocatedRate": len(allc) / raw_c if raw_c else None,
        "quoteMatch": match, "rewritesRejected": sum(r["rewritesRejected"] for r in results),
        "claimsWithAddedWords": sum(bool(c["grounding"]["addedTerms"]) for c in allc),
        "claimsPerDoc": len(allc) / max(1, len(results)),
        "kinds": {k: sum(c["kind"] == k for c in allc) for k in claims.CLAIM_KINDS},
        "statementsRaw": raw_s, "statementsKept": len(alls),
        "statementsWithUnsupportedNumbers": sum(bool(s["numbersNotInSource"]) for s in alls),
        "secondsPerDoc": statistics.mean(r["seconds"] for r in results) if results else None,
        "secondsPerChunk": sum(r["seconds"] for r in results) / max(1, sum(r["chunks"] for r in results)),
        "outputTokens": sum(r["outputTokens"] for r in results),
        "fallbackChunks": sum(m == "extractive_fallback" for r in results for m in r["methods"]),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--claims", type=int, default=300, help="archived claims per language for part A")
    ap.add_argument("--docs", type=int, default=12, help="documents for part B (half AR, half EN); 0 = skip")
    args = ap.parse_args()
    conn = sqlite3.connect(store.DB_PATH); conn.row_factory = sqlite3.Row
    report = {"date": time.strftime("%Y-%m-%d %H:%M"), "partA": part_a(conn, args.claims)}
    examples = []
    if args.docs:
        gen = llm.status(0)
        docs = sample_docs(conn, args.docs)
        report["generator"] = gen
        for label, use in (("extractive", False), ("llm", True)):
            if use and not gen["available"]:
                report[label] = {"skipped": gen["reason"]}
                continue
            res = []
            for i, (vid, title, lang) in enumerate(docs, 1):
                r = run_doc(conn, vid, use); r["lang"] = lang; r["title"] = title
                res.append(r)
                print(f"  {label} {i}/{len(docs)} {lang} {r['seconds']:.1f}s claims={len(r['claims'])}", flush=True)
            report[label] = {"all": summarise(res), "ar": summarise([r for r in res if r["lang"] == "ar"]),
                             "en": summarise([r for r in res if r["lang"] == "en"])}
            if use:
                for r in res[:1] + res[len(res) // 2: len(res) // 2 + 1]:
                    examples.append({"title": r["title"], "summary": [s["text"] for s in r["statements"][:3]],
                                     "claims": [{"text": c["text"], "quote": c["quote"], "kind": c["kind"], **c["grounding"]} for c in r["claims"][:4]]})
    report["examples"] = examples
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(to_md(report), encoding="utf-8")
    (REPORT.with_suffix(".json")).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {REPORT}")


def pct(v):
    return "—" if v is None else f"{100 * v:.1f}%"


def to_md(r: dict) -> str:
    L = [f"# F03 / F04 validation — {r['date']}", "",
         "Development measurements on the dataset database. Automatic integrity checks only; human faithfulness and",
         "coverage ratings (E3/E10) are still required before any quality claim.", "",
         "## Part A — F04 context decisions on perturbed archive claims", "",
         "Each archived claim (AraFacts AR, AVeriTeC EN) is changed in one slot. *Correct* = unchanged → same claim;",
         "perturbed → related — different claim. `old` = matcher before this change.", "",
         "| Case | n | new | old | new AR | new EN |", "|---|---|---|---|---|---|"]
    for k, v in r["partA"].items():
        if k.startswith("_"):
            continue
        L.append(f"| {k} | {v['cases']} | {pct(v.get('new'))} | {pct(v.get('old'))} | {pct(v.get('new_ar'))} | {pct(v.get('new_en'))} |")
    eq = r["partA"].get("_equivalents", {})
    L += ["", f"Equivalent expressions (AR↔EN entity, scaled numbers) not reported as contradictions: new {pct(eq.get('new'))}, old {pct(eq.get('old'))} (6 hand-made pairs).", ""]
    if "llm" in r or "extractive" in r:
        g = r.get("generator", {})
        L += ["## Part B — F03 summaries and claims", "", f"Generator: `{g.get('model')}` via {g.get('backend')} ({g.get('reason')}).", "",
              "| Measure | extractive (all) | LLM (all) | LLM AR | LLM EN |", "|---|---|---|---|---|"]
        e, l = r.get("extractive", {}).get("all", {}), r.get("llm", {}).get("all", {})
        la, le = r.get("llm", {}).get("ar", {}), r.get("llm", {}).get("en", {})
        def row(name, key, f=lambda x: "—" if x is None else (f"{x:.2f}" if isinstance(x, float) else str(x))):
            L.append(f"| {name} | {f(e.get(key))} | {f(l.get(key))} | {f(la.get(key))} | {f(le.get(key))} |")
        row("documents", "documents")
        row("claims proposed by generator", "claimsRaw")
        row("claims kept (span located)", "claimsKept")
        row("located rate", "claimsLocatedRate", lambda x: pct(x))
        row("claims / document", "claimsPerDoc")
        row("rewrites rejected (new number)", "rewritesRejected")
        row("claims with words not in source", "claimsWithAddedWords")
        row("summary statements kept / raw", "statementsKept")
        row("statements with numbers not in source", "statementsWithUnsupportedNumbers")
        row("seconds / document", "secondsPerDoc")
        row("seconds / chunk", "secondsPerChunk")
        row("fallback chunks (LLM error)", "fallbackChunks")
        if l:
            L += ["", f"LLM span matches: {l.get('quoteMatch')} · kinds: {l.get('kinds')} · output tokens: {l.get('outputTokens')}"]
        if e:
            L += [f"Extractive kinds: {e.get('kinds')}"]
    if r.get("examples"):
        L += ["", "## Examples (LLM)", ""]
        for ex in r["examples"]:
            L += [f"**{ex['title']}**", ""] + [f"- summary: {s}" for s in ex["summary"]]
            for c in ex["claims"]:
                flag = f" · words not in source: {', '.join(c['addedTerms'])}" if c["addedTerms"] else ""
                L.append(f"- claim ({c['kind']}, span {c['quoteMatch']}{', rewrite rejected' if c['rewriteRejected'] else ''}{flag}): {c['text']}")
            L.append("")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
