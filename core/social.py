"""Social connectors — one shared service for F05 (evidence leads), F06 (same-event coverage) and F07 (reactions).

Architecture §2.4: a source adapter exposes `capabilities`, `discover`, `fetch` and, where supported,
`fetch_context`. Every result keeps platform id, canonical URL, created/retrieved times, original language,
author, and the query that found it. Unknown metadata stays unknown.

First adapter: X posts through twitterapi.io (third-party, pay-per-use; see docs/decisions/0001).
    TWITTERAPI_IO_KEY              API key (required; never logged or returned by the API)
    PLATFORM_SOCIAL_MAX_POSTS      hard cap of returned posts per run          (default 100)
    PLATFORM_SOCIAL_MAX_CALLS      hard cap of HTTP calls per run              (default 12)
    PLATFORM_SOCIAL_DAILY_USD      spend cap across all runs per UTC day       (default 0.50)
    PLATFORM_SOCIAL_BASE_URL       https://api.twitterapi.io

Billing (published 2026-12): 15 credits per returned tweet, minimum 15 credits per call, 100,000 credits = $1.
Costs below are estimates from that rule; the provider's dashboard is authoritative.

A disabled/failed connector never blocks core work: runs end with outcome `unavailable` / `partial` and the
reason, and the rest of the investigation keeps working (product plan §4 "Additional social search")."""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx
import numpy as np

from . import store
from .nlp import detect_language, extract_slots, normalize, tokenize
from .retrieval import STOPWORDS, embed

BASE_URL = os.environ.get("PLATFORM_SOCIAL_BASE_URL", "https://api.twitterapi.io").rstrip("/")
MAX_POSTS = int(os.environ.get("PLATFORM_SOCIAL_MAX_POSTS", "100"))
MAX_CALLS = int(os.environ.get("PLATFORM_SOCIAL_MAX_CALLS", "12"))
DAILY_USD = float(os.environ.get("PLATFORM_SOCIAL_DAILY_USD", "0.50"))
CREDITS_PER_TWEET, MIN_CREDITS_PER_CALL, CREDITS_PER_USD = 15, 15, 100_000
QUERY_MAX_CHARS = 512
# Relevance gate: post vs target (multilingual MiniLM cosine) — below it a post is kept but marked unrelated.
RELEVANCE_MIN_COSINE = 0.35
# Reactions are short and elliptical ("أنا مع القرار" scored 0.29 on a real-shaped sample) and were already found by a
# topical query: only clearly unrelated posts are dropped here; the stance model marks the rest off-target if needed.
RELEVANCE_MIN_BY_PURPOSE = {"evidence": RELEVANCE_MIN_COSINE, "coverage": RELEVANCE_MIN_COSINE, "reactions": 0.10}
CONTEXT_MAX_POSTS = 60     # reply context allowance on top of max_posts (3 posts x 20 replies)
PURPOSES = ("evidence", "coverage", "reactions")

RUNNER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="social")


class NotFound(LookupError):
    pass


class SocialError(Exception):
    def __init__(self, code: str, retryable: bool = False):
        super().__init__(code)
        self.code, self.retryable = code, retryable


# =============================================================== schema
SCHEMA = """
CREATE TABLE IF NOT EXISTS social_runs (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
  purpose TEXT NOT NULL CHECK (purpose IN ('evidence','coverage','reactions')),
  connector TEXT NOT NULL, target_text TEXT NOT NULL, target_ref TEXT,
  queries_json TEXT NOT NULL, languages_json TEXT NOT NULL, since TEXT, until TEXT,
  max_posts INTEGER NOT NULL, include_context INTEGER NOT NULL DEFAULT 0,
  state TEXT NOT NULL CHECK (state IN ('queued','running','succeeded','failed','cancelled')),
  outcome TEXT, message_key TEXT, counts_json TEXT NOT NULL DEFAULT '{}', cost_json TEXT NOT NULL DEFAULT '{}',
  errors_json TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS social_runs_inv ON social_runs(investigation_id, created_at);
CREATE TABLE IF NOT EXISTS social_posts (
  rid INTEGER PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES social_runs(id) ON DELETE CASCADE,
  post_id TEXT NOT NULL,                 -- platform-qualified, e.g. x:1866...
  platform TEXT NOT NULL, url TEXT, text TEXT NOT NULL, language TEXT NOT NULL,
  created_at TEXT, retrieved_at TEXT NOT NULL, author_json TEXT NOT NULL, metrics_json TEXT NOT NULL,
  is_reply INTEGER NOT NULL DEFAULT 0, parent_id TEXT, conversation_id TEXT, quoted_json TEXT,
  context_of TEXT,                       -- set for replies/quotes fetched as context of another post
  query TEXT, relevance REAL, status TEXT NOT NULL CHECK (status IN ('eligible','duplicate','unrelated','excluded')),
  status_reason TEXT, duplicate_of TEXT, imported_version_id TEXT,
  UNIQUE (run_id, post_id)
);
CREATE INDEX IF NOT EXISTS social_posts_run ON social_posts(run_id);
"""

