"""FastAPI app for the investigation workspace (F01 search, F02 intake, F03 summaries/claims, F04 previous checks,
F05 evidence-assisted assessment, F06 same-event comparison, social connectors + F07 reaction collection).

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

from core import envfile  # noqa: E402

envfile.load()  # Project/.env (git-ignored) before modules read their settings

from core import assessment, claims, comparison, intake, llm, reactions, services, social, store  # noqa: E402
from core.retrieval import encoder  # noqa: E402


@asynccontextmanager
async def lifespan(_: FastAPI):
    conn = store.db()
    if not conn.execute("SELECT 1 FROM investigations LIMIT 1").fetchone():
        services.create_investigation(conn, "Demo investigation")
    services.ENGINE.refresh(conn)
    # Runs that were queued/running when the API stopped can never finish: mark them interrupted (paused F05 runs stay).
    for module in (assessment, comparison, social, reactions):
        module.recover_interrupted(conn)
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
@app.exception_handler(comparison.NotFound)
@app.exception_handler(social.NotFound)
@app.exception_handler(reactions.NotFound)
async def _not_found(_, __):
    return JSONResponse({"code": "not_found"}, status_code=404)


@app.exception_handler(services.Conflict)
@app.exception_handler(claims.Conflict)
@app.exception_handler(reactions.Conflict)
async def _conflict(_, exc):
    code = str(exc) if str(exc) in ("run_not_paused", "run_not_finished") else "revision_conflict"
    return JSONResponse({"code": code}, status_code=409)


@app.exception_handler(claims.Invalid)
@app.exception_handler(comparison.Invalid)
@app.exception_handler(reactions.Invalid)
async def _invalid_claim(_, exc):
    return JSONResponse({"code": str(exc)}, status_code=422)


@app.exception_handler(social.SocialError)
async def _social(_, exc):
    return JSONResponse({"code": exc.code, "retryable": exc.retryable}, status_code=422 if exc.code.startswith("invalid") else 503)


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


class AssessmentBody(BaseModel):
    revision: int
    questions: list[str] | None = Field(default=None, max_length=4)
    socialRunId: str | None = None
    reviewQuestions: bool = False          # pause after question generation so the user can edit them


class ResumeBody(BaseModel):
    revision: int
    questions: list[str] | None = Field(default=None, max_length=4)


class DecisionBody(BaseModel):
    decision: Literal["accepted", "rejected"] | None = None


class ConclusionBody(BaseModel):
    revision: int
    runId: str | None = None
    label: Literal["supported", "refuted", "conflicting", "insufficient", "unresolved"]
    rationale: str = Field(min_length=1, max_length=4000)
    reviewer: str = Field(default="local-user", min_length=1, max_length=80)   # sign-in (stage 02) will replace this


class ComparisonBody(BaseModel):
    event: str = Field(min_length=1, max_length=1000)
    versionIds: list[str] = Field(min_length=2, max_length=6)
    windowStart: str | None = None
    windowEnd: str | None = None
    eventDecisions: dict[str, Literal["include", "exclude"]] = Field(default_factory=dict)
    basedOn: str | None = None


class ComparisonNote(BaseModel):
    note: str = Field(default="", max_length=5000)
    reviewed: bool = False


class SocialQuery(BaseModel):
    q: str = Field(min_length=1, max_length=512)
    language: Literal["ar", "en"] | None = None
    kind: str = "user"


class SocialSearchBody(BaseModel):
    purpose: Literal["evidence", "coverage", "reactions"] = "evidence"
    targetText: str = Field(min_length=1, max_length=2000)
    targetRef: str | None = Field(default=None, max_length=100)
    queries: list[SocialQuery] | None = Field(default=None, max_length=6)
    languages: list[Literal["ar", "en"]] = ["ar", "en"]
    since: str | None = None
    until: str | None = None
    maxPosts: int = Field(default=40, ge=1, le=500)
    includeContext: bool = False


class QueryPlanBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    languages: list[Literal["ar", "en"]] = ["ar", "en"]
    since: str | None = None
    until: str | None = None
    purpose: Literal["evidence", "coverage", "reactions"] = "evidence"


class ImportPostBody(BaseModel):
    role: Literal["claim_source", "candidate_evidence", "reaction"] = "claim_source"


class ReactionTargetBody(BaseModel):
    decision: str = Field(min_length=1, max_length=1000)
    context: str = Field(default="", max_length=2000)
    entities: list[str] | None = Field(default=None, max_length=12)


class ReactionTargetRevision(ReactionTargetBody):
    revision: int = Field(ge=1)


class ReactionAnalysisBody(BaseModel):
    targetId: str
    collectionRunId: str


class ReactionReviewBody(BaseModel):
    field: Literal["sentiment", "stance"]
    label: str | None = None
    note: str = Field(default="", max_length=1000)


class ReactionCollectionBody(BaseModel):
    decision: str = Field(min_length=1, max_length=1000)
    context: str = Field(default="", max_length=2000)
    entities: list[str] | None = Field(default=None, max_length=12)
    targetId: str | None = None
    revision: int | None = None
    queries: list[SocialQuery] | None = Field(default=None, max_length=6)
    languages: list[Literal["ar", "en"]] = ["ar", "en"]
    since: str | None = None
    until: str | None = None
    maxPosts: int = Field(default=60, ge=1, le=500)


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


# ------------------------------------------------------------------ F05 evidence-assisted assessment
@app.post("/investigations/{inv_id}/claims/{claim_id}/assessment-runs", status_code=202)
def start_assessment(inv_id: str, claim_id: str, body: AssessmentBody):
    return assessment.start_run(store.db(), inv_id, claim_id, body.revision, body.questions, body.socialRunId, body.reviewQuestions)


@app.get("/investigations/{inv_id}/claims/{claim_id}/assessment-runs")
def list_assessments(inv_id: str, claim_id: str):
    return assessment.list_runs(store.db(), inv_id, claim_id)


@app.get("/investigations/{inv_id}/assessment-runs/{run_id}")
def get_assessment(inv_id: str, run_id: str):
    return assessment.get_run(store.db(), run_id, inv_id)


@app.post("/investigations/{inv_id}/assessment-runs/{run_id}/resume", status_code=202)
def resume_assessment(inv_id: str, run_id: str, body: ResumeBody):
    """Continue a run paused after question generation (409 if the claim changed since)."""
    return assessment.resume_run(store.db(), inv_id, run_id, body.revision, body.questions)


@app.post("/investigations/{inv_id}/assessment-runs/{run_id}/cancel")
def cancel_assessment(inv_id: str, run_id: str):
    return assessment.cancel_run(store.db(), run_id, inv_id)


@app.put("/investigations/{inv_id}/assessment-runs/{run_id}/evidence/{evidence_id:path}")
def decide_evidence(inv_id: str, run_id: str, evidence_id: str, body: DecisionBody):
    return assessment.set_decision(store.db(), inv_id, run_id, evidence_id, body.decision)


@app.post("/investigations/{inv_id}/claims/{claim_id}/conclusions", status_code=201)
def add_conclusion(inv_id: str, claim_id: str, body: ConclusionBody):
    return assessment.add_conclusion(store.db(), inv_id, claim_id, body.revision, body.runId, body.label, body.rationale, body.reviewer)


@app.get("/investigations/{inv_id}/claims/{claim_id}/conclusions")
def list_conclusions(inv_id: str, claim_id: str):
    return assessment.list_conclusions(store.db(), inv_id, claim_id)


# ------------------------------------------------------------------ F06 same-event coverage comparison
@app.post("/investigations/{inv_id}/comparisons", status_code=202)
def start_comparison(inv_id: str, body: ComparisonBody):
    return comparison.start(store.db(), inv_id, body.event, body.versionIds, body.windowStart, body.windowEnd,
                            body.eventDecisions, body.basedOn)


@app.get("/investigations/{inv_id}/comparisons")
def list_comparisons(inv_id: str):
    services.get_investigation_row(store.db(), inv_id)
    return comparison.list_runs(store.db(), inv_id)


@app.get("/investigations/{inv_id}/comparisons/{run_id}")
def get_comparison(inv_id: str, run_id: str):
    return comparison.get(store.db(), run_id, inv_id)


@app.patch("/investigations/{inv_id}/comparisons/{run_id}")
def note_comparison(inv_id: str, run_id: str, body: ComparisonNote):
    return comparison.save_note(store.db(), inv_id, run_id, body.note, body.reviewed)


@app.post("/investigations/{inv_id}/comparisons/{run_id}/cancel")
def cancel_comparison(inv_id: str, run_id: str):
    return comparison.cancel(store.db(), run_id, inv_id)


@app.get("/investigations/{inv_id}/document-candidates")
def document_candidates(inv_id: str):
    """Articles selectable for comparison: this investigation's documents (incl. imported posts)."""
    return services.list_documents(store.db(), inv_id)


