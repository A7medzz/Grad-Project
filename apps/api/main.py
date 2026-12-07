"""FastAPI app for the investigation workspace (F01 search, F02 intake, F03 summaries/claims, F04 previous checks).

Run from the Project folder:
    python -m uvicorn apps.api.main:app --port 8000
Data: data/db/platform.sqlite (build with scripts/load_datasets.py).

Not yet implemented here (later stages): sign-in/sessions, CSRF, rate limits, SSE progress.
All investigations currently belong to the single local user."""
from __future__ import annotations

import os
import sys
import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import claims, intake, llm, services, store  # noqa: E402
from core.retrieval import encoder  # noqa: E402


@asynccontextmanager
async def lifespan(_: FastAPI):
    conn = store.db()
    if not conn.execute("SELECT 1 FROM investigations LIMIT 1").fetchone():
        services.create_investigation(conn, "Demo investigation")
    services.ENGINE.refresh(conn)
    # Warm the embedding model in the background so the first search is fast.
    threading.Thread(target=encoder, daemon=True).start()
    yield


app = FastAPI(title="Investigation Platform API", version="0.1.0", lifespan=lifespan)
# Origins allowed to call the API from a browser. Add others (e.g. http://192.168.1.20:5173 for LAN use)
# with PLATFORM_CORS_ORIGINS="http://a:5173,http://b:5173".
CORS_ORIGINS = [o.strip() for o in os.environ.get("PLATFORM_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(services.NotFound)
@app.exception_handler(claims.NotFound)
async def _not_found(_, __):
    return JSONResponse({"code": "not_found"}, status_code=404)


@app.exception_handler(services.Conflict)
@app.exception_handler(claims.Conflict)
async def _conflict(_, __):
    return JSONResponse({"code": "revision_conflict"}, status_code=409)


@app.exception_handler(claims.Invalid)
async def _invalid_claim(_, exc):
    return JSONResponse({"code": str(exc)}, status_code=422)


@app.exception_handler(RequestValidationError)
async def _invalid(_, exc):
    return JSONResponse({"code": "invalid_request", "errors": exc.errors()[:5]}, status_code=422)


# ------------------------------------------------------------------ models
class CreateInvestigation(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class PatchInvestigation(BaseModel):
    revision: int
    title: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=20_000)


class TextInput(BaseModel):
    kind: Literal["text"]
    text: str = Field(max_length=intake.MAX_TEXT_CHARS)
    title: str | None = Field(default=None, max_length=200)


class UrlInput(BaseModel):
    kind: Literal["url"]
    url: str = Field(max_length=2048)


class Filters(BaseModel):
    languages: list[Literal["ar", "en"]] = ["ar", "en"]
    includeUnknownDates: bool = True
    scope: Literal["investigation", "all"] = "all"


class SearchBody(BaseModel):
    investigationId: str
    query: str = Field(max_length=2000)
    filters: Filters = Filters()


class Slots(BaseModel):
    date: str | None = None
    quantity: str | None = None
    quantities: list[str] | None = None
    entity: str | None = None
    negation: bool = False
    modality: Literal["asserted", "hedged", "reported"] = "asserted"


class SlotOverrides(BaseModel):
    """Only the slots the user changed; everything else is detected on the server."""
    date: str | None = None
    quantity: str | None = None
    entity: str | None = None
    negation: bool | None = None
    modality: Literal["asserted", "hedged", "reported"] | None = None


class FactCheckBody(BaseModel):
    claim: str = Field(min_length=1, max_length=2000)
    slots: Slots | None = None          # legacy: full slot set from the client preview
    overrides: SlotOverrides | None = None


class SlotsBody(BaseModel):
    text: str = Field(max_length=2000)


class ClaimCreate(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    slots: SlotOverrides | None = None
    note: str = Field(default="", max_length=2000)


class ClaimPatch(BaseModel):
    revision: int
    text: str | None = Field(default=None, max_length=2000)
    slots: SlotOverrides | None = None
    status: Literal["proposed", "selected", "rejected"] | None = None
    kind: Literal["factual", "opinion", "unverifiable"] | None = None
    note: str | None = Field(default=None, max_length=2000)


class RevisionBody(BaseModel):
    revision: int


class ToggleBody(BaseModel):
    passageId: str


# ------------------------------------------------------------------ routes
@app.get("/health")
def health():
    return {"status": "ok", **services.stats(store.db())}


@app.get("/stats")
def stats():
    return services.stats(store.db())


@app.get("/investigations")
def list_investigations():
    return services.list_investigations(store.db())


@app.post("/investigations", status_code=201)
def create_investigation(body: CreateInvestigation):
    return services.create_investigation(store.db(), body.title)


@app.get("/investigations/{inv_id}")
def get_investigation(inv_id: str):
    conn = store.db()
    return services.investigation_json(services.get_investigation_row(conn, inv_id), services.count_docs(conn, inv_id))


@app.patch("/investigations/{inv_id}")
def patch_investigation(inv_id: str, body: PatchInvestigation):
    return services.update_investigation(store.db(), inv_id, body.model_dump(exclude_none=True))


@app.delete("/investigations/{inv_id}", status_code=204)
def delete_investigation(inv_id: str):
    services.delete_investigation(store.db(), inv_id)


@app.post("/investigations/{inv_id}/documents", status_code=202)
async def submit_document(inv_id: str, request: Request):
    conn = store.db()
    services.get_investigation_row(conn, inv_id)
    if request.headers.get("content-type", "").startswith("multipart/form-data"):
        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            return JSONResponse({"code": "invalid_request"}, status_code=422)
        name = Path(upload.filename or "upload.pdf").name[:200]
        data = await upload.read(intake.MAX_PDF_BYTES + 1)
        await form.close()
        if len(data) > intake.MAX_PDF_BYTES:  # nothing is stored; the job records the rejection
            return services.submit(conn, inv_id, "pdf", {"fileName": name, "fileKey": None, "rejected": "jobs.msg.tooLarge"})
        key = f"{inv_id}/{uuid.uuid4().hex}.pdf"  # generated storage name, never the user's
        path = store.UPLOADS / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return services.submit(conn, inv_id, "pdf", {"fileName": name, "fileKey": key})
    body = await request.json()
    kind = body.get("kind") if isinstance(body, dict) else None
    if kind == "text":
        t = TextInput.model_validate(body)
        return services.submit(conn, inv_id, "text", {"text": t.text, "title": t.title})
    if kind == "url":
        u = UrlInput.model_validate(body)
        return services.submit(conn, inv_id, "url", {"url": u.url.strip()})
    return JSONResponse({"code": "invalid_request"}, status_code=422)


@app.get("/investigations/{inv_id}/jobs")
def list_jobs(inv_id: str):
    return services.list_jobs(store.db(), inv_id)


@app.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    return services.cancel_job(store.db(), job_id)


@app.post("/jobs/{job_id}/retry")
def retry_job(job_id: str):
    return services.retry_job(store.db(), job_id)


@app.get("/investigations/{inv_id}/documents")
def list_documents(inv_id: str):
    return services.list_documents(store.db(), inv_id)


@app.get("/document-versions/{version_id}/passages")
def list_passages(version_id: str, investigationId: str | None = None):
    return services.list_passages(store.db(), version_id, investigationId)


@app.get("/document-versions/{version_id}/file")
def original_file(version_id: str, investigationId: str | None = None):
    r = services.get_document_row(store.db(), version_id, investigationId)
    if not r["file_key"]:
        raise services.NotFound(version_id)
    path = (store.UPLOADS / r["file_key"]).resolve()
    if store.UPLOADS.resolve() not in path.parents or not path.exists():
        raise services.NotFound(version_id)
    return FileResponse(path, media_type="application/pdf", headers={"Content-Disposition": "inline", "X-Content-Type-Options": "nosniff"})


@app.post("/search")
def search(body: SearchBody):
    return services.search_passages(store.db(), body.investigationId, body.query, body.filters.model_dump())


@app.get("/investigations/{inv_id}/evidence")
def list_evidence(inv_id: str):
    return services.list_attached(store.db(), inv_id)


@app.post("/investigations/{inv_id}/evidence/toggle")
def toggle_evidence(inv_id: str, body: ToggleBody):
    return services.toggle_attached(store.db(), inv_id, body.passageId)


@app.post("/fact-checks/search")
def search_fact_checks(body: FactCheckBody):
    slots = body.overrides.model_dump(exclude_unset=True) if body.overrides else body.slots.model_dump() if body.slots else None
    return services.search_fact_checks(store.db(), body.claim, slots)


@app.post("/slots")
def detect_slots(body: SlotsBody):
    """Context slots exactly as the server detects them (gazetteer, scaled numbers, modality)."""
    from core.nlp import extract_slots
    return extract_slots(body.text)


# ------------------------------------------------------------------ F03 summaries and claims
@app.get("/generator")
def generator_status():
    return llm.status()


@app.post("/investigations/{inv_id}/documents/{version_id}/summary-runs", status_code=202)
def start_summary_run(inv_id: str, version_id: str):
    return claims.start_run(store.db(), inv_id, version_id)


@app.get("/investigations/{inv_id}/summary-runs")
def list_summary_runs(inv_id: str, versionId: str | None = None):
    return claims.list_runs(store.db(), inv_id, versionId)


@app.get("/investigations/{inv_id}/summary-runs/{run_id}")
def get_summary_run(inv_id: str, run_id: str):
    return claims.get_run(store.db(), run_id, inv_id)


@app.post("/investigations/{inv_id}/summary-runs/{run_id}/cancel")
def cancel_summary_run(inv_id: str, run_id: str):
    return claims.cancel_run(store.db(), run_id, inv_id)


@app.get("/investigations/{inv_id}/claims")
def list_claims(inv_id: str):
    return claims.list_claims(store.db(), inv_id)


@app.post("/investigations/{inv_id}/claims", status_code=201)
def create_claim(inv_id: str, body: ClaimCreate):
    return claims.create_claim(store.db(), inv_id, body.text, body.slots.model_dump(exclude_unset=True) if body.slots else None, body.note)


@app.get("/investigations/{inv_id}/claims/{claim_id}")
def get_claim(inv_id: str, claim_id: str):
    return claims.get_claim(store.db(), claim_id, inv_id)


@app.patch("/investigations/{inv_id}/claims/{claim_id}")
def patch_claim(inv_id: str, claim_id: str, body: ClaimPatch):
    patch = body.model_dump(exclude_unset=True)
    if body.slots is not None:
        patch["slots"] = body.slots.model_dump(exclude_unset=True)
    return claims.update_claim(store.db(), claim_id, inv_id, patch)


@app.get("/investigations/{inv_id}/claims/{claim_id}/revisions")
def claim_revisions(inv_id: str, claim_id: str):
    return claims.list_revisions(store.db(), claim_id, inv_id)


@app.post("/investigations/{inv_id}/claims/{claim_id}/prior-check-runs", status_code=201)
def run_prior_checks(inv_id: str, claim_id: str, body: RevisionBody):
    return claims.run_prior_checks(store.db(), claim_id, inv_id, body.revision, services.search_fact_checks)


@app.get("/investigations/{inv_id}/claims/{claim_id}/prior-check-runs")
def list_prior_check_runs(inv_id: str, claim_id: str):
    return claims.list_prior_check_runs(store.db(), claim_id, inv_id)