_schema_done: set[int] = set()


def ensure_schema(conn) -> None:
    if id(conn) not in _schema_done:
        conn.executescript(SCHEMA)
        _schema_done.add(id(conn))


# =============================================================== normalised post
@dataclass
class Post:
    platform: str
    id: str
    url: str | None
    text: str
    language: str
    created_at: str | None
    author: dict
    metrics: dict
    is_reply: bool = False
    is_retweet: bool = False
    parent_id: str | None = None
    conversation_id: str | None = None
    quoted: dict | None = None
    query: str | None = None
    context_of: str | None = None

    @property
    def key(self) -> str:
        return f"{self.platform}:{self.id}"


@dataclass
class Page:
    posts: list[Post]
    next_cursor: str | None
    credits: int


@dataclass
class Budget:
    """Per-run caps. Every call is charged before it is made, so a cap is never overshot by more than one page."""
    max_posts: int
    max_calls: int
    usd_left: float
    calls: int = 0
    credits: int = 0
    posts: int = 0
    log: list = field(default_factory=list)

    def can_call(self) -> bool:
        worst = (MIN_CREDITS_PER_CALL + 20 * CREDITS_PER_TWEET) / CREDITS_PER_USD   # one full page
        return self.calls < self.max_calls and self.posts < self.max_posts and self.credits / CREDITS_PER_USD + worst <= self.usd_left

    def charge(self, endpoint: str, n: int) -> int:
        c = max(MIN_CREDITS_PER_CALL, n * CREDITS_PER_TWEET)
        self.calls += 1; self.credits += c; self.posts += n
        self.log.append({"endpoint": endpoint, "returned": n, "credits": c})
        return c

    @property
    def usd(self) -> float:
        return round(self.credits / CREDITS_PER_USD, 5)


def _parse_x_date(s: str | None) -> str | None:
    if not s:
        return None
    try:  # "Tue Dec 10 07:00:30 +0000 2024" (classic X format)
        return datetime.strptime(s, "%a %b %d %H:%M:%S %z %Y").astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    except ValueError:
        try:
            return parsedate_to_datetime(s).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        except Exception:
            return None


# =============================================================== adapters
class Connector:
    name = "base"
    platform = "?"
    label = "?"

    def status(self) -> dict:
        raise NotImplementedError

    def capabilities(self) -> dict:
        return {"search": False, "replies": False, "quotes": False, "lookup": False, "since": False, "languageFilter": False}

    def search(self, query: str, cursor: str | None, mode: str = "Latest") -> Page:
        raise NotImplementedError

    def replies(self, post_id: str, cursor: str | None = None) -> Page:
        raise NotImplementedError

    def quotes(self, post_id: str, cursor: str | None = None) -> Page:
        raise NotImplementedError


