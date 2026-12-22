"""Async job orchestrator with pause/resume, SSE fan-out, and extension ingest."""

from __future__ import annotations

import asyncio
import traceback
from typing import Any

from engine import store
from engine.checklist import apply_checklist_patch, attach_checklist, build_checklist, snapshot_result
from engine.pipeline import bootstrap_job, finalize_job, ingest_section, run_fallback_pipeline

_waiters: dict[str, asyncio.Future] = {}
_tasks: dict[str, asyncio.Task] = {}
_subscribers: dict[str, list[asyncio.Queue]] = {}
_ext_waiters: dict[str, asyncio.Future] = {}


class JobContext:
    def __init__(self, job_id: str, payload: dict):
        self.job_id = job_id
        self.payload = payload
        self.result: dict[str, Any] = {
            "warnings": [],
            "scores": {},
            "partial": True,
        }

    def emit(self, kind: str, **payload):
        store.add_event(self.job_id, kind, payload)
        for q in _subscribers.get(self.job_id, []):
            try:
                q.put_nowait({"kind": kind, **payload})
            except asyncio.QueueFull:
                pass

    def progress(self, step: str, message: str, **extra):
        store.update_job(self.job_id, status="running", step=step)
        self.emit("progress", step=step, message=message, **extra)

    def warn(self, message: str):
        self.result.setdefault("warnings", []).append(message)
        self.emit("warning", message=message)

    def partial(self, **fields):
        self.result.update(fields)
        store.update_job(self.job_id, result=self.result)
        self.emit("partial", fields=list(fields.keys()))


def subscribe(job_id: str) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=200)
    _subscribers.setdefault(job_id, []).append(q)
    return q


def unsubscribe(job_id: str, q: asyncio.Queue):
    subs = _subscribers.get(job_id, [])
    if q in subs:
        subs.remove(q)


def emit_job(job_id: str, kind: str, **payload):
    store.add_event(job_id, kind, payload)
    for q in _subscribers.get(job_id, []):
        try:
            q.put_nowait({"kind": kind, **payload})
        except asyncio.QueueFull:
            pass


def resolve(job_id: str, answer: dict) -> bool:
    fut = _waiters.get(job_id) or _ext_waiters.get(job_id)
    if not fut or fut.done():
        return False
    fut.set_result(answer)
    return True


async def start_extension_job(payload: dict) -> dict:
    store.init()
    job_id = store.create_job(payload)
    store.update_job(job_id, status="running", step="bootstrap")
    emit_job(job_id, "started", message="Audit started")
    try:
        boot = await bootstrap_job(payload)
        result = boot["result"]
        checklist = boot["checklist"]
        store.update_job(job_id, status="collecting", step="extension", result=result)
        emit_job(
            job_id,
            "collection_plan",
            plan=boot["collection_plan"],
            checklist=checklist,
        )
        emit_job(job_id, "progress", step="discovery", message="Waiting for browser extension…")
        return {
            "id": job_id,
            "status": "collecting",
            "collection_plan": boot["collection_plan"],
            "checklist": checklist,
        }
    except Exception as exc:
        store.update_job(job_id, status="failed", error=str(exc), step="failed")
        emit_job(job_id, "failed", message=str(exc))
        raise


async def start_fallback_job(payload: dict, serp_key: str | None = None) -> str:
    store.init()
    job_id = store.create_job(payload)
    task = asyncio.create_task(_run_fallback(job_id, payload, serp_key))
    _tasks[job_id] = task

    def _done(t: asyncio.Task):
        _tasks.pop(job_id, None)

    task.add_done_callback(_done)
    return job_id


async def _run_fallback(job_id: str, payload: dict, serp_key: str | None):
    store.update_job(job_id, status="running", step="start")
    emit_job(job_id, "started", message="Fallback audit started")

    def emit(kind, **kw):
        emit_job(job_id, kind, **kw)

    try:
        result = await run_fallback_pipeline(job_id, payload, emit=emit, serp_key=serp_key)
        store.update_job(job_id, status="completed", result=result, step="done")
        emit_job(job_id, "completed", message="Audit complete", checklist=result.get("checklist"))
    except asyncio.CancelledError:
        store.update_job(job_id, status="cancelled", step="cancelled")
        emit_job(job_id, "cancelled", message="Cancelled")
        raise
    except Exception as exc:
        store.update_job(
            job_id,
            status="failed",
            error=str(exc),
            step="failed",
        )
        emit_job(job_id, "failed", message=str(exc), trace=traceback.format_exc()[-2000:])


async def handle_ingest(job_id: str, section: str, data: dict, source: str = "extension") -> dict:
    job = store.get_job(job_id)
    if not job:
        raise KeyError("Job not found")
    if job["status"] in ("completed", "failed", "cancelled"):
        raise ValueError("Job is already finished")
    payload = job["input"]
    result = job.get("result") or {}
    merged = await ingest_section(result, payload, section, data, source)
    result = merged["result"]
    overrides = (result.get("checklist") or {}).get("overrides") or {}
    checklist = attach_checklist(result, overrides)
    store.update_job(job_id, status="collecting", step=section, result=result)
    emit_job(
        job_id,
        "partial",
        section=section,
        fields=[section],
        checklist=checklist,
    )
    emit_job(job_id, "progress", step=section, message=f"Received {section.replace('_', ' ')}")
    return {"ok": True, "next_tasks": merged["next_tasks"], "checklist": checklist, "result_keys": list(result.keys())}


