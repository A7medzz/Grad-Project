"""F05 — evidence-assisted claim assessment with a separate human conclusion (architecture §3.2–3.3).

One background run per explicit claim revision:
  questions (editable; direct-claim baseline always included)
  → bilingual retrieval per question (+ evidence the user attached) → per-passage relationship to the claim
  → sufficiency report (question coverage, independent source groups, copied reporting, dates, conflicts, gaps)
  → provisional label by an explicit rule → cited explanation (deterministic citation integrity check).

Rules that keep it honest:
  * the label comes from a written rule over the evidence table, never from the model's opinion;
  * a model statement survives only if every citation resolves to an evidence item of THIS run, and numbers it
    states occur in the cited passages (otherwise it is flagged);
  * missing evidence → `insufficient`; execution failure → run `failed`; neither becomes `refuted`;
  * previous fact-checks are shown as context only — their verdict is never copied;
  * human conclusions live in their own table and are never overwritten by reruns.

Relationship labels per passage: supports | contradicts | not_established | not_relevant.
Without the local model a heuristic does this (best sentence cosine + context-slot comparison) and the run is
labelled `heuristic`; with the model both are kept and disagreements are flagged for the reviewer."""
from __future__ import annotations

import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import numpy as np

from . import llm, store
from .claims import Conflict, Invalid, NotFound, _claim_row, _input_hash, _rev_json, locate, sentences
from .nlp import compare_slots, detect_language, extract_slots, normalize, tokenize
from .retrieval import MODEL_NAME as EMBEDDER, STOPWORDS, embed

PROMPT_VERSION = "f05-v1"
MAX_QUESTIONS = 4
PER_QUESTION = 6
MAX_EVIDENCE = 16
# Heuristic thresholds (multilingual MiniLM cosine between the claim and the passage's best sentence).
REL_MIN = 0.45          # below this, and little word overlap → not relevant
CONTRA_MIN = 0.55       # a changed number/date/negation in a sentence this close → contradiction candidate
SUPPORT_MIN = 0.70      # this close with an agreeing detail (or ≥ 0.80 alone) → support candidate
DUP_COSINE = 0.92       # two passages from different outlets this similar → copied/shared reporting
LABELS = ("supported", "refuted", "conflicting", "insufficient")
HUMAN_LABELS = LABELS + ("unresolved",)

RUNNER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="assess")

SCHEMA = """
CREATE TABLE IF NOT EXISTS assessment_runs (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
  claim_id TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
  claim_revision INTEGER NOT NULL, input_hash TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('queued','running','paused','succeeded','failed','cancelled')),
  progress INTEGER NOT NULL DEFAULT 0, outcome TEXT, message_key TEXT,
  method TEXT NOT NULL, model TEXT, prompt_version TEXT NOT NULL,
  questions_json TEXT NOT NULL, evidence_json TEXT NOT NULL DEFAULT '[]', sufficiency_json TEXT NOT NULL DEFAULT '{}',
  label TEXT, explanation_json TEXT NOT NULL DEFAULT '[]', decisions_json TEXT NOT NULL DEFAULT '{}',
  prior_json TEXT, social_run_id TEXT, config_json TEXT NOT NULL DEFAULT '{}', usage_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  review_questions INTEGER NOT NULL DEFAULT 0, question_method TEXT,
  decision_log_json TEXT NOT NULL DEFAULT '[]', inherited_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS assessment_runs_claim ON assessment_runs(claim_id, created_at);
CREATE TABLE IF NOT EXISTS reviewer_conclusions (
  id TEXT PRIMARY KEY,
  claim_id TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
  claim_revision INTEGER NOT NULL, run_id TEXT, input_hash TEXT NOT NULL,
  label TEXT NOT NULL CHECK (label IN ('supported','refuted','conflicting','insufficient','unresolved')),
  rationale TEXT NOT NULL, reviewer TEXT NOT NULL, evidence_json TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL, superseded_by TEXT
);
CREATE INDEX IF NOT EXISTS reviewer_conclusions_claim ON reviewer_conclusions(claim_id, created_at);
"""
_schema_done: set[int] = set()


NEW_COLUMNS = {"review_questions": "INTEGER NOT NULL DEFAULT 0", "question_method": "TEXT",
               "decision_log_json": "TEXT NOT NULL DEFAULT '[]'", "inherited_json": "TEXT NOT NULL DEFAULT '{}'"}


def ensure_schema(conn) -> None:
    if id(conn) not in _schema_done:
        old = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'assessment_runs'").fetchone()
        if old and "'paused'" not in old["sql"]:
            _migrate(conn)
        conn.executescript(SCHEMA)
        _schema_done.add(id(conn))


def _migrate(conn) -> None:
    """Databases from the first F05 release: the state CHECK lacks 'paused' (SQLite cannot alter a CHECK), and the
    review columns are missing. Rebuild the table inside one transaction; rows and ids are kept."""
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(assessment_runs)")]
    shared = ", ".join(c for c in cols if c not in NEW_COLUMNS)
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.executescript("BEGIN; ALTER TABLE assessment_runs RENAME TO assessment_runs_old; DROP INDEX IF EXISTS assessment_runs_claim;"
                           + SCHEMA + f"INSERT INTO assessment_runs({shared}) SELECT {shared} FROM assessment_runs_old;"
                           " DROP TABLE assessment_runs_old; COMMIT;")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def _begin_immediate(conn) -> None:
    """Take the write lock now (not at the first write), so read-check-write sequences cannot interleave."""
    if conn.in_transaction:
        conn.commit()
    conn.execute("BEGIN IMMEDIATE")


def recover_interrupted(conn) -> int:
    """At API start: a run that was queued or running when the process stopped will never finish. Mark it as an
    execution failure (never as an evidence outcome). Paused runs hold no worker and stay resumable."""
    ensure_schema(conn)
    n = conn.execute("UPDATE assessment_runs SET state = 'failed', outcome = 'error', message_key = 'assess.msg.interrupted', updated_at = ?"
                     " WHERE state IN ('queued','running')", (store.now(),)).rowcount
    conn.commit()
    return n


