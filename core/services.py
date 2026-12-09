"""Use cases shared by the API and workers: investigations, intake jobs, search, prior checks."""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import intake, store
from .nlp import RELATIONS, compare_slots, extract_slots, match_kind, match_relation, tokenize, verdict_label
from .retrieval import STOPWORDS, VEC_DIR, DenseIndex, embed, fts_query, rrf

# Fact-check gate, calibrated on SemEval dev + AraFacts (eval report, 305 correct / 3,955 wrong candidates):
# MiniLM cosine alone does not separate right from wrong (unrelated claims score 0.52–0.77), so a candidate is
# shown when ≥15% of the claim's content words occur in it (original or dataset translation) OR cosine ≥ 0.80.
# Keeps 81% of correct matches, drops ~51% of wrong ones, and rejects clearly unrelated claims.
FACT_CHECK_MIN_TERM_OVERLAP = 0.15
FACT_CHECK_MIN_COSINE = 0.80
FACT_CHECK_CANDIDATES = 20
FACT_CHECK_MIN_SHARED_TERMS = 2  # one shared word is not enough evidence of the same topic


def claim_key(claim: str) -> str:
    return " ".join(t for t in tokenize(claim) if t not in STOPWORDS)[:200]


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


# =============================================================== serialisation
def investigation_json(r, document_count: int) -> dict:
    return {"id": r["id"], "title": r["title"], "notes": r["notes"], "revision": r["revision"],
            "updatedAt": r["updated_at"], "documentCount": document_count}


def document_json(r, with_text: bool = True) -> dict:
    return {
        "id": r["id"], "documentId": r["document_id"], "investigationId": r["investigation_id"], "title": r["title"],
        "outlet": r["outlet"], "sourceRole": r["source_role"], "origin": r["origin"], "language": r["language"],
        "canonicalUrl": r["canonical_url"], "fileName": r["file_name"], "pageCount": r["page_count"],
        "publishedAt": r["published_at"], "retrievedAt": r["retrieved_at"], "version": r["version"],
        "originalText": r["original_text"] if with_text else "", "dataset": r["dataset"],
    }


def passage_json(r) -> dict:
    return {"id": r["id"], "versionId": r["version_id"], "page": r["page"], "paragraph": r["paragraph"],
            "charStart": r["char_start"], "charEnd": r["char_end"], "text": r["text"], "normalizedText": "",
            "language": r["language"]}


def job_json(r) -> dict:
    return {"id": r["id"], "investigationId": r["investigation_id"], "inputKind": r["input_kind"], "label": r["label"],
            "state": r["state"], "progress": r["progress"], "outcome": r["outcome"], "messageKey": r["message_key"],
            "documentId": r["document_id"], "createdAt": r["created_at"]}


