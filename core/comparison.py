"""F06 — same-event coverage comparison (architecture §3.4, stage 06).

Input: an explicit event description, an optional time window, and 2–6 selected document versions (this
investigation's own documents — including imported social posts — or shared dataset articles).

  1. Event check per article: meaning similarity to the event, shared entities, publication date vs window,
     usable text. Different events and successive developments are flagged, never silently compared.
  2. Fact extraction: check-worthy sentences (numbers, dates, names, attributed statements) with exact
     passage ids and character offsets.
  3. Cross-language alignment: multilingual embeddings pair corresponding facts across articles (no
     translation is substituted for the original text).
  4. Comparison: aligned facts that agree, aligned facts whose numbers/dates/names/negation differ (apparent
     contradiction — timing is checked before calling it one), details found in only one article, and what
     each article leads with (emphasis).

Omission is reported only relative to the selected texts. Emphasis is not evidence of bias or error."""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import numpy as np

from . import llm, store
from .claims import CHECKWORTHY, sentences
from .nlp import REPORTED, compare_slots, detect_language, extract_slots, normalize, tokenize
from .retrieval import STOPWORDS
from .assessment import embed_texts

PROMPT_VERSION = "f06-v1"
MIN_ARTICLES, MAX_ARTICLES = 2, 6
MAX_FACTS_PER_DOC = 40
ALIGN_MIN = 0.62          # multilingual MiniLM cosine for "the same fact" across articles
EVENT_SAME = 0.45         # article ↔ event description similarity
EVENT_UNSURE = 0.30
ENTITY_CONFLICT_OVERRIDE = 0.80   # only near-identical meaning survives an entity conflict (as 'uncertain')
MIN_TEXT_CHARS = 200
LEAD_SHARE = 0.25         # first quarter of an article = its lead

RUNNER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="compare")


class NotFound(Exception):
    pass


class Invalid(Exception):
    pass


SCHEMA = """
CREATE TABLE IF NOT EXISTS comparison_runs (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
  event_text TEXT NOT NULL, window_start TEXT, window_end TEXT, version_ids_json TEXT NOT NULL, input_hash TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('queued','running','succeeded','failed','cancelled')),
  progress INTEGER NOT NULL DEFAULT 0, outcome TEXT, message_key TEXT, method TEXT NOT NULL, model TEXT,
  prompt_version TEXT NOT NULL, result_json TEXT NOT NULL DEFAULT '{}', note TEXT NOT NULL DEFAULT '',
  reviewed_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS comparison_runs_inv ON comparison_runs(investigation_id, created_at);
"""
_schema_done: set[int] = set()


EVENT_DECISIONS = ("include", "exclude")


def ensure_schema(conn) -> None:
    if id(conn) not in _schema_done:
        conn.executescript(SCHEMA)
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(comparison_runs)")}
        # Added after the first release: the user's same-event decisions and the run they revise.
        if "event_decisions_json" not in cols:
            conn.execute("ALTER TABLE comparison_runs ADD COLUMN event_decisions_json TEXT NOT NULL DEFAULT '{}'")
        if "based_on" not in cols:
            conn.execute("ALTER TABLE comparison_runs ADD COLUMN based_on TEXT")
        conn.commit()
        _schema_done.add(id(conn))


def _content(text: str) -> set[str]:
    return {t for t in tokenize(text) if t not in STOPWORDS and len(t) > 1}


def _hash(event: str, ids: list[str], ws: str | None, we: str | None, decisions: dict | None = None) -> str:
    key = [event.strip(), sorted(ids), ws, we] + ([sorted(decisions.items())] if decisions else [])
    return hashlib.sha1(json.dumps(key, ensure_ascii=False).encode()).hexdigest()[:16]


def effective_use(check: dict, decision: str | None) -> bool:
    """Whether an article enters the comparison. The user's decision wins over the automatic check, except that an
    article without enough text can never be compared."""
    if check["status"] == "too_little_text":
        return False
    if decision in EVENT_DECISIONS:
        return decision == "include"
    return check["status"] in ("same_event", "uncertain")


def _doc(conn, inv_id: str, vid: str):
    d = conn.execute("SELECT * FROM documents WHERE id = ?", (vid,)).fetchone()
    if not d or (d["investigation_id"] is not None and d["investigation_id"] != inv_id):
        raise NotFound(vid)
    return d