# ------------------------------------------------------------------ social connectors (shared by F05/F06/F07)
@app.get("/social/connectors")
def social_connectors():
    conn = store.db()
    social.ensure_schema(conn)
    return {"connectors": social.statuses(), "spentTodayUsd": round(social.spent_today(conn), 5), "dailyCapUsd": social.DAILY_USD}


@app.post("/social/query-plan")
def social_query_plan(body: QueryPlanBody):
    return social.plan_queries(body.text, body.languages, body.since, body.until, exclude_replies=body.purpose != "reactions")


@app.post("/investigations/{inv_id}/social-searches", status_code=202)
def start_social_search(inv_id: str, body: SocialSearchBody):
    return social.start_run(store.db(), inv_id, purpose=body.purpose, target_text=body.targetText,
                            queries=[q.model_dump() for q in body.queries] if body.queries else None, languages=body.languages,
                            since=body.since, until=body.until, max_posts=body.maxPosts, include_context=body.includeContext,
                            target_ref=body.targetRef)


@app.get("/investigations/{inv_id}/social-searches")
def list_social_searches(inv_id: str, purpose: str | None = None):
    services.get_investigation_row(store.db(), inv_id)
    return social.list_runs(store.db(), inv_id, purpose)


@app.get("/investigations/{inv_id}/social-searches/{run_id}")
def get_social_search(inv_id: str, run_id: str):
    return social.get_run(store.db(), run_id, inv_id)