class TwitterApiIo(Connector):
    """X (Twitter) through twitterapi.io. Read-only GET endpoints; X-API-Key header."""
    name = "twitterapi_io"
    platform = "x"
    label = "X via twitterapi.io"

    def __init__(self, key: str | None = None, client: httpx.Client | None = None):
        self.key = key if key is not None else os.environ.get("TWITTERAPI_IO_KEY", "")
        self.client = client or httpx.Client(base_url=BASE_URL, timeout=20.0, follow_redirects=False)
        self._interval = 0.0          # raised to the free-tier pace (1 request / 5 s) after the first 429
        self._last = 0.0
        self._lock = threading.Lock()

    def status(self) -> dict:
        enabled = bool(self.key)
        return {"name": self.name, "platform": self.platform, "label": self.label, "enabled": enabled,
                "reason": "ok" if enabled else "missing_key", "capabilities": self.capabilities(),
                "pricing": {"usdPer1000Posts": 0.15, "minUsdPerCall": 0.00015, "source": "twitterapi.io/pricing (2026-12)"},
                "caps": {"maxPostsPerRun": MAX_POSTS, "maxCallsPerRun": MAX_CALLS, "dailyUsd": DAILY_USD},
                "terms": "Third-party service, not affiliated with X Corp. Public posts only; storage, display and deletion "
                         "follow the investigation's private scope. Not used for model training."}

    def capabilities(self) -> dict:
        return {"search": True, "replies": True, "quotes": True, "lookup": True, "since": True, "languageFilter": True}

    # --------------------------------------------------------- HTTP
    def _get(self, path: str, params: dict) -> dict:
        if not self.key:
            raise SocialError("missing_key")
        for attempt in range(4):
            with self._lock:
                wait = self._interval - (time.time() - self._last)
                if wait > 0:
                    time.sleep(wait)
                self._last = time.time()
            try:
                r = self.client.get(path, params=params, headers={"X-API-Key": self.key, "Accept": "application/json"})
            except httpx.HTTPError as e:
                if attempt == 3:
                    raise SocialError(f"network:{type(e).__name__}", retryable=True) from e
                time.sleep(1.5 * (attempt + 1)); continue
            if r.status_code == 429:          # new accounts: 1 request every 5 seconds
                self._interval = max(self._interval, 5.2)
                time.sleep(5.2); continue
            if r.status_code in (500, 502, 503, 504):   # 503 is not billed; honour Retry-After
                time.sleep(min(10.0, float(r.headers.get("Retry-After", 2 * (attempt + 1))))); continue
            if r.status_code in (401, 403):
                raise SocialError("unauthorized")
            if r.status_code == 402:
                raise SocialError("no_credits")
            if r.status_code >= 400:
                raise SocialError(f"http_{r.status_code}")
            try:
                data = r.json()
            except ValueError as e:
                raise SocialError("invalid_response") from e
            if isinstance(data, dict) and data.get("status") == "error":
                raise SocialError("provider_error:" + str(data.get("msg") or data.get("message") or "")[:80])
            return data
        raise SocialError("rate_limited", retryable=True)

    @staticmethod
    def to_post(t: dict, query: str | None = None, context_of: str | None = None) -> Post:
        a = t.get("author") or {}
        q = t.get("quoted_tweet")
        text = t.get("text") or ""
        lang = t.get("lang") or ""
        language = lang if lang in ("ar", "en") else detect_language(text)
        return Post(
            platform="x", id=str(t.get("id")), url=t.get("url") or (f"https://x.com/{a.get('userName')}/status/{t.get('id')}" if a.get("userName") else None),
            text=text, language=language, created_at=_parse_x_date(t.get("createdAt")),
            author={"handle": a.get("userName"), "name": a.get("name"), "verified": bool(a.get("isBlueVerified")) or bool(a.get("verifiedType")),
                    "verifiedType": a.get("verifiedType"), "followers": a.get("followers"), "automated": a.get("isAutomated")},
            metrics={k: t.get(k) for k in ("likeCount", "retweetCount", "replyCount", "quoteCount", "viewCount")},
            is_reply=bool(t.get("isReply")), is_retweet=bool(t.get("retweeted_tweet")) or text.startswith("RT @"),
            parent_id=str(t["inReplyToId"]) if t.get("inReplyToId") else None,
            conversation_id=str(t["conversationId"]) if t.get("conversationId") else None,
            quoted={"id": str(q.get("id")), "text": q.get("text"), "author": (q.get("author") or {}).get("userName"), "url": q.get("url")} if isinstance(q, dict) else None,
            query=query, context_of=context_of)

    def _page(self, data: dict, query: str | None = None, context_of: str | None = None) -> Page:
        tweets = data.get("tweets") or (data.get("data") or {}).get("tweets") or []
        posts = [self.to_post(t, query, context_of) for t in tweets if isinstance(t, dict) and t.get("id")]
        nxt = data.get("next_cursor") if data.get("has_next_page") and data.get("next_cursor") else None
        return Page(posts, nxt, max(MIN_CREDITS_PER_CALL, len(posts) * CREDITS_PER_TWEET))

    def search(self, query: str, cursor: str | None, mode: str = "Latest") -> Page:
        return self._page(self._get("/twitter/tweet/advanced_search", {"query": query[:QUERY_MAX_CHARS], "queryType": mode, "cursor": cursor or ""}), query)

    def replies(self, post_id: str, cursor: str | None = None) -> Page:
        return self._page(self._get("/twitter/tweet/replies", {"tweetId": post_id, "cursor": cursor or ""}), context_of=f"x:{post_id}")

    def quotes(self, post_id: str, cursor: str | None = None) -> Page:
        return self._page(self._get("/twitter/tweet/quotes", {"tweetId": post_id, "cursor": cursor or ""}), context_of=f"x:{post_id}")


