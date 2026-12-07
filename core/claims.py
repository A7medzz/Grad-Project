"""F03 — grounded summaries and editable factual claims; F04 — previous checks saved per claim revision.

Pipeline for one document version (a background run):
  passages → chunks (≤ CHUNK_CHARS, ≤ MAX_CHUNKS) → generator (local LLM, or the extractive baseline)
  → deterministic grounding checks → summary statements with passage citations + proposed claims with spans.

Grounding rules (architecture §3.3 "deterministic integrity"):
  * every summary statement must cite at least one passage of this version; numbers it states must occur in
    the cited passages, otherwise it is flagged (`numbersNotInSource`);
  * every proposed claim must be located in its cited passage (exact, normalised, or best-sentence match);
    unlocatable claims are dropped and counted, never shown as grounded;
  * a rewritten claim that introduces a number not in its source falls back to the source sentence;
    other words absent from the source are listed (`addedTerms`) for the reviewer.
Claims are never overwritten by a rerun: a new run only adds proposals that are not already present.
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor

from . import llm, store
from .nlp import SENTENCE_END, detect_language, extract_slots, normalize, tokenize
from .retrieval import STOPWORDS

PROMPT_VERSION = "f03-v1"
CHUNK_CHARS = 3500
MAX_CHUNKS = 8                 # ≈ 28k characters per run; longer documents → outcome 'partial'
MAX_CLAIMS_PER_CHUNK = 8
FUZZY_MIN_OVERLAP = 0.6        # share of the quote's content tokens found in the best source sentence
CLAIM_KINDS = ("factual", "opinion", "unverifiable")
STATUSES = ("proposed", "selected", "rejected")

RUNNER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="claims")


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


class Invalid(Exception):
    pass


# =============================================================== text helpers
def _content(text: str) -> set[str]:
    return {t for t in tokenize(text) if t not in STOPWORDS and len(t) > 1}


def added_words(text: str, source: str) -> list[str]:
    """Words of `text` (as written) whose normalised content token does not occur in `source`."""
    src, out = _content(source), []
    # Split on spaces/punctuation only: \w would cut "ستُحذف" at the diacritic into "ست" + "حذف".
    for w in (x.strip("\"'«»“”()[]") for x in re.split(r"[\s.,،؛:!?؟]+", text)):
        if not w:
            continue
        if _content(w) - src and w not in out:
            out.append(w)
    return out


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d{3})", "", normalize(text))))


def sentences(text: str) -> list[tuple[int, int]]:
    """(start, end) spans of sentences inside `text`, trimmed of whitespace."""
    out, start = [], 0
    for i, ch in enumerate(text):
        if SENTENCE_END.match(ch) and (i + 1 == len(text) or text[i + 1].isspace()):
            out.append((start, i + 1)); start = i + 1
    if start < len(text):
        out.append((start, len(text)))
    spans = []
    for s, e in out:
        seg = text[s:e]
        lead = len(seg) - len(seg.lstrip())
        t = seg.strip()
        if t:
            spans.append((s + lead, s + lead + len(t)))
    return spans


def locate(quote: str, passage: str) -> tuple[int, int, str] | None:
    """Find `quote` in `passage`: exact → whitespace/diacritic-normalised → best sentence by token overlap."""
    q = quote.strip().strip('"“”«»')
    if not q:
        return None
    i = passage.find(q)
    if i >= 0:
        return i, i + len(q), "exact"
    # Normalised search, mapped back to original offsets through a char index.
    norm_chars, index = [], []
    for j, ch in enumerate(passage):
        n = normalize(ch)
        for c in n:
            norm_chars.append(c); index.append(j)
    norm_p = "".join(norm_chars)
    nq = re.sub(r"\s+", " ", normalize(q))
    collapsed, cidx, prev_space = [], [], False
    for c, j in zip(norm_p, index):
        if c.isspace():
            if prev_space:
                continue
            c, prev_space = " ", True
        else:
            prev_space = False
        collapsed.append(c); cidx.append(j)
    k = "".join(collapsed).find(nq)
    if k >= 0 and nq:
        return cidx[k], cidx[k + len(nq) - 1] + 1, "normalized"
    qt = _content(q)
    if not qt:
        return None
    best, best_score = None, 0.0
    for s, e in sentences(passage):
        score = len(qt & _content(passage[s:e])) / len(qt)
        if score > best_score:
            best, best_score = (s, e), score
    if best and best_score >= FUZZY_MIN_OVERLAP:
        return best[0], best[1], "fuzzy"
    return None


def _passage_ref(ref, ids: dict[str, dict]) -> dict | None:
    m = re.search(r"\d+", str(ref))
    return ids.get(f"P{m.group()}") if m else None


# =============================================================== generators
SYSTEM_PROMPT = """You read numbered passages ([P1], [P2], ...) from ONE document and return JSON.
1. "summary": 2-5 short statements in the SAME language as the document. Each lists the passage ids it is based on.
   State only what the passages say. Attribute statements to their source ("the ministry said ...").