# =============================================================== search engine
class Engine:
    """Holds dense indexes in memory; BM25 lives in SQLite FTS5."""

    def __init__(self):
        self.lock = threading.RLock()
        self.passages: DenseIndex | None = None
        self.fact_checks: DenseIndex | None = None
        self._mtimes: tuple = ()
        self.embed_lock = threading.Lock()

    def _vector_mtimes(self) -> tuple:
        return tuple((VEC_DIR / f"{k}.npz").stat().st_mtime if (VEC_DIR / f"{k}.npz").exists() else 0 for k in ("passages", "fact_checks"))

    def refresh(self, conn) -> None:
        """(Re)load vectors when the files change, e.g. after the background build finishes."""
        m = self._vector_mtimes()
        with self.lock:
            if m == self._mtimes and self.passages is not None:
                return
            self.passages = DenseIndex.load(conn, "passages")
            self.fact_checks = DenseIndex.load(conn, "fact_checks")
            self._passage_meta(conn)
            self._fc_pos = {int(r): i for i, r in enumerate(self.fact_checks.rids)}
            self._mtimes = m

    def _passage_meta(self, conn) -> None:
        rows = conn.execute("SELECT p.rid, d.language, d.published_at IS NOT NULL AS dated, d.investigation_id FROM passages p"
                            " JOIN documents d ON d.id = p.version_id").fetchall()
        meta = {r["rid"]: (r["language"], bool(r["dated"]), r["investigation_id"] or "") for r in rows}
        rids = self.passages.rids
        self.p_lang = np.array([meta.get(int(r), ("?", False, "?"))[0] for r in rids], dtype=object)
        self.p_dated = np.array([meta.get(int(r), ("?", False, "?"))[1] for r in rids], dtype=bool)
        self.p_inv = np.array([meta.get(int(r), ("?", False, "?"))[2] for r in rids], dtype=object)

    @property
    def dense_ready(self) -> bool:
        # Ready only when the bulk dataset vectors exist; a few vectors for private uploads don't count.
        return all(m > 0 for m in self._mtimes) and self.passages is not None and self.fact_checks is not None

    def embed_query(self, text: str) -> np.ndarray:
        with self.embed_lock:
            return embed([text])[0]

    def add_passages(self, conn, rows: list[dict], language: str, investigation_id: str) -> None:
        if not rows:
            return
        with self.embed_lock:
            vecs = embed([r["text"] for r in rows])
        with self.lock:
            if self.passages is None:
                self.refresh(conn)
            self.passages.add(conn, [r["rid"] for r in rows], vecs)
            self.p_lang = np.concatenate([self.p_lang, np.array([language] * len(rows), dtype=object)])
            self.p_dated = np.concatenate([self.p_dated, np.zeros(len(rows), dtype=bool)])
            self.p_inv = np.concatenate([self.p_inv, np.array([investigation_id] * len(rows), dtype=object)])

    def remove_investigation(self, investigation_id: str) -> None:
        with self.lock:
            if self.passages is None:
                return
            keep = self.p_inv != investigation_id
            self.passages.rids, self.passages.vecs = self.passages.rids[keep], self.passages.vecs[keep]
            self.p_lang, self.p_dated, self.p_inv = self.p_lang[keep], self.p_dated[keep], self.p_inv[keep]


ENGINE = Engine()


def _lang_values(languages: list[str]) -> list[str]:
    vals = [l for l in languages if l in ("ar", "en")]
    if set(vals) == {"ar", "en"}:
        vals += ["mixed", "unknown"]
    return vals or ["ar", "en"]


def search_passages(conn, investigation_id: str, query: str, filters: dict, k: int = 20) -> dict:
    get_investigation_row(conn, investigation_id)
    ENGINE.refresh(conn)
    langs = _lang_values(filters.get("languages") or ["ar", "en"])
    include_unknown = bool(filters.get("includeUnknownDates", True))
    only_inv = filters.get("scope") == "investigation"

    where = ["d.language IN (%s)" % ",".join("?" * len(langs))]
    params: list = list(langs)
    if only_inv:
        where.append("d.investigation_id = ?"); params.append(investigation_id)
    else:
        where.append("(d.investigation_id IS NULL OR d.investigation_id = ?)"); params.append(investigation_id)
    if not include_unknown:
        where.append("d.published_at IS NOT NULL")

    lexical: list[int] = []
    q = fts_query(query)
    if q:
        lexical = [r[0] for r in conn.execute(
            "SELECT p.rid FROM passages_fts JOIN passages p ON p.rid = passages_fts.rowid JOIN documents d ON d.id = p.version_id"
            f" WHERE passages_fts MATCH ? AND {' AND '.join(where)} ORDER BY bm25(passages_fts, 1.0, 0.6, 0.4) LIMIT 100",
            [q, *params]).fetchall()]

    semantic: list[int] = []
    sem_scores: dict[int, float] = {}
    failed: list[str] = []
    if ENGINE.dense_ready and query.strip():
        with ENGINE.lock:
            allowed = np.isin(ENGINE.p_lang, langs)
            allowed &= (ENGINE.p_inv == investigation_id) if only_inv else ((ENGINE.p_inv == "") | (ENGINE.p_inv == investigation_id))
            if not include_unknown:
                allowed &= ENGINE.p_dated
            hits = ENGINE.passages.search(ENGINE.embed_query(query), 100, allowed)
        semantic = [rid for rid, _ in hits]
        sem_scores = dict(hits)
    else:
        failed.append("semantic-index")

    lex_rank = {rid: i + 1 for i, rid in enumerate(lexical)}
    results, seen_docs = [], set()
    for rid, _ in rrf(lexical, semantic):
        if len(results) >= k:
            break
        p = conn.execute("SELECT * FROM passages WHERE rid = ?", (rid,)).fetchone()
        if not p or p["version_id"] in seen_docs:  # best passage per document only
            continue
        d = conn.execute("SELECT * FROM documents WHERE id = ?", (p["version_id"],)).fetchone()
        if not d:
            continue
        seen_docs.add(p["version_id"])
        rank = len(results) + 1
        results.append({"passage": passage_json(p), "document": document_json(d, with_text=False), "rank": rank,
                        "signals": {"keywordRank": lex_rank.get(rid), "semanticScore": round(sem_scores[rid], 3) if rid in sem_scores else None}})
    return {"results": results, "partial": bool(failed), "failedConnectors": failed}