# =============================================================== steps
def event_check(event: str, event_vec, d, passages: list, doc_vec, window: tuple[str | None, str | None]) -> dict:
    ev_slots = extract_slots(event)
    head = d["title"] + ". " + " ".join(p["text"] for p in passages[:4])
    doc_slots = extract_slots(head[:3000])
    ev_ents, doc_ents = set(ev_slots.get("entities") or []), set(doc_slots.get("entities") or [])
    shared_ents = sorted(ev_ents & doc_ents)
    sim = float(doc_vec @ event_vec) if (doc_vec is not None and event_vec is not None) else None
    overlap = len(_content(event) & _content(head)) / max(1, len(_content(event)))
    score = sim if sim is not None else overlap
    # The event names places/organisations and the article names others but none of these: same topic, different
    # event (found on real data: a Saudi fuel-price article scored 0.64 against an Egyptian fuel-price event).
    entity_conflict = bool(ev_ents) and bool(doc_ents) and not shared_ents
    if len(d["original_text"]) < MIN_TEXT_CHARS:
        status = "too_little_text"
    elif entity_conflict:
        status = "uncertain" if score >= ENTITY_CONFLICT_OVERRIDE else "different_event"
    elif score >= EVENT_SAME or (score >= EVENT_UNSURE and shared_ents):
        status = "same_event"
    elif score >= EVENT_UNSURE or shared_ents:
        status = "uncertain"
    else:
        status = "different_event"
    ws, we = window
    pub = d["published_at"]
    if not pub:
        in_window = "unknown"
    elif (ws and pub[:10] < ws) or (we and pub[:10] > we):
        in_window = "outside"
    else:
        in_window = "inside" if (ws or we) else "no_window"
    return {"status": status, "entityConflict": entity_conflict, "similarity": round(sim, 3) if sim is not None else None, "termOverlap": round(overlap, 2),
            "sharedEntities": shared_ents, "articleEntities": sorted(doc_ents)[:8], "eventDate": ev_slots.get("date"),
            "articleDates": [doc_slots["date"]] if doc_slots.get("date") else [], "publishedAt": pub, "window": in_window}


def extract_facts(doc_index: int, passages: list) -> list[dict]:
    facts, n_pass = [], max(1, len(passages))
    for pi, p in enumerate(passages):
        for s, e in sentences(p["text"]):
            t = p["text"][s:e]
            toks = tokenize(t)
            if not (4 <= len(toks) <= 90) or t.rstrip().endswith(("?", "؟")):
                continue
            n = normalize(t)
            slots = extract_slots(t)
            attributed = bool(REPORTED.search(n)) or bool(re.search(r"[\"«“].{8,}[\"»”]", t))
            informative = bool(CHECKWORTHY.search(n)) or bool(slots.get("entities")) or attributed
            if not informative:
                continue
            facts.append({"id": f"A{doc_index + 1}.{len(facts) + 1}", "doc": doc_index, "passageId": p["id"], "page": p["page"],
                          "paragraph": p["paragraph"], "start": s, "end": e, "text": t, "language": detect_language(t),
                          "slots": {k: slots.get(k) for k in ("date", "quantity", "quantities", "entities", "negation", "modality")},
                          "attributed": attributed, "position": round(pi / n_pass, 3), "lead": pi / n_pass < LEAD_SHARE or pi == 0})
            if len(facts) >= MAX_FACTS_PER_DOC:
                return facts
    return facts


def align(facts: list[dict], vecs) -> list[list[int]]:
    """Groups of fact indexes, at most one fact per article per group. Greedy on best cross-article pairs."""
    if vecs is None or not facts:
        # Without vectors: exact content-word overlap ≥ 0.6 as a weak stand-in.
        sets = [_content(f["text"]) for f in facts]
        sims = np.zeros((len(facts), len(facts)), dtype=np.float32)
        for a in range(len(facts)):
            for b in range(a + 1, len(facts)):
                inter = len(sets[a] & sets[b]); u = max(1, min(len(sets[a]), len(sets[b])))
                sims[a, b] = sims[b, a] = inter / u
        thresh = 0.6
    else:
        sims = vecs @ vecs.T
        thresh = ALIGN_MIN
    pairs = [(float(sims[a, b]), a, b) for a in range(len(facts)) for b in range(a + 1, len(facts))
             if facts[a]["doc"] != facts[b]["doc"] and sims[a, b] >= thresh]
    pairs.sort(reverse=True)
    group_of: dict[int, int] = {}
    groups: list[list[int]] = []
    for _, a, b in pairs:
        ga, gb = group_of.get(a), group_of.get(b)
        if ga is None and gb is None:
            groups.append([a, b]); group_of[a] = group_of[b] = len(groups) - 1
        elif ga is not None and gb is None:
            if all(facts[x]["doc"] != facts[b]["doc"] for x in groups[ga]):
                groups[ga].append(b); group_of[b] = ga
        elif gb is not None and ga is None:
            if all(facts[x]["doc"] != facts[a]["doc"] for x in groups[gb]):
                groups[gb].append(a); group_of[a] = gb
    for i in range(len(facts)):
        if i not in group_of:
            groups.append([i]); group_of[i] = len(groups) - 1
    return groups