2. "claims": up to 8 check-worthy statements. For each:
   - "passage": the id of the passage containing it;
   - "quote": the sentence copied character-for-character from that passage;
   - "claim": a standalone version of the quote in the same language that keeps every name, number, date and
     negation of the quote and adds nothing else (replace pronouns with the names they refer to);
   - "kind": "factual" (a verifiable statement of fact), "opinion" (a judgement, prediction or value statement),
     or "unverifiable" (too vague or private to check).
Never use outside knowledge. If nothing is check-worthy, return an empty "claims" list."""

SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "array", "items": {"type": "object", "properties": {
            "text": {"type": "string"}, "passages": {"type": "array", "items": {"type": "string"}}}, "required": ["text", "passages"]}},
        "claims": {"type": "array", "items": {"type": "object", "properties": {
            "passage": {"type": "string"}, "quote": {"type": "string"}, "claim": {"type": "string"},
            "kind": {"type": "string", "enum": list(CLAIM_KINDS)}}, "required": ["passage", "quote", "claim", "kind"]}},
    },
    "required": ["summary", "claims"],
}

OPINION_MARKERS = re.compile(r"\b(think|believe|should|must|feel|opinion|hopefully|best|worst)\b|(^|\s)[وف]?(يرى|يري|ترى|اعتقد|يعتقد|نعتقد|يجب|ينبغي|افضل|اسوا|نامل)(\s|$)")
CHECKWORTHY = re.compile(r"\d|%|\b(said|announced|reported|according|percent|million|billion|killed|died|increase|decrease|banned|approved)\b"
                         r"|(^|\s)[وف]?(اعلن|اعلنت|قال|قالت|اكد|اكدت|نفي|نفت|بنسبه|مليون|مليار|قتل|مقتل|وفاه|ارتفاع|انخفاض|قرار|حظر)")


def extractive(chunk: list[dict]) -> dict:
    """Baseline without a model: central sentences as the summary, check-worthy sentences as claims.
    Every output is a verbatim source sentence, so faithfulness is by construction; coverage is the weakness."""
    sents = []
    for p in chunk:
        for s, e in sentences(p["text"]):
            t = p["text"][s:e]
            if 4 <= len(tokenize(t)) <= 80 and not t.rstrip().endswith(("?", "؟")):
                sents.append((p, t))
    if not sents:
        return {"summary": [], "claims": []}
    tf: dict[str, int] = {}
    for _, t in sents:
        for w in _content(t):
            tf[w] = tf.get(w, 0) + 1
    scored = sorted(range(len(sents)), key=lambda i: -sum(tf[w] for w in _content(sents[i][1])) / (1 + len(_content(sents[i][1])) ** 0.5))
    top = sorted(scored[:3])
    summary = [{"text": sents[i][1], "passages": [sents[i][0]["ref"]]} for i in top]
    claims = []
    for p, t in sents:
        n = normalize(t)
        if not CHECKWORTHY.search(n):
            continue
        claims.append({"passage": p["ref"], "quote": t, "claim": t, "kind": "opinion" if OPINION_MARKERS.search(n) else "factual"})
        if len(claims) >= MAX_CLAIMS_PER_CHUNK:
            break
    return {"summary": summary, "claims": claims}


def generate(chunk: list[dict], use_llm: bool) -> tuple[dict, dict, str]:
    """Returns (raw output, usage, method actually used). LLM failures fall back to the baseline for that chunk."""
    if use_llm:
        user = "\n".join(f"[{p['ref']}] {p['text']}" for p in chunk)
        try:
            out, usage = llm.generate_structured(SYSTEM_PROMPT, user, SCHEMA)
            return out, usage, "llm"
        except llm.LLMError as e:
            return extractive(chunk), {"error": str(e)}, "extractive_fallback"
    return extractive(chunk), {}, "extractive"


# =============================================================== validation
def validate(raw: dict, chunk: list[dict]) -> tuple[list[dict], list[dict], dict]:
    ids = {p["ref"]: p for p in chunk}
    statements, claims = [], []
    counts = {"statementsDropped": 0, "claimsDropped": 0, "rewritesRejected": 0}
    for st in raw.get("summary") or []:
        text = str(st.get("text", "")).strip()
        cited = []
        for ref in st.get("passages") or []:
            p = _passage_ref(ref, ids)
            if p and p not in cited:
                cited.append(p)
        if not text or not cited:
            counts["statementsDropped"] += 1
            continue
        src_nums = set().union(*(_numbers(p["text"]) for p in cited))
        missing = sorted(_numbers(text) - src_nums)
        statements.append({"text": text, "language": detect_language(text),
                           "citations": [{"passageId": p["id"], "page": p["page"], "paragraph": p["paragraph"]} for p in cited],
                           "numbersNotInSource": missing})
    for c in (raw.get("claims") or [])[:MAX_CLAIMS_PER_CHUNK]:
        p = _passage_ref(c.get("passage"), ids)
        quote = str(c.get("quote", "")).strip()
        found = locate(quote, p["text"]) if p else None
        if not found:  # the model may cite the wrong passage: try the others in the chunk
            for q in chunk:
                found = locate(quote, q["text"])
                if found and found[2] != "fuzzy":
                    p = q
                    break
                found = None
        if not found or not p:
            counts["claimsDropped"] += 1
            continue
        s, e, how = found
        source = p["text"][s:e]
        text = str(c.get("claim", "")).strip() or source
        rewrite_rejected = False
        if _numbers(text) - _numbers(p["text"]):
            text, rewrite_rejected = source, True
            counts["rewritesRejected"] += 1
        added = added_words(text, p["text"])
        kind = c.get("kind") if c.get("kind") in CLAIM_KINDS else "factual"
        claims.append({"passage": p, "start": s, "end": e, "quote": source, "text": text, "kind": kind,
                       "grounding": {"quoteMatch": how, "addedTerms": added[:12], "rewriteRejected": rewrite_rejected}})
    return statements, claims, counts


# =============================================================== serialisation
def run_json(r) -> dict:
    return {"id": r["id"], "investigationId": r["investigation_id"], "versionId": r["version_id"], "state": r["state"],
            "progress": r["progress"], "outcome": r["outcome"], "messageKey": r["message_key"], "method": r["method"],
            "model": r["model"], "promptVersion": r["prompt_version"],
            "summary": json.loads(r["summary_json"]) if r["summary_json"] else [],
            "stats": json.loads(r["stats_json"]) if r["stats_json"] else {}, "createdAt": r["created_at"], "updatedAt": r["updated_at"]}


def _rev_json(r) -> dict:
    return {"revision": r["revision"], "text": r["text"], "language": r["language"], "slots": json.loads(r["slots_json"]),
            "status": r["status"], "author": r["author"], "change": r["change"], "note": r["note"], "createdAt": r["created_at"]}


def _input_hash(text: str, slots: dict) -> str:
    return hashlib.sha1(json.dumps([text.strip(), slots], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def claim_json(conn, r) -> dict:
    cur = conn.execute("SELECT * FROM claim_revisions WHERE claim_id = ? AND revision = ?", (r["id"], r["revision"])).fetchone()
    rev = _rev_json(cur)
    last = conn.execute("SELECT * FROM fact_check_runs WHERE claim_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1", (r["id"],)).fetchone()
    doc = conn.execute("SELECT title FROM documents WHERE id = ?", (r["version_id"],)).fetchone() if r["version_id"] else None
    return {
        "id": r["id"], "investigationId": r["investigation_id"], "origin": r["origin"], "runId": r["run_id"],
        "kind": r["kind"], "revision": r["revision"], "text": rev["text"], "language": rev["language"], "slots": rev["slots"],
        "status": rev["status"], "lastAuthor": rev["author"],
        "source": None if r["origin"] == "direct" else {
            "versionId": r["version_id"], "documentTitle": doc["title"] if doc else None, "passageId": r["passage_id"],
            "page": r["page"], "charStart": r["span_start"], "charEnd": r["span_end"], "quote": r["source_quote"]},
        "grounding": json.loads(r["grounding_json"] or "{}"),
        "priorChecks": None if not last else {
            "runId": last["id"], "outcome": last["outcome"], "claimRevision": last["claim_revision"], "createdAt": last["created_at"],
            "count": len(json.loads(last["results_json"])), "stale": last["input_hash"] != _input_hash(rev["text"], rev["slots"])},
        "createdAt": r["created_at"], "updatedAt": r["updated_at"],
    }


# =============================================================== access helpers
def _investigation(conn, inv_id: str):
    r = conn.execute("SELECT * FROM investigations WHERE id = ?", (inv_id,)).fetchone()
    if not r:
        raise NotFound(inv_id)
    return r


def _claim_row(conn, claim_id: str, inv_id: str):
    r = conn.execute("SELECT * FROM claims WHERE id = ?", (claim_id,)).fetchone()
    # Claims are private to their investigation: another investigation's id behaves as "not found".
    if not r or r["investigation_id"] != inv_id:
        raise NotFound(claim_id)
    return r


def _touch(conn, inv_id: str) -> None:
    conn.execute("UPDATE investigations SET updated_at = ? WHERE id = ?", (store.now(), inv_id))


# =============================================================== summary / extraction runs
def start_run(conn, inv_id: str, version_id: str) -> dict:
    _investigation(conn, inv_id)
    d = conn.execute("SELECT * FROM documents WHERE id = ?", (version_id,)).fetchone()
    # Only this investigation's own documents or the shared dataset index can be summarised here.
    if not d or (d["investigation_id"] is not None and d["investigation_id"] != inv_id):
        raise NotFound(version_id)
    gen = llm.status()
    method = "llm" if gen["available"] else "extractive"
    rid, t = f"run-{uuid.uuid4().hex[:12]}", store.now()
    conn.execute("INSERT INTO summary_runs(id, investigation_id, version_id, state, progress, message_key, method, model, prompt_version,"
                 " created_at, updated_at) VALUES (?,?,?,'queued',0,'claims.msg.queued',?,?,?,?,?)",
                 (rid, inv_id, version_id, method, gen["model"] if method == "llm" else None, PROMPT_VERSION, t, t))
    conn.commit()
    RUNNER.submit(execute_run, rid)
    return get_run(conn, rid, inv_id)


def get_run(conn, run_id: str, inv_id: str) -> dict:
    r = conn.execute("SELECT * FROM summary_runs WHERE id = ?", (run_id,)).fetchone()
    if not r or r["investigation_id"] != inv_id:
        raise NotFound(run_id)
    return run_json(r)


def list_runs(conn, inv_id: str, version_id: str | None = None) -> list[dict]:
    _investigation(conn, inv_id)
    sql, args = "SELECT * FROM summary_runs WHERE investigation_id = ?", [inv_id]
    if version_id:
        sql += " AND version_id = ?"; args.append(version_id)
    return [run_json(r) for r in conn.execute(sql + " ORDER BY created_at DESC, rowid DESC", args)]


def cancel_run(conn, run_id: str, inv_id: str) -> dict:
    r = get_run(conn, run_id, inv_id)
    if r["state"] in ("queued", "running"):
        _set_run(conn, run_id, state="cancelled", message_key="claims.msg.cancelled")
    return get_run(conn, run_id, inv_id)


def _set_run(conn, run_id: str, **fields) -> None:
    fields["updated_at"] = store.now()
    conn.execute(f"UPDATE summary_runs SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), run_id))
    conn.commit()


def _state(conn, run_id: str) -> str:
    return conn.execute("SELECT state FROM summary_runs WHERE id = ?", (run_id,)).fetchone()["state"]


def chunk_passages(passages: list[dict]) -> list[list[dict]]:
    chunks, cur, size = [], [], 0
    for p in passages:
        if cur and size + len(p["text"]) > CHUNK_CHARS:
            chunks.append(cur); cur, size = [], 0
        cur.append(p); size += len(p["text"])
    if cur:
        chunks.append(cur)
    for ch in chunks:  # refs are local to the chunk so the model sees small, stable ids
        for i, p in enumerate(ch, start=1):
            p["ref"] = f"P{i}"
    return chunks


def execute_run(run_id: str) -> None:
    conn = store.db()
    run = conn.execute("SELECT * FROM summary_runs WHERE id = ?", (run_id,)).fetchone()
    if not run or run["state"] != "queued":
        return
    try:
        _set_run(conn, run_id, state="running", progress=5, message_key="claims.msg.reading")
        rows = conn.execute("SELECT * FROM passages WHERE version_id = ? ORDER BY rid", (run["version_id"],)).fetchall()
        passages = [{"id": r["id"], "page": r["page"], "paragraph": r["paragraph"], "charStart": r["char_start"], "text": r["text"]} for r in rows]
        chunks = chunk_passages(passages)
        todo = chunks[:MAX_CHUNKS]
        use_llm = run["method"] == "llm"
        statements, proposals, methods, usage = [], [], [], []
        counts = {"statementsDropped": 0, "claimsDropped": 0, "rewritesRejected": 0}
        for i, ch in enumerate(todo, start=1):
            if _state(conn, run_id) == "cancelled":
                return
            _set_run(conn, run_id, progress=5 + int(80 * (i - 1) / max(1, len(todo))), message_key="claims.msg.generating")
            raw, u, m = generate(ch, use_llm)
            methods.append(m); usage.append(u)
            st, cl, cnt = validate(raw, ch)
            statements += st; proposals += cl
            for k in counts:
                counts[k] += cnt[k]
        if _state(conn, run_id) == "cancelled":
            return
        _set_run(conn, run_id, progress=90, message_key="claims.msg.saving")
        added, skipped = _save_proposals(conn, run, proposals)
        covered = sum(len(p["text"]) for ch in todo for p in ch)
        total = sum(len(p["text"]) for p in passages)
        method = "llm" if all(m == "llm" for m in methods) and methods else "extractive" if not use_llm else "mixed"
        stats = {
            "chunks": len(todo), "chunksTotal": len(chunks), "charsCovered": covered, "charsTotal": total,
            "statements": len(statements), "claimsProposed": added, "claimsDuplicate": skipped, **counts,
            "fallbackChunks": sum(m == "extractive_fallback" for m in methods),
            "outputTokens": sum((u.get("outputTokens") or 0) for u in usage), "latencyMs": sum((u.get("latencyMs") or 0) for u in usage),
            "errors": sorted({u["error"] for u in usage if u.get("error")}),
        }
        if not passages:
            outcome, msg = "unsupported", "claims.msg.noText"
        elif len(chunks) > len(todo) or stats["fallbackChunks"]:
            outcome, msg = "partial", "claims.msg.partial"
        else:
            outcome, msg = "ok", "claims.msg.done"
        _set_run(conn, run_id, state="succeeded", progress=100, outcome=outcome, message_key=msg, method=method,
                 summary_json=json.dumps(statements, ensure_ascii=False), stats_json=json.dumps(stats))
    except Exception as e:  # an execution failure is never reported as "no claims found"
        _set_run(conn, run_id, state="failed", progress=0, outcome="error", message_key="claims.msg.failed",
                 stats_json=json.dumps({"errors": [type(e).__name__]}))


def _existing_keys(conn, inv_id: str) -> set[str]:
    rows = conn.execute("SELECT cr.text, c.source_quote FROM claims c JOIN claim_revisions cr ON cr.claim_id = c.id WHERE c.investigation_id = ?", (inv_id,))
    keys = set()
    for r in rows:
        for t in (r["text"], r["source_quote"]):
            if t:
                keys.add(" ".join(sorted(_content(t))))
    return keys


def _save_proposals(conn, run, proposals: list[dict]) -> tuple[int, int]:
    seen = _existing_keys(conn, run["investigation_id"])
    added = skipped = 0
    t = store.now()
    for c in proposals:
        key = " ".join(sorted(_content(c["text"])))
        qkey = " ".join(sorted(_content(c["quote"])))
        if key in seen or qkey in seen:
            skipped += 1
            continue
        seen.update({key, qkey})
        p = c["passage"]
        cid = f"clm-{uuid.uuid4().hex[:12]}"
        conn.execute("INSERT INTO claims(id, investigation_id, origin, run_id, version_id, passage_id, page, span_start, span_end, source_quote,"
                     " kind, grounding_json, revision, created_at, updated_at) VALUES (?,?,'extracted',?,?,?,?,?,?,?,?,?,1,?,?)",
                     (cid, run["investigation_id"], run["id"], run["version_id"], p["id"], p["page"], p["charStart"] + c["start"],
                      p["charStart"] + c["end"], c["quote"], c["kind"], json.dumps(c["grounding"], ensure_ascii=False), t, t))
        conn.execute("INSERT INTO claim_revisions VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (cid, 1, c["text"], detect_language(c["text"]), json.dumps(extract_slots(c["text"]), ensure_ascii=False),
                      "proposed", "ai", "proposed", "", t))
        added += 1
    _touch(conn, run["investigation_id"])
    conn.commit()
    return added, skipped


# =============================================================== claims and revisions
def list_claims(conn, inv_id: str) -> list[dict]:
    _investigation(conn, inv_id)
    return [claim_json(conn, r) for r in conn.execute("SELECT * FROM claims WHERE investigation_id = ? ORDER BY created_at, rowid", (inv_id,))]


def get_claim(conn, claim_id: str, inv_id: str) -> dict:
    return claim_json(conn, _claim_row(conn, claim_id, inv_id))


def create_claim(conn, inv_id: str, text: str, slots: dict | None = None, note: str = "") -> dict:
    """Direct claim entry, independent of any document."""
    _investigation(conn, inv_id)
    text = text.strip()
    if not text:
        raise Invalid("empty_claim")
    cid, t = f"clm-{uuid.uuid4().hex[:12]}", store.now()
    s = {**extract_slots(text), **_clean_slots(slots)}
    conn.execute("INSERT INTO claims(id, investigation_id, origin, kind, revision, created_at, updated_at) VALUES (?,?,'direct','factual',1,?,?)",
                 (cid, inv_id, t, t))
    conn.execute("INSERT INTO claim_revisions VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (cid, 1, text, detect_language(text), json.dumps(s, ensure_ascii=False), "selected", "user", "created", note, t))
    _touch(conn, inv_id)
    conn.commit()
    return get_claim(conn, cid, inv_id)


SLOT_KEYS = ("date", "quantity", "quantities", "entity", "entities", "negation", "modality")


def _clean_slots(slots: dict | None) -> dict:
    out = {k: v for k, v in (slots or {}).items() if k in SLOT_KEYS}
    if "entity" in out and "entities" not in out:
        out["entities"] = [out["entity"]] if out["entity"] else []
    if "quantity" in out and "quantities" not in out:
        out["quantities"] = [out["quantity"]] if out["quantity"] else []
    return out


def update_claim(conn, claim_id: str, inv_id: str, patch: dict) -> dict:
    """Revision-protected edit. Any change (text, slots, status, kind) appends a revision; nothing is overwritten."""
    r = _claim_row(conn, claim_id, inv_id)
    if patch.get("revision") != r["revision"]:
        raise Conflict("revision_conflict")
    cur = _rev_json(conn.execute("SELECT * FROM claim_revisions WHERE claim_id = ? AND revision = ?", (claim_id, r["revision"])).fetchone())
    text, slots, status, changes = cur["text"], dict(cur["slots"]), cur["status"], []
    if patch.get("text") is not None and patch["text"].strip() != cur["text"]:
        text = patch["text"].strip()
        if not text:
            raise Invalid("empty_claim")
        # New wording → re-detect slots, then keep the user's explicit slot edits from this patch.
        slots = extract_slots(text); changes.append("text")
    if patch.get("slots") is not None:
        new = {**slots, **_clean_slots(patch["slots"])}
        if new != slots:
            slots = new; changes.append("slots")
    if patch.get("status") is not None and patch["status"] != status:
        if patch["status"] not in STATUSES:
            raise Invalid("bad_status")
        status = patch["status"]; changes.append(f"status:{status}")
    kind = r["kind"]
    if patch.get("kind") is not None and patch["kind"] != kind:
        if patch["kind"] not in CLAIM_KINDS:
            raise Invalid("bad_kind")
        kind = patch["kind"]; changes.append(f"kind:{kind}")
    if not changes and not patch.get("note"):
        return claim_json(conn, r)
    t, nxt = store.now(), r["revision"] + 1
    cnt = conn.execute("UPDATE claims SET revision = ?, kind = ?, updated_at = ? WHERE id = ? AND revision = ?",
                       (nxt, kind, t, claim_id, r["revision"])).rowcount
    if cnt == 0:  # a concurrent edit won the race
        raise Conflict("revision_conflict")
    conn.execute("INSERT INTO claim_revisions VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (claim_id, nxt, text, detect_language(text), json.dumps(slots, ensure_ascii=False), status, "user",
                  ",".join(changes) or "note", (patch.get("note") or "")[:2000], t))
    _touch(conn, inv_id)
    conn.commit()
    return get_claim(conn, claim_id, inv_id)


def list_revisions(conn, claim_id: str, inv_id: str) -> list[dict]:
    _claim_row(conn, claim_id, inv_id)
    return [_rev_json(r) for r in conn.execute("SELECT * FROM claim_revisions WHERE claim_id = ? ORDER BY revision DESC", (claim_id,))]


# =============================================================== F04 per claim
def run_prior_checks(conn, claim_id: str, inv_id: str, revision: int, search) -> dict:
    """Search previous checks for an explicit claim revision and save the result. `search` is
    services.search_fact_checks (injected to avoid an import cycle)."""
    r = _claim_row(conn, claim_id, inv_id)
    if revision != r["revision"]:
        raise Conflict("revision_conflict")
    rev = _rev_json(conn.execute("SELECT * FROM claim_revisions WHERE claim_id = ? AND revision = ?", (claim_id, revision)).fetchone())
    matches = search(conn, rev["text"], rev["slots"])
    outcome = "same_claim_found" if any(m["kind"] == "same_claim" for m in matches) else "related_only" if matches else "no_match"
    rid, t = f"fcr-{uuid.uuid4().hex[:12]}", store.now()
    from . import services  # local import: services imports nothing from here
    config = {"gate": {"minTermOverlap": services.FACT_CHECK_MIN_TERM_OVERLAP, "minCosine": services.FACT_CHECK_MIN_COSINE,
                       "candidates": services.FACT_CHECK_CANDIDATES}, "semanticIndex": services.ENGINE.dense_ready}
    conn.execute("INSERT INTO fact_check_runs VALUES (?,?,?,?,?,?,?,?)",
                 (rid, claim_id, revision, _input_hash(rev["text"], rev["slots"]), outcome, json.dumps(matches, ensure_ascii=False),
                  json.dumps(config), t))
    conn.commit()
    return prior_check_run_json(conn, conn.execute("SELECT * FROM fact_check_runs WHERE id = ?", (rid,)).fetchone(), rev)


def prior_check_run_json(conn, r, current_rev: dict | None = None) -> dict:
    if current_rev is None:
        c = conn.execute("SELECT revision FROM claims WHERE id = ?", (r["claim_id"],)).fetchone()
        current_rev = _rev_json(conn.execute("SELECT * FROM claim_revisions WHERE claim_id = ? AND revision = ?", (r["claim_id"], c["revision"])).fetchone())
    return {"id": r["id"], "claimId": r["claim_id"], "claimRevision": r["claim_revision"], "outcome": r["outcome"],
            "matches": json.loads(r["results_json"]), "config": json.loads(r["config_json"]), "createdAt": r["created_at"],
            "stale": r["input_hash"] != _input_hash(current_rev["text"], current_rev["slots"])}


def list_prior_check_runs(conn, claim_id: str, inv_id: str) -> list[dict]:
    _claim_row(conn, claim_id, inv_id)
    return [prior_check_run_json(conn, r) for r in
            conn.execute("SELECT * FROM fact_check_runs WHERE claim_id = ? ORDER BY created_at DESC, rowid DESC", (claim_id,))]
