import asyncio
import os
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import directory
from audit import Prospect, build
from website import PLATFORMS, clean_url, domain_in, host

ROOT = Path(__file__).parent
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
slots = asyncio.Semaphore(3)


@app.middleware("http")
async def security(request: Request, call_next):
    if request.method == "POST" and (
        request.headers.get("x-fieldnote") != "audit"
        or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
    ):
        return JSONResponse({"detail": "Only same-origin requests are accepted."}, 403)
    response = await call_next(request)
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'",
        }
    )
    return response


@app.get("/")
def index():
    return FileResponse(ROOT / "static/index.html")


@app.get("/checklist")
def checklist():
    return FileResponse(ROOT / "CHECKLIST.md", media_type="text/plain")


@app.get("/config")
def config():
    return {
        "connected": bool(os.getenv("SERPAPI_KEY")),
        "directory": directory.status(),
    }


@app.post("/audit")
async def audit(p: Prospect, x_search_key: str = Header("", max_length=200)):
    # A domain in the primary search box always takes the free direct path.
    direct = not p.website and ("://" in p.name or ("." in p.name and " " not in p.name))
    if direct:
        p.website = p.name
        p.manual = True
        p.local = False
    if p.website:
        p.website = clean_url(
            p.website if "://" in p.website else "https://" + p.website
        )
        if not p.website or domain_in(p.website, PLATFORMS):
            raise HTTPException(
                422, "Enter a public business website or a business name."
            )
        if direct:
            p.name = host(p.website)
    if slots.locked():
        raise HTTPException(429, "Other checks are running. Try again shortly.")
    async with slots:
        try:
            return await asyncio.wait_for(
                build(p, x_search_key.strip() or os.getenv("SERPAPI_KEY")), timeout=80
            )
        except TimeoutError:
            raise HTTPException(504, "Search took too long. Try the guided audit.")
