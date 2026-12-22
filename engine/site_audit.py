"""Website quality audit: static HTML + extension render + PageSpeed + score."""

from __future__ import annotations

import asyncio
import base64
import os
import re
from pathlib import Path

import httpx

from engine.util import score_band
from website import clean_url, domain_in, host, inspect_site, PLATFORMS

DATA = Path(os.getenv("FIELDNOTE_DATA") or Path(__file__).resolve().parent.parent / "data")
SHOTS = DATA / "screenshots"
MAX_SHOT_BYTES = 4_000_000


async def audit_website_hybrid(
    job_id: str,
    url: str,
    rendered_from_ext: dict | None = None,
    phone: str | None = None,
) -> dict:
    url = clean_url(url if url and "://" in url else ("https://" + url if url else ""))
    if not url or domain_in(url, PLATFORMS):
        return {
            "url": url or "",
            "present": False,
            "score": {"value": 0, "band": "No website", "details": ["No dedicated website"]},
        }

    static = await asyncio.to_thread(inspect_site, url)
    rendered = await _materialize_rendered(job_id, rendered_from_ext or {})
    pagespeed = await _pagespeed(url)
    score = _score(static, rendered, pagespeed)
    return {
        "url": url,
        "present": True,
        "static": static,
        "rendered": rendered,
        "pagespeed": pagespeed,
        "score": score,
        "phone_match": _phone_match(phone, static.get("contacts") or []),
    }


async def _materialize_rendered(job_id: str, rendered: dict) -> dict:
    out = {
        "desktop": dict(rendered.get("desktop") or {}),
        "mobile": dict(rendered.get("mobile") or {}),
        "console_errors": int(rendered.get("console_errors") or 0),
        "http_errors": int(rendered.get("http_errors") or 0),
        "screenshots": dict(rendered.get("screenshots") or {}),
        "sample_http_errors": list(rendered.get("sample_http_errors") or [])[:5],
    }
    shots_dir = SHOTS / job_id
    for label, key in (("desktop", "screenshot_desktop_b64"), ("mobile", "screenshot_mobile_b64")):
        raw = rendered.get(key) or ""
        if not raw:
            continue
        path = _save_screenshot(shots_dir, label, raw)
        if path:
            out["screenshots"][label] = f"/screenshots/{job_id}/{label}.png"
    return out


def _save_screenshot(shots_dir: Path, label: str, raw: str) -> Path | None:
    try:
        if "," in raw and raw.strip().startswith("data:"):
            raw = raw.split(",", 1)[1]
        data = base64.b64decode(raw, validate=False)
        if not data or len(data) > MAX_SHOT_BYTES:
            return None
        if not (data.startswith(b"\x89PNG") or data.startswith(b"\xff\xd8")):
            return None
        shots_dir.mkdir(parents=True, exist_ok=True)
        path = shots_dir / f"{label}.png"
        path.write_bytes(data)
        return path
    except Exception:
        return None


async def _pagespeed(url: str) -> dict:
    """Free PageSpeed Insights API (no key required for limited use)."""
    key = os.getenv("PAGESPEED_API_KEY", "")
    result = {}
    async with httpx.AsyncClient(timeout=60) as client:
        for strategy in ("mobile", "desktop"):
            params = {
                "url": url,
                "strategy": strategy,
                "category": ["performance", "accessibility", "best-practices", "seo"],
            }
            if key:
                params["key"] = key
            try:
                r = await client.get(
                    "https://www.googleapis.com/pagespeedonline/v5/runPagespeed",
                    params=params,
                )
                if r.status_code != 200:
                    result[strategy] = {"error": f"HTTP {r.status_code}"}
                    continue
                data = r.json()
                cats = (data.get("lighthouseResult") or {}).get("categories") or {}
                audits = (data.get("lighthouseResult") or {}).get("audits") or {}

                def score_of(name):
                    s = (cats.get(name) or {}).get("score")
                    return int(round(s * 100)) if isinstance(s, (int, float)) else None

                def metric(aid):
                    a = audits.get(aid) or {}
                    return a.get("displayValue") or a.get("numericValue")

                result[strategy] = {
                    "performance": score_of("performance"),
                    "accessibility": score_of("accessibility"),
                    "best_practices": score_of("best-practices"),
                    "seo": score_of("seo"),
                    "lcp": metric("largest-contentful-paint"),
                    "cls": metric("cumulative-layout-shift"),
                    "inp": metric("interaction-to-next-paint") or metric("total-blocking-time"),
                }
            except Exception as exc:
                result[strategy] = {"error": str(exc)}
    return result


def _phone_match(listed: str | None, contacts: list[str]) -> bool | None:
    def digits(v):
        return re.sub(r"\D", "", v or "")

    phones = [digits(p) for p in re.split(r"[,;]", listed or "") if digits(p)]
    numbers = [digits(c) for c in contacts if "@" not in c]
    comps = [
        a.endswith(b) or b.endswith(a)
        for a in phones
        for b in numbers
        if min(len(a), len(b)) >= 7
    ]
    return any(comps) if comps else None


def _score(static: dict, rendered: dict, pagespeed: dict) -> dict:
    if static.get("error") and not rendered.get("desktop"):
        return {"value": 10, "band": "Weak / Rebuild", "details": [static["error"]]}

    details = []
    tech = 0
    checks = static.get("checks") or {}
    if checks.get("Secure HTTPS"):
        tech += 8
    else:
        details.append("Not on HTTPS")
    if checks.get("Page title"):
        tech += 3
    if checks.get("Mobile viewport"):
        tech += 4
    if checks.get("Canonical link"):
        tech += 2
    if rendered.get("console_errors", 0) == 0:
        tech += 3
    tech = min(20, tech)

    speed = 0
    mobile_ps = (pagespeed.get("mobile") or {}).get("performance")
    if isinstance(mobile_ps, int):
        speed += int(mobile_ps * 0.2)
    else:
        speed += 8
    if rendered.get("mobile", {}).get("overflow") is False:
        speed += 5
    elif rendered.get("mobile", {}).get("overflow"):
        details.append("Mobile horizontal overflow")
    if checks.get("Mobile viewport"):
        speed += 5
    speed = min(30, speed)

    conv = 0
    signals = static.get("signals") or {}
    if checks.get("Contact or order action") or signals.get("Phone or email"):
        conv += 12
    else:
        details.append("No clear contact/order action")
    if signals.get("Address or directions"):
        conv += 4
    if signals.get("Opening hours"):
        conv += 3
    if signals.get("Menu, services or shop link"):
        conv += 3
    if rendered.get("desktop", {}).get("has_cta") or rendered.get("mobile", {}).get("has_cta"):
        conv += 3
    conv = min(25, conv)

    seo = 0
    if checks.get("Search description"):
        seo += 5
    if checks.get("Main heading"):
        seo += 5
    if checks.get("Social preview image"):
        seo += 3
    if signals.get("Business details in JSON-LD"):
        seo += 5
    if checks.get("Image alt attributes"):
        seo += 4
    elif checks.get("Image alt attributes") is False:
        details.append("Missing image alt attributes")
    ps_seo = (pagespeed.get("mobile") or {}).get("seo")
    if isinstance(ps_seo, int) and ps_seo >= 80:
        seo += 3
    seo = min(25, seo)

    total = tech + speed + conv + seo
    if static.get("sparse"):
        total = min(total, 55)
        details.append("Sparse page content")
    return {
        "value": total,
        "band": score_band(total),
        "breakdown": {
            "technical": tech,
            "mobile_speed": speed,
            "conversion": conv,
            "seo_trust": seo,
        },
        "details": details,
    }
