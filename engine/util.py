"""Shared helpers for the audit engine."""

from __future__ import annotations

import math
import re
import unicodedata
from urllib.parse import urlparse


def normal(text: str) -> str:
    return "".join(
        c
        for c in unicodedata.normalize("NFC", str(text).casefold())
        if c.isalnum() or unicodedata.category(c).startswith("M")
    )


def host(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower().removeprefix("www.").rstrip(".")
    except Exception:
        return ""


def parse_count(text: str | None) -> int | None:
    if not text:
        return None
    raw = str(text).strip().replace(",", "").replace(" ", "")
    m = re.search(r"([\d.]+)\s*([KMB])?", raw, re.I)
    if not m:
        digits = re.sub(r"\D", "", raw)
        return int(digits) if digits else None
    value = float(m.group(1))
    suffix = (m.group(2) or "").upper()
    mult = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}.get(suffix, 1)
    return int(value * mult)


def score_band(score: int | None) -> str:
    if score is None:
        return "Unknown"
    if score >= 75:
        return "Good enough"
    if score >= 50:
        return "Needs work"
    return "Weak / Rebuild"


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def grid_points(lat: float, lng: float, size: int, radius_km: float) -> list[dict]:
    """Return size×size lat/lng pins centered on the business."""
    size = max(1, min(9, int(size)))
    if size % 2 == 0:
        size += 1
    half = size // 2
    step_km = (radius_km / half) if half else 0
    points = []
    for row in range(-half, half + 1):
        for col in range(-half, half + 1):
            dlat = (row * step_km) / 111.0
            dlng = (col * step_km) / (111.0 * max(0.2, math.cos(math.radians(lat))))
            points.append(
                {
                    "row": row + half,
                    "col": col + half,
                    "lat": round(lat + dlat, 6),
                    "lng": round(lng + dlng, 6),
                    "offset_km": round(math.hypot(row * step_km, col * step_km), 3),
                }
            )
    return points


LINK_IN_BIO = (
    "linktr.ee",
    "beacons.ai",
    "bio.site",
    "carrd.co",
    "taplink.in",
    "campsite.bio",
    "lnk.bio",
    "linkin.bio",
    "solo.to",
    "allmylinks.com",
)