_connectors: dict[str, Connector] = {}


def connector(name: str = "twitterapi_io") -> Connector:
    """Registry. New platforms (Bluesky, Threads, …) are added here behind the same interface."""
    cur = _connectors.get(name)
    # Re-read the key so setting TWITTERAPI_IO_KEY needs no code change; an injected (test) connector is kept.
    if cur is None or (not getattr(cur, "injected", False) and getattr(cur, "key", None) != os.environ.get("TWITTERAPI_IO_KEY", "")):
        if name != "twitterapi_io":
            raise SocialError("unknown_connector")
        _connectors[name] = TwitterApiIo()
    return _connectors[name]


def set_connector(c: Connector) -> None:
    """Tests inject a fake transport here."""
    c.injected = True
    _connectors[c.name] = c


def statuses() -> list[dict]:
    return [connector("twitterapi_io").status()]


# =============================================================== query planning
_WORD = re.compile(r"[\w؀-ۿ]+(?:[.,]\d+)?", re.UNICODE)


# Words that appear in almost every news post about any decision: they make AND-queries narrow without making them
# more on-topic (real run: "الحكومة المصرية" outranked "البنزين" for a fuel-price decision).
GENERIC = {normalize(w) for w in (
    "قرار", "القرار", "قرارات", "الحكومة", "حكومة", "الحكومية", "الرسمية", "رسمي", "رسميا", "المصرية", "المصري", "مصري",
    "رفع", "زيادة", "خفض", "إعلان", "اعلان", "أعلنت", "اعلنت", "اليوم", "الجديد", "الجديدة", "لجنة", "بشأن",
    "government", "decision", "official", "officially", "announces", "announced", "announcement", "new", "today", "raise", "raises",
    "بنسبة", "نسبة", "بالمئة", "المئة", "percent", "per", "cent",
    # months narrow a search that already has a date window
    "يناير", "فبراير", "مارس", "أبريل", "ابريل", "مايو", "يونيو", "يوليو", "أغسطس", "اغسطس", "سبتمبر", "أكتوبر", "اكتوبر", "نوفمبر", "ديسمبر",
    "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december",
)}


def _surface(w: str) -> str:
    """Arabic attaches "و" (and) to the next word: "والسولار" matches far fewer posts than "السولار"."""
    if len(w) > 4 and w[0] == "و" and w[1:3] == "ال":
        return w[1:]
    return w


