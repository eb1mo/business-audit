import asyncio
import json
import os
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

import directory
from engine import store
from engine.auth import check_extension_token, get_extension_token
from engine.checklist import checklist_to_markdown
from engine.jobs import (
    handle_fail,
    handle_finalize,
    handle_from_bundle,
    handle_ingest,
    handle_progress,
    handle_prompt,
    patch_checklist,
    resolve as resolve_job,
    start_extension_job,
    start_fallback_job,
    subscribe,
    unsubscribe,
)
from engine.schemas import (
    ChecklistPatchPayload,
    FailPayload,
    IngestPayload,
    JobInput,
    ManualBundlePayload,
    ProgressPayload,
    PromptPayload,
    ResolveBody,
)
from engine.serpapi_fallback import serpapi_available
from website import PLATFORMS, clean_url, domain_in

ROOT = Path(__file__).parent
DATA = Path(os.getenv("FIELDNOTE_DATA") or ROOT / "data")
SHOTS = DATA / "screenshots"
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.on_event("startup")
def _startup():
    store.init()
    SHOTS.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)
    get_extension_token()


@app.middleware("http")
async def security(request: Request, call_next):
    path = request.url.path
    origin = request.headers.get("origin", "")
    is_ext = path.startswith("/api/ext/")
    is_mutating = request.method in ("POST", "PATCH", "PUT", "DELETE")

    if is_ext:
        # CORS preflight for chrome-extension://
        if request.method == "OPTIONS":
            response = JSONResponse({})
            if origin.startswith("chrome-extension://"):
                response.headers["Access-Control-Allow-Origin"] = origin
                response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
                response.headers["Access-Control-Allow-Headers"] = (
                    "Authorization, Content-Type, X-Fieldnote, X-Search-Key"
                )
                response.headers["Access-Control-Max-Age"] = "86400"
            return response
        if is_mutating or path.endswith("/resolution") or path.endswith("/pair-info"):
            # pair-info is same-origin only (handled in route); other ext routes need bearer
            if not path.endswith("/pair-info"):
                if not check_extension_token(request.headers.get("authorization")):
                    return JSONResponse({"detail": "Invalid or missing extension token."}, 401)
    elif is_mutating:
        if (
            request.headers.get("x-fieldnote") != "audit"
            or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
        ):
            return JSONResponse({"detail": "Only same-origin requests are accepted."}, 403)

    response = await call_next(request)
    if is_ext and origin.startswith("chrome-extension://"):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Content-Security-Policy": (
                "default-src 'self'; object-src 'none'; base-uri 'none'; "
                "frame-ancestors 'self'; "
                "img-src 'self' data: blob: https://*.tile.openstreetmap.org; "
                "style-src 'self' 'unsafe-inline'; "
                "script-src 'self'; "
                "connect-src 'self'"
            ),
        }
    )
    return response


@app.get("/")
def index():
    return FileResponse(ROOT / "static/index.html")


@app.get("/config")
async def config():
    return {
        "serpapi": serpapi_available(),
        "pagespeed": bool(os.getenv("PAGESPEED_API_KEY")),
        "directory": directory.status(),
        "extension": True,
        "version": 3,
    }


@app.get("/api/ext/pair-info")
async def pair_info(request: Request):
    # Website Setup, Fieldnote content script, and the extension UI can fetch pairing info.
    origin = request.headers.get("origin", "")
    sec_fetch = request.headers.get("sec-fetch-site", "same-origin")
    if sec_fetch not in ("same-origin", "none") and not origin.startswith("chrome-extension://"):
        raise HTTPException(403, "Pairing info is only available to Fieldnote or the extension.")
    base = str(request.base_url).rstrip("/")
    return {"serverUrl": base, "token": get_extension_token()}


class _CreateJobBody(JobInput):
    pass


@app.post("/jobs")
async def create_job(body: JobInput, x_search_key: str = Header("", max_length=200)):
    payload = body.model_dump()
    if payload.get("website"):
        payload["website"] = clean_url(
            payload["website"]
            if "://" in payload["website"]
            else "https://" + payload["website"]
        )
        if not payload["website"] or domain_in(payload["website"], PLATFORMS):
            raise HTTPException(422, "Enter a public business website or leave blank.")
    if payload["grid_size"] % 2 == 0:
        payload["grid_size"] += 1

    if payload.get("collection_mode") == "fallback":
        job_id = await start_fallback_job(payload, serp_key=x_search_key.strip() or None)
        return {"id": job_id, "status": "queued", "collection_mode": "fallback"}

    created = await start_extension_job(payload)
    return created


@app.get("/jobs")
def list_jobs():
    return store.list_jobs()


