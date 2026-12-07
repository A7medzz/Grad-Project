"""Load the provided datasets into the platform database (the shared, public index).

  python -I scripts/load_datasets.py records   # tables + BM25 indexes (a few minutes)
  python -I scripts/load_datasets.py vectors   # multilingual embeddings (CPU, ~30-40 min, resumable)
  python -I scripts/load_datasets.py all

Search corpus (documents → passages, F01):
  AraStance articles (ar news, all splits, deduplicated by URL)      source_role = candidate_evidence
  AraFacts fact-check articles (ar, AraFacts_content.csv)             source_role = previous_check
  AVeriTeC evidence answers (en, extractive/abstractive, with URL)    source_role = candidate_evidence
Fact-check archive (F04):
  AraFacts v2 claims (18,598, ar) · SemEval-2025 T7 fact-checks (ara + eng) · AVeriTeC claims (en)

Unknown publication dates stay NULL. Licences: AraFacts and AVeriTeC are CC BY-NC 4.0.
"""
from __future__ import annotations

import ast
import csv
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
csv.field_size_limit(10**9)

from core import store  # noqa: E402
from core.nlp import detect_language, split_passages, tokenize  # noqa: E402

RAW = ROOT / "data" / "raw"
AF1 = RAW / "arafacts/AraFacts-master/Dataset/AraFacts"
AF2 = RAW / "arafacts/AraFacts-master/Dataset/AraFacts 2/AraFacts 2.csv"
AST = RAW / "arastance/arastance-main/data"
SEM = RAW / "semeval2025_task7/train_dev_sets/fact_checks.csv"
AVE = RAW / "averitec/AVeriTeC-main/data"


def lit(v):
    if not isinstance(v, str):
        return v
    if not v:
        return None
    try:
        return ast.literal_eval(v)
    except (ValueError, SyntaxError):
        return None


def norm_url(u: str | None) -> str | None:
    if not u:
        return None
    u = unquote(u.strip())
    m = re.match(r"https?://web\.archive\.org/web/\d+[^/]*/(.+)", u)
    if m:
        u = m.group(1)
    return u.rstrip("/")


def host(u: str | None) -> str:
    try:
        return urlsplit(norm_url(u) or "").hostname or "unknown"
    except ValueError:
        return "unknown"


def sha(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:16]


def read_csv(p: Path):
    with open(p, encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f)


class Loader:
    def __init__(self, conn):
        self.conn = conn
        self.now = store.now()
        self.doc_n = 0
        self.passage_n = 0

    def add_document(self, *, key: str, title: str, outlet: str, role: str, language: str, url: str | None,
                     published_at: str | None, text: str, dataset: str) -> None:
        vid = f"{dataset.lower()}:{key}"
        parts = split_passages(text)
        if not parts:
            return
        self.conn.execute(
            "INSERT OR IGNORE INTO documents(id, document_id, investigation_id, title, outlet, source_role, origin, language,"
            " canonical_url, published_at, retrieved_at, version, original_text, dataset, content_hash)"
            " VALUES (?,?,NULL,?,?,?,'dataset',?,?,?,?,1,?,?,?)",
            (vid, vid, title, outlet, role, language, url, published_at, self.now, text, dataset, sha(text)),
        )
        title_tokens = store.fts_text(tokenize(title))
        for i, p in enumerate(parts, 1):
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO passages(id, version_id, page, paragraph, char_start, char_end, text, language)"
                " VALUES (?,?,NULL,?,?,?,?,?)",
                (f"{vid}#p{i}", vid, i, p["start"], p["end"], p["text"], detect_language(p["text"])),
            )
            if cur.rowcount:
                self.conn.execute("INSERT INTO passages_fts(rowid, search, search_en, title) VALUES (?,?,?,?)",
                                  (cur.lastrowid, store.fts_text(tokenize(p["text"])), "", title_tokens))
                self.passage_n += 1
        self.doc_n += 1

    def add_fact_check(self, *, fid: str, claim: str, claim_en: str | None, language: str, publisher: str | None,
                       published_at: str | None, claim_date: str | None, verdict: str | None, url: str | None, dataset: str) -> None:
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO fact_checks(id, claim, claim_en, language, publisher, published_at, claim_date, verdict_original, url, dataset)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (fid, claim, claim_en, language, publisher, published_at, claim_date, verdict, url, dataset),
        )
        if cur.rowcount:
            self.conn.execute("INSERT INTO fact_checks_fts(rowid, search, search_en) VALUES (?,?,?)",
                              (cur.lastrowid, store.fts_text(tokenize(claim)), store.fts_text(tokenize(claim_en or ""))))


