"""Backend behaviour tests (F02 intake, F01 search, F04 previous checks) on a temporary database.

    python -I -m unittest discover -s tests -v        (from the Project folder)

Vectors are deliberately absent here, so the keyword path and the "semantic index
unavailable → partial" behaviour are exercised. Semantic quality is measured separately
on the real database by eval/run_backend_eval.py."""
from __future__ import annotations

import importlib.util
import os
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="platform-test-"))
os.environ["PLATFORM_DB"] = str(TMP / "test.sqlite")
os.environ["PLATFORM_UPLOADS"] = str(TMP / "uploads")
os.environ["PLATFORM_VECTORS"] = str(TMP / "vectors")  # empty → keyword-only
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
import pymupdf  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from apps.api.main import app  # noqa: E402
from core import intake, services, store  # noqa: E402

spec = importlib.util.spec_from_file_location("load_datasets", ROOT / "scripts" / "load_datasets.py")
loader_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(loader_mod)

# Embeddings are not under test here; keep intake from loading the model.
services.ENGINE.add_passages = lambda *a, **k: None

AR_DOC = "أعلنت وزارة البترول رفع أسعار البنزين بنسبة 25٪ اعتباراً من ديسمبر 2026.\nوأوضح البيان أن القرار لا يشمل السولار المستخدم في النقل العام."
EN_DOC = "The petroleum ministry said gasoline prices will rise by 25 percent in December 2026.\nDiesel used for public transport is exempt."


def seed_public():
    conn = store.connect()
    L = loader_mod.Loader(conn)
    L.add_document(key="ar1", title="وزارة البترول ترفع أسعار البنزين", outlet="ar.example", role="candidate_evidence", language="ar",
                   url="https://ar.example/1", published_at="2026-11-30", text=AR_DOC, dataset="TestAR")
    L.add_document(key="en1", title="Gasoline prices rise", outlet="en.example", role="candidate_evidence", language="en",
                   url="https://en.example/1", published_at=None, text=EN_DOC, dataset="TestEN")
    L.add_fact_check(fid="fc:same", claim="وزارة البترول ترفع أسعار البنزين بنسبة 25٪ في ديسمبر 2026", claim_en=None, language="ar",
                     publisher="fact.example", published_at="2026-12-02", claim_date=None, verdict="صحيح", url="https://fact.example/1", dataset="Test")
    L.add_fact_check(fid="fc:old", claim="وزارة البترول ترفع أسعار البنزين بنسبة 15٪ في مارس 2024", claim_en=None, language="ar",
                     publisher="fact.example", published_at="2024-03-14", claim_date=None, verdict="مضلل", url="https://fact.example/2", dataset="Test")
    L.add_fact_check(fid="fc:other", claim="Electricity tariffs will double next year", claim_en=None, language="en",
                     publisher="desk.example", published_at="2025-06-01", claim_date=None, verdict="Misleading", url="https://desk.example/3", dataset="Test")
    conn.commit()


FONTS = Path("C:/Windows/Fonts")
CSS = "@font-face {font-family: ar; src: url(arial.ttf);} p {font-family: ar; font-size: 14px;}" if (FONTS / "arial.ttf").exists() else ""