@app.post("/investigations/{inv_id}/social-searches/{run_id}/cancel")
def cancel_social_search(inv_id: str, run_id: str):
    return social.cancel_run(store.db(), run_id, inv_id)


@app.post("/investigations/{inv_id}/social-searches/{run_id}/posts/{post_id}/import", status_code=201)
def import_social_post(inv_id: str, run_id: str, post_id: str, body: ImportPostBody):
    return services.import_social_post(store.db(), inv_id, run_id, post_id, body.role)


# ------------------------------------------------------------------ F07 audience reactions
# Decision target (revisioned) -> reaction collection (social run, purpose "reactions", replies as context)
# -> analysis (XLM-R sentiment + target-conditioned LLM stance + grouped reasons) -> reviewer corrections.
@app.post("/investigations/{inv_id}/reaction-collections", status_code=202)
def start_reaction_collection(inv_id: str, body: ReactionCollectionBody):
    return reactions.start_collection(store.db(), inv_id, target_id=body.targetId, decision=body.decision, context=body.context,
                                      entities=body.entities, expected_revision=body.revision,
                                      queries=[q.model_dump() for q in body.queries] if body.queries else None, languages=body.languages,
                                      since=body.since, until=body.until, max_posts=body.maxPosts)


@app.get("/investigations/{inv_id}/reaction-collections")
def list_reaction_collections(inv_id: str):
    services.get_investigation_row(store.db(), inv_id)
    return social.list_runs(store.db(), inv_id, "reactions")


@app.delete("/investigations/{inv_id}/social-searches/{run_id}")
def delete_social_search(inv_id: str, run_id: str):
    return reactions.delete_collection(store.db(), inv_id, run_id)


@app.get("/investigations/{inv_id}/reaction-targets")
def list_reaction_targets(inv_id: str):
    services.get_investigation_row(store.db(), inv_id)
    return reactions.list_targets(store.db(), inv_id)


@app.post("/investigations/{inv_id}/reaction-targets", status_code=201)
def create_reaction_target(inv_id: str, body: ReactionTargetBody):
    return reactions.create_target(store.db(), inv_id, body.decision, body.context, body.entities)


@app.put("/investigations/{inv_id}/reaction-targets/{target_id}")
def revise_reaction_target(inv_id: str, target_id: str, body: ReactionTargetRevision):
    return reactions.revise_target(store.db(), inv_id, target_id, body.revision, body.decision, body.context, body.entities)


@app.get("/investigations/{inv_id}/reaction-analyses")
def list_reaction_analyses(inv_id: str):
    services.get_investigation_row(store.db(), inv_id)
    return reactions.list_analyses(store.db(), inv_id)


@app.post("/investigations/{inv_id}/reaction-analyses", status_code=202)
def start_reaction_analysis(inv_id: str, body: ReactionAnalysisBody):
    """Re-analyse an existing collection (new target revision, new model) without collecting or paying again."""
    return reactions.start_analysis(store.db(), inv_id, body.targetId, body.collectionRunId)


@app.get("/investigations/{inv_id}/reaction-analyses/{analysis_id}")
def get_reaction_analysis(inv_id: str, analysis_id: str):
    return reactions.get_analysis(store.db(), inv_id, analysis_id)


@app.post("/investigations/{inv_id}/reaction-analyses/{analysis_id}/cancel")
def cancel_reaction_analysis(inv_id: str, analysis_id: str):
    return reactions.cancel_analysis(store.db(), inv_id, analysis_id)


@app.put("/investigations/{inv_id}/reaction-analyses/{analysis_id}/posts/{post_id:path}/review")
def review_reaction(inv_id: str, analysis_id: str, post_id: str, body: ReactionReviewBody):
    return reactions.review(store.db(), inv_id, analysis_id, post_id, body.field, body.label, body.note)


@app.get("/reactions/models")
def reaction_models():
    return {"sentiment": reactions.sentiment_status(), "stance": llm.status() | {"promptVersion": reactions.PROMPT_VERSION}}