def _keywords(text: str, n: int) -> list[str]:
    """Most informative words as written (search matches surface forms): numbers, entities, then long words;
    generic news words last."""
    seen, out = set(), []
    words = [_surface(w) for w in _WORD.findall(text) if len(w) > 1]
    scored = []
    for i, w in enumerate(words):
        toks = [t for t in tokenize(w) if t not in STOPWORDS]
        if not toks or normalize(w) in seen:
            continue
        seen.add(normalize(w))
        year = bool(re.fullmatch(r"(19|20)\d\d", w))
        score = (0.2 if year else 3 if any(ch.isdigit() for ch in w) else 0) + (2 if w[:1].isupper() else 0) + min(len(w), 10) / 10 - i * 0.01
        if normalize(w) in GENERIC or normalize(w).lower() in GENERIC:
            score -= 2
        scored.append((score, i, w))
    for _, _, w in sorted(scored, reverse=True)[:n]:
        out.append(w)
    return out


def plan_queries(text: str, languages: list[str], since: str | None = None, until: str | None = None,
                 exclude_replies: bool = True) -> list[dict]:
    """Bounded query variants that keep the target: a precise AND query, then a broader one. The original
    language first; the other language only from language-neutral parts (numbers, gazetteer entity names)."""
    lang = detect_language(text)
    kws = _keywords(text, 8)
    slots = extract_slots(text)
    ents = [e for e in (slots.get("entities") or []) if e]
    nums = [w for w in kws if any(ch.isdigit() for ch in w) and not re.fullmatch(r"(19|20)\d\d", w)]
    topical = [w for w in kws if not any(ch.isdigit() for ch in w)]
    # Topic words lead every query; a number only narrows the precise one (a query of numbers alone is off-topic).
    precise = topical[:3] if not nums else topical[:2] + nums[:1]
    broad = topical[:2] if len(topical) >= 2 else topical[:1] + nums[:1]
    filters = " -filter:retweets" + (" -filter:replies" if exclude_replies else "")
    win = ""
    if since:
        win += f" since_time:{_unix(since)}"
    if until:
        win += f" until_time:{_unix(until, end=True)}"
    out = []
    src_lang = lang if lang in ("ar", "en") else "en"
    for l in [x for x in languages if x in ("ar", "en")] or ["ar", "en"]:
        if l == src_lang:
            if len(precise) >= 2:
                out.append({"language": l, "kind": "precise", "q": f"{' '.join(precise)} lang:{l}{filters}{win}"})
            if broad and (broad != precise or len(precise) < 2):
                out.append({"language": l, "kind": "broad", "q": f"{' '.join(broad)} lang:{l}{filters}{win}"})
        else:
            neutral = [*ents[:2], *nums[:1]]
            if neutral:
                out.append({"language": l, "kind": "cross_language", "q": f"{' '.join(neutral)} lang:{l}{filters}{win}",
                            "note": "built from entity names and numbers only — edit it with words in this language"})
    for o in out:
        o["q"] = o["q"][:QUERY_MAX_CHARS]
    return out


def _unix(day: str, end: bool = False) -> int:
    d = datetime.fromisoformat(day[:10]).replace(tzinfo=timezone.utc)
    return int(d.timestamp()) + (86399 if end else 0)


# =============================================================== runs
def _run_json(conn, r, with_posts: bool = False) -> dict:
    out = {"id": r["id"], "investigationId": r["investigation_id"], "purpose": r["purpose"], "connector": r["connector"],
           "targetText": r["target_text"], "targetRef": r["target_ref"], "queries": json.loads(r["queries_json"]),
           "languages": json.loads(r["languages_json"]), "since": r["since"], "until": r["until"], "maxPosts": r["max_posts"],
           "includeContext": bool(r["include_context"]), "state": r["state"], "outcome": r["outcome"], "messageKey": r["message_key"],
           "counts": json.loads(r["counts_json"]), "cost": json.loads(r["cost_json"]), "errors": json.loads(r["errors_json"]),
           "createdAt": r["created_at"], "updatedAt": r["updated_at"]}
    if with_posts:
        out["posts"] = [post_json(p) for p in conn.execute("SELECT * FROM social_posts WHERE run_id = ? ORDER BY (status = 'eligible') DESC,"
                                                           " relevance DESC, rid", (r["id"],))]
    return out