def compare_group(members: list[dict], published: dict[int, str | None]) -> dict:
    diffs = []
    for i in range(len(members)):
        for j in range(i + 1, len(members)):
            a, b = members[i], members[j]
            for c in compare_slots(a["slots"], b["slots"]):
                if c["status"] == "differs" and c["slot"] in ("date", "quantity", "entity", "negation"):
                    diffs.append({"slot": c["slot"], "a": a["id"], "b": b["id"], "aValue": c["ours"], "bValue": c["theirs"]})
    if not diffs:
        return {"status": "agrees", "differences": []}
    # Successive development: different publication days + a changed number is often an update, not a contradiction.
    days = {published.get(m["doc"])[:10] for m in members if published.get(m["doc"])}
    timing = "different_days" if len(days) > 1 else "same_day" if days else "unknown"
    return {"status": "differs", "differences": diffs[:6], "timing": timing}


S_SYSTEM = """You compare news articles about ONE event. You get numbered findings: [G#] groups of facts reported by several
articles (with whether their details agree or differ) and [S#] details reported by only one article. Write 2-5 short neutral
statements in {lang} about shared reporting, the differences, and what only some articles include. Cite the group/detail ids
each statement relies on. Do not judge which article is right, and never call an omission a denial or bias. Return JSON."""
S_SCHEMA = {"type": "object", "properties": {"statements": {"type": "array", "items": {"type": "object", "properties": {
    "text": {"type": "string"}, "citations": {"type": "array", "items": {"type": "string"}}}, "required": ["text", "citations"]}}},
    "required": ["statements"]}


# =============================================================== runs
def run_json(r) -> dict:
    return {"id": r["id"], "investigationId": r["investigation_id"], "event": r["event_text"], "windowStart": r["window_start"],
            "windowEnd": r["window_end"], "versionIds": json.loads(r["version_ids_json"]), "state": r["state"], "progress": r["progress"],
            "outcome": r["outcome"], "messageKey": r["message_key"], "method": r["method"], "model": r["model"],
            "promptVersion": r["prompt_version"], "result": json.loads(r["result_json"] or "{}"), "note": r["note"],
            "reviewedAt": r["reviewed_at"], "eventDecisions": json.loads(r["event_decisions_json"] or "{}"), "basedOn": r["based_on"],
            "createdAt": r["created_at"], "updatedAt": r["updated_at"]}


def _set(conn, run_id: str, **fields) -> None:
    fields["updated_at"] = store.now()
    conn.execute(f"UPDATE comparison_runs SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), run_id))
    conn.commit()


def _valid_day(s: str | None) -> str | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s[:10]).date().isoformat()
    except ValueError as e:
        raise Invalid("invalid_window") from e


