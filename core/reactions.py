"""F07 — audience-reaction analysis over a bounded, automatically collected sample (stage 07).

Flow: decision target (revisioned) -> collection run (core.social, purpose `reactions`) -> analysis run:
  1. eligible posts only (duplicates/copies, unrelated, too-short posts keep their exclusion reason in social_posts);
  2. sentiment baseline  = multilingual XLM-R fine-tuned on tweets (cardiffnlp/twitter-xlm-roberta-base-sentiment),
     run locally on the original text: positive / neutral / negative, plus `mixed` and `uncertain` from its scores;
  3. stance baseline     = local LLM (core.llm, qwen2.5) conditioned on the decision text: support / oppose /
     no_clear_position, plus abstention (`uncertain`) and `off_target`. Separate from sentiment on purpose:
     angry-but-supportive and calm-but-opposed posts are common;
  4. reasons             = short phrases the stance model quotes or paraphrases from the post, grouped by meaning,
     every group linked to the original posts that state it (a post may give two reasons);
  5. aggregates          = computed on read from predictions + reviewer corrections, with reconciled counts and
     separate denominators for sentiment and stance.

Rules that keep it honest:
  * this is a sample of what one source returned for these queries and this window, never "public opinion";
  * a copied post is not independent recurrence (copies are excluded before classification);
  * reviewer corrections are stored as their own rows; the model's output is never overwritten;
  * low confidence ("uncertain") is kept apart from a confident "no clear position";
  * an unavailable model or source gives an explicit partial/unavailable outcome, not an empty chart.

Settings:
    PLATFORM_SENTIMENT_MODEL   cardiffnlp/twitter-xlm-roberta-base-sentiment
    PLATFORM_SENTIMENT         on (default) | off"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import llm, social, store
from .nlp import detect_language, extract_slots, normalize, tokenize
from .retrieval import STOPWORDS, embed

SENTIMENT_MODEL = os.environ.get("PLATFORM_SENTIMENT_MODEL", "cardiffnlp/twitter-xlm-roberta-base-sentiment")
SENTIMENT_ON = os.environ.get("PLATFORM_SENTIMENT", "on").lower() != "off"
PROMPT_VERSION = "f07-stance-v4"

SENTIMENTS = ("positive", "neutral", "negative", "mixed")
STANCES = ("support", "oppose", "no_clear_position")
REVIEW_FIELDS = {"sentiment": SENTIMENTS, "stance": STANCES + ("off_target",)}

SENTIMENT_MIN = 0.50       # top class probability below this -> sentiment `uncertain`
MIXED_MIN = 0.30           # positive and negative both at least this -> `mixed`
STANCE_MIN_CONF = 0.60     # model confidence below this -> stance `uncertain` (abstained)
REASON_JOIN = 0.70         # MiniLM cosine to join a reason group
MIN_SAMPLE = 20            # fewer stance-classified posts than this -> inadequate data for distributions
MAX_CLASSIFY = 150         # hard cap of posts sent to the stance model per analysis
COLLECTION_WAIT_S = 20 * 60

RUNNER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reactions")


class NotFound(LookupError):
    pass


class Invalid(ValueError):
    pass


class Conflict(Exception):
    pass


SCHEMA = """
CREATE TABLE IF NOT EXISTS reaction_targets (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
  current_revision INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reaction_target_revisions (
  target_id TEXT NOT NULL REFERENCES reaction_targets(id) ON DELETE CASCADE,
  revision INTEGER NOT NULL, decision TEXT NOT NULL, context TEXT NOT NULL DEFAULT '',
  entities_json TEXT NOT NULL DEFAULT '[]', language TEXT NOT NULL, created_at TEXT NOT NULL,
  PRIMARY KEY (target_id, revision)
);
CREATE TABLE IF NOT EXISTS reaction_analyses (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
  target_id TEXT NOT NULL REFERENCES reaction_targets(id) ON DELETE CASCADE,
  target_revision INTEGER NOT NULL,
  collection_run_id TEXT NOT NULL REFERENCES social_runs(id) ON DELETE CASCADE,
  state TEXT NOT NULL CHECK (state IN ('queued','waiting','running','succeeded','failed','cancelled')),
  progress INTEGER NOT NULL DEFAULT 0, outcome TEXT, message_key TEXT,
  sentiment_model TEXT, stance_model TEXT, prompt_version TEXT NOT NULL,
  reasons_json TEXT NOT NULL DEFAULT '[]', errors_json TEXT NOT NULL DEFAULT '[]', usage_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS reaction_analyses_inv ON reaction_analyses(investigation_id, created_at);
CREATE TABLE IF NOT EXISTS reaction_predictions (
  analysis_id TEXT NOT NULL REFERENCES reaction_analyses(id) ON DELETE CASCADE,
  post_id TEXT NOT NULL,
  sentiment TEXT, sentiment_scores_json TEXT, sentiment_status TEXT NOT NULL,
  stance TEXT, stance_raw TEXT, stance_confidence REAL, stance_status TEXT NOT NULL, abstain_reason TEXT,
  flags_json TEXT NOT NULL DEFAULT '{}', reasons_json TEXT NOT NULL DEFAULT '[]', evidence TEXT,
  PRIMARY KEY (analysis_id, post_id)
);
CREATE TABLE IF NOT EXISTS reaction_reviews (
  id TEXT PRIMARY KEY,
  analysis_id TEXT NOT NULL REFERENCES reaction_analyses(id) ON DELETE CASCADE,
  post_id TEXT NOT NULL, field TEXT NOT NULL CHECK (field IN ('sentiment','stance')),
  label TEXT, note TEXT NOT NULL DEFAULT '', reviewer TEXT NOT NULL, created_at TEXT NOT NULL, superseded_by TEXT
);
CREATE INDEX IF NOT EXISTS reaction_reviews_post ON reaction_reviews(analysis_id, post_id);
"""
_schema_done: set[int] = set()


def ensure_schema(conn) -> None:
    if id(conn) not in _schema_done:
        social.ensure_schema(conn)
        conn.executescript(SCHEMA)
        _schema_done.add(id(conn))


# =============================================================== decision targets
def _target_json(conn, t) -> dict:
    revs = [{"revision": r["revision"], "decision": r["decision"], "context": r["context"], "entities": json.loads(r["entities_json"]),
             "language": r["language"], "createdAt": r["created_at"]}
            for r in conn.execute("SELECT * FROM reaction_target_revisions WHERE target_id = ? ORDER BY revision", (t["id"],))]
    cur = next(r for r in revs if r["revision"] == t["current_revision"])
    return {"id": t["id"], "investigationId": t["investigation_id"], "revision": t["current_revision"], **{k: cur[k] for k in ("decision", "context", "entities", "language")},
            "revisions": revs, "createdAt": t["created_at"], "updatedAt": t["updated_at"]}


def _target_row(conn, inv_id: str, target_id: str):
    t = conn.execute("SELECT * FROM reaction_targets WHERE id = ?", (target_id,)).fetchone()
    if not t or t["investigation_id"] != inv_id:
        raise NotFound(target_id)
    return t


def _clean(decision: str, context: str, entities: list[str] | None) -> tuple[str, str, list[str], str]:
    decision, context = (decision or "").strip(), (context or "").strip()
    if not decision:
        raise Invalid("decision_required")
    ents = [e.strip() for e in (entities if entities is not None else extract_slots(decision + " " + context).get("entities") or []) if e and e.strip()]
    return decision[:1000], context[:2000], list(dict.fromkeys(ents))[:12], detect_language(decision)


def create_target(conn, inv_id: str, decision: str, context: str = "", entities: list[str] | None = None) -> dict:
    ensure_schema(conn)
    if not conn.execute("SELECT 1 FROM investigations WHERE id = ?", (inv_id,)).fetchone():
        raise NotFound(inv_id)
    d, c, e, lang = _clean(decision, context, entities)
    tid, t = f"tgt-{uuid.uuid4().hex[:10]}", store.now()
    conn.execute("INSERT INTO reaction_targets(id, investigation_id, current_revision, created_at, updated_at) VALUES (?,?,1,?,?)", (tid, inv_id, t, t))
    conn.execute("INSERT INTO reaction_target_revisions(target_id, revision, decision, context, entities_json, language, created_at) VALUES (?,1,?,?,?,?,?)",
                 (tid, d, c, json.dumps(e, ensure_ascii=False), lang, t))
    conn.commit()
    return get_target(conn, inv_id, tid)


def revise_target(conn, inv_id: str, target_id: str, expected_revision: int, decision: str, context: str = "",
                  entities: list[str] | None = None) -> dict:
    ensure_schema(conn)
    t = _target_row(conn, inv_id, target_id)
    if t["current_revision"] != expected_revision:
        raise Conflict(target_id)
    d, c, e, lang = _clean(decision, context, entities)
    cur = conn.execute("SELECT * FROM reaction_target_revisions WHERE target_id = ? AND revision = ?", (target_id, expected_revision)).fetchone()
    if (cur["decision"], cur["context"], json.loads(cur["entities_json"])) == (d, c, e):
        return get_target(conn, inv_id, target_id)
    n, now = expected_revision + 1, store.now()
    conn.execute("INSERT INTO reaction_target_revisions(target_id, revision, decision, context, entities_json, language, created_at) VALUES (?,?,?,?,?,?,?)",
                 (target_id, n, d, c, json.dumps(e, ensure_ascii=False), lang, now))
    conn.execute("UPDATE reaction_targets SET current_revision = ?, updated_at = ? WHERE id = ?", (n, now, target_id))
    conn.commit()
    return get_target(conn, inv_id, target_id)


def get_target(conn, inv_id: str, target_id: str) -> dict:
    ensure_schema(conn)
    return _target_json(conn, _target_row(conn, inv_id, target_id))


def list_targets(conn, inv_id: str) -> list[dict]:
    ensure_schema(conn)
    return [_target_json(conn, t) for t in conn.execute("SELECT * FROM reaction_targets WHERE investigation_id = ? ORDER BY created_at DESC, rowid DESC", (inv_id,))]


def _revision(conn, target_id: str, revision: int):
    return conn.execute("SELECT * FROM reaction_target_revisions WHERE target_id = ? AND revision = ?", (target_id, revision)).fetchone()


def target_text(rev) -> str:
    return rev["decision"] + (f" — {rev['context']}" if rev["context"] else "")


# =============================================================== sentiment baseline (XLM-R)
_sent: dict = {"pipe": None, "error": None}
_sent_lock = threading.Lock()


def _load_sentiment():
    with _sent_lock:
        if _sent["pipe"] is not None or _sent["error"]:
            return _sent["pipe"]
        if not SENTIMENT_ON:
            _sent["error"] = "disabled"
            return None
        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
            try:
                tok = AutoTokenizer.from_pretrained(SENTIMENT_MODEL, local_files_only=True)
                model = AutoModelForSequenceClassification.from_pretrained(SENTIMENT_MODEL, local_files_only=True)
            except OSError:
                tok = AutoTokenizer.from_pretrained(SENTIMENT_MODEL)
                model = AutoModelForSequenceClassification.from_pretrained(SENTIMENT_MODEL)
            model.eval()
            labels = [str(model.config.id2label[i]).lower() for i in range(model.config.num_labels)]
            if not set(labels) >= {"negative", "neutral", "positive"}:
                labels = ["negative", "neutral", "positive"][: model.config.num_labels]  # LABEL_0..2 checkpoints
            _sent["pipe"] = (tok, model, labels, torch)
        except Exception as e:  # missing download / library: sentiment becomes unavailable, stance still runs
            _sent["error"] = f"{type(e).__name__}"
        return _sent["pipe"]


def _prep(text: str) -> str:
    """The checkpoint was trained with users and links masked."""
    t = re.sub(r"@\w+", "@user", text)
    return re.sub(r"https?://\S+", "http", t)


def sentiment_scores(texts: list[str]) -> list[dict] | None:
    """Per text {'negative','neutral','positive'} probabilities, or None if the model is unavailable."""
    pipe = _load_sentiment()
    if pipe is None:
        return None
    tok, model, labels, torch = pipe
    out: list[dict] = []
    with torch.no_grad():
        for i in range(0, len(texts), 32):
            batch = tok([_prep(t) for t in texts[i:i + 32]], padding=True, truncation=True, max_length=256, return_tensors="pt")
            probs = torch.softmax(model(**batch).logits, dim=-1).tolist()
            out += [{labels[j]: round(p[j], 4) for j in range(len(labels))} for p in probs]
    return out


def sentiment_status() -> dict:
    _load_sentiment()
    return {"model": SENTIMENT_MODEL, "available": _sent["pipe"] is not None, "reason": "ok" if _sent["pipe"] is not None else _sent["error"]}


def sentiment_label(scores: dict) -> tuple[str, float]:
    """Model label from probabilities: `mixed` when both poles are strong, `uncertain` when no class dominates."""
    pos, neg = scores.get("positive", 0.0), scores.get("negative", 0.0)
    top = max(scores, key=scores.get)
    if pos >= MIXED_MIN and neg >= MIXED_MIN:
        return "mixed", round(min(pos, neg), 3)
    if scores[top] < SENTIMENT_MIN:
        return "uncertain", round(scores[top], 3)
    return top, round(scores[top], 3)


# =============================================================== stance baseline (local LLM, target-conditioned)
ST_SYSTEM = """You label the position of a social-media post's AUTHOR towards one stated DECISION.
Answer with JSON only. Fill the fields in order: first restate what the author actually means, then label it.

intended_meaning: one short sentence in English with what the author really means about the decision
  (for sarcasm, the opposite of the literal words).
about_target: true if the post is about the decision or its subject, including questions, news and jokes about it.
  false only when it is about something else entirely.
stance:
- "support": the author favours the decision (including reluctant or conditional acceptance).
- "oppose": the author rejects the decision, mocks it, or demands it be reversed.
- "no_clear_position": about the decision but takes no side (sharing news, a neutral question, asking if it is true).
- "cannot_tell": the text does not let you decide (unclear sarcasm, missing context, unknown slang).

Rules:
- Sentiment is not stance: an angry or tired post can still support; a calm post can oppose.
- Only the AUTHOR's words count. Text after QUOTED or REPLYING TO is context: quoting a view is not holding it.
- Conditional support ("ok if they also raise salaries") is support with conditional=true.
- Sarcasm is common: praise followed by suffering, exaggeration, or mocking emojis (clapping, laughing) means
  sarcasm=true and usually oppose.
- A question alone is no_clear_position unless it plainly implies a position.
- Doubting that the decision is real or true is no_clear_position.
- reasons: at most two EXACT QUOTES copied character for character from the AUTHOR's post, each the shortest part
  that says WHY the author supports or opposes (a cause or a consequence). Never paraphrase, translate or add words.
  Praise, insults, demands or the stance itself ("bravo", "I agree", "unfair", "cancel it") are not reasons.
  If the post gives no reason, [].
- evidence: copy, character for character, the shortest span of the AUTHOR's post that shows the position, or "".
- confidence: 0 to 1. Use below 0.6 when sarcasm, slang or missing context could change the label.

Examples (decision: "raising fuel prices by 25%"):
- "برافو يا حكومة، زودوا كل حاجة عشان نموت أسرع 👏" -> sarcasm=true, oppose, reasons ["زودوا كل حاجة"].
- "Is there an official statement about the fuel increase?" -> about_target=true, no_clear_position, question=true.
- "مؤلم بس أؤيده عشان الموازنة" -> support, reasons ["عشان الموازنة"].
- "Fine with it if salaries go up too" -> support, conditional=true, reasons [] (a condition, not a reason).
- "This is unfair, cancel it now" -> oppose, reasons [] (no reason is stated)."""

ST_SCHEMA = {
    "type": "object",
    "properties": {
        "intended_meaning": {"type": "string"},
        "about_target": {"type": "boolean"},
        "sarcasm": {"type": "boolean"},
        "stance": {"type": "string", "enum": ["support", "oppose", "no_clear_position", "cannot_tell"]},
        "confidence": {"type": "number"},
        "conditional": {"type": "boolean"},
        "question": {"type": "boolean"},
        "reasons": {"type": "array", "items": {"type": "string"}, "maxItems": 2},
        "evidence": {"type": "string"},
    },
    "required": ["intended_meaning", "about_target", "sarcasm", "stance", "confidence", "conditional", "question", "reasons", "evidence"],
}


def stance_prompt(rev, post, parent_text: str | None) -> str:
    lines = [f"DECISION: {rev['decision']}"]
    if rev["context"]:
        lines.append(f"DECISION CONTEXT: {rev['context']}")
    if parent_text:
        lines.append(f"REPLYING TO: {parent_text[:600]}")
    quoted = json.loads(post["quoted_json"]) if post["quoted_json"] else None
    if quoted and quoted.get("text"):
        lines.append(f"QUOTED: {str(quoted['text'])[:600]}")
    lines.append(f"AUTHOR'S POST: {post['text'][:1200]}")
    return "\n".join(lines)


def _in_text(span: str, text: str) -> bool:
    return bool(span) and normalize(span) in normalize(text)


def _stems(text: str) -> set[str]:
    return {t[:4] for t in tokenize(text) if len(t) >= 3 and t not in STOPWORDS}


def grounded(reason: str, post_text: str) -> bool:
    """Reasons are exact quotes of the author's post. Paraphrased reasons were tried first (prompt v2-v3): on a
    24-post sample 15 of 31 named things the post never said, often copied from the prompt's own examples."""
    return _in_text(reason, post_text) and bool(_stems(reason))


def interpret_stance(out: dict, post_text: str, missing_parent: bool) -> dict:
    """Model JSON -> stored stance fields. Abstention and off-target are separate from a confident no-position."""
    raw = out.get("stance") if out.get("stance") in STANCES + ("cannot_tell",) else "cannot_tell"
    try:
        conf = max(0.0, min(1.0, float(out.get("confidence", 0))))
    except (TypeError, ValueError):
        conf = 0.0
    flags = {k: bool(out.get(k)) for k in ("conditional", "sarcasm", "question")}
    flags["missingParent"] = missing_parent
    evidence = str(out.get("evidence") or "").strip()
    if evidence and not _in_text(evidence, post_text):
        flags["evidenceNotInPost"] = True
        evidence = ""
    reasons = [r.strip()[:80] for r in (out.get("reasons") or []) if isinstance(r, str) and r.strip()][:2]
    kept = [r for r in reasons if grounded(r, post_text)]
    if len(kept) < len(reasons):
        flags["reasonNotGrounded"] = True
    reasons = kept
    stance, abstain = raw, None
    if out.get("about_target") is False:
        stance = "off_target"
    elif raw == "cannot_tell":
        stance, abstain = "uncertain", ("missing_context" if missing_parent else "sarcasm_unclear" if flags["sarcasm"] else "model_cannot_tell")
    elif conf < STANCE_MIN_CONF:
        stance, abstain = "uncertain", "low_confidence"
    if stance not in ("support", "oppose"):
        reasons = []
    return {"stance": stance, "raw": raw, "confidence": round(conf, 2), "abstain": abstain, "flags": flags, "reasons": reasons, "evidence": evidence}


# =============================================================== reasons
def group_reasons(items: list[dict]) -> list[dict]:
    """items: {'post', 'phrase', 'evidence'} -> groups of similar reasons, each linked to its posts.
    Greedy single pass over phrases; without embeddings identical normalised phrases are grouped."""
    if not items:
        return []
    try:
        vecs = embed([i["phrase"] for i in items]).astype(np.float32)
    except Exception:
        vecs = None
    groups: list[dict] = []
    for k, it in enumerate(items):
        best, best_sim = None, 0.0
        for g in groups:
            if vecs is not None:
                c = g["centroid"] / (np.linalg.norm(g["centroid"]) or 1.0)
                sim = float(vecs[k] @ c)
            else:
                sim = 1.0 if normalize(it["phrase"]) == g["key"] else 0.0
            if sim > best_sim:
                best, best_sim = g, sim
        if best is not None and best_sim >= REASON_JOIN:
            best["members"].append(k)
            if vecs is not None:
                best["centroid"] = best["centroid"] + vecs[k]
        else:
            groups.append({"members": [k], "key": normalize(it["phrase"]), "centroid": vecs[k].copy() if vecs is not None else None})
    out = []
    for g in groups:
        members = [items[k] for k in g["members"]]
        if vecs is not None:
            c = g["centroid"] / (np.linalg.norm(g["centroid"]) or 1.0)
            label_k = max(g["members"], key=lambda k: float(vecs[k] @ c))
        else:
            label_k = g["members"][0]
        posts = list(dict.fromkeys(m["post"] for m in members))
        out.append({"label": items[label_k]["phrase"], "language": detect_language(items[label_k]["phrase"]), "posts": posts,
                    "phrases": list(dict.fromkeys(m["phrase"] for m in members))[:6],
                    "examples": _examples(members)})
    out.sort(key=lambda g: -len(g["posts"]))
    for i, g in enumerate(out):
        g["id"] = f"R{i + 1}"
    return out[:20]


TH_SYSTEM = """You group the reasons people gave for supporting or opposing one DECISION into themes.
Answer with JSON only.
- Put reasons with the same meaning in one theme, across languages and dialects ("المرتبات ثابتة" and "wages stay
  flat" are one theme). Keep support reasons and opposition reasons in different themes.
- At most 8 themes. Every reason index appears in at most one theme. A reason that fits no theme can be left out.
- label: a short neutral name for the theme (max 6 words) in {lang}. Do not add claims that are not in the reasons."""

TH_SCHEMA = {
    "type": "object",
    "properties": {"themes": {"type": "array", "maxItems": 8, "items": {
        "type": "object", "properties": {"label": {"type": "string"}, "members": {"type": "array", "items": {"type": "integer"}}},
        "required": ["label", "members"]}}},
    "required": ["themes"],
}


def _groups_from(items: list[dict], memberships: list[tuple[str, list[int]]], method: str) -> list[dict]:
    out = []
    for label, ks in memberships:
        members = [items[k] for k in ks]
        if not members:
            continue
        posts = list(dict.fromkeys(m["post"] for m in members))
        out.append({"label": label, "language": detect_language(label), "posts": posts, "method": method,
                    "phrases": list(dict.fromkeys(m["phrase"] for m in members))[:6],
                    "examples": _examples(members)})
    out.sort(key=lambda g: -len(g["posts"]))
    for i, g in enumerate(out):
        g["id"] = f"R{i + 1}"
    return out[:20]


def _examples(members: list[dict], n: int = 4) -> list[dict]:
    """One example per post (a post giving two reasons in one theme is shown once, with its first quote)."""
    seen, out = set(), []
    for m in members:
        if m["post"] not in seen:
            seen.add(m["post"])
            out.append({"post": m["post"], "phrase": m["phrase"], "evidence": m["evidence"]})
    return out[:n]


def theme_reasons(items: list[dict], lang: str) -> list[dict] | None:
    """One LLM call groups all reason phrases into themes. The mapping is validated (indexes in range, each used
    once); unassigned phrases stay as their own groups so no stated reason disappears. None if the call fails."""
    if not items or not llm.status()["available"]:
        return None
    lines = [f"[{k}] ({it['stance']}) {it['phrase']}" for k, it in enumerate(items[:200])]
    try:
        out, _ = llm.generate_structured(TH_SYSTEM.replace("{lang}", "Arabic" if lang == "ar" else "English"), "\n".join(lines), TH_SCHEMA, max_tokens=900)
    except llm.LLMError:
        return None
    used: set[int] = set()
    memberships: list[tuple[str, list[int]]] = []
    for th in out.get("themes") or []:
        ks = [k for k in (th.get("members") or []) if isinstance(k, int) and 0 <= k < len(lines) and k not in used]
        label = str(th.get("label") or "").strip()[:80]
        if not ks or not label:
            continue
        # A theme mixing support and opposition reasons keeps its label for the majority side only; the other side's
        # reasons become their own groups (they were given that label by mistake).
        sides = {st: [k for k in ks if items[k]["stance"] == st] for st in ("support", "oppose")}
        major = max(sides, key=lambda st: len(sides[st]))
        memberships.append((label, sides[major]))
        used.update(sides[major])
    memberships += [(items[k]["phrase"], [k]) for k in range(len(items)) if k not in used]
    return _groups_from(items, memberships, "llm")


# =============================================================== analyses
def _set(conn, aid: str, **fields) -> None:
    fields["updated_at"] = store.now()
    conn.execute(f"UPDATE reaction_analyses SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), aid))
    conn.commit()


def _state(conn, aid: str) -> str:
    return conn.execute("SELECT state FROM reaction_analyses WHERE id = ?", (aid,)).fetchone()["state"]


def start_analysis(conn, inv_id: str, target_id: str, collection_run_id: str) -> dict:
    ensure_schema(conn)
    t = _target_row(conn, inv_id, target_id)
    run = social.get_run(conn, collection_run_id, inv_id, with_posts=False)
    if run["purpose"] != "reactions":
        raise Invalid("not_a_reaction_collection")
    gen = llm.status()
    aid, now = f"rea-{uuid.uuid4().hex[:12]}", store.now()
    conn.execute("INSERT INTO reaction_analyses(id, investigation_id, target_id, target_revision, collection_run_id, state, message_key,"
                 " sentiment_model, stance_model, prompt_version, created_at, updated_at) VALUES (?,?,?,?,?,'queued','reactions.msg.queued',?,?,?,?,?)",
                 (aid, inv_id, target_id, t["current_revision"], collection_run_id, SENTIMENT_MODEL if SENTIMENT_ON else None,
                  gen["model"] if gen["available"] else None, PROMPT_VERSION, now, now))
    conn.commit()
    RUNNER.submit(execute, aid)
    return get_analysis(conn, inv_id, aid, with_posts=False)


def start_collection(conn, inv_id: str, *, target_id: str | None, decision: str, context: str, entities: list[str] | None,
                     expected_revision: int | None, queries: list[dict] | None, languages: list[str], since: str | None,
                     until: str | None, max_posts: int) -> dict:
    """One call for the user flow: create/revise the decision target, collect, then analyse when collection ends."""
    ensure_schema(conn)
    if target_id:
        cur = _target_row(conn, inv_id, target_id)
        tgt = revise_target(conn, inv_id, target_id, expected_revision if expected_revision is not None else cur["current_revision"],
                            decision, context, entities)
    else:
        tgt = create_target(conn, inv_id, decision, context, entities)
    rev = _revision(conn, tgt["id"], tgt["revision"])
    # Queries come from the decision (+ named entities) only: context words ("committee", "country") narrow an
    # AND-search without making it more on-topic. The full target text still drives the relevance filter.
    if not queries:
        ents = json.loads(rev["entities_json"])
        queries = social.plan_queries(rev["decision"] + (" " + " ".join(ents[:2]) if ents else ""), languages, since, until, exclude_replies=False)
    run = social.start_run(conn, inv_id, purpose="reactions", target_text=target_text(rev), queries=queries, languages=languages,
                           since=since, until=until, max_posts=max_posts, include_context=True, target_ref=f"{tgt['id']}@{tgt['revision']}")
    analysis = start_analysis(conn, inv_id, tgt["id"], run["id"])
    return {"target": tgt, "collection": run, "analysis": analysis}


def cancel_analysis(conn, inv_id: str, aid: str) -> dict:
    a = get_analysis(conn, inv_id, aid, with_posts=False)
    if a["state"] in ("queued", "waiting", "running"):
        _set(conn, aid, state="cancelled", message_key="reactions.msg.cancelled")
    return get_analysis(conn, inv_id, aid, with_posts=False)


def _wait_for_collection(conn, aid: str, run_id: str) -> dict | None:
    end = time.time() + COLLECTION_WAIT_S
    while time.time() < end:
        r = conn.execute("SELECT * FROM social_runs WHERE id = ?", (run_id,)).fetchone()
        if r is None:
            return None
        if r["state"] not in ("queued", "running"):
            return dict(r)
        if _state(conn, aid) == "cancelled":
            return None
        time.sleep(1.0)
    return None


def _parent_text(conn, run_id: str, post) -> tuple[str | None, bool]:
    """(parent text, missing) for replies. Fetched context replies point at their parent with context_of."""
    if not post["is_reply"]:
        return None, False
    keys = [k for k in (post["context_of"], f"x:{post['parent_id']}" if post["parent_id"] else None) if k]
    for k in keys:
        p = conn.execute("SELECT text FROM social_posts WHERE run_id = ? AND post_id = ?", (run_id, k)).fetchone()
        if p:
            return p["text"], False
    return None, True


def execute(aid: str) -> None:
    conn = store.db()
    ensure_schema(conn)
    a = conn.execute("SELECT * FROM reaction_analyses WHERE id = ?", (aid,)).fetchone()
    if not a or a["state"] != "queued":
        return
    errors: list[dict] = []
    usage = {"stanceCalls": 0, "stanceFailures": 0, "stanceLatencyMs": 0, "promptTokens": 0, "outputTokens": 0, "sentimentMs": 0}
    try:
        _set(conn, aid, state="waiting", message_key="reactions.msg.collecting")
        run = _wait_for_collection(conn, aid, a["collection_run_id"])
        if run is None:
            if _state(conn, aid) != "cancelled":
                _set(conn, aid, state="failed", outcome="error", message_key="reactions.msg.collectionLost")
            return
        if run["outcome"] == "unavailable" or run["state"] != "succeeded":
            _set(conn, aid, state="succeeded", progress=100, outcome="collection_unavailable", message_key="reactions.msg.collection_unavailable")
            return
        posts = conn.execute("SELECT * FROM social_posts WHERE run_id = ? AND status = 'eligible' ORDER BY relevance DESC, rid",
                             (a["collection_run_id"],)).fetchall()
        if not posts:
            _set(conn, aid, state="succeeded", progress=100, outcome="no_posts", message_key="reactions.msg.no_posts")
            return
        _set(conn, aid, state="running", progress=5, message_key="reactions.msg.sentiment")
        rev = _revision(conn, a["target_id"], a["target_revision"])

        t0 = time.time()
        try:
            scores = sentiment_scores([p["text"] for p in posts])
            if scores is None:
                errors.append({"stage": "sentiment", "code": _sent["error"] or "unavailable"})
        except Exception as e:
            scores = None
            errors.append({"stage": "sentiment", "code": type(e).__name__})
        usage["sentimentMs"] = int((time.time() - t0) * 1000)

        use_llm = a["stance_model"] is not None and llm.status()["available"]
        if not use_llm:
            errors.append({"stage": "stance", "code": "model_unavailable"})
        reason_items: list[dict] = []
        for i, p in enumerate(posts):
            if _state(conn, aid) == "cancelled":
                return
            sent, sent_scores, sent_status = None, None, "unavailable"
            if scores is not None:
                sent_scores = scores[i]
                sent, _ = sentiment_label(sent_scores)
                sent_status = "classified" if sent != "uncertain" else "uncertain"
            st = {"stance": None, "raw": None, "confidence": None, "abstain": None, "flags": {}, "reasons": [], "evidence": None}
            st_status = "unavailable"
            if use_llm and i < MAX_CLASSIFY:
                parent, missing = _parent_text(conn, a["collection_run_id"], p)
                try:
                    out, u = llm.generate_structured(ST_SYSTEM, stance_prompt(rev, p, parent), ST_SCHEMA, max_tokens=300)
                    usage["stanceCalls"] += 1
                    usage["stanceLatencyMs"] += u.get("latencyMs") or 0
                    usage["promptTokens"] += u.get("promptTokens") or 0
                    usage["outputTokens"] += u.get("outputTokens") or 0
                    st = interpret_stance(out, p["text"], missing)
                    st_status = "uncertain" if st["stance"] == "uncertain" else "off_target" if st["stance"] == "off_target" else "classified"
                except llm.LLMError as e:
                    usage["stanceFailures"] += 1
                    st_status = "failed"
                    if usage["stanceFailures"] <= 3:
                        errors.append({"stage": "stance", "post": p["post_id"], "code": str(e)})
            elif use_llm:
                st_status = "skipped_cap"
            for r in st["reasons"]:
                reason_items.append({"post": p["post_id"], "phrase": r, "evidence": st["evidence"], "stance": st["stance"]})
            conn.execute("INSERT OR REPLACE INTO reaction_predictions(analysis_id, post_id, sentiment, sentiment_scores_json, sentiment_status, stance,"
                         " stance_raw, stance_confidence, stance_status, abstain_reason, flags_json, reasons_json, evidence) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (aid, p["post_id"], sent, json.dumps(sent_scores) if sent_scores else None, sent_status, st["stance"], st["raw"],
                          st["confidence"], st_status, st["abstain"], json.dumps(st["flags"]), json.dumps(st["reasons"], ensure_ascii=False), st["evidence"]))
            conn.commit()
            _set(conn, aid, progress=10 + int(80 * (i + 1) / len(posts)), message_key="reactions.msg.stance")
        _set(conn, aid, progress=92, message_key="reactions.msg.reasons")
        # Short dialect phrases embed poorly (measured: synonyms 0.32, unrelated pairs 0.53 with MiniLM), so themes come
        # from one validated LLM call; the embedding grouping is the fallback.
        reasons = theme_reasons(reason_items, rev["language"]) if use_llm else None
        if reasons is None:
            reasons = group_reasons(reason_items)
        agg = aggregates(conn, aid)
        if scores is None and not use_llm:
            outcome = "models_unavailable"
        elif not agg["adequate"]:
            outcome = "inadequate_data"
        elif errors or run["outcome"] == "partial":
            outcome = "partial"
        else:
            outcome = "ok"
        _set(conn, aid, state="succeeded", progress=100, outcome=outcome, message_key=f"reactions.msg.{outcome}",
             reasons_json=json.dumps(reasons, ensure_ascii=False), errors_json=json.dumps(errors[-20:]), usage_json=json.dumps(usage),
             stance_model=a["stance_model"] if use_llm else None, sentiment_model=SENTIMENT_MODEL if scores is not None else None)
    except Exception as e:  # never leave an analysis running
        _set(conn, aid, state="failed", outcome="error", message_key="reactions.msg.error",
             errors_json=json.dumps(errors + [{"stage": "internal", "code": type(e).__name__}]))


# =============================================================== reviews and aggregates
def _reviews(conn, aid: str) -> dict[tuple[str, str], dict]:
    """Current (not superseded) review per (post, field)."""
    out = {}
    for r in conn.execute("SELECT * FROM reaction_reviews WHERE analysis_id = ? AND superseded_by IS NULL", (aid,)):
        out[(r["post_id"], r["field"])] = {"id": r["id"], "label": r["label"], "note": r["note"], "reviewer": r["reviewer"], "createdAt": r["created_at"]}
    return out


def review(conn, inv_id: str, aid: str, post_id: str, field: str, label: str | None, note: str = "", reviewer: str = "reviewer") -> dict:
    """A reviewer's label for one post and field. label None reverts to the model output. History is kept."""
    get_analysis(conn, inv_id, aid, with_posts=False)
    if field not in REVIEW_FIELDS or (label is not None and label not in REVIEW_FIELDS[field]):
        raise Invalid("invalid_review_label")
    if not conn.execute("SELECT 1 FROM reaction_predictions WHERE analysis_id = ? AND post_id = ?", (aid, post_id)).fetchone():
        raise NotFound(post_id)
    rid, now = f"rrv-{uuid.uuid4().hex[:10]}", store.now()
    conn.execute("UPDATE reaction_reviews SET superseded_by = ? WHERE analysis_id = ? AND post_id = ? AND field = ? AND superseded_by IS NULL",
                 (rid, aid, post_id, field))
    conn.execute("INSERT INTO reaction_reviews(id, analysis_id, post_id, field, label, note, reviewer, created_at) VALUES (?,?,?,?,?,?,?,?)",
                 (rid, aid, post_id, field, label, note[:1000], reviewer[:80], now))
    conn.commit()
    return get_analysis(conn, inv_id, aid)


def _dist(values: list[str], labels: tuple[str, ...]) -> dict:
    n = len(values)
    return {"n": n, "counts": {l: values.count(l) for l in labels}, "shares": {l: round(values.count(l) / n, 3) if n else None for l in labels}}


def aggregates(conn, aid: str) -> dict:
    a = conn.execute("SELECT * FROM reaction_analyses WHERE id = ?", (aid,)).fetchone()
    run = conn.execute("SELECT * FROM social_runs WHERE id = ?", (a["collection_run_id"],)).fetchone()
    status_counts = {r["status"]: r["n"] for r in conn.execute("SELECT status, COUNT(*) n FROM social_posts WHERE run_id = ? GROUP BY status", (a["collection_run_id"],))}
    preds = conn.execute("SELECT p.*, s.language FROM reaction_predictions p JOIN social_posts s ON s.run_id = ? AND s.post_id = p.post_id"
                         " WHERE p.analysis_id = ?", (a["collection_run_id"], aid)).fetchall()
    revs = _reviews(conn, aid)
    collection = json.loads(run["counts_json"] or "{}") if run else {}
    stored = sum(status_counts.values())
    eligible = status_counts.get("eligible", 0)

    def effective(p, field):
        r = revs.get((p["post_id"], field))
        if r and r["label"] is not None:
            return r["label"], True
        return (p["sentiment"] if field == "sentiment" else p["stance"]), False

    model_sent = [p["sentiment"] for p in preds if p["sentiment_status"] == "classified"]
    model_st = [p["stance"] for p in preds if p["stance_status"] == "classified"]
    eff_sent, eff_st, reviewed = [], [], 0
    by_lang: dict[str, list[str]] = {}
    for p in preds:
        s, rs = effective(p, "sentiment")
        t, rt = effective(p, "stance")
        reviewed += int(rs or rt)
        if s in SENTIMENTS:
            eff_sent.append(s)
        if t in STANCES:
            eff_st.append(t)
            by_lang.setdefault(p["language"], []).append(t)
    st_status = [p["stance_status"] for p in preds]
    se_status = [p["sentiment_status"] for p in preds]
    counts = {
        "retrieved": collection.get("retrieved", 0) + collection.get("context", 0), "stored": stored,
        "retweetsSkipped": collection.get("retweetsSkipped", 0), "duplicates": status_counts.get("duplicate", 0),
        "unrelated": status_counts.get("unrelated", 0), "excluded": status_counts.get("excluded", 0), "eligible": eligible,
        "analysed": len(preds),
        "sentiment": {s: se_status.count(s) for s in ("classified", "uncertain", "unavailable")},
        "stance": {s: st_status.count(s) for s in ("classified", "uncertain", "off_target", "failed", "skipped_cap", "unavailable")},
        "reviewed": reviewed,
    }
    # Reconciliation: every stored post has one status; every eligible post has one prediction row with one status per field.
    reconciled = (stored == eligible + counts["duplicates"] + counts["unrelated"] + counts["excluded"]
                  and (a["state"] != "succeeded" or not preds or len(preds) == eligible)
                  and sum(counts["sentiment"].values()) == len(preds) and sum(counts["stance"].values()) == len(preds))
    adequate = len(eff_st) >= MIN_SAMPLE
    flags = {"conditional": 0, "sarcasm": 0, "question": 0, "missingParent": 0}
    for p in preds:
        f = json.loads(p["flags_json"] or "{}")
        for k in flags:
            flags[k] += int(bool(f.get(k)))
    cross = {s: {t: 0 for t in STANCES} for s in SENTIMENTS}
    for p in preds:
        s, _ = effective(p, "sentiment")
        t, _ = effective(p, "stance")
        if s in SENTIMENTS and t in STANCES:
            cross[s][t] += 1
    return {"counts": counts, "reconciled": reconciled, "adequate": adequate, "minSample": MIN_SAMPLE,
            "sentiment": {"model": _dist(model_sent, SENTIMENTS), "effective": _dist(eff_sent, SENTIMENTS)},
            "stance": {"model": _dist(model_st, STANCES), "effective": _dist(eff_st, STANCES)},
            "stanceByLanguage": {lang: _dist(v, STANCES) for lang, v in sorted(by_lang.items())},
            "sentimentByStance": cross, "flags": flags,
            "window": {"since": run["since"] if run else None, "until": run["until"] if run else None},
            "source": run["connector"] if run else None}


def _analysis_json(conn, a, with_posts: bool) -> dict:
    t = conn.execute("SELECT current_revision FROM reaction_targets WHERE id = ?", (a["target_id"],)).fetchone()
    rev = _revision(conn, a["target_id"], a["target_revision"])
    out = {"id": a["id"], "investigationId": a["investigation_id"], "targetId": a["target_id"], "targetRevision": a["target_revision"],
           "target": {"decision": rev["decision"], "context": rev["context"], "entities": json.loads(rev["entities_json"]), "language": rev["language"]},
           "stale": bool(t) and t["current_revision"] != a["target_revision"], "collectionRunId": a["collection_run_id"],
           "state": a["state"], "progress": a["progress"], "outcome": a["outcome"], "messageKey": a["message_key"],
           "sentimentModel": a["sentiment_model"], "stanceModel": a["stance_model"], "promptVersion": a["prompt_version"],
           "reasons": json.loads(a["reasons_json"] or "[]"), "errors": json.loads(a["errors_json"] or "[]"), "usage": json.loads(a["usage_json"] or "{}"),
           "config": {"sentimentMin": SENTIMENT_MIN, "mixedMin": MIXED_MIN, "stanceMinConfidence": STANCE_MIN_CONF, "reasonJoin": REASON_JOIN,
                      "minSample": MIN_SAMPLE, "maxClassify": MAX_CLASSIFY},
           "createdAt": a["created_at"], "updatedAt": a["updated_at"]}
    run = conn.execute("SELECT * FROM social_runs WHERE id = ?", (a["collection_run_id"],)).fetchone()
    if run:
        out["collection"] = {k: v for k, v in social._run_json(conn, run).items() if k not in ("posts",)}
    out["aggregates"] = aggregates(conn, a["id"])
    # Reason counts by effective stance (reviews change them without re-running the model).
    eff = {}
    revs = _reviews(conn, a["id"])
    for p in conn.execute("SELECT post_id, stance FROM reaction_predictions WHERE analysis_id = ?", (a["id"],)):
        r = revs.get((p["post_id"], "stance"))
        eff[p["post_id"]] = r["label"] if r and r["label"] is not None else p["stance"]
    positioned = sum(1 for v in eff.values() if v in ("support", "oppose"))
    for g in out["reasons"]:
        g["byStance"] = {s: sum(1 for pid in g["posts"] if eff.get(pid) == s) for s in ("support", "oppose", "no_clear_position", "off_target", "uncertain")}
        g["share"] = round(len(g["posts"]) / positioned, 3) if positioned else None
    out["positionedPosts"] = positioned
    if with_posts:
        posts = []
        for p in conn.execute("SELECT s.*, p.sentiment, p.sentiment_scores_json, p.sentiment_status, p.stance AS pstance, p.stance_raw, p.stance_confidence,"
                              " p.stance_status, p.abstain_reason, p.flags_json, p.reasons_json AS preasons, p.evidence FROM reaction_predictions p"
                              " JOIN social_posts s ON s.run_id = ? AND s.post_id = p.post_id WHERE p.analysis_id = ? ORDER BY s.relevance DESC, s.rid",
                              (a["collection_run_id"], a["id"])):
            item = social.post_json(p)
            item["prediction"] = {
                "sentiment": p["sentiment"], "sentimentScores": json.loads(p["sentiment_scores_json"]) if p["sentiment_scores_json"] else None,
                "sentimentStatus": p["sentiment_status"], "stance": p["pstance"], "stanceRaw": p["stance_raw"], "stanceConfidence": p["stance_confidence"],
                "stanceStatus": p["stance_status"], "abstainReason": p["abstain_reason"], "flags": json.loads(p["flags_json"] or "{}"),
                "reasons": json.loads(p["preasons"] or "[]"), "evidence": p["evidence"]}
            item["review"] = {f: revs.get((p["post_id"], f)) for f in ("sentiment", "stance")}
            posts.append(item)
        out["posts"] = posts
    return out


def get_analysis(conn, inv_id: str, aid: str, with_posts: bool = True) -> dict:
    ensure_schema(conn)
    a = conn.execute("SELECT * FROM reaction_analyses WHERE id = ?", (aid,)).fetchone()
    if not a or a["investigation_id"] != inv_id:
        raise NotFound(aid)
    return _analysis_json(conn, a, with_posts)


def recover_interrupted(conn) -> int:
    ensure_schema(conn)
    n = conn.execute("UPDATE reaction_analyses SET state = 'failed', outcome = 'error', message_key = 'reactions.msg.interrupted', updated_at = ?"
                     " WHERE state IN ('queued','waiting','running')", (store.now(),)).rowcount
    conn.commit()
    return n


def list_analyses(conn, inv_id: str) -> list[dict]:
    ensure_schema(conn)
    return [_analysis_json(conn, a, False) for a in
            conn.execute("SELECT * FROM reaction_analyses WHERE investigation_id = ? ORDER BY created_at DESC, rowid DESC", (inv_id,))]


def delete_collection(conn, inv_id: str, run_id: str) -> dict:
    """Source deletion: removes the collected raw text and everything derived from it (predictions, reviews,
    reasons). Documents the user explicitly imported stay — they are the user's own evidence copies."""
    ensure_schema(conn)
    social.get_run(conn, run_id, inv_id, with_posts=False)
    n = conn.execute("SELECT COUNT(*) n FROM reaction_analyses WHERE collection_run_id = ?", (run_id,)).fetchone()["n"]
    posts = conn.execute("SELECT COUNT(*) n FROM social_posts WHERE run_id = ?", (run_id,)).fetchone()["n"]
    conn.execute("DELETE FROM reaction_analyses WHERE collection_run_id = ?", (run_id,))
    conn.execute("DELETE FROM social_posts WHERE run_id = ?", (run_id,))
    conn.execute("DELETE FROM social_runs WHERE id = ?", (run_id,))
    conn.commit()
    return {"deleted": run_id, "posts": posts, "analyses": n}