def merge_slots(claim: str, overrides: dict | None) -> dict:
    """Server-side slots for the claim, with the user's edits applied on top. An edited entity replaces the
    detected entity list (it is resolved through the gazetteer at comparison time)."""
    ours = extract_slots(claim)
    for k, v in (overrides or {}).items():
        if k in ours and v is not None or k in ("date", "quantity", "entity"):
            ours[k] = v
    if overrides and "entity" in overrides and "entities" not in overrides:
        ours["entities"] = None
    if overrides and "quantity" in overrides and "quantities" not in overrides:
        ours["quantities"] = [overrides["quantity"]] if overrides["quantity"] else []
    return ours


def search_fact_checks(conn, claim: str, slots: dict | None, k: int = 10) -> list[dict]:
    ENGINE.refresh(conn)
    ours = merge_slots(claim, slots)
    q = fts_query(claim)
    lexical = [r[0] for r in conn.execute(
        "SELECT rowid FROM fact_checks_fts WHERE fact_checks_fts MATCH ? ORDER BY bm25(fact_checks_fts, 1.0, 0.8) LIMIT 100", (q,)).fetchall()] if q else []
    semantic, cos = [], {}
    if ENGINE.dense_ready:
        qv = ENGINE.embed_query(claim)
        with ENGINE.lock:
            hits = ENGINE.fact_checks.search(qv, 100)
            for rid in lexical:  # cosine for lexical-only candidates too, so the gate is uniform
                pos = ENGINE._fc_pos.get(rid)
                if pos is not None:
                    cos[rid] = float(ENGINE.fact_checks.vecs[pos].astype(np.float32) @ qv.astype(np.float32))
        semantic = [rid for rid, _ in hits]
        cos.update(dict(hits))
    qterms = set(tokenize(claim)) - STOPWORDS
    out, seen_urls = [], set()
    # Only the best-ranked candidates are gated: scanning deeper always finds some claim sharing a word.
    for rid, _ in rrf(lexical, semantic)[:FACT_CHECK_CANDIDATES]:
        r = conn.execute("SELECT * FROM fact_checks WHERE rid = ?", (rid,)).fetchone()
        if not r:
            continue
        terms = (set(tokenize(r["claim"])) | set(tokenize(r["claim_en"] or ""))) - STOPWORDS
        shared = len(qterms & terms)
        lexical_ok = shared >= min(FACT_CHECK_MIN_SHARED_TERMS, len(qterms)) and shared / max(1, len(qterms)) >= FACT_CHECK_MIN_TERM_OVERLAP
        if not lexical_ok and cos.get(rid, -1.0) < FACT_CHECK_MIN_COSINE:
            continue
        # The same check can appear in several datasets (AraFacts and SemEval share publishers), often under
        # slightly different URLs. Collapse by claim text, not URL: one article can hold dozens of distinct claims.
        key = claim_key(r["claim"])
        if key in seen_urls:
            continue
        seen_urls.add(key)
        theirs = extract_slots(r["claim"])
        comparison = compare_slots(ours, theirs)
        overlap = shared / max(1, len(qterms))
        out.append({
            "factCheck": {"id": r["id"], "claim": r["claim"], "claimEn": r["claim_en"], "language": r["language"], "publisher": r["publisher"] or "",
                          "publishedAt": r["published_at"], "claimDate": r["claim_date"], "verdictOriginal": r["verdict_original"] or "",
                          "verdictLabel": verdict_label(r["verdict_original"]),
                          "url": r["url"] or "", "dataset": r["dataset"], "slots": theirs},
            "kind": match_kind(comparison, cos.get(rid), overlap), "relation": match_relation(comparison, cos.get(rid), overlap),
            "comparison": comparison, "similarity": round(cos[rid], 3) if rid in cos else None,
            "termOverlap": round(overlap, 2),
        })
        if len(out) >= k:
            break
    # Most useful first: same claim → changed details → same topic → loose; retrieval order within a group.
    order = {r: i for i, r in enumerate(RELATIONS)}
    out.sort(key=lambda m: order[m["relation"]])
    return out