def start(conn, inv_id: str, event: str, version_ids: list[str], window_start: str | None = None, window_end: str | None = None,
          event_decisions: dict[str, str] | None = None, based_on: str | None = None) -> dict:
    ensure_schema(conn)
    if not conn.execute("SELECT 1 FROM investigations WHERE id = ?", (inv_id,)).fetchone():
        raise NotFound(inv_id)
    ids = list(dict.fromkeys(v for v in version_ids if v))
    if not event.strip():
        raise Invalid("event_required")
    if not MIN_ARTICLES <= len(ids) <= MAX_ARTICLES:
        raise Invalid("article_count")
    for v in ids:
        _doc(conn, inv_id, v)
    ws, we = _valid_day(window_start), _valid_day(window_end)
    if ws and we and ws > we:
        raise Invalid("invalid_window")
    decisions = {}
    for v, dec in (event_decisions or {}).items():
        if v not in ids or dec not in EVENT_DECISIONS:
            raise Invalid("invalid_event_decision")
        decisions[v] = dec
    if based_on:
        get(conn, based_on, inv_id)
    gen = llm.status()
    method = "llm" if gen["available"] else "heuristic"
    rid, t = f"cmp-{uuid.uuid4().hex[:12]}", store.now()
    conn.execute("INSERT INTO comparison_runs(id, investigation_id, event_text, window_start, window_end, version_ids_json, input_hash, state,"
                 " message_key, method, model, prompt_version, event_decisions_json, based_on, created_at, updated_at)"
                 " VALUES (?,?,?,?,?,?,?,'queued','compare.msg.queued',?,?,?,?,?,?,?)",
                 (rid, inv_id, event.strip()[:1000], ws, we, json.dumps(ids), _hash(event, ids, ws, we, decisions), method,
                  gen["model"] if method == "llm" else None, PROMPT_VERSION, json.dumps(decisions), based_on, t, t))
    conn.commit()
    RUNNER.submit(execute, rid)
    return get(conn, rid, inv_id)


def get(conn, run_id: str, inv_id: str) -> dict:
    ensure_schema(conn)
    r = conn.execute("SELECT * FROM comparison_runs WHERE id = ?", (run_id,)).fetchone()
    if not r or r["investigation_id"] != inv_id:
        raise NotFound(run_id)
    out = run_json(r)
    # Stale when a selected version is gone (deleted document) — versions themselves are immutable.
    missing = [v for v in out["versionIds"] if not conn.execute("SELECT 1 FROM documents WHERE id = ?", (v,)).fetchone()]
    out["stale"] = bool(missing)
    out["missingVersions"] = missing
    return out


def recover_interrupted(conn) -> int:
    ensure_schema(conn)
    n = conn.execute("UPDATE comparison_runs SET state = 'failed', outcome = 'error', message_key = 'compare.msg.interrupted', updated_at = ?"
                     " WHERE state IN ('queued','running')", (store.now(),)).rowcount
    conn.commit()
    return n


def list_runs(conn, inv_id: str) -> list[dict]:
    ensure_schema(conn)
    return [run_json(r) | {"result": {k: v for k, v in json.loads(r["result_json"] or "{}").items() if k in ("counts", "articles")}}
            for r in conn.execute("SELECT * FROM comparison_runs WHERE investigation_id = ? ORDER BY created_at DESC, rowid DESC", (inv_id,))]


def save_note(conn, inv_id: str, run_id: str, note: str, reviewed: bool) -> dict:
    get(conn, run_id, inv_id)
    _set(conn, run_id, note=note[:5000], reviewed_at=store.now() if reviewed else None)
    return get(conn, run_id, inv_id)


def cancel(conn, run_id: str, inv_id: str) -> dict:
    r = get(conn, run_id, inv_id)
    if r["state"] in ("queued", "running"):
        _set(conn, run_id, state="cancelled", message_key="compare.msg.cancelled")
    return get(conn, run_id, inv_id)