def load_records() -> None:
    conn = store.connect()
    # Replace only dataset records; private investigation content is left untouched.
    conn.execute("DELETE FROM passages_fts WHERE rowid IN (SELECT p.rid FROM passages p JOIN documents d ON d.id = p.version_id"
                 " WHERE d.investigation_id IS NULL)")
    conn.execute("DELETE FROM documents WHERE investigation_id IS NULL")  # cascades to passages
    conn.execute("DELETE FROM fact_checks_fts")
    conn.execute("DELETE FROM fact_checks")
    conn.commit()
    L = Loader(conn)
    t0 = time.time()

    # --- AraStance articles (news), dedupe by URL
    seen = set()
    for split in ("train", "dev", "test"):
        for line in open(AST / f"{split}.jsonl", encoding="utf-8"):
            o = json.loads(line)
            bodies, titles, urls = lit(o["article"]) or [], lit(o["article_title"]) or [], lit(o["article_url"]) or []
            for i, body in enumerate(bodies):
                url = norm_url(urls[i] if i < len(urls) else None)
                key = sha(url or str(body)[:200])
                if key in seen or not str(body).strip():
                    continue
                seen.add(key)
                L.add_document(key=key, title=str(titles[i] if i < len(titles) else "").strip() or host(url), outlet=host(url),
                               role="candidate_evidence", language="ar", url=url, published_at=None, text=str(body).strip(), dataset="AraStance")
    print(f"AraStance: {L.doc_n} articles, {L.passage_n} passages ({time.time() - t0:.0f}s)")

    # --- AraFacts fact-check articles (content) with v1 metadata
    meta = {r["ClaimID"]: r for r in read_csv(AF1 / "AraFacts.csv")}
    n0 = L.doc_n
    for r in read_csv(AF1 / "AraFacts_content.csv"):
        m = meta.get(r["ClaimID"])
        if not m or not r["content"].strip():
            continue
        L.add_document(key=r["ClaimID"], title=m["claim"].strip(), outlet=m["source"].strip(), role="previous_check", language="ar",
                       url=norm_url(m["source_url"]), published_at=(m["date"] or None) and m["date"][:10], text=r["content"].strip(), dataset="AraFacts")
    print(f"AraFacts articles: {L.doc_n - n0} ({time.time() - t0:.0f}s)")

    # --- AVeriTeC evidence answers (English)
    n0, ave = L.doc_n, []
    for split in ("train", "dev"):
        ave += [(split, i, c) for i, c in enumerate(json.load(open(AVE / f"{split}.json", encoding="utf-8")))]
    for split, i, c in ave:
        for qi, q in enumerate(lit(c.get("questions")) or []):
            for ai, a in enumerate(q.get("answers") or []):
                text = (a.get("answer") or "").strip()
                if a.get("answer_type") == "Boolean" or len(text) < 40:
                    continue
                url = norm_url(a.get("source_url"))
                L.add_document(key=f"{split}-{i}-{qi}-{ai}", title=q.get("question", "").strip(), outlet=host(url), role="candidate_evidence",
                               language="en", url=url, published_at=None, text=text, dataset="AVeriTeC")
    print(f"AVeriTeC evidence: {L.doc_n - n0} ({time.time() - t0:.0f}s)")
    conn.commit()

    # --- Fact-check archive
    for r in read_csv(AF2):
        if not r["claim"].strip():
            continue
        L.add_fact_check(fid=f"arafacts:{r['ClaimID']}", claim=r["claim"].strip(), claim_en=None, language="ar", publisher=r["source"].strip(),
                         published_at=(r["date"] or "")[:10] or None, claim_date=None, verdict=r["source_label"].strip() or None,
                         url=norm_url(r["source_url"]), dataset="AraFacts")
    print(f"AraFacts claims loaded ({time.time() - t0:.0f}s)")
    n = 0
    for r in read_csv(SEM):
        c = lit(r["claim"])
        if not c:
            continue
        lang = c[2][0][0] if c[2] else "und"
        if lang not in ("ara", "eng"):
            continue
        inst = lit(r["instances"]) or []
        ts, url = (inst[0] if inst else (None, None))
        published = datetime.fromtimestamp(ts, timezone.utc).date().isoformat() if ts else None
        title = lit(r["title"])
        claim = c[0].strip() or (title[0].strip() if title else "")
        if not claim:
            continue
        L.add_fact_check(fid=f"semeval:{r['fact_check_id']}", claim=claim, claim_en=c[1].strip() if lang == "ara" else None,
                         language="ar" if lang == "ara" else "en", publisher=host(url), published_at=published, claim_date=None,
                         verdict=None, url=norm_url(url), dataset="SemEval2025-T7")
        n += 1
    print(f"SemEval fact-checks (ara+eng): {n} ({time.time() - t0:.0f}s)")
    for split, i, c in ave:
        d = c.get("claim_date")
        try:
            claim_date = datetime.strptime(d, "%d-%m-%Y").date().isoformat() if d else None
        except ValueError:
            claim_date = None
        L.add_fact_check(fid=f"averitec:{split}:{i}", claim=c["claim"].strip(), claim_en=None, language="en",
                         publisher=host(c.get("fact_checking_article")), published_at=None, claim_date=claim_date,
                         verdict=c.get("label"), url=norm_url(c.get("fact_checking_article")), dataset="AVeriTeC")
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('records_loaded_at', ?)", (store.now(),))
    conn.commit()
    conn.execute("INSERT INTO passages_fts(passages_fts) VALUES ('optimize')")
    conn.execute("INSERT INTO fact_checks_fts(fact_checks_fts) VALUES ('optimize')")
    conn.commit()
    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("documents", "passages", "fact_checks")}
    print("done:", counts, f"({time.time() - t0:.0f}s)")


