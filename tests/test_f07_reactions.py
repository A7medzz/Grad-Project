"""F07 audience reactions: decision targets, collection -> analysis, sentiment/stance separation, reasons,
reconciled counts, reviewer corrections, staleness and source deletion. No network and no real models: the
connector uses the FakeX transport, sentiment scores and the stance model are stubbed per post text.

    python -I -m unittest discover -s tests -v        (from the Project folder)"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
_TMP = Path(tempfile.mkdtemp(prefix="platform-test-f07-"))
os.environ.setdefault("PLATFORM_DB", str(_TMP / "test.sqlite"))
os.environ.setdefault("PLATFORM_UPLOADS", str(_TMP / "uploads"))
os.environ.setdefault("PLATFORM_VECTORS", str(_TMP / "vectors"))
os.environ.setdefault("PLATFORM_LLM", "off")
os.environ.setdefault("PLATFORM_SENTIMENT", "off")
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from apps.api.main import app  # noqa: E402
from core import llm, reactions, social  # noqa: E402
from tests.test_f05_f06_social import FakeX  # noqa: E402  (same documented response shapes)


def _no_embed(*a, **k):
    raise RuntimeError("embeddings disabled in tests")


reactions.embed = _no_embed

# Stub sentiment by text: the opposing post is calm, the supporting reply is negative ("مرهق") — stance must not follow sentiment.
SENT = {"ترهق": {"negative": 0.2, "neutral": 0.7, "positive": 0.1},
        "أؤيده": {"negative": 0.8, "neutral": 0.15, "positive": 0.05},
        "هل": {"negative": 0.3, "neutral": 0.4, "positive": 0.3}}


def fake_sentiment(texts):
    out = []
    for t in texts:
        out.append(next((v for k, v in SENT.items() if k in t), {"negative": 0.1, "neutral": 0.85, "positive": 0.05}))
    return out


def fake_stance(system, user, schema, max_tokens=0):
    if "AUTHOR'S POST: " not in user:                                   # the reason-theme call
        lines = [ln for ln in user.splitlines() if ln.startswith("[")]
        themes = [{"label": ln.split(") ", 1)[1], "members": [i]} for i, ln in enumerate(lines)] + [{"label": "bogus", "members": [99]}]
        return {"themes": themes}, {"latencyMs": 5}
    post = user.split("AUTHOR'S POST: ", 1)[1]
    base = {"about_target": True, "conditional": False, "sarcasm": False, "question": False, "reasons": [], "evidence": ""}
    if "أؤيده" in post:
        out = base | {"stance": "support", "confidence": 0.9, "reasons": ["إصلاح الميزانية"], "evidence": "أؤيده لإصلاح الميزانية"}
    elif "ترهق" in post:
        out = base | {"stance": "oppose", "confidence": 0.8, "reasons": ["ترهق السائقين"], "evidence": "ترهق السائقين"}
    elif "هل" in post:
        out = base | {"stance": "no_clear_position", "confidence": 0.85, "question": True}
    else:
        out = base | {"stance": "no_clear_position", "confidence": 0.4, "evidence": "made up span"}
    return out, {"latencyMs": 5, "promptTokens": 100, "outputTokens": 20}


class F07Reactions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app).__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def setUp(self):
        self._saved = (llm.status, llm.generate_structured, reactions.sentiment_scores)
        self.fake = FakeX()
        social.set_connector(social.TwitterApiIo(key="test-key", client=httpx.Client(base_url="https://api.twitterapi.io",
                                                                                     transport=httpx.MockTransport(self.fake))))

    def tearDown(self):
        llm.status, llm.generate_structured, reactions.sentiment_scores = self._saved

    def models_on(self):
        llm.status = lambda max_age=30.0: {"backend": "test", "model": "stub-llm", "available": True, "reason": "ok"}
        llm.generate_structured = fake_stance
        reactions.sentiment_scores = fake_sentiment

    def inv(self, title):
        return self.client.post("/investigations", json={"title": title}).json()["id"]

    def wait(self, url, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            r = self.client.get(url).json()
            if r["state"] not in ("queued", "waiting", "running"):
                return r
            time.sleep(0.1)
        self.fail(f"did not finish: {url}")

    def collect(self, inv, **extra):
        body = {"decision": "قرار الحكومة رفع أسعار البنزين 25٪", "context": "ديسمبر 2026", "queries": [{"q": "البنزين 25 lang:ar"}], "maxPosts": 20} | extra
        r = self.client.post(f"/investigations/{inv}/reaction-collections", json=body)
        self.assertEqual(r.status_code, 202, r.text)
        return r.json()

    # ------------------------------------------------------------ full flow
    def test_collect_classify_reasons_review_and_reconcile(self):
        self.models_on()
        inv = self.inv("F07")
        started = self.collect(inv)
        self.assertEqual((started["target"]["revision"], started["collection"]["purpose"]), (1, "reactions"))
        self.assertEqual(started["collection"]["targetRef"], f"{started['target']['id']}@1")
        a = self.wait(f"/investigations/{inv}/reaction-analyses/{started['analysis']['id']}")
        self.assertEqual(a["state"], "succeeded", a)
        self.assertEqual(a["outcome"], "inadequate_data")               # 5 eligible posts < MIN_SAMPLE: no claims about shares
        agg = a["aggregates"]
        self.assertTrue(agg["reconciled"], agg["counts"])
        self.assertFalse(agg["adequate"])
        c = agg["counts"]
        self.assertEqual(c["eligible"], c["analysed"])
        self.assertEqual(c["duplicates"], 1)                              # the copied post is not a second voice
        # Only the sports post: short reactions that barely repeat the topic words are kept for the stance model.
        self.assertEqual(c["unrelated"], 1)
        self.assertEqual(c["retweetsSkipped"], 1)
        posts = {p["id"]: p for p in a["posts"]}
        self.assertNotIn("x:102", posts)                                  # copies are never classified
        sup, opp, q = posts["x:201"]["prediction"], posts["x:105"]["prediction"], posts["x:202"]["prediction"]
        self.assertEqual((q["stance"], q["flags"]["question"]), ("no_clear_position", True))
        # Stance is not sentiment: a negative post supports, a neutral one opposes.
        self.assertEqual((sup["stance"], sup["sentiment"]), ("support", "negative"))
        self.assertEqual((opp["stance"], opp["sentiment"]), ("oppose", "neutral"))
        self.assertFalse(sup["flags"]["missingParent"])                   # reply's parent (x:101) was collected
        low = posts["x:101"]["prediction"]
        self.assertEqual((low["stance"], low["stanceStatus"], low["abstainReason"]), ("uncertain", "uncertain", "low_confidence"))
        self.assertTrue(low["flags"]["evidenceNotInPost"])                # an invented span is dropped, not shown
        self.assertEqual(agg["sentimentByStance"]["negative"]["support"], 1)
        # Reasons link back to the posts that state them.
        by_label = {g["label"]: g for g in a["reasons"]}
        self.assertEqual(by_label["إصلاح الميزانية"]["posts"], ["x:201"])
        self.assertEqual(by_label["ترهق السائقين"]["byStance"]["oppose"], 1)
        self.assertEqual(a["positionedPosts"], 2)
        for g in a["reasons"]:
            for ex in g["examples"]:
                self.assertIn(ex["evidence"], posts[ex["post"]]["text"])

        # Reviewer correction: effective counts change, the model output and history are kept, revert restores.
        url = f"/investigations/{inv}/reaction-analyses/{a['id']}/posts/{quote('x:101', safe='')}/review"
        self.assertEqual(self.client.put(url, json={"field": "stance", "label": "maybe"}).status_code, 422)
        r = self.client.put(url, json={"field": "stance", "label": "oppose", "note": "reads as a complaint about the decision"}).json()
        p101 = {p["id"]: p for p in r["posts"]}["x:101"]
        self.assertEqual((p101["prediction"]["stance"], p101["review"]["stance"]["label"]), ("uncertain", "oppose"))
        st = r["aggregates"]["stance"]
        self.assertEqual((st["model"]["counts"]["oppose"], st["effective"]["counts"]["oppose"]), (1, 2))
        self.assertEqual(r["aggregates"]["counts"]["reviewed"], 1)
        back = self.client.put(url, json={"field": "stance", "label": None}).json()
        self.assertEqual(back["aggregates"]["stance"]["effective"]["counts"]["oppose"], 1)

        # Revising the decision makes the analysis stale; re-analysing reuses the collection (no new API calls).
        tid = started["target"]["id"]
        self.assertEqual(self.client.put(f"/investigations/{inv}/reaction-targets/{tid}", json={"revision": 5, "decision": "x"}).status_code, 409)
        t2 = self.client.put(f"/investigations/{inv}/reaction-targets/{tid}", json={"revision": 1, "decision": "قرار رفع أسعار البنزين والسولار"}).json()
        self.assertEqual((t2["revision"], len(t2["revisions"])), (2, 2))
        self.assertTrue(self.client.get(f"/investigations/{inv}/reaction-analyses/{a['id']}").json()["stale"])
        calls = len(self.fake.calls)
        re_a = self.client.post(f"/investigations/{inv}/reaction-analyses", json={"targetId": tid, "collectionRunId": started["collection"]["id"]}).json()
        re_a = self.wait(f"/investigations/{inv}/reaction-analyses/{re_a['id']}")
        self.assertEqual((re_a["targetRevision"], re_a["stale"], len(self.fake.calls)), (2, False, calls))
        self.assertEqual(len(self.client.get(f"/investigations/{inv}/reaction-analyses").json()), 2)

        # Other investigations cannot read it; deleting the source removes raw posts and everything derived.
        other = self.inv("other F07")
        self.assertEqual(self.client.get(f"/investigations/{other}/reaction-analyses/{a['id']}").status_code, 404)
        d = self.client.delete(f"/investigations/{inv}/social-searches/{started['collection']['id']}").json()
        self.assertEqual(d["analyses"], 2)
        self.assertEqual(self.client.get(f"/investigations/{inv}/reaction-analyses/{a['id']}").status_code, 404)
        self.assertEqual(self.client.get(f"/investigations/{inv}/social-searches/{started['collection']['id']}").status_code, 404)

    def test_models_unavailable_is_explicit_and_still_reconciles(self):
        inv = self.inv("F07 no models")                                   # PLATFORM_LLM=off, PLATFORM_SENTIMENT=off
        started = self.collect(inv)
        a = self.wait(f"/investigations/{inv}/reaction-analyses/{started['analysis']['id']}")
        self.assertEqual((a["state"], a["outcome"]), ("succeeded", "models_unavailable"))
        c = a["aggregates"]["counts"]
        self.assertEqual((c["sentiment"]["unavailable"], c["stance"]["unavailable"]), (c["analysed"], c["analysed"]))
        self.assertTrue(a["aggregates"]["reconciled"])
        self.assertEqual(a["aggregates"]["stance"]["effective"]["n"], 0)

    def test_missing_key_gives_collection_unavailable(self):
        social.set_connector(social.TwitterApiIo(key="", client=httpx.Client(transport=httpx.MockTransport(FakeX()))))
        inv = self.inv("F07 no key")
        started = self.collect(inv)
        a = self.wait(f"/investigations/{inv}/reaction-analyses/{started['analysis']['id']}")
        self.assertEqual(a["outcome"], "collection_unavailable")

    # ------------------------------------------------------------ rules
    def test_stance_interpretation_rules(self):
        base = {"about_target": True, "conditional": False, "sarcasm": False, "question": False, "reasons": ["سبب الموافقة"], "evidence": ""}
        f = reactions.interpret_stance
        self.assertEqual(f(base | {"stance": "cannot_tell", "confidence": 0.9}, "نص", True)["abstain"], "missing_context")
        self.assertEqual(f(base | {"stance": "cannot_tell", "confidence": 0.9, "sarcasm": True}, "نص", False)["abstain"], "sarcasm_unclear")
        self.assertEqual(f(base | {"stance": "support", "confidence": 0.3}, "نص", False)["stance"], "uncertain")
        self.assertEqual(f(base | {"stance": "oppose", "confidence": 0.9, "about_target": False}, "نص", False)["stance"], "off_target")
        cond = f(base | {"stance": "support", "confidence": 0.8, "conditional": True, "evidence": "لو زادوا المرتبات"}, "موافق لو زادوا المرتبات", False)
        self.assertEqual((cond["stance"], cond["flags"]["conditional"], cond["evidence"], cond["reasons"]), ("support", True, "لو زادوا المرتبات", []))   # not a quote
        self.assertEqual(f(base | {"stance": "no_clear_position", "confidence": 0.9}, "نص", False)["reasons"], [])
        # Reasons are exact quotes: a paraphrase copied from a prompt example (seen on real-shaped data) is dropped and flagged.
        g = f(base | {"stance": "oppose", "confidence": 0.9, "reasons": ["يصلح عجز الموازنة", "زودوا البنزين كمان"]},
              "برافو يا حكومة زودوا البنزين كمان عشان نمشي ونوفر", False)
        self.assertEqual((g["reasons"], g["flags"]["reasonNotGrounded"]), (["زودوا البنزين كمان"], True))
        self.assertEqual(f(base | {"stance": "weird", "confidence": 0.9}, "نص", False)["stance"], "uncertain")

    def test_query_plan_keeps_topic_words(self):
        # Regression (real run): "الحكومة المصرية … البترولية" outranked "البنزين" and the AND-query of four words was too narrow.
        qs = {q["kind"]: q["q"].split(" lang:")[0].split() for q in social.plan_queries("قرار الحكومة المصرية رفع أسعار البنزين والسولار", ["ar"])}
        self.assertIn("البنزين", qs["precise"])
        self.assertIn("السولار", qs["precise"])                         # "و" detached: matches more posts
        self.assertFalse({"الحكومة", "المصرية", "قرار"} & set(qs["precise"] + qs["broad"]))
        self.assertLessEqual(len(qs["precise"]), 3)
        dated = social.plan_queries("الحكومة رفعت أسعار البنزين بنسبة 25٪ في ديسمبر 2026", ["ar"])
        self.assertTrue(all("البنزين" in q["q"] for q in dated))           # a query of numbers alone is off-topic
        self.assertEqual([q["kind"] for q in social.plan_queries("fuel", ["en"])], ["broad"])

    def test_sentiment_labels(self):
        self.assertEqual(reactions.sentiment_label({"negative": 0.4, "neutral": 0.2, "positive": 0.4})[0], "mixed")
        self.assertEqual(reactions.sentiment_label({"negative": 0.25, "neutral": 0.45, "positive": 0.3})[0], "uncertain")
        self.assertEqual(reactions.sentiment_label({"negative": 0.05, "neutral": 0.15, "positive": 0.8})[0], "positive")

    def test_reason_themes_are_validated(self):
        items = [{"post": "a", "phrase": "يصلح الموازنة", "evidence": "", "stance": "support"},
                 {"post": "b", "phrase": "fixes the budget", "evidence": "", "stance": "support"},
                 {"post": "c", "phrase": "يرهق الأسر", "evidence": "", "stance": "oppose"},
                 {"post": "d", "phrase": "الأجور ثابتة", "evidence": "", "stance": "oppose"}]
        self.models_on()
        llm.generate_structured = lambda *a, **k: ({"themes": [
            {"label": "الموازنة", "members": [0, 1, 2]},          # mixes stances: must be split
            {"label": "تكرار", "members": [0, 7, -1]},             # already used / out of range: ignored
        ]}, {})
        g = reactions.theme_reasons(items, "ar")
        got = sorted((x["label"], tuple(x["posts"])) for x in g)
        self.assertEqual(got, [("الأجور ثابتة", ("d",)), ("الموازنة", ("a", "b")), ("يرهق الأسر", ("c",))])
        llm.generate_structured = lambda *a, **k: (_ for _ in ()).throw(llm.LLMError("down"))
        self.assertIsNone(reactions.theme_reasons(items, "ar"))   # caller falls back to embedding groups

    def test_reasons_group_without_embeddings_by_identical_phrase(self):
        g = reactions.group_reasons([{"post": "a", "phrase": "الأسعار مرتفعة", "evidence": ""}, {"post": "b", "phrase": "الأسعار مرتفعة", "evidence": ""},
                                     {"post": "c", "phrase": "دعم الميزانية", "evidence": ""}])
        self.assertEqual([(x["id"], x["posts"]) for x in g], [("R1", ["a", "b"]), ("R2", ["c"])])


if __name__ == "__main__":
    unittest.main()