def execute(run_id: str) -> None:
    conn = store.db()
    ensure_schema(conn)
    run = conn.execute("SELECT * FROM comparison_runs WHERE id = ?", (run_id,)).fetchone()
    if not run or run["state"] != "queued":
        return
    try:
        _set(conn, run_id, state="running", progress=5, message_key="compare.msg.reading")
        inv_id, event = run["investigation_id"], run["event_text"]
        ids = json.loads(run["version_ids_json"])
        docs, pass_lists = [], []
        for v in ids:
            d = _doc(conn, inv_id, v)
            docs.append(d)
            pass_lists.append([dict(p) for p in conn.execute("SELECT * FROM passages WHERE version_id = ? ORDER BY rid", (v,))])
        heads = [d["title"] + ". " + " ".join(p["text"] for p in ps[:4])[:1500] for d, ps in zip(docs, pass_lists)]
        vecs = embed_texts([event] + heads)
        event_vec = vecs[0] if vecs is not None else None
        decisions = json.loads(run["event_decisions_json"] or "{}")
        articles = []
        for i, (d, ps) in enumerate(zip(docs, pass_lists)):
            chk = event_check(event, event_vec, d, ps, vecs[i + 1] if vecs is not None else None, (run["window_start"], run["window_end"]))
            chk["userDecision"] = decisions.get(d["id"])
            chk["used"] = effective_use(chk, chk["userDecision"])
            articles.append({"index": i, "label": f"A{i + 1}", "versionId": d["id"], "title": d["title"], "outlet": d["outlet"], "language": d["language"],
                             "url": d["canonical_url"], "publishedAt": d["published_at"], "dataset": d["dataset"], "origin": d["origin"],
                             "chars": len(d["original_text"]), "eventCheck": chk})
        _set(conn, run_id, progress=30, message_key="compare.msg.facts")
        usable = [a["index"] for a in articles if a["eventCheck"]["used"]]
        facts: list[dict] = []
        for i in usable:
            facts += extract_facts(i, pass_lists[i])
        _set(conn, run_id, progress=55, message_key="compare.msg.aligning")
        fvecs = embed_texts([f["text"] for f in facts]) if facts else None
        groups_idx = align(facts, fvecs)
        published = {a["index"]: a["publishedAt"] for a in articles}
        aligned, single = [], []
        for g in groups_idx:
            members = sorted((facts[i] for i in g), key=lambda f: f["doc"])
            if len(members) >= 2:
                cmp = compare_group(members, published)
                sim = None
                if fvecs is not None:
                    sims = [float(fvecs[a] @ fvecs[b]) for x, a in enumerate(g) for b in g[x + 1:]]
                    sim = round(min(sims), 3) if sims else None
                aligned.append({"id": f"G{len(aligned) + 1}", "facts": [m["id"] for m in members], "articles": [m["doc"] for m in members],
                                "minSimilarity": sim, **cmp})
            else:
                f = members[0]
                weight = (2 if f["slots"].get("quantity") else 0) + (1 if f["slots"].get("date") else 0) + (1 if f["slots"].get("entities") else 0) + (1 if f["attributed"] else 0)
                single.append({"id": f"S{len(single) + 1}", "fact": f["id"], "article": f["doc"], "weight": weight, "lead": f["lead"]})
        single.sort(key=lambda s: (-s["weight"], s["article"]))
        # Emphasis: what each article puts in its lead, and how much of its lead others also report.
        fact_group = {fid: g for g in aligned for fid in g["facts"]}
        emphasis = []
        for a in articles:
            if a["index"] not in usable:
                continue
            own = [f for f in facts if f["doc"] == a["index"]]
            lead = [f for f in own if f["lead"]]
            emphasis.append({"article": a["index"], "facts": len(own), "leadFacts": [f["id"] for f in lead[:4]],
                             "leadShared": sum(1 for f in lead if f["id"] in fact_group), "leadOnlyHere": sum(1 for f in lead if f["id"] not in fact_group),
                             "attributed": sum(1 for f in own if f["attributed"]), "numbers": sum(1 for f in own if f["slots"].get("quantity")),
                             "onlyHere": sum(1 for s in single if s["article"] == a["index"])})
        counts = {"articles": len(articles), "usable": len(usable), "facts": len(facts), "aligned": len(aligned),
                  "agree": sum(1 for g in aligned if g["status"] == "agrees"), "differ": sum(1 for g in aligned if g["status"] == "differs"),
                  "singleSource": len(single)}
        limitations = []
        if any(a["eventCheck"]["status"] == "different_event" and not a["eventCheck"]["used"] for a in articles):
            limitations.append("different_event_excluded")
        if any(a["eventCheck"]["status"] == "uncertain" and not a["eventCheck"]["userDecision"] for a in articles):
            limitations.append("uncertain_event_match")
        if any(a["eventCheck"]["userDecision"] for a in articles):
            limitations.append("user_event_decisions")
        if any(a["eventCheck"]["status"] == "too_little_text" for a in articles):
            limitations.append("too_little_text")
        if any(a["eventCheck"]["window"] == "outside" for a in articles):
            limitations.append("outside_window")
        if any(a["eventCheck"]["window"] == "unknown" for a in articles):
            limitations.append("unknown_dates")
        if len({a["language"] for a in articles}) > 1:
            limitations.append("cross_language_alignment")
        if fvecs is None:
            limitations.append("no_semantic_model")
        if any(g.get("timing") == "different_days" for g in aligned):
            limitations.append("possible_successive_updates")
        limitations.append("omission_is_relative")

        _set(conn, run_id, progress=75, message_key="compare.msg.summarising")
        statements, method, usage = [], "heuristic", {}
        lang = detect_language(event)
        # With fewer than two comparable articles there is nothing to compare: no summary at all (a model asked
        # anyway wrote "all articles agree" about a single article on real data).
        if run["method"] == "llm" and len(usable) >= 2 and (aligned or single):
            by_id = {f["id"]: f for f in facts}
            lines = []
            for g in aligned[:12]:
                lines.append(f"[{g['id']}] {g['status'].upper()}: " + " | ".join(f"{by_id[f]['id']}: {by_id[f]['text'][:220]}" for f in g["facts"]))
            for s in single[:10]:
                lines.append(f"[{s['id']}] ONLY {articles[s['article']]['label']}: {by_id[s['fact']]['text'][:220]}")
            try:
                out, usage = llm.generate_structured(S_SYSTEM.replace("{lang}", "Arabic" if lang == "ar" else "English"),
                                                     f"EVENT: {event}\n\n" + "\n".join(lines), S_SCHEMA, max_tokens=900)
                valid = {g["id"] for g in aligned} | {s["id"] for s in single}
                for st in out.get("statements") or []:
                    cites = [c for c in (re.sub(r"[\[\]\s]", "", str(c)) for c in st.get("citations") or []) if c in valid]
                    if str(st.get("text", "")).strip() and cites:
                        statements.append({"text": str(st["text"]).strip(), "citations": cites, "author": "model"})
                method = "llm"
            except llm.LLMError as ex:
                usage, method = {"error": str(ex)}, "heuristic_fallback"
        if not statements and len(usable) >= 2:
            statements = template_summary(counts, aligned, single, articles, lang == "ar")
        if len(usable) < 2:
            outcome = "insufficient_material"
        elif counts["aligned"] == 0:
            outcome = "nothing_aligned"
        else:
            outcome = "ok" if not [l for l in limitations if l not in ("omission_is_relative", "cross_language_alignment", "user_event_decisions")] else "partial"
        result = {"articles": articles, "facts": facts, "aligned": aligned, "singleSource": single[:40], "emphasis": emphasis,
                  "summary": statements, "counts": counts, "limitations": limitations,
                  "config": {"alignMin": ALIGN_MIN, "eventSame": EVENT_SAME, "eventUnsure": EVENT_UNSURE, "maxFactsPerDoc": MAX_FACTS_PER_DOC},
                  "usage": usage}
        _set(conn, run_id, state="succeeded", progress=100, outcome=outcome, message_key=f"compare.msg.{outcome}", method=method,
             result_json=json.dumps(result, ensure_ascii=False))
    except NotFound:
        _set(conn, run_id, state="failed", outcome="error", message_key="compare.msg.missingVersion")
    except Exception as e:
        _set(conn, run_id, state="failed", outcome="error", message_key="compare.msg.error", result_json=json.dumps({"error": type(e).__name__}))