def embed_texts(texts: list[str]) -> np.ndarray | None:
    """Normalised float32 vectors, or None when the embedding model cannot load (heuristic then uses overlap)."""
    if not texts:
        return None
    try:
        from .services import ENGINE
        with ENGINE.embed_lock:
            return embed(texts).astype(np.float32)
    except Exception:
        return None


def _content(text: str) -> set[str]:
    return {t for t in tokenize(text) if t not in STOPWORDS and len(t) > 1}


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d{3})", "", normalize(text))))


# =============================================================== questions
def heuristic_questions(claim: str, slots: dict) -> list[dict]:
    """Bounded, editable questions that keep the claim's scope. The direct claim is the experiment baseline (B)."""
    ar = detect_language(claim) == "ar"
    kw = " ".join(sorted(_content(claim), key=len, reverse=True)[:5])
    qs = [{"text": claim, "aspect": "direct"}]
    if slots.get("quantity"):
        qs.append({"text": (f"ما الرقم المعلن بخصوص {kw}؟" if ar else f"What figure was officially reported for {kw}?"), "aspect": "quantity"})
    if slots.get("date"):
        qs.append({"text": (f"متى حدث ذلك: {kw}؟" if ar else f"When did this happen: {kw}?"), "aspect": "date"})
    qs.append({"text": (f"ماذا قال المصدر الرسمي عن {kw}؟" if ar else f"What did the official source say about {kw}?"), "aspect": "source"})
    return qs[:MAX_QUESTIONS]


Q_SYSTEM = """You help a fact-checker. Given ONE factual claim, write 2-3 short neutral investigation questions whose
answers would show whether the claim is accurate (who/what/when/how many/official source). Same language as the claim.
Keep every name, number and date of the claim. Do not answer them. Return JSON."""
Q_SCHEMA = {"type": "object", "properties": {"questions": {"type": "array", "items": {"type": "object", "properties": {
    "text": {"type": "string"}, "aspect": {"type": "string"}}, "required": ["text", "aspect"]}}}, "required": ["questions"]}


def generate_questions(claim: str, slots: dict, use_llm: bool) -> tuple[list[dict], str]:
    if use_llm:
        try:
            out, _ = llm.generate_structured(Q_SYSTEM, claim, Q_SCHEMA, max_tokens=400)
            qs = [{"text": str(q.get("text", "")).strip()[:300], "aspect": str(q.get("aspect", "other"))[:20]}
                  for q in out.get("questions") or [] if str(q.get("text", "")).strip()]
            if qs:
                return [{"text": claim, "aspect": "direct"}] + qs[:MAX_QUESTIONS - 1], "llm"
        except llm.LLMError:
            pass
    return heuristic_questions(claim, slots), "heuristic"


T_SYSTEM = """Translate each numbered fact-checking question into {target}. Keep every name, number, date and unit exactly;
do not add or drop information; do not answer. Return JSON with one translation per question, in order."""
T_SCHEMA = {"type": "object", "properties": {"translations": {"type": "array", "items": {"type": "string"}}}, "required": ["translations"]}