def make_pdf(pages: list[str | None]) -> bytes:
    """Arabic is shaped by PyMuPDF/HarfBuzz into presentation forms, like real Arabic PDFs."""
    doc = pymupdf.open()
    archive = pymupdf.Archive(str(FONTS)) if CSS else None
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_htmlbox(pymupdf.Rect(50, 50, 550, 750), f'<p dir="auto">{text}</p>', css=CSS, archive=archive)
    data = doc.tobytes()
    doc.close()
    return data


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        seed_public()
        cls.client = TestClient(app).__enter__()
        cls.inv = cls.client.post("/investigations", json={"title": "Test investigation"}).json()
        cls.other = cls.client.post("/investigations", json={"title": "Someone else's"}).json()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def wait_job(self, job, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            jobs = {j["id"]: j for j in self.client.get(f"/investigations/{job['investigationId']}/jobs").json()}
            j = jobs[job["id"]]
            if j["state"] not in ("queued", "running"):
                return j
            time.sleep(0.1)
        self.fail("job did not finish")

    def submit(self, inv, **body):
        r = self.client.post(f"/investigations/{inv}/documents", json=body)
        self.assertEqual(r.status_code, 202, r.text)
        return self.wait_job(r.json())

    def submit_pdf(self, inv, data: bytes, name="file.pdf"):
        r = self.client.post(f"/investigations/{inv}/documents", files={"file": (name, data, "application/pdf")}, data={"kind": "pdf"})
        self.assertEqual(r.status_code, 202, r.text)
        return self.wait_job(r.json())

    # ------------------------------------------------------------ investigations
    def test_investigation_revision_conflict_and_404(self):
        inv = self.client.post("/investigations", json={"title": "Rev"}).json()
        ok = self.client.patch(f"/investigations/{inv['id']}", json={"title": "Rev 2", "revision": inv["revision"]})
        self.assertEqual(ok.status_code, 200)
        stale = self.client.patch(f"/investigations/{inv['id']}", json={"notes": "x", "revision": inv["revision"]})
        self.assertEqual((stale.status_code, stale.json()["code"]), (409, "revision_conflict"))
        self.assertEqual(self.client.get("/investigations/nope").status_code, 404)

    # ------------------------------------------------------------ F02 intake
    def test_text_intake_keeps_exact_offsets(self):
        job = self.submit(self.inv["id"], kind="text", text=AR_DOC, title="بيان")
        self.assertEqual((job["state"], job["outcome"]), ("succeeded", "ok"))
        docs = self.client.get(f"/investigations/{self.inv['id']}/documents").json()
        doc = next(d for d in docs if d["id"] == job["documentId"])
        self.assertEqual(doc["language"], "ar")
        ps = self.client.get(f"/document-versions/{doc['id']}/passages", params={"investigationId": self.inv["id"]}).json()
        self.assertEqual(len(ps), 2)
        for p in ps:
            self.assertEqual(doc["originalText"][p["charStart"]:p["charEnd"]], p["text"])
        dup = self.submit(self.inv["id"], kind="text", text=AR_DOC)
        self.assertEqual((dup["messageKey"], dup["documentId"]), ("jobs.msg.duplicate", doc["id"]))

    def test_private_documents_are_not_visible_to_other_investigations(self):
        job = self.submit(self.inv["id"], kind="text", text="Private note about a secret source 1234.")
        r = self.client.get(f"/document-versions/{job['documentId']}/passages", params={"investigationId": self.other["id"]})
        self.assertEqual(r.status_code, 404)
        res = self.client.post("/search", json={"investigationId": self.other["id"], "query": "secret source"}).json()
        self.assertFalse(any(x["document"]["id"] == job["documentId"] for x in res["results"]))
        mine = self.client.post("/search", json={"investigationId": self.inv["id"], "query": "secret source"}).json()
        self.assertTrue(any(x["document"]["id"] == job["documentId"] for x in mine["results"]))

    def test_url_guard_blocks_private_literal_and_dns(self):
        job = self.submit(self.inv["id"], kind="url", url="http://169.254.169.254/latest/meta-data")
        self.assertEqual((job["state"], job["outcome"], job["messageKey"]), ("failed", "rejected", "jobs.msg.blocked"))
        job = self.submit(self.inv["id"], kind="url", url="ftp://example.com/a")
        self.assertEqual(job["messageKey"], "jobs.msg.badUrl")
        real = socket.getaddrinfo
        socket.getaddrinfo = lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.1.2.3", 80))]
        try:
            with self.assertRaises(intake.IntakeError) as e:
                intake.safe_fetch("http://looks-public.example/")
            self.assertEqual(e.exception.message_key, "jobs.msg.blocked")
        finally:
            socket.getaddrinfo = real

    def test_redirect_to_private_address_is_rechecked(self):
        def handler(request: httpx.Request):
            return httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})
        real = socket.getaddrinfo
        socket.getaddrinfo = lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 80))]
        try:
            with self.assertRaises(intake.IntakeError) as e:
                intake.safe_fetch("http://public.example/", transport=httpx.MockTransport(handler))
            self.assertEqual(e.exception.message_key, "jobs.msg.blocked")
        finally:
            socket.getaddrinfo = real

    def test_url_extraction_with_trafilatura(self):
        html = ("<html><head><title>Fuel prices rise</title><meta property='og:site_name' content='Example News'></head><body>"
                "<nav>Home | World</nav><article><h1>Fuel prices rise</h1>" + "<p>The petroleum ministry said gasoline prices will rise by 25 percent in December 2026, while diesel is exempt.</p>" * 3 +
                "</article><footer>Copyright</footer></body></html>")
        real_fetch = intake.safe_fetch
        intake.safe_fetch = lambda url, transport=None: (url, html)
        try:
            ex = intake.from_url("https://news.example/fuel")
        finally:
            intake.safe_fetch = real_fetch
        self.assertEqual(ex.language, "en")
        self.assertIn("gasoline prices", ex.original_text)
        self.assertNotIn("Copyright", ex.original_text)

    def test_pdf_pages_partial_image_only_and_limits(self):
        data = make_pdf(["Page one: gasoline prices rise by 25 percent.", None, "أعلنت وزارة البترول رفع أسعار البنزين"])
        job = self.submit_pdf(self.inv["id"], data, "statement.pdf")
        self.assertEqual((job["state"], job["outcome"], job["messageKey"]), ("succeeded", "partial", "jobs.msg.partialPages"))
        ps = self.client.get(f"/document-versions/{job['documentId']}/passages", params={"investigationId": self.inv["id"]}).json()
        self.assertEqual(sorted({p["page"] for p in ps}), [1, 3])
        page3 = " ".join(p["text"] for p in ps if p["page"] == 3)
        self.assertIn("أعلنت وزارة البترول", page3)  # logical word order, ordinary letters
        hit = self.client.post("/search", json={"investigationId": self.inv["id"], "query": "البترول", "filters": {"scope": "investigation"}}).json()
        self.assertTrue(any(r["passage"]["page"] == 3 for r in hit["results"]))  # Arabic PDF text is searchable
        f = self.client.get(f"/document-versions/{job['documentId']}/file", params={"investigationId": self.inv["id"]})
        self.assertEqual((f.status_code, f.content[:5]), (200, b"%PDF-"))
        self.assertEqual(self.client.get(f"/document-versions/{job['documentId']}/file", params={"investigationId": self.other["id"]}).status_code, 404)

        self.assertEqual(self.submit_pdf(self.inv["id"], make_pdf([None, None]), "scan.pdf")["outcome"], "unsupported")
        self.assertEqual(self.submit_pdf(self.inv["id"], b"hello, not a pdf", "fake.pdf")["messageKey"], "jobs.msg.notPdf")
        self.assertEqual(self.submit_pdf(self.inv["id"], b"%PDF-1.7 broken", "broken.pdf")["messageKey"], "jobs.msg.malformedPdf")
        big = self.submit_pdf(self.inv["id"], b"%PDF-" + b"0" * (intake.MAX_PDF_BYTES + 10), "huge.pdf")
        self.assertEqual((big["state"], big["messageKey"]), ("failed", "jobs.msg.tooLarge"))

    def test_cancel_and_retry_rules(self):
        job = self.submit(self.inv["id"], kind="url", url="http://127.0.0.1/")
        self.assertEqual(self.client.post(f"/jobs/{job['id']}/retry").json()["state"], "failed")  # rejected is not retryable

    # ------------------------------------------------------------ F01 search
    def test_search_filters_and_partial_flag(self):
        inv = self.inv["id"]
        res = self.client.post("/search", json={"investigationId": inv, "query": "أسعار البنزين"}).json()
        self.assertTrue(res["partial"])  # no vectors in the test DB
        public = [x for x in res["results"] if x["document"]["investigationId"] is None]
        self.assertEqual(public[0]["document"]["dataset"], "TestAR")
        r = public[0]
        self.assertIsNotNone(r["signals"]["keywordRank"])
        en = self.client.post("/search", json={"investigationId": inv, "query": "gasoline prices", "filters": {"languages": ["en"]}}).json()
        self.assertTrue(en["results"]) ; self.assertTrue(all(x["document"]["language"] == "en" for x in en["results"]))
        dated = self.client.post("/search", json={"investigationId": inv, "query": "gasoline prices", "filters": {"includeUnknownDates": False}}).json()
        self.assertTrue(all(x["document"]["publishedAt"] for x in dated["results"]))
        scoped = self.client.post("/search", json={"investigationId": inv, "query": "gasoline prices", "filters": {"scope": "investigation"}}).json()
        self.assertTrue(all(x["document"]["investigationId"] == inv for x in scoped["results"]))
        weird = self.client.post("/search", json={"investigationId": inv, "query": 'NEAR("x" OR) * ^'}).json()  # FTS syntax is neutralised
        self.assertIn("results", weird)

    def test_evidence_toggle(self):
        res = self.client.post("/search", json={"investigationId": self.inv["id"], "query": "gasoline"}).json()
        pid = res["results"][0]["passage"]["id"]
        self.assertIn(pid, self.client.post(f"/investigations/{self.inv['id']}/evidence/toggle", json={"passageId": pid}).json())
        self.assertNotIn(pid, self.client.post(f"/investigations/{self.inv['id']}/evidence/toggle", json={"passageId": pid}).json())

    # ------------------------------------------------------------ F04 previous checks
    def test_fact_check_matching_and_context_slots(self):
        res = self.client.post("/fact-checks/search", json={"claim": "رفعت وزارة البترول أسعار البنزين بنسبة 25٪ في ديسمبر 2026"}).json()
        kinds = {m["factCheck"]["id"]: m["kind"] for m in res}
        self.assertEqual(kinds.get("fc:same"), "same_claim")
        self.assertEqual(kinds.get("fc:old"), "related_different")
        old = next(m for m in res if m["factCheck"]["id"] == "fc:old")
        self.assertEqual({c["slot"]: c["status"] for c in old["comparison"]}["date"], "differs")
        self.assertEqual(old["factCheck"]["verdictOriginal"], "مضلل")  # publisher wording kept
        self.assertNotIn("fc:other", kinds)
        none = self.client.post("/fact-checks/search", json={"claim": "Mars colony opens a public library"}).json()
        self.assertEqual(none, [])


if __name__ == "__main__":
    unittest.main()