def template_summary(counts: dict, aligned: list, single: list, articles: list, ar: bool) -> list[dict]:
    out = []
    agree = [g["id"] for g in aligned if g["status"] == "agrees"]
    differ = [g["id"] for g in aligned if g["status"] == "differs"]
    if agree:
        out.append({"text": (f"{len(agree)} من الوقائع وردت في أكثر من مقال بتفاصيل متطابقة." if ar else
                             f"{len(agree)} fact(s) are reported by more than one article with matching details."), "citations": agree[:6], "author": "template"})
    if differ:
        out.append({"text": (f"{len(differ)} من الوقائع المشتركة تختلف في رقم أو تاريخ أو اسم أو نفي — تحقق من التوقيت قبل اعتبارها تناقضاً." if ar else
                             f"{len(differ)} shared fact(s) differ in a number, date, name or negation — check timing before treating them as contradictions."),
                    "citations": differ[:6], "author": "template"})
    for a in articles:
        own = [s["id"] for s in single if s["article"] == a["index"]]
        if own:
            out.append({"text": (f"{len(own)} تفصيلاً ورد في {a['label']} فقط بين المقالات المختارة." if ar else
                                 f"{len(own)} detail(s) appear only in {a['label']} among the selected articles."), "citations": own[:4], "author": "template"})
    return out
