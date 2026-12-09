"""F05 assessment, F06 comparison and the social connector (twitterapi.io) on a temporary database.

    python -I -m unittest discover -s tests -v        (from the Project folder)

No network: the connector talks to an httpx.MockTransport that returns responses in the provider's documented
shape. Embeddings are stubbed out, so the word-overlap fallback paths are what is exercised here."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
_TMP = Path(tempfile.mkdtemp(prefix="platform-test-f05-"))
os.environ.setdefault("PLATFORM_DB", str(_TMP / "test.sqlite"))
os.environ.setdefault("PLATFORM_UPLOADS", str(_TMP / "uploads"))
os.environ.setdefault("PLATFORM_VECTORS", str(_TMP / "vectors"))
os.environ.setdefault("PLATFORM_LLM", "off")
os.environ.setdefault("PLATFORM_SENTIMENT", "off")
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from apps.api.main import app  # noqa: E402
from core import assessment, comparison, services, social, store  # noqa: E402

services.ENGINE.add_passages = lambda *a, **k: None
assessment.embed_texts = lambda texts: None
comparison.embed_texts = lambda texts: None


def _no_embed(*a, **k):
    raise RuntimeError("embeddings disabled in tests")


social.embed = _no_embed


def tweet(i, text, lang="ar", user="user", replies=0, rt=False, reply_to=None, quoted=None):
    return {"type": "tweet", "id": str(i), "url": f"https://x.com/{user}/status/{i}", "text": text, "lang": lang,
            "createdAt": "Tue Dec 01 07:00:30 +0000 2026", "likeCount": 3, "retweetCount": 1, "replyCount": replies, "quoteCount": 0,
            "viewCount": 100, "isReply": reply_to is not None, "inReplyToId": reply_to, "conversationId": str(reply_to or i),
            "author": {"userName": user, "name": user.title(), "isBlueVerified": False, "followers": 10},
            "retweeted_tweet": {"id": "9"} if rt else None, "quoted_tweet": quoted}


class FakeX:
    """Responds like api.twitterapi.io for the endpoints the connector uses; records every call."""

    def __init__(self):
        self.calls = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append((request.url.path, dict(request.url.params), request.headers.get("X-API-Key")))
        if request.headers.get("X-API-Key") != "test-key":
            return httpx.Response(401, json={"status": "error", "msg": "unauthorized"})
        if request.url.path == "/twitter/tweet/advanced_search":
            return httpx.Response(200, json={"tweets": [
                tweet(101, "الحكومة قررت رفع أسعار البنزين بنسبة 25٪ في ديسمبر 2026", user="news_ar", replies=4),
                tweet(102, "الحكومة قررت رفع أسعار البنزين بنسبة 25٪ في ديسمبر 2026 https://t.co/x", user="copycat"),   # copy
                tweet(103, "RT @news_ar: الحكومة قررت رفع أسعار البنزين", user="rt", rt=True),                           # retweet
                tweet(104, "مباراة الأهلي والزمالك انتهت بالتعادل", user="sports"),                                          # unrelated
                tweet(105, "أسعار البنزين الجديدة في ديسمبر 2026 بزيادة 25٪ ترهق السائقين", user="driver",
                      quoted={"id": "101", "text": "الحكومة قررت رفع أسعار البنزين", "author": {"userName": "news_ar"}}),
            ], "has_next_page": False, "next_cursor": ""})
        if request.url.path == "/twitter/tweet/replies":
            return httpx.Response(200, json={"tweets": [
                tweet(201, "قرار رفع البنزين 25٪ مرهق لكن أؤيده لإصلاح الميزانية", user="r1", reply_to=101),
                tweet(202, "هل صدر بيان رسمي عن زيادة البنزين؟", user="r2", reply_to=101),
            ], "has_next_page": False, "next_cursor": "", "status": "success", "msg": ""})
        return httpx.Response(404, json={"status": "error", "msg": "not found"})


class F05F06Social(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app).__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    # ------------------------------------------------------------ helpers
    def inv(self, title):
        return self.client.post("/investigations", json={"title": title}).json()["id"]

    def doc(self, inv, text, title=None):
        r = self.client.post(f"/investigations/{inv}/documents", json={"kind": "text", "text": text, "title": title})
        job = r.json()
        end = time.time() + 20
        while time.time() < end:
            j = {x["id"]: x for x in self.client.get(f"/investigations/{inv}/jobs").json()}[job["id"]]
            if j["state"] not in ("queued", "running"):
                return j["documentId"]
            time.sleep(0.05)
        self.fail("intake did not finish")

    def wait(self, url, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            r = self.client.get(url).json()
            if r["state"] not in ("queued", "running"):
                return r
            time.sleep(0.1)
        self.fail(f"run did not finish: {url}")

    # ------------------------------------------------------------ F05
    def test_assessment_rule_decisions_and_human_conclusion(self):
        inv = self.inv("F05")
        self.doc(inv, "أعلنت وزارة البترول رفع أسعار البنزين بنسبة 25٪ اعتباراً من ديسمبر 2026.", "بيان الوزارة")
        self.doc(inv, "قالت الحكومة إن وزارة البترول رفعت أسعار البنزين بنسبة 25٪ في ديسمبر 2026.", "تقرير صحفي")
        contra = self.doc(inv, "وزارة البترول رفعت أسعار البنزين بنسبة 10٪ فقط في ديسمبر 2026 بحسب الجريدة الرسمية.", "الجريدة الرسمية")
        c = self.client.post(f"/investigations/{inv}/claims", json={"text": "وزارة البترول ترفع أسعار البنزين بنسبة 25٪ في ديسمبر 2026"}).json()

        r = self.client.post(f"/investigations/{inv}/claims/{c['id']}/assessment-runs", json={"revision": 1})
        self.assertEqual(r.status_code, 202, r.text)
        run = self.wait(f"/investigations/{inv}/assessment-runs/{r.json()['id']}")
        self.assertEqual((run["state"], run["method"]), ("succeeded", "heuristic"))
        self.assertEqual(run["questions"][0]["aspect"], "direct")               # direct-claim baseline always included
        rel = {e["versionId"]: e["relation"] for e in run["evidence"]}
        self.assertEqual(rel[contra], "contradicts")
        self.assertGreaterEqual(sum(1 for v in rel.values() if v == "supports"), 2)  # + public corpus when seeded
        self.assertEqual(run["label"], "conflicting")
        self.assertIn("conflict", run["sufficiency"]["gaps"])
        for st in run["explanation"]:                                           # every statement cites evidence of this run
            self.assertTrue(set(st["citations"]) <= {e["id"] for e in run["evidence"]})
        for e in run["evidence"]:                                                # cited sentence is an exact span of the passage
            self.assertEqual(e["text"][e["sentence"]["start"]:e["sentence"]["end"]], e["sentence"]["text"])

        # The user rejects the contradicting item → label recomputed from the stored table, no new retrieval.
        eid = next(e["id"] for e in run["evidence"] if e["versionId"] == contra)
        after = self.client.put(f"/investigations/{inv}/assessment-runs/{run['id']}/evidence/{quote(eid, safe='')}", json={"decision": "rejected"}).json()
        self.assertEqual((after["label"], after["decisions"][eid]), ("supported", "rejected"))
        undo = self.client.put(f"/investigations/{inv}/assessment-runs/{run['id']}/evidence/{quote(eid, safe='')}", json={"decision": None}).json()
        self.assertEqual(undo["label"], "conflicting")

        # Human conclusion: separate record, needs a rationale, a later one supersedes, a claim edit makes it stale.
        self.assertEqual(self.client.post(f"/investigations/{inv}/claims/{c['id']}/conclusions",
                                          json={"revision": 1, "runId": run["id"], "label": "supported", "rationale": " "}).status_code, 422)
        first = self.client.post(f"/investigations/{inv}/claims/{c['id']}/conclusions",
                                 json={"revision": 1, "runId": run["id"], "label": "conflicting", "rationale": "Official gazette says 10%."}).json()
        second = self.client.post(f"/investigations/{inv}/claims/{c['id']}/conclusions",
                                  json={"revision": 1, "runId": run["id"], "label": "unresolved", "rationale": "Waiting for the decree text."}).json()
        cons = self.client.get(f"/investigations/{inv}/claims/{c['id']}/conclusions").json()
        self.assertEqual([x["id"] for x in cons], [second["id"], first["id"]])
        self.assertEqual(cons[1]["supersededBy"], second["id"])
        self.assertEqual(self.client.get(f"/investigations/{inv}/assessment-runs/{run['id']}").json()["label"], "conflicting")  # AI run untouched
        self.client.patch(f"/investigations/{inv}/claims/{c['id']}", json={"revision": 1, "text": "وزارة البترول ترفع أسعار البنزين بنسبة 10٪ في ديسمبر 2026"})
        self.assertTrue(self.client.get(f"/investigations/{inv}/claims/{c['id']}/conclusions").json()[0]["stale"])
        self.assertTrue(self.client.get(f"/investigations/{inv}/claims/{c['id']}/assessment-runs").json()[0]["stale"])
        # Old revision refused; other investigations cannot see the run.
        self.assertEqual(self.client.post(f"/investigations/{inv}/claims/{c['id']}/assessment-runs", json={"revision": 1}).status_code, 409)
        other = self.inv("other")
        self.assertEqual(self.client.get(f"/investigations/{other}/assessment-runs/{run['id']}").status_code, 404)

    def test_reporting_a_rumour_is_not_support(self):
        # Regression (real data): a fact-check quoting the rumour it debunks was counted as support.
        claim = "الشركة المالكة للعبة ببجي أعلنت أن اللعبة ستحذف بعد 24 ساعة"
        slots = assessment.extract_slots(claim)
        quoted = "تداول حساب على تيك توك خبراً يفيد بأن الشركة المالكة للعبة ببجي أعلنت أن اللعبة ستحذف بعد 24 ساعة"
        self.assertEqual(assessment.heuristic_relation(claim, slots, quoted, 0.9)[0], "not_established")
        stated = "الشركة المالكة للعبة ببجي أعلنت أن اللعبة ستحذف بعد 24 ساعة"
        self.assertEqual(assessment.heuristic_relation(claim, slots, stated, 0.95)[0], "supports")
        # Published fact-checks are previous checks: listed, never counted towards the label.
        ev = [{"id": "e1", "versionId": "v1", "relation": "supports", "sourceRole": "previous_check", "url": "https://misbar.com/a", "questions": [0]},
              {"id": "e2", "versionId": "v2", "relation": "supports", "sourceRole": "previous_check", "url": "https://fatabyyano.net/b", "questions": [0]}]
        report, label = assessment.sufficiency(slots, [{"text": claim}], ev, {}, None, True)
        self.assertEqual((label, report["factCheckArticles"], report["supporting"]), ("insufficient", 2, 0))

    def test_no_evidence_is_insufficient_not_refuted(self):
        inv = self.inv("F05 empty")
        c = self.client.post(f"/investigations/{inv}/claims", json={"text": "A colony on Mars opened a library with 900 books in 2031"}).json()
        run = self.wait(f"/investigations/{inv}/assessment-runs/" +
                        self.client.post(f"/investigations/{inv}/claims/{c['id']}/assessment-runs", json={"revision": 1}).json()["id"])
        self.assertEqual((run["state"], run["label"], run["outcome"]), ("succeeded", "insufficient", "insufficient_evidence"))

    # ------------------------------------------------------------ F06
    def test_comparison_aligns_flags_and_cites(self):
        inv = self.inv("F06")
        a = self.doc(inv, "The petroleum ministry announced on Friday that gasoline prices will rise by 25 percent in December 2026.\n"
                          "Minister Ahmed said the decision protects the state budget from new debt.\n"
                          "Diesel for public transport remains at 10 pounds per litre.", "Ministry raises fuel prices")
        b = self.doc(inv, "Gasoline prices will rise by 30 percent in December 2026, the petroleum ministry announced.\n"
                          "Taxi drivers protested in Cairo against the increase on Saturday morning.\n"
                          "Diesel for public transport remains at 10 pounds per litre, officials said.", "Fuel price hike")
        c = self.doc(inv, "The football league final will be played in Alexandria next month with 40000 fans expected in the stadium.\n"
                          "Both clubs trained on Thursday and the coaches named their squads for the match, the league said.", "League final")
        self.assertEqual(self.client.post(f"/investigations/{inv}/comparisons", json={"event": "x", "versionIds": [a]}).status_code, 422)
        r = self.client.post(f"/investigations/{inv}/comparisons",
                             json={"event": "Petroleum ministry raises gasoline prices in December 2026", "versionIds": [a, b, c]})
        self.assertEqual(r.status_code, 202, r.text)
        run = self.wait(f"/investigations/{inv}/comparisons/{r.json()['id']}")
        res = run["result"]
        status = {x["versionId"]: x["eventCheck"]["status"] for x in res["articles"]}
        self.assertEqual(status[c], "different_event")
        self.assertIn("different_event_excluded", res["limitations"])
        facts = {f["id"]: f for f in res["facts"]}
        differ = [g for g in res["aligned"] if g["status"] == "differs"]
        agree = [g for g in res["aligned"] if g["status"] == "agrees"]
        self.assertTrue(any(d["slot"] == "quantity" for g in differ for d in g["differences"]))   # 25 % vs 30 %
        self.assertTrue(any(all("10" in facts[f]["text"] for f in g["facts"]) for g in agree))    # diesel price agrees
        single_texts = [facts[s["fact"]]["text"] for s in res["singleSource"]]
        self.assertTrue(any("Taxi drivers" in t for t in single_texts))
        self.assertTrue(any("Minister Ahmed" in t for t in single_texts))
        for f in res["facts"]:                                                       # citations resolve to exact passage spans
            p = store.connect().execute("SELECT text FROM passages WHERE id = ?", (f["passageId"],)).fetchone()
            self.assertEqual(p["text"][f["start"]:f["end"]], f["text"])
        self.assertTrue(all(set(s["citations"]) <= {g["id"] for g in res["aligned"]} | {s2["id"] for s2 in res["singleSource"]} for s in res["summary"]))
        noted = self.client.patch(f"/investigations/{inv}/comparisons/{run['id']}", json={"note": "Check 25 vs 30.", "reviewed": True}).json()
        self.assertEqual(noted["note"], "Check 25 vs 30.")
        self.assertIsNotNone(noted["reviewedAt"])
        self.assertEqual(noted["result"]["counts"], res["counts"])                   # review never edits generated output
        other = self.inv("other F06")
        self.assertEqual(self.client.post(f"/investigations/{other}/comparisons", json={"event": "e", "versionIds": [a, b]}).status_code, 404)

        # The user's event decisions override the automatic check and produce a new run linked to this one.
        bad = self.client.post(f"/investigations/{inv}/comparisons", json={"event": run["event"], "versionIds": [a, b, c], "eventDecisions": {"nope": "include"}})
        self.assertEqual((bad.status_code, bad.json()["code"]), (422, "invalid_event_decision"))
        r2 = self.client.post(f"/investigations/{inv}/comparisons", json={"event": run["event"], "versionIds": [a, b, c], "basedOn": run["id"],
                                                                          "eventDecisions": {b: "exclude", c: "include"}})
        run2 = self.wait(f"/investigations/{inv}/comparisons/{r2.json()['id']}")
        checks = {x["versionId"]: x["eventCheck"] for x in run2["result"]["articles"]}
        self.assertEqual((checks[b]["used"], checks[b]["userDecision"], checks[b]["status"]), (False, "exclude", "same_event"))
        self.assertEqual((checks[c]["used"], checks[c]["userDecision"]), (True, "include"))
        self.assertEqual((run2["basedOn"], run2["eventDecisions"]), (run["id"], {b: "exclude", c: "include"}))
        self.assertIn("user_event_decisions", run2["result"]["limitations"])
        self.assertNotIn("different_event_excluded", run2["result"]["limitations"])

    def test_event_check_flags_a_different_country(self):
        # Regression (real data): a Saudi fuel-price article passed as "same event" for an Egyptian decision.
        d = {"title": "السعودية ترفع سعر البنزين", "original_text": "x" * 400, "published_at": None}
        ps = [{"text": "قررت السعودية رفع سعر البنزين 30 في المئة اعتباراً من الشهر المقبل."}]
        chk = comparison.event_check("الحكومة المصرية ترفع أسعار الوقود", None, d, ps, None, (None, None))
        self.assertEqual((chk["status"], chk["entityConflict"]), ("different_event", True))
        ps_eg = [{"text": "قررت الحكومة المصرية رفع أسعار الوقود في القاهرة."}]
        self.assertEqual(comparison.event_check("الحكومة المصرية ترفع أسعار الوقود", None, d | {"title": "مصر ترفع الوقود"}, ps_eg, None, (None, None))["status"], "same_event")

    # ------------------------------------------------------------ social connector
    def test_social_search_filters_dedups_imports_and_counts(self):
        fake = FakeX()
        social.set_connector(social.TwitterApiIo(key="test-key", client=httpx.Client(base_url="https://api.twitterapi.io", transport=httpx.MockTransport(fake))))
        inv = self.inv("Social")
        plan = self.client.post("/social/query-plan", json={"text": "الحكومة رفعت أسعار البنزين بنسبة 25٪ في ديسمبر 2026", "since": "2026-11-01"}).json()
        self.assertTrue(plan and all(len(q["q"]) <= 512 and "since_time:" in q["q"] for q in plan))
        r = self.client.post(f"/investigations/{inv}/social-searches",
                             json={"purpose": "evidence", "targetText": "الحكومة رفعت أسعار البنزين بنسبة 25٪ في ديسمبر 2026",
                                   "queries": [{"q": "أسعار البنزين 25 lang:ar"}], "maxPosts": 20})
        self.assertEqual(r.status_code, 202, r.text)
        run = self.wait(f"/investigations/{inv}/social-searches/{r.json()['id']}")
        self.assertEqual((run["state"], run["outcome"]), ("succeeded", "ok"))
        by = {p["id"]: p for p in run["posts"]}
        self.assertNotIn("x:103", by)                                   # retweet skipped
        self.assertEqual(by["x:102"]["status"], "duplicate")
        self.assertEqual(by["x:102"]["duplicateOf"], "x:101")
        self.assertEqual(by["x:104"]["status"], "unrelated")
        self.assertEqual(by["x:101"]["status"], "eligible")
        self.assertEqual(by["x:105"]["quoted"]["author"], "news_ar")   # quoted author kept separate from the poster
        k = run["counts"]
        self.assertEqual((k["retrieved"], k["retweetsSkipped"], k["duplicates"], k["unrelated"], k["eligible"]), (4, 1, 1, 1, 2))
        self.assertEqual(run["cost"]["credits"], 5 * 15)                # 5 returned posts × 15 credits
        self.assertEqual(fake.calls[0][2], "test-key")
        # Import: a private, citable document with the connector recorded; importing twice reuses it.
        d = self.client.post(f"/investigations/{inv}/social-searches/{run['id']}/posts/x:101/import", json={"role": "claim_source"}).json()
        self.assertEqual((d["dataset"], d["sourceRole"], d["investigationId"], d["canonicalUrl"]), ("social:x", "claim_source", inv, "https://x.com/news_ar/status/101"))
        again = self.client.post(f"/investigations/{inv}/social-searches/{run['id']}/posts/x:101/import", json={"role": "claim_source"}).json()
        self.assertEqual(again["id"], d["id"])
        q = self.client.post(f"/investigations/{inv}/social-searches/{run['id']}/posts/x:105/import", json={"role": "reaction"}).json()
        self.assertIn("[quoted @news_ar]", q["originalText"])
        other = self.inv("other social")
        self.assertEqual(self.client.get(f"/investigations/{other}/social-searches/{run['id']}").status_code, 404)

        # F07 collection route: replies fetched as context of the most-replied post, counts reconciled.
        rc = self.client.post(f"/investigations/{inv}/reaction-collections",
                              json={"decision": "قرار الحكومة رفع أسعار البنزين 25٪", "queries": [{"q": "البنزين 25 lang:ar"}], "maxPosts": 20})
        col = self.wait(f"/investigations/{inv}/social-searches/{rc.json()['collection']['id']}")
        self.assertEqual((col["purpose"], col["includeContext"]), ("reactions", True))
        self.assertEqual(col["counts"]["context"], 2)
        self.assertTrue(any(p["contextOf"] == "x:101" and p["isReply"] for p in col["posts"]))
        self.assertIn("/twitter/tweet/replies", [c[0] for c in fake.calls])

    def test_missing_key_is_an_explicit_unavailable_outcome(self):
        social.set_connector(social.TwitterApiIo(key="", client=httpx.Client(transport=httpx.MockTransport(FakeX()))))
        st = self.client.get("/social/connectors").json()["connectors"][0]
        self.assertEqual((st["enabled"], st["reason"]), (False, "missing_key"))
        inv = self.inv("Social off")
        run = self.wait(f"/investigations/{inv}/social-searches/" +
                        self.client.post(f"/investigations/{inv}/social-searches", json={"targetText": "fuel prices"}).json()["id"])
        self.assertEqual((run["state"], run["outcome"], run["messageKey"]), ("succeeded", "unavailable", "social.msg.missing_key"))
        self.assertEqual(run["posts"], [])

    def test_daily_budget_cap_blocks_new_calls(self):
        fake = FakeX()
        social.set_connector(social.TwitterApiIo(key="test-key", client=httpx.Client(base_url="https://api.twitterapi.io", transport=httpx.MockTransport(fake))))
        old = social.DAILY_USD
        social.DAILY_USD = 0.0
        try:
            inv = self.inv("Budget")
            run = self.wait(f"/investigations/{inv}/social-searches/" +
                            self.client.post(f"/investigations/{inv}/social-searches", json={"targetText": "fuel prices rise"}).json()["id"])
        finally:
            social.DAILY_USD = old
        self.assertEqual((run["outcome"], run["messageKey"]), ("unavailable", "social.msg.budget"))
        self.assertEqual(fake.calls, [])

    def test_tweet_shape_normalisation(self):
        p = social.TwitterApiIo.to_post(tweet(7, "Fuel prices up 25% in Egypt", lang="en", user="desk"))
        self.assertEqual((p.key, p.language, p.created_at, p.author["handle"]), ("x:7", "en", "2026-12-01T07:00:30Z", "desk"))
        self.assertIsNone(social._parse_x_date("not a date"))


if __name__ == "__main__":
    unittest.main()