def load_vectors(chunk: int = 4096) -> None:
    import numpy as np
    from core.retrieval import VEC_DIR, embed

    conn = store.connect()
    VEC_DIR.mkdir(parents=True, exist_ok=True)
    jobs = {
        "fact_checks": "SELECT rid, claim AS t FROM fact_checks ORDER BY rid",
        "passages": "SELECT p.rid, d.title || '. ' || p.text AS t FROM passages p JOIN documents d ON d.id = p.version_id"
                    " WHERE d.investigation_id IS NULL ORDER BY p.rid",
    }
    for kind, sql in jobs.items():
        rows = conn.execute(sql).fetchall()
        final = VEC_DIR / f"{kind}.npz"
        part = VEC_DIR / f"{kind}.partial.npz"
        rids, vecs = np.zeros(0, np.int64), np.zeros((0, 384), np.float16)
        if part.exists():  # resume
            z = np.load(part)
            rids, vecs = z["rids"], z["vecs"]
        done = set(rids.tolist())
        todo = [r for r in rows if r["rid"] not in done]
        print(f"{kind}: {len(rows)} rows, {len(done)} already embedded")
        t0 = time.time()
        for s in range(0, len(todo), chunk):
            batch = todo[s:s + chunk]
            v = embed([r["t"][:1000] for r in batch], batch_size=128)
            rids = np.concatenate([rids, np.array([r["rid"] for r in batch], np.int64)])
            vecs = np.vstack([vecs, v])
            np.savez(part, rids=rids, vecs=vecs)
            rate = (s + len(batch)) / (time.time() - t0)
            print(f"  {kind}: {len(rids)}/{len(rows)}  {rate:.0f}/s  eta {(len(todo) - s - len(batch)) / rate / 60:.1f} min", flush=True)
        np.savez(final, rids=rids, vecs=vecs)
        if part.exists():
            part.unlink()
    conn.execute("DELETE FROM extra_vectors WHERE rid NOT IN (SELECT rid FROM passages) AND kind = 'passages'")
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('vectors_built_at', ?)", (store.now(),))
    conn.commit()
    print("vectors done")


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "all"
    if stage in ("records", "all"):
        load_records()
    if stage in ("vectors", "all"):
        load_vectors()