@app.get("/jobs/{job_id}")
def get_job(job_id: str):
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@app.post("/jobs/{job_id}/resolve")
async def job_resolve(job_id: str, body: ResolveBody):
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    if job["status"] != "awaiting_user":
        raise HTTPException(409, "Job is not waiting for input")
    ok = resolve_job(job_id, body.model_dump())
    if not ok:
        raise HTTPException(409, "Nothing to resolve")
    return {"ok": True}


@app.patch("/jobs/{job_id}/checklist")
async def job_checklist_patch(job_id: str, body: ChecklistPatchPayload):
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    try:
        updated = patch_checklist(job_id, [i.model_dump() for i in body.items])
    except KeyError:
        raise HTTPException(404, "Job not found")
    return updated


@app.get("/jobs/{job_id}/checklist.md")
def job_checklist_md(job_id: str):
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    checklist = (job.get("result") or {}).get("checklist") or {}
    return PlainTextResponse(checklist_to_markdown(checklist), media_type="text/markdown")


@app.get("/jobs/{job_id}/events")
async def job_events(job_id: str, request: Request):
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")

    async def stream():
        last = 0
        for ev in store.events_after(job_id, 0):
            last = ev["id"]
            yield f"data: {json.dumps({'id': ev['id'], 'kind': ev['kind'], **ev['payload']})}\n\n"
        q = subscribe(job_id)
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    item = await asyncio.wait_for(q.get(), timeout=15)
                    yield f"data: {json.dumps(item)}\n\n"
                    if item.get("kind") in ("completed", "failed", "cancelled"):
                        break
                except asyncio.TimeoutError:
                    for ev in store.events_after(job_id, last):
                        last = ev["id"]
                        yield f"data: {json.dumps({'id': ev['id'], 'kind': ev['kind'], **ev['payload']})}\n\n"
                    current = store.get_job(job_id)
                    if current and current["status"] in ("completed", "failed", "cancelled"):
                        yield f"data: {json.dumps({'kind': current['status']})}\n\n"
                        break
                    yield ": ping\n\n"
        finally:
            unsubscribe(job_id, q)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/screenshots/{job_id}/{name}")
def screenshot(job_id: str, name: str):
    if not name.endswith((".png", ".jpg")) or "/" in name or "\\" in name or ".." in name:
        raise HTTPException(404)
    path = (SHOTS / job_id / name).resolve()
    if not str(path).startswith(str(SHOTS.resolve())) or not path.is_file():
        raise HTTPException(404)
    media = "image/png" if name.endswith(".png") else "image/jpeg"
    return FileResponse(path, media_type=media)


# --- Extension API ---


@app.post("/api/ext/jobs/{job_id}/ingest")
async def ext_ingest(job_id: str, body: IngestPayload):
    try:
        return await handle_ingest(job_id, body.section, body.data, body.source)
    except KeyError:
        raise HTTPException(404, "Job not found")
    except ValueError as exc:
        raise HTTPException(409, str(exc))


@app.post("/api/ext/jobs/{job_id}/progress")
async def ext_progress(job_id: str, body: ProgressPayload):
    try:
        return await handle_progress(
            job_id,
            body.step,
            body.message,
            current=body.current,
            total=body.total,
        )
    except KeyError:
        raise HTTPException(404, "Job not found")


@app.post("/api/ext/jobs/{job_id}/prompt")
async def ext_prompt(job_id: str, body: PromptPayload):
    try:
        answer = await handle_prompt(
            job_id,
            {
                "type": body.type,
                "reason": body.reason,
                "message": body.message,
                "candidates": body.candidates,
            },
        )
        return answer
    except KeyError:
        raise HTTPException(404, "Job not found")


@app.post("/api/ext/jobs/{job_id}/fail")
async def ext_fail(job_id: str, body: FailPayload):
    try:
        return await handle_fail(job_id, body.message)
    except KeyError:
        raise HTTPException(404, "Job not found")


@app.post("/api/ext/jobs/{job_id}/finalize")
async def ext_finalize(job_id: str, x_search_key: str = Header("", max_length=200)):
    try:
        result = await handle_finalize(job_id, serp_key=x_search_key.strip() or None)
        return {"ok": True, "status": "completed", "result": result}
    except KeyError:
        raise HTTPException(404, "Job not found")


@app.post("/api/ext/jobs/from-bundle")
async def ext_from_bundle(body: ManualBundlePayload, x_search_key: str = Header("", max_length=200)):
    out = await handle_from_bundle(body.model_dump(), serp_key=x_search_key.strip() or None)
    return {"id": out["id"], "status": out["status"], "report_url": out["report_url"]}