# =============================================================== investigations
def get_investigation_row(conn, inv_id: str):
    r = conn.execute("SELECT * FROM investigations WHERE id = ?", (inv_id,)).fetchone()
    if not r:
        raise NotFound(inv_id)
    return r


def count_docs(conn, inv_id: str) -> int:
    return conn.execute("SELECT COUNT(*) FROM documents WHERE investigation_id = ?", (inv_id,)).fetchone()[0]


def list_investigations(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM investigations ORDER BY updated_at DESC").fetchall()
    return [investigation_json(r, count_docs(conn, r["id"])) for r in rows]


def create_investigation(conn, title: str) -> dict:
    iid, t = f"inv-{uuid.uuid4().hex[:10]}", store.now()
    conn.execute("INSERT INTO investigations(id, title, created_at, updated_at) VALUES (?,?,?,?)", (iid, title.strip() or "Untitled", t, t))
    conn.commit()
    return investigation_json(get_investigation_row(conn, iid), 0)


def update_investigation(conn, inv_id: str, patch: dict) -> dict:
    r = get_investigation_row(conn, inv_id)
    if patch.get("revision") != r["revision"]:
        raise Conflict("revision_conflict")
    title = patch.get("title", r["title"])
    notes = patch.get("notes", r["notes"])
    conn.execute("UPDATE investigations SET title = ?, notes = ?, revision = revision + 1, updated_at = ? WHERE id = ? AND revision = ?",
                 ((title or "").strip() or r["title"], notes, store.now(), inv_id, r["revision"]))
    conn.commit()
    return investigation_json(get_investigation_row(conn, inv_id), count_docs(conn, inv_id))


def delete_investigation(conn, inv_id: str) -> None:
    get_investigation_row(conn, inv_id)
    rids = [r[0] for r in conn.execute("SELECT p.rid FROM passages p JOIN documents d ON d.id = p.version_id WHERE d.investigation_id = ?", (inv_id,))]
    keys = [r[0] for r in conn.execute("SELECT file_key FROM documents WHERE investigation_id = ? AND file_key IS NOT NULL", (inv_id,))]
    conn.executemany("DELETE FROM passages_fts WHERE rowid = ?", [(r,) for r in rids])
    conn.executemany("DELETE FROM extra_vectors WHERE kind = 'passages' AND rid = ?", [(r,) for r in rids])
    conn.execute("DELETE FROM investigations WHERE id = ?", (inv_id,))
    conn.commit()
    for k in keys:
        (store.UPLOADS / k).unlink(missing_ok=True)
    ENGINE.remove_investigation(inv_id)


def list_documents(conn, inv_id: str) -> list[dict]:
    get_investigation_row(conn, inv_id)
    return [document_json(r) for r in conn.execute("SELECT * FROM documents WHERE investigation_id = ? ORDER BY retrieved_at DESC", (inv_id,))]


def get_document_row(conn, version_id: str, inv_id: str | None):
    r = conn.execute("SELECT * FROM documents WHERE id = ?", (version_id,)).fetchone()
    # Private documents are only visible inside their own investigation.
    if not r or (r["investigation_id"] is not None and r["investigation_id"] != inv_id):
        raise NotFound(version_id)
    return r


def list_passages(conn, version_id: str, inv_id: str | None) -> list[dict]:
    get_document_row(conn, version_id, inv_id)
    return [passage_json(r) for r in conn.execute("SELECT * FROM passages WHERE version_id = ? ORDER BY rid", (version_id,))]


def toggle_attached(conn, inv_id: str, passage_id: str) -> list[str]:
    get_investigation_row(conn, inv_id)
    if conn.execute("DELETE FROM attached WHERE investigation_id = ? AND passage_id = ?", (inv_id, passage_id)).rowcount == 0:
        if not conn.execute("SELECT 1 FROM passages WHERE id = ?", (passage_id,)).fetchone():
            raise NotFound(passage_id)
        conn.execute("INSERT INTO attached VALUES (?,?,?)", (inv_id, passage_id, store.now()))
    conn.commit()
    return list_attached(conn, inv_id)


def list_attached(conn, inv_id: str) -> list[str]:
    get_investigation_row(conn, inv_id)
    return [r[0] for r in conn.execute("SELECT passage_id FROM attached WHERE investigation_id = ? ORDER BY created_at", (inv_id,))]


def stats(conn) -> dict:
    ENGINE.refresh(conn)
    by = lambda sql: {r[0]: r[1] for r in conn.execute(sql)}
    return {
        "documents": by("SELECT dataset, COUNT(*) FROM documents WHERE investigation_id IS NULL GROUP BY dataset"),
        "passages": conn.execute("SELECT COUNT(*) FROM passages p JOIN documents d ON d.id = p.version_id WHERE d.investigation_id IS NULL").fetchone()[0],
        "factChecks": by("SELECT dataset, COUNT(*) FROM fact_checks GROUP BY dataset"),
        "semanticIndex": {"ready": ENGINE.dense_ready, "passages": int(len(ENGINE.passages.rids)) if ENGINE.passages else 0,
                          "factChecks": int(len(ENGINE.fact_checks.rids)) if ENGINE.fact_checks else 0},
    }


# =============================================================== intake jobs
EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="intake")


