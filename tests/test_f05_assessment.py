"""F05 completion: pause/resume against the right claim revision, restart recovery, reviewer preservation across
reruns and concurrent decisions, copied reporting without embeddings, answerability vs support, deleted evidence
versions, statement checks, meaning-preserving language variants, and the schema migration.

    python -I -m unittest discover -s tests -v        (from the Project folder)"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
_TMP = Path(tempfile.mkdtemp(prefix="platform-test-f05b-"))
os.environ.setdefault("PLATFORM_DB", str(_TMP / "test.sqlite"))
os.environ.setdefault("PLATFORM_UPLOADS", str(_TMP / "uploads"))
os.environ.setdefault("PLATFORM_VECTORS", str(_TMP / "vectors"))
os.environ.setdefault("PLATFORM_LLM", "off")
os.environ.setdefault("PLATFORM_SENTIMENT", "off")
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from apps.api.main import app  # noqa: E402
from core import assessment, llm, services, store  # noqa: E402

services.ENGINE.add_passages = lambda *a, **k: None
assessment.embed_texts = lambda texts: None

CLAIM = "وزارة البترول ترفع أسعار البنزين بنسبة 25٪ في ديسمبر 2026"
SUPPORT_A = "أعلنت وزارة البترول رفع أسعار البنزين بنسبة 25٪ اعتباراً من ديسمبر 2026."
SUPPORT_B = "قالت الحكومة إن وزارة البترول رفعت أسعار البنزين بنسبة 25٪ في ديسمبر 2026."
CONTRA = "وزارة البترول رفعت أسعار البنزين بنسبة 10٪ فقط في ديسمبر 2026 بحسب الجريدة الرسمية."


class F05Completion(unittest.TestCase):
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
        job = self.client.post(f"/investigations/{inv}/documents", json={"kind": "text", "text": text, "title": title}).json()
        end = time.time() + 20
        while time.time() < end:
            j = {x["id"]: x for x in self.client.get(f"/investigations/{inv}/jobs").json()}[job["id"]]
            if j["state"] not in ("queued", "running"):
                return j["documentId"]
            time.sleep(0.05)
        self.fail("intake did not finish")

    def wait(self, inv, run_id, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            r = self.client.get(f"/investigations/{inv}/assessment-runs/{run_id}").json()
            if r["state"] not in ("queued", "running"):
                return r
            time.sleep(0.05)
        self.fail("run did not finish")

    def claim(self, inv, text=CLAIM):
        return self.client.post(f"/investigations/{inv}/claims", json={"text": text}).json()

    def start(self, inv, c, **body):
        r = self.client.post(f"/investigations/{inv}/claims/{c['id']}/assessment-runs", json={"revision": c["revision"]} | body)
        self.assertEqual(r.status_code, 202, r.text)
        return self.wait(inv, r.json()["id"])

    def decide(self, inv, run_id, eid, decision):
        return self.client.put(f"/investigations/{inv}/assessment-runs/{run_id}/evidence/{quote(eid, safe='')}", json={"decision": decision})

    # ------------------------------------------------------------ pause / resume
    def test_pause_after_questions_and_resume_with_edits(self):
        inv = self.inv("F05 pause")
        self.doc(inv, SUPPORT_A, "بيان")
        c = self.claim(inv)
        run = self.start(inv, c, reviewQuestions=True)
        self.assertEqual((run["state"], run["messageKey"]), ("paused", "assess.msg.paused"))
        self.assertEqual(run["questions"][0], {"text": CLAIM, "aspect": "direct"})
        self.assertEqual(run["evidence"], [])                                     # nothing retrieved before the user agrees
        url = f"/investigations/{inv}/assessment-runs/{run['id']}/resume"
        self.assertEqual(self.client.post(url, json={"revision": 2}).status_code, 409)   # wrong revision
        edited = [CLAIM, "ما نسبة زيادة البنزين في ديسمبر 2026؟"]
        r = self.client.post(url, json={"revision": 1, "questions": edited})
        self.assertEqual(r.status_code, 202, r.text)
        done = self.wait(inv, run["id"])
        self.assertEqual(done["state"], "succeeded")
        self.assertEqual([q["text"] for q in done["questions"]], edited)
        self.assertTrue(done["questionMethod"].endswith("+edited"))
        again = self.client.post(url, json={"revision": 1})
        self.assertEqual((again.status_code, again.json()["code"]), (409, "run_not_paused"))

    def test_resume_refused_after_the_claim_changed(self):
        inv = self.inv("F05 pause stale")
        c = self.claim(inv)
        run = self.start(inv, c, reviewQuestions=True)
        self.client.patch(f"/investigations/{inv}/claims/{c['id']}", json={"revision": 1, "text": CLAIM.replace("25", "30")})
        r = self.client.post(f"/investigations/{inv}/assessment-runs/{run['id']}/resume", json={"revision": 1})
        self.assertEqual((r.status_code, r.json()["code"]), (409, "revision_conflict"))
        self.assertEqual(self.client.get(f"/investigations/{inv}/assessment-runs/{run['id']}").json()["state"], "paused")
        cancelled = self.client.post(f"/investigations/{inv}/assessment-runs/{run['id']}/cancel").json()
        self.assertEqual(cancelled["state"], "cancelled")                        # a paused run can be abandoned

    # ------------------------------------------------------------ restart
    def test_restart_marks_interrupted_runs_and_keeps_paused_ones(self):
        inv = self.inv("F05 restart")
        c = self.claim(inv)
        paused = self.start(inv, c, reviewQuestions=True)
        conn = store.connect()
        t = store.now()
        conn.execute("INSERT INTO assessment_runs(id, investigation_id, claim_id, claim_revision, input_hash, state, method, prompt_version,"
                     " questions_json, created_at, updated_at) VALUES ('asr-crashed', ?, ?, 1, 'h', 'running', 'heuristic', 'f05-v1', '[]', ?, ?)",
                     (inv, c["id"], t, t))
        conn.commit()
        self.assertGreaterEqual(assessment.recover_interrupted(conn), 1)
        crashed = self.client.get(f"/investigations/{inv}/assessment-runs/asr-crashed").json()
        self.assertEqual((crashed["state"], crashed["outcome"], crashed["messageKey"]), ("failed", "error", "assess.msg.interrupted"))
        self.assertEqual(self.client.get(f"/investigations/{inv}/assessment-runs/{paused['id']}").json()["state"], "paused")

    # ------------------------------------------------------------ reviewer preservation
    def test_rerun_keeps_decisions_and_concurrent_decisions_do_not_overwrite(self):
        inv = self.inv("F05 preserve")
        self.doc(inv, SUPPORT_A, "بيان الوزارة")
        self.doc(inv, SUPPORT_B, "تقرير صحفي")
        contra = self.doc(inv, CONTRA, "الجريدة الرسمية")
        c = self.claim(inv)
        run = self.start(inv, c)
        eid = next(e["id"] for e in run["evidence"] if e["versionId"] == contra)
        after = self.decide(inv, run["id"], eid, "rejected").json()
        self.assertEqual(after["label"], "supported")
        self.assertEqual([(x["evidence"], x["decision"], x["source"]) for x in after["decisionLog"]], [(eid, "rejected", "user")])

        rerun = self.start(inv, c)                                                # same claim revision → decisions carry over
        self.assertEqual(rerun["decisions"].get(eid), "rejected")
        self.assertEqual(rerun["inherited"].get(eid), run["id"])
        self.assertEqual(rerun["label"], "supported")
        self.assertTrue(rerun["decisionLog"][0]["source"].startswith("inherited:"))
        changed = self.decide(inv, rerun["id"], eid, None).json()
        self.assertNotIn(eid, changed["inherited"])
        self.assertEqual(changed["label"], "conflicting")
        self.assertEqual(self.client.get(f"/investigations/{inv}/assessment-runs/{run['id']}").json()["decisions"][eid], "rejected")  # old run intact

        # Two reviewers decide different items at the same moment: both decisions survive.
        others = [e["id"] for e in rerun["evidence"] if e["id"] != eid][:2]
        errors = []

        def worker(evid, dec):
            try:
                assessment.set_decision(store.connect(), inv, rerun["id"], evid, dec)
            except Exception as ex:          # noqa: BLE001 — surfaced by the assertion below
                errors.append(ex)
        threads = [threading.Thread(target=worker, args=(x, "accepted")) for x in others]
        [th.start() for th in threads]
        [th.join() for th in threads]
        self.assertEqual(errors, [])
        final = self.client.get(f"/investigations/{inv}/assessment-runs/{rerun['id']}").json()
        self.assertEqual({k: v for k, v in final["decisions"].items() if k in others}, {x: "accepted" for x in others})

        # A reviewer name is recorded with the conclusion.
        con = self.client.post(f"/investigations/{inv}/claims/{c['id']}/conclusions",
                               json={"revision": 1, "runId": rerun["id"], "label": "supported", "rationale": "Two ministry sources.", "reviewer": "Mona"}).json()
        self.assertEqual(con["reviewer"], "Mona")

    # ------------------------------------------------------------ evidence quality
    def test_copied_reporting_counts_once_without_embeddings(self):
        inv = self.inv("F05 copies")
        a = self.doc(inv, SUPPORT_A, "وكالة")
        b = self.doc(inv, SUPPORT_A.replace(".", " نقلاً عن الوكالة."), "موقع ينقل")
        run = self.start(inv, self.claim(inv))
        ev = {e["versionId"]: e for e in run["evidence"]}
        self.assertIn(a, ev); self.assertIn(b, ev)
        self.assertTrue(ev[a].get("dupGroup") and ev[a]["dupGroup"] == ev[b].get("dupGroup"))
        self.assertIn("copied_reporting", run["sufficiency"]["gaps"])
        self.assertEqual(run["config"]["copyDetection"], "word_jaccard")
        keys = [g["key"] for g in run["sufficiency"]["groups"]]
        self.assertEqual(keys.count(ev[a]["dupGroup"]), 1)                      # one group, not two independent sources

    def test_deleted_evidence_version_makes_the_run_stale(self):
        inv = self.inv("F05 deleted")
        v = self.doc(inv, SUPPORT_A, "بيان")
        run = self.start(inv, self.claim(inv))
        self.assertIn(v, {e["versionId"] for e in run["evidence"]})
        self.assertFalse(run["stale"])
        conn = store.connect()
        conn.execute("DELETE FROM passages WHERE version_id = ?", (v,))
        conn.execute("DELETE FROM documents WHERE id = ?", (v,))
        conn.commit()
        again = self.client.get(f"/investigations/{inv}/assessment-runs/{run['id']}").json()
        self.assertTrue(again["stale"])
        self.assertEqual(again["missingVersions"], [v])

    def test_answerability_is_separate_from_support_and_outdated_evidence(self):
        slots = assessment.extract_slots(CLAIM)
        qs = [{"text": CLAIM}, {"text": "ما نسبة الزيادة؟"}, {"text": "ماذا قال المصدر الرسمي؟"}]
        ev = [{"id": "e1", "versionId": "v1", "relation": "supports", "url": "https://a.example/1", "questions": [0], "publishedAt": "2026-12-02"},
              {"id": "e2", "versionId": "v2", "relation": "not_established", "url": "https://b.example/2", "questions": [1], "publishedAt": "2025-01-10"}]
        report, label = assessment.sufficiency(slots, qs, ev, {}, None, True)
        self.assertEqual([q["status"] for q in report["questions"]], ["answered", "addressed", "unanswered"])
        self.assertEqual(report["questions"][1]["addressedBy"], ["e2"])
        self.assertEqual(report["outdated"], ["e2"])                              # published before the claimed month
        self.assertIn("evidence_predates_claim", report["gaps"])
        self.assertEqual(label, "insufficient")                                  # one supporting group is not enough

    def test_statement_citing_only_unsettled_evidence_is_flagged(self):
        ev = [{"id": "p1", "ref": "E1", "text": "الوزارة ستعلن الأسعار لاحقاً", "relation": "not_established", "modelRelation": None},
              {"id": "p2", "ref": "E2", "text": "رفعت الوزارة البنزين 25٪", "relation": "supports", "modelRelation": None}]
        out, dropped = assessment.validate_statements([{"text": "الأسعار سترتفع 25٪", "citations": ["E1"]},
                                                       {"text": "رفعت الوزارة البنزين 25٪", "citations": ["[E2]"]},
                                                       {"text": "بلا مصدر", "citations": ["E9"]}], ev)
        self.assertEqual(dropped, 1)
        self.assertEqual([(s["citesOnlyUnsettled"], s["numbersNotInSource"]) for s in out], [(True, ["25"]), (False, [])])

    def test_language_variants_keep_numbers(self):
        saved = llm.generate_structured
        try:
            llm.generate_structured = lambda *a, **k: ({"translations": ["Did the ministry raise petrol prices by 25% in December 2026?",
                                                                         "What did the official source say?"]}, {"latencyMs": 3})
            qs = [{"text": CLAIM, "aspect": "direct"}, {"text": "ماذا قال المصدر الرسمي عن البنزين في 2026؟", "aspect": "source"}]
            out, usage = assessment.language_variants(qs, True)
            self.assertEqual(out[0]["variants"], [{"language": "en", "text": "Did the ministry raise petrol prices by 25% in December 2026?"}])
            self.assertNotIn("variants", out[1])                                  # "2026" lost in translation → dropped
            self.assertEqual((usage["translated"], usage["dropped"]), (1, 1))
            llm.generate_structured = lambda *a, **k: (_ for _ in ()).throw(llm.LLMError("down"))
            out, usage = assessment.language_variants([{"text": CLAIM, "aspect": "direct"}], True)
            self.assertNotIn("variants", out[0])
            self.assertEqual(usage["error"], "translation_failed")
        finally:
            llm.generate_structured = saved
        self.assertEqual(assessment.language_variants([{"text": CLAIM}], False)[1], {"translated": 0, "dropped": 0})

    def test_interpretation_is_batched_and_a_failed_batch_is_reported(self):
        # Regression (eval/run_assessment_eval.py): one call for 16 passages was truncated in 4 of 7 runs.
        ev = [{"id": f"p{i}", "ref": f"E{i}", "outlet": "o", "publishedAt": None, "text": f"passage {i}", "relation": "not_established",
               "sentence": {"text": f"passage {i}"}, "modelRelation": None, "sourceRole": None} for i in range(1, 15)]
        calls = []

        def fake(system, user, schema, max_tokens=0):
            calls.append((system[:20], max_tokens))
            if "statements" in schema["properties"]:
                return {"statements": [{"text": "s", "citations": ["E1"]}]}, {"latencyMs": 1}
            refs = [ln.split("]")[0][1:] for ln in user.split("\n\n")[1:]]
            if "E7" in refs:
                raise llm.LLMError("truncated")
            return {"items": [{"id": r, "relation": "supports", "quote": "q", "reason": "r"} for r in refs]}, {"latencyMs": 1, "outputTokens": 10}
        saved = llm.generate_structured
        try:
            llm.generate_structured = fake
            out, usage = assessment.model_interpretation("claim", ev)
            self.assertEqual((usage["calls"], usage["failedBatches"]), (2, 1))       # 14 passages → 3 batches, E7-E12 failed
            self.assertEqual(sorted(int(i["id"][1:]) for i in out["items"]), [1, 2, 3, 4, 5, 6, 13, 14])
            self.assertTrue(all(m <= 1400 for _, m in calls))
            self.assertEqual(assessment.model_statements("claim", ev, usage), [{"text": "s", "citations": ["E1"]}])
            self.assertEqual(usage["calls"], 3)
            llm.generate_structured = lambda *a, **k: (_ for _ in ()).throw(llm.LLMError("down"))
            with self.assertRaises(llm.LLMError):
                assessment.model_interpretation("claim", ev)                       # every batch failed → caller falls back
        finally:
            llm.generate_structured = saved

    # ------------------------------------------------------------ migration
    def test_old_database_is_migrated_without_losing_runs(self):
        path = _TMP / "old.sqlite"
        conn = store.connect(path)
        conn.executescript("""
        INSERT INTO investigations(id, title, created_at, updated_at) VALUES ('inv-old', 'old', '2026-01-01', '2026-01-01');
        CREATE TABLE assessment_runs (
          id TEXT PRIMARY KEY, investigation_id TEXT NOT NULL, claim_id TEXT NOT NULL, claim_revision INTEGER NOT NULL,
          input_hash TEXT NOT NULL, state TEXT NOT NULL CHECK (state IN ('queued','running','succeeded','failed','cancelled')),
          progress INTEGER NOT NULL DEFAULT 0, outcome TEXT, message_key TEXT, method TEXT NOT NULL, model TEXT,
          prompt_version TEXT NOT NULL, questions_json TEXT NOT NULL, evidence_json TEXT NOT NULL DEFAULT '[]',
          sufficiency_json TEXT NOT NULL DEFAULT '{}', label TEXT, explanation_json TEXT NOT NULL DEFAULT '[]',
          decisions_json TEXT NOT NULL DEFAULT '{}', prior_json TEXT, social_run_id TEXT, config_json TEXT NOT NULL DEFAULT '{}',
          usage_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        INSERT INTO assessment_runs(id, investigation_id, claim_id, claim_revision, input_hash, state, method, prompt_version, questions_json,
          label, decisions_json, created_at, updated_at)
          VALUES ('asr-old', 'inv-old', 'clm-x', 1, 'h', 'succeeded', 'heuristic', 'f05-v1', '[]', 'supported', '{"p":"rejected"}', 't', 't');
        """)
        assessment.ensure_schema(conn)
        row = conn.execute("SELECT * FROM assessment_runs WHERE id = 'asr-old'").fetchone()
        self.assertEqual((row["label"], json.loads(row["decisions_json"]), row["decision_log_json"]), ("supported", {"p": "rejected"}, "[]"))
        conn.execute("UPDATE assessment_runs SET state = 'paused' WHERE id = 'asr-old'")   # the new state is now allowed
        conn.commit()
        self.assertIn("'paused'", conn.execute("SELECT sql FROM sqlite_master WHERE name = 'assessment_runs'").fetchone()["sql"])
        self.assertIsNone(conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'assessment_runs_old'").fetchone())
        conn.close()
        sqlite3.connect(path).close()


if __name__ == "__main__":
    unittest.main()