async def handle_fail(job_id: str, message: str) -> dict:
    job = store.get_job(job_id)
    if not job:
        raise KeyError("Job not found")
    if job["status"] in ("completed", "failed", "cancelled"):
        return {"ok": True, "status": job["status"]}
    store.update_job(job_id, status="failed", error=message, step="failed")
    emit_job(job_id, "failed", message=message)
    return {"ok": True, "status": "failed"}


async def handle_progress(job_id: str, step: str, message: str, **extra) -> dict:
    job = store.get_job(job_id)
    if not job:
        raise KeyError("Job not found")
    store.update_job(job_id, status="collecting", step=step or job.get("step"))
    emit_job(job_id, "progress", step=step, message=message, **extra)
    return {"ok": True}


async def handle_prompt(job_id: str, prompt: dict) -> dict:
    job = store.get_job(job_id)
    if not job:
        raise KeyError("Job not found")
    store.update_job(job_id, status="awaiting_user", prompt=prompt)
    emit_job(job_id, "awaiting_user", **prompt)
    loop = asyncio.get_running_loop()
    fut: asyncio.Future = loop.create_future()
    _ext_waiters[job_id] = fut
    try:
        answer = await asyncio.wait_for(fut, timeout=1800)
    except asyncio.TimeoutError:
        answer = {"action": "skip"}
    finally:
        _ext_waiters.pop(job_id, None)
        store.update_job(job_id, clear_prompt=True, status="collecting")
        emit_job(job_id, "resumed", reason=prompt.get("reason"))
    return answer if isinstance(answer, dict) else {"action": "continue"}


async def handle_finalize(job_id: str, serp_key: str | None = None) -> dict:
    job = store.get_job(job_id)
    if not job:
        raise KeyError("Job not found")
    store.update_job(job_id, status="running", step="finalize")
    emit_job(job_id, "progress", step="finalize", message="Scoring & building report…")
    try:
        result = await finalize_job(job_id, job.get("result") or {}, job["input"], serp_key=serp_key)
        store.update_job(job_id, status="completed", result=result, step="done")
        emit_job(job_id, "completed", message="Audit complete", checklist=result.get("checklist"))
        return result
    except Exception as exc:
        store.update_job(job_id, status="failed", error=str(exc), step="failed")
        emit_job(job_id, "failed", message=str(exc), trace=traceback.format_exc()[-2000:])
        raise


async def handle_from_bundle(bundle: dict, serp_key: str | None = None) -> dict:
    payload = {
        "name": bundle.get("name") or "Unknown business",
        "area": bundle.get("area") or "",
        "category": bundle.get("category") or "",
        "website": bundle.get("website") or "",
        "country": bundle.get("country") or "np",
        "instagram": bundle.get("instagram") or "",
        "facebook": bundle.get("facebook") or "",
        "tiktok": bundle.get("tiktok") or "",
        "grid_size": int(bundle.get("grid_size") or 5),
        "grid_radius_km": float(bundle.get("grid_radius_km") or 5),
        "collection_mode": "extension",
    }
    created = await start_extension_job(payload)
    job_id = created["id"]
    mapping = (
        ("maps_discovery", bundle.get("maps_discovery")),
        ("gbp", bundle.get("gbp")),
        ("social", bundle.get("social")),
        ("website_rendered", bundle.get("website_rendered")),
        ("city_rankings", bundle.get("city_rankings")),
        ("geo_grid", bundle.get("geo_grid")),
    )
    for section, data in mapping:
        if data:
            await handle_ingest(job_id, section, data, source="manual")
    result = await handle_finalize(job_id, serp_key=serp_key)
    return {"id": job_id, "status": "completed", "report_url": f"/?job={job_id}", "result": result}


def patch_checklist(job_id: str, items: list[dict]) -> dict:
    job = store.get_job(job_id)
    if not job:
        raise KeyError("Job not found")
    result = job.get("result") or {}
    snapshot = snapshot_result(result)
    checklist = result.get("checklist") or build_checklist(snapshot, {})
    updated = apply_checklist_patch({**checklist, "_result": snapshot}, items)
    result["checklist"] = updated
    store.update_job(job_id, result=result)
    emit_job(job_id, "checklist", checklist=updated)
    return updated


# Back-compat alias used by older imports
def start_job(payload: dict) -> str:
    """Deprecated sync-style starter; schedules fallback or extension bootstrap."""
    store.init()
    job_id = store.create_job(payload)
    mode = payload.get("collection_mode") or "extension"
    if mode == "fallback":
        task = asyncio.create_task(_run_fallback(job_id, payload, None))
        _tasks[job_id] = task
        task.add_done_callback(lambda t: _tasks.pop(job_id, None))
        return job_id

    async def _boot():
        try:
            boot = await bootstrap_job(payload)
            result = boot["result"]
            store.update_job(job_id, status="collecting", step="extension", result=result)
            emit_job(job_id, "started", message="Audit started")
            emit_job(job_id, "collection_plan", plan=boot["collection_plan"], checklist=boot["checklist"])
            emit_job(job_id, "progress", step="discovery", message="Waiting for browser extension…")
        except Exception as exc:
            store.update_job(job_id, status="failed", error=str(exc), step="failed")
            emit_job(job_id, "failed", message=str(exc))

    task = asyncio.create_task(_boot())
    _tasks[job_id] = task
    task.add_done_callback(lambda t: _tasks.pop(job_id, None))
    return job_id