def post_json(p) -> dict:
    return {"id": p["post_id"], "platform": p["platform"], "url": p["url"], "text": p["text"], "language": p["language"],
            "createdAt": p["created_at"], "retrievedAt": p["retrieved_at"], "author": json.loads(p["author_json"]),
            "metrics": json.loads(p["metrics_json"]), "isReply": bool(p["is_reply"]), "parentId": p["parent_id"],
            "conversationId": p["conversation_id"], "quoted": json.loads(p["quoted_json"]) if p["quoted_json"] else None,
            "contextOf": p["context_of"], "query": p["query"], "relevance": p["relevance"], "status": p["status"],
            "statusReason": p["status_reason"], "duplicateOf": p["duplicate_of"], "importedVersionId": p["imported_version_id"]}


def spent_today(conn) -> float:
    day = store.now()[:10]
    total = 0.0
    for r in conn.execute("SELECT cost_json FROM social_runs WHERE substr(created_at, 1, 10) = ?", (day,)):
        total += float(json.loads(r["cost_json"] or "{}").get("usd") or 0)
    return total


def start_run(conn, inv_id: str, *, purpose: str, target_text: str, queries: list[dict] | None, languages: list[str],
              since: str | None, until: str | None, max_posts: int, include_context: bool, target_ref: str | None = None) -> dict:
    ensure_schema(conn)
    if purpose not in PURPOSES:
        raise SocialError("invalid_purpose")
    if not conn.execute("SELECT 1 FROM investigations WHERE id = ?", (inv_id,)).fetchone():
        raise NotFound(inv_id)
    qs = queries or plan_queries(target_text, languages, since, until, exclude_replies=purpose != "reactions")
    qs = [{"language": q.get("language") or detect_language(q["q"]), "kind": q.get("kind", "user"), "q": q["q"][:QUERY_MAX_CHARS]}
          for q in qs if (q.get("q") or "").strip()][:6]
    rid, t = f"soc-{uuid.uuid4().hex[:12]}", store.now()
    c = connector()
    conn.execute("INSERT INTO social_runs(id, investigation_id, purpose, connector, target_text, target_ref, queries_json, languages_json,"
                 " since, until, max_posts, include_context, state, message_key, created_at, updated_at)"
                 " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'queued','social.msg.queued',?,?)",
                 (rid, inv_id, purpose, c.name, target_text.strip()[:2000], target_ref, json.dumps(qs, ensure_ascii=False),
                  json.dumps(languages), since, until, max(1, min(int(max_posts), MAX_POSTS)), int(include_context), t, t))
    conn.commit()
    RUNNER.submit(execute_run, rid)
    return _run_json(conn, conn.execute("SELECT * FROM social_runs WHERE id = ?", (rid,)).fetchone())


def get_run(conn, run_id: str, inv_id: str, with_posts: bool = True) -> dict:
    ensure_schema(conn)
    r = conn.execute("SELECT * FROM social_runs WHERE id = ?", (run_id,)).fetchone()
    if not r or r["investigation_id"] != inv_id:
        raise NotFound(run_id)
    return _run_json(conn, r, with_posts)


def recover_interrupted(conn) -> int:
    ensure_schema(conn)
    n = conn.execute("UPDATE social_runs SET state = 'failed', outcome = 'error', message_key = 'social.msg.interrupted', updated_at = ?"
                     " WHERE state IN ('queued','running')", (store.now(),)).rowcount
    conn.commit()
    return n


def list_runs(conn, inv_id: str, purpose: str | None = None) -> list[dict]:
    ensure_schema(conn)
    sql, args = "SELECT * FROM social_runs WHERE investigation_id = ?", [inv_id]
    if purpose:
        sql += " AND purpose = ?"; args.append(purpose)
    return [_run_json(conn, r) for r in conn.execute(sql + " ORDER BY created_at DESC, rowid DESC", args)]


def cancel_run(conn, run_id: str, inv_id: str) -> dict:
    r = get_run(conn, run_id, inv_id, with_posts=False)
    if r["state"] in ("queued", "running"):
        _set(conn, run_id, state="cancelled", message_key="social.msg.cancelled")
    return get_run(conn, run_id, inv_id)