def _digits(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", normalize(text)))


def language_variants(questions: list[dict], use_llm: bool) -> tuple[list[dict], dict]:
    """Meaning-preserving variants in the other language (Arabic <-> English), so keyword search also finds evidence
    written in the other language. A translation that loses or changes a number is dropped."""
    usage = {"translated": 0, "dropped": 0}
    if not use_llm:
        return questions, usage
    by_target: dict[str, list[int]] = {}
    for i, q in enumerate(questions):
        by_target.setdefault("en" if detect_language(q["text"]) == "ar" else "ar", []).append(i)
    for target, idx in by_target.items():
        lines = "\n".join(f"{n + 1}. {questions[i]['text']}" for n, i in enumerate(idx))
        try:
            out, u = llm.generate_structured(T_SYSTEM.replace("{target}", "English" if target == "en" else "Modern Standard Arabic"),
                                             lines, T_SCHEMA, max_tokens=600)
        except llm.LLMError:
            usage["error"] = "translation_failed"
            continue
        usage["latencyMs"] = usage.get("latencyMs", 0) + (u.get("latencyMs") or 0)
        for i, tr in zip(idx, out.get("translations") or []):
            tr = str(tr).strip()[:300]
            if not tr or detect_language(tr) != target or _digits(tr) != _digits(questions[i]["text"]):
                usage["dropped"] += 1
                continue
            questions[i].setdefault("variants", []).append({"language": target, "text": tr})
            usage["translated"] += 1
    return questions, usage


def _jaccard(a: str, b: str) -> float:
    x, y = _content(a), _content(b)
    return len(x & y) / max(1, len(x | y))


# =============================================================== interpretation
def best_sentence(claim_vec, passage: str, vecs_cache: dict) -> tuple[str, int, int, float | None]:
    spans = sentences(passage) or [(0, len(passage))]
    texts = [passage[s:e] for s, e in spans]
    vecs = vecs_cache.get(passage)
    if vecs is None and claim_vec is not None:
        vecs = embed_texts(texts)
        vecs_cache[passage] = vecs
    if vecs is not None and claim_vec is not None:
        sims = vecs @ claim_vec
        i = int(np.argmax(sims))
        return texts[i], spans[i][0], spans[i][1], float(sims[i])
    return texts[0], spans[0][0], spans[0][1], None


# A sentence that reports that a claim is circulating ("a post claims that…", "يتداول ناشطون أن…") restates the
# claim without asserting it. Found on real data: a fact-check quoting the rumour it debunks scored 0.87 and was
# counted as support by both the heuristic and the model.
CLAIM_REPORT = re.compile(r"\b(claim|claims|claimed|claiming|rumou?rs?|viral|circulat\w*|alleg\w*|purport\w*|hoax)\b"
                          r"|(^|\s)[وف]?(تداول|يتداول|تتداول|متداول|المتداول|متداوله|المتداوله|زعم|يزعم|تزعم|مزاعم|ادعاء|ادعى|ادعت|اشاعه|شائعه|"
                          r"الشائعه|انتشر|انتشرت|يفيد|تفيد|منشور|منشورات|مزعوم)(\s|$)")


def heuristic_relation(claim: str, claim_slots: dict, sentence: str, sim: float | None) -> tuple[str, list[dict], str]:
    """(relation, slot comparison, reason key). A contradiction needs a replaced detail in a sentence about the
    same thing — never just low similarity."""
    cterms = _content(claim)
    overlap = len(cterms & _content(sentence)) / max(1, len(cterms))
    cmp = compare_slots(claim_slots, extract_slots(sentence))
    differs = [c["slot"] for c in cmp if c["status"] == "differs" and c["slot"] in ("date", "quantity", "negation", "entity")]
    agrees = [c["slot"] for c in cmp if c["status"] == "match" and c["slot"] in ("date", "quantity", "entity")]
    s = sim if sim is not None else overlap  # without vectors, word overlap stands in (weaker)
    if s < REL_MIN and overlap < 0.3:
        return "not_relevant", cmp, "low_similarity"
    if differs and (s >= CONTRA_MIN or overlap >= 0.5):
        return "contradicts", cmp, "detail_differs:" + ",".join(differs)
    if (s >= SUPPORT_MIN and agrees) or s >= 0.80 or (sim is None and overlap >= 0.7 and agrees):
        if CLAIM_REPORT.search(normalize(sentence)):
            return "not_established", cmp, "reports_claim"
        return "supports", cmp, "close_and_details_agree" if agrees else "very_close"
    return "not_established", cmp, "related_but_unsettled"


E_SYSTEM = """You assist a fact-checker. You get ONE claim and numbered evidence passages [E1], [E2], ... from news,
fact-check archives and documents, possibly in Arabic or English. For EACH passage decide its relationship to the claim:
  "supports"        — the passage states the same fact (same who/what/when/how many);
  "contradicts"     — the passage states something incompatible (different number/date/place, denial, correction);
  "not_established" — on topic but does not settle the claim;
  "not_relevant"    — about something else.
A passage that only REPORTS that the claim is circulating, or quotes the claim in order to check it, does NOT support
it — use "not_established" unless the passage itself states the fact (or refutes it: then "contradicts").
Give "quote": the shortest sentence copied character-for-character from that passage that justifies the decision, and
a short "reason" (one sentence) in the claim's language. Use only the passages. Never use outside knowledge. Return JSON."""
E_SCHEMA = {"type": "object", "properties": {
    "items": {"type": "array", "items": {"type": "object", "properties": {
        "id": {"type": "string"}, "relation": {"type": "string", "enum": ["supports", "contradicts", "not_established", "not_relevant"]},
        "quote": {"type": "string"}, "reason": {"type": "string"}}, "required": ["id", "relation", "quote", "reason"]}}},
    "required": ["items"]}

ST_SYSTEM = """You assist a fact-checker. You get ONE claim and the evidence items already judged against it, each with
its id, its relationship to the claim and the quoted sentence. Write 1-4 short neutral "statements" in the claim's
language summarising what this evidence shows about the claim, each citing the ids it relies on. Do not add facts,
numbers or names that are not in the quotes. If nothing settles the claim, say so. Return JSON."""
ST_SCHEMA = {"type": "object", "properties": {"statements": {"type": "array", "items": {"type": "object", "properties": {
    "text": {"type": "string"}, "citations": {"type": "array", "items": {"type": "string"}}}, "required": ["text", "citations"]}}},
    "required": ["statements"]}
# Judged in batches: one call for 16 passages overflowed the output budget (found by eval/run_assessment_eval.py:
# 4 of 7 runs truncated and silently fell back to the heuristic).
INTERP_BATCH = 6


def model_interpretation(claim: str, evidence: list[dict]) -> tuple[dict, dict]:
    """Item judgements in batches, then one statements call over the judged quotes. A failed batch leaves its items
    to the heuristic (reported in usage); LLMError only if every batch failed."""
    items, usage = [], {"model": llm.MODEL, "calls": 0, "failedBatches": 0, "promptTokens": 0, "outputTokens": 0, "latencyMs": 0, "errors": []}

    def add(u):
        usage["calls"] += 1
        for k in ("promptTokens", "outputTokens", "latencyMs"):
            usage[k] += u.get(k) or 0
    for i in range(0, len(evidence), INTERP_BATCH):
        part = evidence[i:i + INTERP_BATCH]
        user = f"CLAIM: {claim}\n\n" + "\n\n".join(f"[{e['ref']}] ({e['outlet']}, {e['publishedAt'] or 'date unknown'}) {e['text'][:900]}" for e in part)
        try:
            out, u = llm.generate_structured(E_SYSTEM, user, E_SCHEMA, max_tokens=1400)
            add(u)
            items += out.get("items") or []
        except llm.LLMError as ex:
            usage["failedBatches"] += 1
            usage["errors"].append(str(ex))
    if usage["calls"] == 0:
        raise llm.LLMError(usage["errors"][0] if usage["errors"] else "failed")
    return {"items": items}, usage


def model_statements(claim: str, evidence: list[dict], usage: dict) -> list[dict]:
    """Statements from the already-judged items (relation + located quote); not_relevant items are left out."""
    lines = [f"[{e['ref']}] {e.get('modelRelation') or e['relation']}: {(e.get('modelQuote') or e['sentence'])['text'][:300]}"
             for e in evidence if (e.get("modelRelation") or e["relation"]) != "not_relevant" and e.get("sourceRole") != "previous_check"]
    if not lines:
        return []
    try:
        out, u = llm.generate_structured(ST_SYSTEM, f"CLAIM: {claim}\n\n" + "\n".join(lines[:16]), ST_SCHEMA, max_tokens=700)
    except llm.LLMError as ex:
        usage["errors"].append(f"statements:{ex}")
        return []
    usage["calls"] += 1
    for k in ("promptTokens", "outputTokens", "latencyMs"):
        usage[k] += u.get(k) or 0
    return out.get("statements") or []


# =============================================================== sufficiency and label
def _source_key(e: dict) -> str:
    """Independence unit: the publishing site; dataset articles without a URL by outlet; a user document
    without a URL is its own unit (its provenance is unknown, which the UI says)."""
    if str(e.get("dataset") or "").startswith("social:"):   # one account = one unit (not the whole platform)
        return (e.get("outlet") or e["versionId"]).lower()
    host = urlparse(e.get("url") or "").netloc.lower().removeprefix("www.")
    if host:
        return host
    if e.get("dataset"):
        return (e.get("outlet") or e["dataset"]).lower()
    return "doc:" + e["versionId"]


def sufficiency(claim_slots: dict, questions: list[dict], evidence: list[dict], decisions: dict, prior: dict | None,
                dense_ok: bool) -> tuple[dict, str]:
    """Pure function of the stored evidence table + user decisions → (report, provisional label)."""
    # Published fact-checks are previous checks (F04): shown as context, never counted towards the label.
    used = [e for e in evidence if decisions.get(e["id"]) != "rejected" and e.get("sourceRole") != "previous_check"]
    for e in used:
        e["effective"] = e.get("modelRelation") or e["relation"]
        if decisions.get(e["id"]) == "accepted" and e["effective"] == "not_relevant":
            e["effective"] = "not_established"   # the user says it is relevant; the relationship stays unsettled
    relevant = [e for e in used if e["effective"] != "not_relevant"]
    groups: dict[str, list[str]] = {}
    for e in relevant:
        groups.setdefault(e.get("dupGroup") or _source_key(e), []).append(e["id"])
    sup_groups = {e.get("dupGroup") or _source_key(e) for e in relevant if e["effective"] == "supports"}
    con_groups = {e.get("dupGroup") or _source_key(e) for e in relevant if e["effective"] == "contradicts"}
    answered = []
    for i, q in enumerate(questions):
        # Answerability is reported separately from support: evidence can address a question without settling it.
        on_q = [e for e in relevant if i in e.get("questions", [])]
        hits = [e["id"] for e in on_q if e["effective"] in ("supports", "contradicts")]
        status = "answered" if hits else "addressed" if on_q else "unanswered"
        answered.append({"question": i, "answered": bool(hits), "status": status, "evidence": hits,
                         "addressedBy": [e["id"] for e in on_q if e["id"] not in hits]})
    claim_date = claim_slots.get("date")
    outdated = []
    if claim_date and len(claim_date) >= 7 and not claim_date.startswith("--"):
        for e in relevant:
            if e.get("publishedAt") and e["publishedAt"][:7] < claim_date[:7]:
                outdated.append(e["id"])
    copied = [g for g, ids in groups.items() if g.startswith("dup:") and len(ids) > 1]
    gaps = []
    if not relevant:
        gaps.append("no_relevant_evidence")
    if any(not a["answered"] for a in answered):
        gaps.append("unanswered_questions")
    if relevant and len(groups) == 1:
        gaps.append("single_source")
    if copied:
        gaps.append("copied_reporting")
    if outdated:
        gaps.append("evidence_predates_claim")
    if sup_groups and con_groups:
        gaps.append("conflict")
    if not dense_ok:
        gaps.append("semantic_index_unavailable")
    if prior and prior.get("outcome") == "same_claim_found":
        gaps.append("prior_check_exists")      # a reminder to read it, not evidence
    if sum(1 for e in used if e.get("disagreement")) > 0:
        gaps.append("model_heuristic_disagree")
    # The rule (documented in the UI): independent groups, not passage counts.
    s, c = len(sup_groups), len(con_groups)
    if s >= 1 and c >= 1:
        label = "conflicting"
    elif s >= 2:
        label = "supported"
    elif c >= 2:
        label = "refuted"
    else:
        label = "insufficient"
    report = {"evidenceUsed": len(used), "relevant": len(relevant),
              "factCheckArticles": sum(1 for e in evidence if e.get("sourceRole") == "previous_check"), "rejectedByUser": sum(1 for v in decisions.values() if v == "rejected"),
              "supporting": sum(1 for e in relevant if e["effective"] == "supports"),
              "contradicting": sum(1 for e in relevant if e["effective"] == "contradicts"),
              "unsettled": sum(1 for e in relevant if e["effective"] == "not_established"),
              "sourceGroups": len(groups), "supportingGroups": s, "contradictingGroups": c,
              "groups": [{"key": g, "evidence": ids} for g, ids in groups.items()],
              "questions": answered, "outdated": outdated, "copiedGroups": copied, "gaps": gaps,
              "rule": "supported: ≥2 independent source groups support and none contradict; refuted: ≥2 contradict and none "
                      "support; conflicting: both present; otherwise insufficient. Copies of one report count once."}
    return report, label


def validate_statements(statements: list[dict], evidence: list[dict]) -> tuple[list[dict], int]:
    by_ref = {e["ref"]: e for e in evidence}
    out, dropped = [], 0
    for st in statements or []:
        text = str(st.get("text", "")).strip()
        refs = []
        for c in st.get("citations") or []:
            m = re.search(r"\d+", str(c))
            e = by_ref.get(f"E{m.group()}") if m else None
            if e and e["id"] not in refs:
                refs.append(e["id"])
        if not text or not refs:
            dropped += 1
            continue
        cited = [e for e in evidence if e["id"] in refs]
        missing = sorted(_numbers(text) - set().union(*(_numbers(e["text"]) for e in cited)))
        rels = {e.get("modelRelation") or e["relation"] for e in cited}
        out.append({"text": text, "language": detect_language(text), "citations": refs, "numbersNotInSource": missing, "author": "model",
                    # semantic check, separate from citation existence: the cited items must settle something
                    "citesOnlyUnsettled": not (rels & {"supports", "contradicts"})})
    return out, dropped


def template_statements(label: str, report: dict, evidence: list[dict], ar: bool) -> list[dict]:
    """Explanation without a model: counts and the strongest items, each cited."""
    counted = [e for e in evidence if e.get("sourceRole") != "previous_check"]
    sup = [e["id"] for e in counted if e.get("effective") == "supports"][:3]
    con = [e["id"] for e in counted if e.get("effective") == "contradicts"][:3]
    out = []
    if sup:
        out.append({"text": (f"{report['supporting']} مقطعاً من {report['supportingGroups']} مصدر مستقل تذكر الأمر نفسه." if ar else
                             f"{report['supporting']} passage(s) from {report['supportingGroups']} independent source group(s) state the same fact."),
                    "citations": sup, "numbersNotInSource": [], "author": "template"})
    if con:
        out.append({"text": (f"{report['contradicting']} مقطعاً من {report['contradictingGroups']} مصدر مستقل تذكر تفصيلاً مختلفاً (رقم أو تاريخ أو نفي)." if ar else
                             f"{report['contradicting']} passage(s) from {report['contradictingGroups']} independent source group(s) give a different detail (number, date or negation)."),
                    "citations": con, "numbersNotInSource": [], "author": "template"})
    return out


# =============================================================== runs
def run_json(conn, r, current_hash: str | None = None) -> dict:
    if current_hash is None:
        c = conn.execute("SELECT revision FROM claims WHERE id = ?", (r["claim_id"],)).fetchone()
        rev = _rev_json(conn.execute("SELECT * FROM claim_revisions WHERE claim_id = ? AND revision = ?", (r["claim_id"], c["revision"])).fetchone())
        current_hash = _input_hash(rev["text"], rev["slots"])
    return {"id": r["id"], "investigationId": r["investigation_id"], "claimId": r["claim_id"], "claimRevision": r["claim_revision"],
            "state": r["state"], "progress": r["progress"], "outcome": r["outcome"], "messageKey": r["message_key"],
            "method": r["method"], "model": r["model"], "promptVersion": r["prompt_version"],
            "questions": json.loads(r["questions_json"]), "evidence": json.loads(r["evidence_json"]),
            "sufficiency": json.loads(r["sufficiency_json"]), "label": r["label"], "explanation": json.loads(r["explanation_json"]),
            "decisions": json.loads(r["decisions_json"]), "prior": json.loads(r["prior_json"]) if r["prior_json"] else None,
            "socialRunId": r["social_run_id"], "config": json.loads(r["config_json"]), "usage": json.loads(r["usage_json"]),
            "reviewQuestions": bool(r["review_questions"]), "questionMethod": r["question_method"],
            "decisionLog": json.loads(r["decision_log_json"] or "[]"), "inherited": json.loads(r["inherited_json"] or "{}"),
            "stale": r["input_hash"] != current_hash, "createdAt": r["created_at"], "updatedAt": r["updated_at"]}


def _with_versions(conn, out: dict) -> dict:
    """Citations point at exact document versions; a deleted version makes the run stale (its citations no longer resolve)."""
    vids = sorted({e["versionId"] for e in out["evidence"]})
    present = {r[0] for r in conn.execute(f"SELECT id FROM documents WHERE id IN ({','.join('?' * len(vids))})", vids)} if vids else set()
    out["missingVersions"] = [v for v in vids if v not in present]
    out["stale"] = out["stale"] or bool(out["missingVersions"])
    return out


def _set(conn, run_id: str, **fields) -> None:
    fields["updated_at"] = store.now()
    conn.execute(f"UPDATE assessment_runs SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), run_id))
    conn.commit()


def start_run(conn, inv_id: str, claim_id: str, revision: int, questions: list[str] | None = None,
              social_run_id: str | None = None, review_questions: bool = False) -> dict:
    ensure_schema(conn)
    r = _claim_row(conn, claim_id, inv_id)
    if revision != r["revision"]:
        raise Conflict("revision_conflict")
    rev = _rev_json(conn.execute("SELECT * FROM claim_revisions WHERE claim_id = ? AND revision = ?", (claim_id, revision)).fetchone())
    gen = llm.status()
    method = "llm" if gen["available"] else "heuristic"
    qs = [{"text": q.strip()[:300], "aspect": "user"} for q in (questions or []) if q and q.strip()][:MAX_QUESTIONS]
    rid, t = f"asr-{uuid.uuid4().hex[:12]}", store.now()
    conn.execute("INSERT INTO assessment_runs(id, investigation_id, claim_id, claim_revision, input_hash, state, message_key, method, model,"
                 " prompt_version, questions_json, social_run_id, review_questions, created_at, updated_at)"
                 " VALUES (?,?,?,?,?,'queued','assess.msg.queued',?,?,?,?,?,?,?,?)",
                 (rid, inv_id, claim_id, revision, _input_hash(rev["text"], rev["slots"]), method, gen["model"] if method == "llm" else None,
                  PROMPT_VERSION, json.dumps(qs, ensure_ascii=False), social_run_id, int(bool(review_questions)), t, t))
    conn.commit()
    RUNNER.submit(execute_run, rid)
    return get_run(conn, rid, inv_id)


def get_run(conn, run_id: str, inv_id: str) -> dict:
    ensure_schema(conn)
    r = conn.execute("SELECT * FROM assessment_runs WHERE id = ?", (run_id,)).fetchone()
    if not r or r["investigation_id"] != inv_id:
        raise NotFound(run_id)
    return _with_versions(conn, run_json(conn, r))


def list_runs(conn, inv_id: str, claim_id: str) -> list[dict]:
    ensure_schema(conn)
    _claim_row(conn, claim_id, inv_id)
    return [_with_versions(conn, run_json(conn, r)) for r in
            conn.execute("SELECT * FROM assessment_runs WHERE claim_id = ? ORDER BY created_at DESC, rowid DESC", (claim_id,))]


def resume_run(conn, inv_id: str, run_id: str, revision: int, questions: list[str] | None) -> dict:
    """Continue a run paused after question generation, with the user's edited questions. Authorised only against
    the claim revision the run was started for, and only if that revision still has the same text and slots."""
    ensure_schema(conn)
    r = conn.execute("SELECT * FROM assessment_runs WHERE id = ?", (run_id,)).fetchone()
    if not r or r["investigation_id"] != inv_id:
        raise NotFound(run_id)
    if r["state"] != "paused":
        raise Conflict("run_not_paused")
    c = _claim_row(conn, r["claim_id"], inv_id)
    rev = _rev_json(conn.execute("SELECT * FROM claim_revisions WHERE claim_id = ? AND revision = ?", (r["claim_id"], c["revision"])).fetchone())
    if revision != r["claim_revision"] or c["revision"] != r["claim_revision"] or _input_hash(rev["text"], rev["slots"]) != r["input_hash"]:
        raise Conflict("revision_conflict")
    old = json.loads(r["questions_json"])
    if questions is not None:
        aspects = {q["text"]: q.get("aspect", "user") for q in old}
        kept = [q.strip()[:300] for q in questions if q and q.strip()][:MAX_QUESTIONS]
        new = [{"text": q, "aspect": aspects.get(q, "user")} for q in kept]
        method = r["question_method"] if [q["text"] for q in new] == [q["text"] for q in old] else f"{r['question_method']}+edited"
    else:
        new, method = old, r["question_method"]
    # BEGIN IMMEDIATE: two resumes at once must not both queue the run.
    _begin_immediate(conn)
    if conn.execute("SELECT state FROM assessment_runs WHERE id = ?", (run_id,)).fetchone()["state"] != "paused":
        conn.rollback()
        raise Conflict("run_not_paused")
    conn.execute("UPDATE assessment_runs SET state = 'queued', message_key = 'assess.msg.queued', questions_json = ?, question_method = ?,"
                 " review_questions = 0, updated_at = ? WHERE id = ?", (json.dumps(new, ensure_ascii=False), method, store.now(), run_id))
    conn.commit()
    RUNNER.submit(execute_run, run_id)
    return get_run(conn, run_id, inv_id)


def cancel_run(conn, run_id: str, inv_id: str) -> dict:
    r = get_run(conn, run_id, inv_id)
    if r["state"] in ("queued", "running", "paused"):
        _set(conn, run_id, state="cancelled", message_key="assess.msg.cancelled")
    return get_run(conn, run_id, inv_id)


def _cancelled(conn, run_id: str) -> bool:
    return conn.execute("SELECT state FROM assessment_runs WHERE id = ?", (run_id,)).fetchone()["state"] == "cancelled"


def execute_run(run_id: str) -> None:
    from . import services  # local import: services does not import this module
    conn = store.db()
    ensure_schema(conn)
    run = conn.execute("SELECT * FROM assessment_runs WHERE id = ?", (run_id,)).fetchone()
    if not run or run["state"] != "queued":
        return
    inv_id = run["investigation_id"]
    try:
        _set(conn, run_id, state="running", progress=5, message_key="assess.msg.questions")
        rev = _rev_json(conn.execute("SELECT * FROM claim_revisions WHERE claim_id = ? AND revision = ?", (run["claim_id"], run["claim_revision"])).fetchone())
        claim, slots = rev["text"], rev["slots"]
        use_llm = run["method"] == "llm"
        questions = json.loads(run["questions_json"])
        q_method = run["question_method"] or "user"
        if not questions:
            questions, q_method = generate_questions(claim, slots, use_llm)
        if not any(q["text"] == claim for q in questions):
            questions = [{"text": claim, "aspect": "direct"}] + questions[:MAX_QUESTIONS - 1]   # the direct baseline is always kept
        if run["review_questions"]:
            # Checkpoint: the questions are saved and the worker is released; resume_run continues from here.
            _set(conn, run_id, state="paused", progress=10, message_key="assess.msg.paused", question_method=q_method,
                 questions_json=json.dumps(questions, ensure_ascii=False))
            return
        for q in questions:
            q.pop("variants", None)
        questions, t_usage = language_variants(questions, use_llm)
        _set(conn, run_id, progress=15, message_key="assess.msg.retrieving", question_method=q_method,
             questions_json=json.dumps(questions, ensure_ascii=False))

        # ---- retrieval: per question, both languages, dataset corpus + this investigation's documents
        found: dict[str, dict] = {}
        partial = False
        for qi, q in enumerate(questions):
            if _cancelled(conn, run_id):
                return
            items = []
            for text in [q["text"]] + [v["text"] for v in q.get("variants", [])]:
                res = services.search_passages(conn, inv_id, text, {"languages": ["ar", "en"], "includeUnknownDates": True, "scope": "all"}, k=PER_QUESTION)
                partial = partial or res["partial"]
                items += res["results"]
            for item in items:
                pid = item["passage"]["id"]
                if pid not in found:
                    found[pid] = {"item": item, "questions": [qi], "origin": "retrieved"}
                elif qi not in found[pid]["questions"]:
                    found[pid]["questions"].append(qi)
        for pid in services.list_attached(conn, inv_id):          # evidence the user chose stays in, ranked first
            p = conn.execute("SELECT * FROM passages WHERE id = ?", (pid,)).fetchone()
            if not p:
                continue
            d = conn.execute("SELECT * FROM documents WHERE id = ?", (p["version_id"],)).fetchone()
            if d and (d["investigation_id"] in (None, inv_id)):
                entry = found.setdefault(pid, {"item": {"passage": services.passage_json(p), "document": services.document_json(d, with_text=False)},
                                               "questions": [], "origin": "attached"})
                entry["origin"] = "attached"
        ordered = sorted(found.values(), key=lambda f: (f["origin"] != "attached", -len(f["questions"])))[:MAX_EVIDENCE]
        _set(conn, run_id, progress=45, message_key="assess.msg.reading")

        # ---- interpretation
        cvec = embed_texts([claim])
        claim_vec = cvec[0] if cvec is not None else None
        cache: dict = {}
        evidence = []
        for i, f in enumerate(ordered, start=1):
            p, d = f["item"]["passage"], f["item"]["document"]
            sent, s, e, sim = best_sentence(claim_vec, p["text"], cache)
            rel, cmp, why = heuristic_relation(claim, slots, sent, sim)
            evidence.append({"id": p["id"], "ref": f"E{i}", "versionId": p["versionId"], "page": p["page"], "paragraph": p["paragraph"],
                             "text": p["text"], "language": p["language"], "title": d["title"], "outlet": d["outlet"], "url": d.get("canonicalUrl"),
                             "publishedAt": d.get("publishedAt"), "dataset": d.get("dataset"), "sourceRole": d.get("sourceRole"),
                             "origin": f["origin"], "questions": f["questions"],
                             "sentence": {"text": sent, "start": s, "end": e}, "similarity": round(sim, 3) if sim is not None else None,
                             "relation": rel, "reason": why, "comparison": [c for c in cmp if c["status"] != "unknown" or c["slot"] in ("date", "quantity")],
                             "modelRelation": None, "modelQuote": None, "modelReason": None, "disagreement": False})
        # copied/shared reporting: near-identical passages from different outlets form one group
        vecs = embed_texts([e["text"][:500] for e in evidence]) if evidence else None
        if len(evidence) > 1:
            # Without the embedding model, near-identical wording (word Jaccard) still reveals copied reporting.
            sims = vecs @ vecs.T if vecs is not None else None
            gid = 0
            for a in range(len(evidence)):
                for b in range(a + 1, len(evidence)):
                    same = sims[a, b] >= DUP_COSINE if sims is not None else _jaccard(evidence[a]["text"], evidence[b]["text"]) >= 0.8
                    if same and _source_key(evidence[a]) != _source_key(evidence[b]):
                        g = evidence[a].get("dupGroup") or evidence[b].get("dupGroup")
                        if not g:
                            gid += 1; g = f"dup:{gid}"
                        evidence[a]["dupGroup"] = evidence[b]["dupGroup"] = g

        statements, usage, dropped = [], {}, 0
        method = "heuristic"
        if use_llm and evidence and not _cancelled(conn, run_id):
            _set(conn, run_id, progress=60, message_key="assess.msg.model")
            try:
                out, usage = model_interpretation(claim, evidence)
                by_ref = {e["ref"]: e for e in evidence}
                for it in out.get("items") or []:
                    m = re.search(r"\d+", str(it.get("id")))
                    e = by_ref.get(f"E{m.group()}") if m else None
                    if not e:
                        continue
                    quote = str(it.get("quote", "")).strip()
                    loc = locate(quote, e["text"]) if quote else None
                    if not loc:          # an unlocatable justification is not trusted: keep the heuristic's decision
                        e["modelReason"] = "quote_not_found"
                        continue
                    e["modelRelation"] = it.get("relation") if it.get("relation") in ("supports", "contradicts", "not_established", "not_relevant") else None
                    e["modelQuote"] = {"text": e["text"][loc[0]:loc[1]], "start": loc[0], "end": loc[1], "match": loc[2]}
                    e["modelReason"] = str(it.get("reason", ""))[:400]
                    if e["modelRelation"] == "supports" and CLAIM_REPORT.search(normalize(e["modelQuote"]["text"])):
                        e["modelRelation"], e["modelReason"] = "not_established", "reports_claim"
                    e["disagreement"] = bool(e["modelRelation"]) and {e["modelRelation"], e["relation"]} in ({"supports", "contradicts"},)
                counted = [e for e in evidence if e.get("sourceRole") != "previous_check"]
                statements, dropped = validate_statements(model_statements(claim, evidence, usage), evidence)
                keep = {e["id"] for e in counted}
                n = len(statements)
                statements = [st for st in statements if any(c in keep for c in st["citations"])]
                dropped += n - len(statements)
                method = "llm" if not usage["failedBatches"] else "llm_partial"
            except llm.LLMError as ex:
                usage = {"error": str(ex)}
                method = "heuristic_fallback"

        prior_row = conn.execute("SELECT * FROM fact_check_runs WHERE claim_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1", (run["claim_id"],)).fetchone()
        prior = None
        if prior_row:
            ms = json.loads(prior_row["results_json"])
            prior = {"runId": prior_row["id"], "outcome": prior_row["outcome"], "claimRevision": prior_row["claim_revision"],
                     "sameClaim": [{"publisher": m["factCheck"]["publisher"], "verdict": m["factCheck"]["verdictOriginal"], "url": m["factCheck"]["url"],
                                    "publishedAt": m["factCheck"]["publishedAt"]} for m in ms if m.get("kind") == "same_claim"][:3]}
        # Human work carries over: accept/reject decisions from the latest earlier run on the same claim text and
        # slots apply again to the same passages (shown as inherited; the user can change them).
        decisions, inherited, log = {}, {}, []
        prev = conn.execute("SELECT id, decisions_json FROM assessment_runs WHERE claim_id = ? AND input_hash = ? AND id != ? AND state = 'succeeded'"
                            " AND decisions_json != '{}' ORDER BY created_at DESC, rowid DESC LIMIT 1",
                            (run["claim_id"], run["input_hash"], run_id)).fetchone()
        if prev:
            ids = {e["id"] for e in evidence}
            for eid, dec in json.loads(prev["decisions_json"]).items():
                if eid in ids:
                    decisions[eid] = dec
                    inherited[eid] = prev["id"]
                    log.append({"evidence": eid, "decision": dec, "at": store.now(), "source": f"inherited:{prev['id']}"})
        report, label = sufficiency(slots, questions, evidence, decisions, prior, services.ENGINE.dense_ready)
        if decisions and statements:
            statements = [st for st in statements if any(decisions.get(c) != "rejected" for c in st["citations"])]
        if not statements:
            statements = template_statements(label, report, [e for e in evidence if decisions.get(e["id"]) != "rejected"], detect_language(claim) == "ar")
        outcome = "ok" if label != "insufficient" else "insufficient_evidence"
        if partial and outcome == "ok":
            outcome = "partial"
        _set(conn, run_id, state="succeeded", progress=100, outcome=outcome, message_key=f"assess.msg.{outcome}", method=method,
             evidence_json=json.dumps(evidence, ensure_ascii=False), sufficiency_json=json.dumps(report, ensure_ascii=False), label=label,
             explanation_json=json.dumps(statements, ensure_ascii=False), prior_json=json.dumps(prior, ensure_ascii=False) if prior else None,
             decisions_json=json.dumps(decisions), inherited_json=json.dumps(inherited), decision_log_json=json.dumps(log),
             config_json=json.dumps({"questionMethod": q_method, "perQuestion": PER_QUESTION, "maxEvidence": MAX_EVIDENCE,
                                     "thresholds": {"relevant": REL_MIN, "contradiction": CONTRA_MIN, "support": SUPPORT_MIN, "duplicate": DUP_COSINE},
                                     "semanticIndex": services.ENGINE.dense_ready, "embedder": EMBEDDER, "statementsDropped": dropped,
                                     "retrieval": {"languages": ["ar", "en"], "scope": "all", "includeUnknownDates": True},
                                     "queryVariants": sum(len(q.get("variants", [])) for q in questions),
                                     "copyDetection": "embedding" if vecs is not None else "word_jaccard"}),
             usage_json=json.dumps({"interpretation": usage, "translation": t_usage}))
    except Exception as e:  # execution failure — never an evidence outcome
        _set(conn, run_id, state="failed", outcome="error", message_key="assess.msg.error", usage_json=json.dumps({"error": type(e).__name__}))


def set_decision(conn, inv_id: str, run_id: str, evidence_id: str, decision: str | None) -> dict:
    """The user accepts/rejects an evidence item; sufficiency and the provisional label are recomputed from the
    stored table (no new retrieval, no model call)."""
    from . import services
    ensure_schema(conn)
    # BEGIN IMMEDIATE serialises read-modify-write of the decision table: two reviewers clicking at once cannot
    # overwrite each other's decision.
    _begin_immediate(conn)
    try:
        out = _set_decision_locked(conn, inv_id, run_id, evidence_id, decision, services)
    except Exception:
        conn.rollback()
        raise
    return out


def _set_decision_locked(conn, inv_id: str, run_id: str, evidence_id: str, decision: str | None, services) -> dict:
    r = conn.execute("SELECT * FROM assessment_runs WHERE id = ?", (run_id,)).fetchone()
    if not r or r["investigation_id"] != inv_id:
        raise NotFound(run_id)
    if r["state"] != "succeeded":
        raise Conflict("run_not_finished")
    evidence = json.loads(r["evidence_json"])
    if not any(e["id"] == evidence_id for e in evidence):
        raise NotFound(evidence_id)
    decisions = json.loads(r["decisions_json"])
    inherited = json.loads(r["inherited_json"] or "{}")
    log = json.loads(r["decision_log_json"] or "[]")
    if decision in ("accepted", "rejected"):
        decisions[evidence_id] = decision
    else:
        decisions.pop(evidence_id, None)
    inherited.pop(evidence_id, None)
    log.append({"evidence": evidence_id, "decision": decision, "at": store.now(), "source": "user"})
    rev = _rev_json(conn.execute("SELECT * FROM claim_revisions WHERE claim_id = ? AND revision = ?", (r["claim_id"], r["claim_revision"])).fetchone())
    report, label = sufficiency(rev["slots"], json.loads(r["questions_json"]), evidence, decisions,
                                json.loads(r["prior_json"]) if r["prior_json"] else None, services.ENGINE.dense_ready)
    explanation = json.loads(r["explanation_json"])
    if all(s.get("author") == "template" for s in explanation):
        explanation = template_statements(label, report, [e for e in evidence if decisions.get(e["id"]) != "rejected"], detect_language(rev["text"]) == "ar")
    else:   # model statements citing only rejected evidence no longer stand
        explanation = [s for s in explanation if any(decisions.get(c) != "rejected" for c in s["citations"])]
    _set(conn, run_id, decisions_json=json.dumps(decisions), inherited_json=json.dumps(inherited), decision_log_json=json.dumps(log[-500:]),
         sufficiency_json=json.dumps(report, ensure_ascii=False), label=label,
         evidence_json=json.dumps(evidence, ensure_ascii=False), explanation_json=json.dumps(explanation, ensure_ascii=False),
         outcome="ok" if label != "insufficient" else "insufficient_evidence")
    return get_run(conn, run_id, inv_id)


# =============================================================== human conclusions
def conclusion_json(r, current_hash: str) -> dict:
    return {"id": r["id"], "claimId": r["claim_id"], "claimRevision": r["claim_revision"], "runId": r["run_id"], "label": r["label"],
            "rationale": r["rationale"], "reviewer": r["reviewer"], "evidence": json.loads(r["evidence_json"]), "createdAt": r["created_at"],
            "supersededBy": r["superseded_by"], "stale": r["input_hash"] != current_hash}


def add_conclusion(conn, inv_id: str, claim_id: str, revision: int, run_id: str | None, label: str, rationale: str,
                   reviewer: str = "local-user") -> dict:
    ensure_schema(conn)
    r = _claim_row(conn, claim_id, inv_id)
    if revision != r["revision"]:
        raise Conflict("revision_conflict")
    if label not in HUMAN_LABELS:
        raise Invalid("invalid_label")
    if not rationale.strip():
        raise Invalid("rationale_required")
    ev = []
    if run_id:
        run = get_run(conn, run_id, inv_id)
        if run["claimId"] != claim_id:
            raise NotFound(run_id)
        ev = [{"id": e["id"], "versionId": e["versionId"], "relation": e.get("modelRelation") or e["relation"]}
              for e in run["evidence"] if run["decisions"].get(e["id"]) != "rejected" and (e.get("modelRelation") or e["relation"]) != "not_relevant"]
    rev = _rev_json(conn.execute("SELECT * FROM claim_revisions WHERE claim_id = ? AND revision = ?", (claim_id, revision)).fetchone())
    h = _input_hash(rev["text"], rev["slots"])
    cid, t = f"con-{uuid.uuid4().hex[:12]}", store.now()
    conn.execute("INSERT INTO reviewer_conclusions VALUES (?,?,?,?,?,?,?,?,?,?,NULL)",
                 (cid, claim_id, revision, run_id, h, label, rationale.strip()[:4000], reviewer, json.dumps(ev), t))
    # A newer human conclusion visibly supersedes the earlier one; nothing is deleted.
    conn.execute("UPDATE reviewer_conclusions SET superseded_by = ? WHERE claim_id = ? AND id != ? AND superseded_by IS NULL", (cid, claim_id, cid))
    conn.commit()
    return conclusion_json(conn.execute("SELECT * FROM reviewer_conclusions WHERE id = ?", (cid,)).fetchone(), h)


def list_conclusions(conn, inv_id: str, claim_id: str) -> list[dict]:
    ensure_schema(conn)
    r = _claim_row(conn, claim_id, inv_id)
    rev = _rev_json(conn.execute("SELECT * FROM claim_revisions WHERE claim_id = ? AND revision = ?", (claim_id, r["revision"])).fetchone())
    h = _input_hash(rev["text"], rev["slots"])
    return [conclusion_json(x, h) for x in conn.execute("SELECT * FROM reviewer_conclusions WHERE claim_id = ? ORDER BY created_at DESC, rowid DESC", (claim_id,))]