def _set_job(conn, job_id: str, **fields) -> None:
    fields["updated_at"] = store.now()
    conn.execute(f"UPDATE jobs SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), job_id))
    conn.commit()


def submit(conn, inv_id: str, kind: str, payload: dict) -> dict:
    get_investigation_row(conn, inv_id)
    label = {"text": (payload.get("title") or payload.get("text", "")[:60]).strip(), "url": payload.get("url", ""),
             "pdf": payload.get("fileName", "upload.pdf")}[kind]
    jid, t = f"job-{uuid.uuid4().hex[:12]}", store.now()
    conn.execute("INSERT INTO jobs(id, investigation_id, input_kind, label, input_json, state, progress, message_key, created_at, updated_at)"
                 " VALUES (?,?,?,?,?,'queued',0,'jobs.msg.queued',?,?)", (jid, inv_id, kind, label or kind, json.dumps(payload, ensure_ascii=False), t, t))
    conn.commit()
    EXECUTOR.submit(run_job, jid)
    return job_json(conn.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone())


def list_jobs(conn, inv_id: str) -> list[dict]:
    get_investigation_row(conn, inv_id)
    return [job_json(r) for r in conn.execute("SELECT * FROM jobs WHERE investigation_id = ? ORDER BY created_at DESC", (inv_id,))]


def cancel_job(conn, job_id: str) -> dict:
    r = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if not r:
        raise NotFound(job_id)
    if r["state"] in ("queued", "running"):
        _set_job(conn, job_id, state="cancelled", message_key="jobs.msg.cancelled")
    return job_json(conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone())


def retry_job(conn, job_id: str) -> dict:
    r = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if not r:
        raise NotFound(job_id)
    if r["state"] == "cancelled" or r["outcome"] == "source_error":
        _set_job(conn, job_id, state="queued", progress=0, outcome=None, message_key="jobs.msg.queued")
        EXECUTOR.submit(run_job, job_id)
    return job_json(conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone())


def _cancelled(conn, job_id: str) -> bool:
    return conn.execute("SELECT state FROM jobs WHERE id = ?", (job_id,)).fetchone()["state"] == "cancelled"


def run_job(job_id: str) -> None:
    conn = store.db()
    job = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if not job or job["state"] != "queued":
        return
    payload, kind, inv_id = json.loads(job["input_json"]), job["input_kind"], job["investigation_id"]
    _set_job(conn, job_id, state="running", progress=5, message_key="jobs.msg.fetching" if kind == "url" else "jobs.msg.extracting")
    try:
        if kind == "text":
            ex = intake.from_text(payload.get("text", ""), payload.get("title"))
            origin, file_name, file_key = "pasted_text", None, None
        elif kind == "url":
            ex = intake.from_url(payload["url"])
            origin, file_name, file_key = "url_fetch", None, None
        else:
            if payload.get("rejected"):
                raise intake.IntakeError("rejected", payload["rejected"])
            file_key = payload["fileKey"]
            data = (store.UPLOADS / file_key).read_bytes()
            ex = intake.from_pdf(data, payload["fileName"],
                                 on_page=lambda i, n: _set_job(conn, job_id, progress=5 + int(70 * i / n)) if i % 5 == 0 or i == n else None)
            origin, file_name = "user_upload", payload["fileName"]
        if _cancelled(conn, job_id):
            return
        _set_job(conn, job_id, progress=80, message_key="jobs.msg.indexing")
        doc_id = _store_extraction(conn, inv_id, ex, origin, file_name, file_key)
        if _cancelled(conn, job_id):
            return
        if doc_id.startswith("dup:"):
            _set_job(conn, job_id, state="succeeded", progress=100, outcome="ok", message_key="jobs.msg.duplicate", document_id=doc_id[4:])
        else:
            _set_job(conn, job_id, state="succeeded", progress=100, outcome=ex.outcome,
                     message_key=("jobs.msg.partialPages" if kind == "pdf" else "jobs.msg.shortText") if ex.outcome == "partial" else "jobs.msg.extracted",
                     document_id=doc_id)
    except intake.IntakeError as e:
        state = "succeeded" if e.outcome == "unsupported" else "failed"
        _set_job(conn, job_id, state=state, progress=100 if state == "succeeded" else 0, outcome=e.outcome, message_key=e.message_key)
    except Exception:  # never leave a job running
        _set_job(conn, job_id, state="failed", progress=0, outcome="source_error", message_key="jobs.msg.internal")


def _store_extraction(conn, inv_id: str, ex: intake.Extraction, origin: str, file_name: str | None, file_key: str | None,
                      role: str = "claim_source", dataset: str | None = None) -> str:
    digest = hashlib.sha1(ex.original_text.encode("utf-8")).hexdigest()
    dup = conn.execute("SELECT id FROM documents WHERE investigation_id = ? AND content_hash = ?", (inv_id, digest)).fetchone()
    if dup:
        return "dup:" + dup["id"]
    vid = f"ver-{uuid.uuid4().hex[:12]}"
    conn.execute(
        "INSERT INTO documents(id, document_id, investigation_id, title, outlet, source_role, origin, language, canonical_url, file_name,"
        " file_key, page_count, published_at, retrieved_at, version, original_text, dataset, content_hash)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?)",
        (vid, f"doc-{uuid.uuid4().hex[:12]}", inv_id, ex.title, ex.outlet, role, origin, ex.language, ex.canonical_url, file_name, file_key,
         ex.page_count, ex.published_at, store.now(), ex.original_text, dataset, digest))
    title_tokens = store.fts_text(tokenize(ex.title))
    added = []
    for i, p in enumerate(ex.passages, start=1):
        lang = intake.detect_language(p["text"])
        cur = conn.execute("INSERT INTO passages(id, version_id, page, paragraph, char_start, char_end, text, language) VALUES (?,?,?,?,?,?,?,?)",
                           (f"{vid}#p{i}", vid, p["page"], i, p["start"], p["end"], p["text"], lang))
        conn.execute("INSERT INTO passages_fts(rowid, search, search_en, title) VALUES (?,?,?,?)",
                     (cur.lastrowid, store.fts_text(tokenize(p["text"])), "", title_tokens))
        added.append({"rid": cur.lastrowid, "text": f"{ex.title}. {p['text']}"})
    conn.execute("UPDATE investigations SET updated_at = ? WHERE id = ?", (store.now(), inv_id))
    conn.commit()
    try:
        ENGINE.add_passages(conn, added, ex.language, inv_id)
        conn.commit()
    except Exception:
        pass  # keyword search still covers the document; vectors can be rebuilt later
    return vid


# =============================================================== social posts → investigation documents
SOCIAL_ROLES = ("claim_source", "candidate_evidence", "reaction")


def import_social_post(conn, inv_id: str, run_id: str, post_id: str, role: str) -> dict:
    """Store one collected post as a private, citable document version of this investigation (F05 evidence lead,
    F06 coverage item, F07 reaction example). The post text is kept verbatim; the dataset field records the
    connector so it is never mistaken for a fetched news article."""
    from . import social
    get_investigation_row(conn, inv_id)
    if role not in SOCIAL_ROLES:
        raise ValueError("invalid_role")
    try:
        p = social.get_post(conn, inv_id, run_id, post_id)
    except LookupError as e:
        raise NotFound(post_id) from e
    if p["imported_version_id"] and conn.execute("SELECT 1 FROM documents WHERE id = ?", (p["imported_version_id"],)).fetchone():
        return document_json(conn.execute("SELECT * FROM documents WHERE id = ?", (p["imported_version_id"],)).fetchone())
    author = json.loads(p["author_json"])
    handle = author.get("handle") or "unknown"
    text = p["text"]
    if p["quoted_json"]:  # keep the quoted post visibly separate: quoting is not endorsing
        q = json.loads(p["quoted_json"])
        text += f"\n\n[quoted @{q.get('author') or '?'}] {q.get('text') or ''}"
    ex = intake.Extraction(title=f"@{handle}: {p['text'][:70]}", outlet=f"X @{handle}", language=p["language"], original_text=text,
                           passages=[{**x, "page": None} for x in intake.split_passages(text)],
                           canonical_url=p["url"], published_at=(p["created_at"] or "")[:10] or None)
    vid = _store_extraction(conn, inv_id, ex, "url_fetch", None, None, role=role, dataset=f"social:{p['platform']}")
    vid = vid[4:] if vid.startswith("dup:") else vid
    social.mark_imported(conn, run_id, post_id, vid)
    return document_json(conn.execute("SELECT * FROM documents WHERE id = ?", (vid,)).fetchone())