def _set(conn, run_id: str, **fields) -> None:
    fields["updated_at"] = store.now()
    conn.execute(f"UPDATE social_runs SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), run_id))
    conn.commit()


def _cancelled(conn, run_id: str) -> bool:
    return conn.execute("SELECT state FROM social_runs WHERE id = ?", (run_id,)).fetchone()["state"] == "cancelled"


def _text_key(text: str) -> str:
    """Copy detection: links, mentions and hashtags stripped, normalised tokens."""
    t = re.sub(r"https?://\S+|@\w+|#", " ", text)
    return hashlib.sha1(" ".join(tokenize(t)).encode()).hexdigest()[:16]


def execute_run(run_id: str) -> None:
    conn = store.db()
    ensure_schema(conn)
    run = conn.execute("SELECT * FROM social_runs WHERE id = ?", (run_id,)).fetchone()
    if not run or run["state"] != "queued":
        return
    c = connector(run["connector"])
    errors: list[dict] = []
    # Reply context has its own allowance, so a search that returns many copies cannot starve it.
    budget = Budget(max_posts=run["max_posts"] + (CONTEXT_MAX_POSTS if run["include_context"] else 0), max_calls=MAX_CALLS,
                    usd_left=max(0.0, DAILY_USD - spent_today(conn)))
    counts = {"retrieved": 0, "context": 0, "retweetsSkipped": 0, "duplicates": 0, "unrelated": 0, "eligible": 0,
              "queries": 0, "queriesFailed": 0}
    try:
        st = c.status()
        if not st["enabled"]:
            _set(conn, run_id, state="succeeded", outcome="unavailable", message_key=f"social.msg.{st['reason']}",
                 counts_json=json.dumps(counts), errors_json=json.dumps([{"stage": "connector", "code": st["reason"]}]))
            return
        if not budget.can_call():
            _set(conn, run_id, state="succeeded", outcome="unavailable", message_key="social.msg.budget",
                 counts_json=json.dumps(counts), errors_json=json.dumps([{"stage": "budget", "code": "daily_cap_reached"}]))
            return
        _set(conn, run_id, state="running", message_key="social.msg.searching")
        queries = json.loads(run["queries_json"])
        collected: dict[str, Post] = {}
        per_query = max(1, run["max_posts"] // max(1, len(queries)))
        for q in queries:
            counts["queries"] += 1
            cursor, got = None, 0
            while got < per_query and budget.can_call() and budget.posts < run["max_posts"]:
                if _cancelled(conn, run_id):
                    return
                try:
                    page = c.search(q["q"], cursor, "Latest" if run["purpose"] != "coverage" else "Top")
                except SocialError as e:
                    errors.append({"stage": "search", "query": q["q"], "code": e.code}); counts["queriesFailed"] += 1
                    if e.code in ("missing_key", "unauthorized", "no_credits"):
                        raise
                    break
                budget.charge("search", len(page.posts))
                for p in page.posts:
                    if p.key in collected:
                        continue
                    if p.is_retweet:
                        counts["retweetsSkipped"] += 1; continue
                    collected[p.key] = p; got += 1
                    if len(collected) >= run["max_posts"]:
                        break
                cursor = page.next_cursor
                if not cursor or not page.posts or len(collected) >= run["max_posts"]:
                    break
            if len(collected) >= run["max_posts"]:
                break
        counts["retrieved"] = len(collected)
        # Context: replies (reactions) or quotes of the most engaged eligible posts, within the same budget.
        context: list[Post] = []
        if run["include_context"] and collected:
            top = sorted(collected.values(), key=lambda p: -((p.metrics.get("replyCount") or 0) + (p.metrics.get("quoteCount") or 0)))[:3]
            for p in top:
                if not budget.can_call() or _cancelled(conn, run_id):
                    break
                if (p.metrics.get("replyCount") or 0) == 0 or p.is_reply:
                    continue
                try:
                    page = c.replies(p.id)
                    budget.charge("replies", len(page.posts))
                    context += [x for x in page.posts if x.key not in collected][:20]
                except SocialError as e:
                    errors.append({"stage": "context", "post": p.key, "code": e.code})
        counts["context"] = len(context)
        _set(conn, run_id, message_key="social.msg.filtering")
        _store_posts(conn, run, list(collected.values()) + context, counts)
        outcome = "ok" if not errors else "partial"
        if counts["retrieved"] == 0:
            outcome = "no_results" if not errors else "partial"
        if budget.calls >= MAX_CALLS or budget.posts >= run["max_posts"]:
            counts["capReached"] = True
        _set(conn, run_id, state="succeeded", outcome=outcome, message_key=f"social.msg.{outcome}", counts_json=json.dumps(counts),
             cost_json=json.dumps({"calls": budget.calls, "credits": budget.credits, "usd": budget.usd, "log": budget.log[-30:]}),
             errors_json=json.dumps(errors[-20:]))
    except SocialError as e:
        _set(conn, run_id, state="succeeded" if e.code in ("missing_key",) else "failed", outcome="unavailable",
             message_key=f"social.msg.{e.code.split(':')[0]}", counts_json=json.dumps(counts),
             cost_json=json.dumps({"calls": budget.calls, "credits": budget.credits, "usd": budget.usd}),
             errors_json=json.dumps(errors + [{"stage": "connector", "code": e.code}]))
    except Exception as e:  # never leave a run running
        _set(conn, run_id, state="failed", outcome="error", message_key="social.msg.internal",
             cost_json=json.dumps({"calls": budget.calls, "credits": budget.credits, "usd": budget.usd}),
             errors_json=json.dumps(errors + [{"stage": "internal", "code": type(e).__name__}]))


def _store_posts(conn, run, posts: list[Post], counts: dict) -> None:
    if not posts:
        return
    target = run["target_text"]
    try:
        vecs = embed([target] + [p.text[:500] for p in posts]).astype(np.float32)
        sims = vecs[1:] @ vecs[0]
    except Exception:
        sims = None
    tterms = {t for t in tokenize(target) if t not in STOPWORDS}
    seen: dict[str, str] = {}
    now = store.now()
    for i, p in enumerate(posts):
        rel = float(sims[i]) if sims is not None else None
        overlap = len(tterms & set(tokenize(p.text))) / max(1, len(tterms))
        k = _text_key(p.text)
        status, reason, dup = "eligible", None, None
        if k in seen:
            status, reason, dup = "duplicate", "copied_text", seen[k]
            counts["duplicates"] += 1
        elif (rel is not None and rel < RELEVANCE_MIN_BY_PURPOSE.get(run["purpose"], RELEVANCE_MIN_COSINE) and overlap < 0.3) \
                or (rel is None and overlap < (0.2 if run["purpose"] != "reactions" else 0.01)):
            status, reason = "unrelated", "low_relevance"
            counts["unrelated"] += 1
        elif len(tokenize(p.text)) < 3:
            status, reason = "excluded", "too_short"
        else:
            seen[k] = p.key
            counts["eligible"] += 1
        conn.execute("INSERT OR IGNORE INTO social_posts(run_id, post_id, platform, url, text, language, created_at, retrieved_at, author_json,"
                     " metrics_json, is_reply, parent_id, conversation_id, quoted_json, context_of, query, relevance, status, status_reason, duplicate_of)"
                     " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (run["id"], p.key, p.platform, p.url, p.text, p.language, p.created_at, now, json.dumps(p.author, ensure_ascii=False),
                      json.dumps(p.metrics), int(p.is_reply), p.parent_id, p.conversation_id,
                      json.dumps(p.quoted, ensure_ascii=False) if p.quoted else None, p.context_of, p.query,
                      round(rel, 3) if rel is not None else None, status, reason, dup))
    conn.commit()


# =============================================================== import into the investigation
def get_post(conn, inv_id: str, run_id: str, post_id: str):
    """The stored post row, scoped to the investigation that collected it."""
    ensure_schema(conn)
    run = get_run(conn, run_id, inv_id, with_posts=False)
    p = conn.execute("SELECT * FROM social_posts WHERE run_id = ? AND post_id = ?", (run["id"], post_id)).fetchone()
    if not p:
        raise NotFound(post_id)
    return p


def mark_imported(conn, run_id: str, post_id: str, version_id: str) -> None:
    conn.execute("UPDATE social_posts SET imported_version_id = ? WHERE run_id = ? AND post_id = ?", (version_id, run_id, post_id))
    conn.commit()
