"""Entity discovery, Nominatim city resolution, and category expansion."""

from __future__ import annotations

import json
import re
from pathlib import Path

import httpx

from engine.util import normal

CATEGORIES = json.loads(
    (Path(__file__).with_name("categories.json")).read_text(encoding="utf-8")
)
NOMINATIM = "https://nominatim.openstreetmap.org"
UA = "Fieldnote/2.0 (local business audit; contact: local)"


def expand_categories(category: str, extras: list[str] | None = None) -> list[str]:
    """Return 2–3 high-intent search categories for a business type."""
    base = (category or "").strip()
    found: list[str] = []
    key = normal(base)
    for name, aliases in CATEGORIES.items():
        if key == normal(name) or any(key == normal(a) for a in aliases):
            found = list(aliases)
            break
        if key and (key in normal(name) or any(key in normal(a) for a in aliases)):
            found = list(aliases)
            break
    if not found and base:
        found = [base]
    for extra in extras or []:
        if extra and normal(extra) not in {normal(x) for x in found}:
            found.append(extra)
    # Prefer primary input first
    if base and normal(base) not in {normal(x) for x in found[:1]}:
        found = [base] + [x for x in found if normal(x) != normal(base)]
    return found[:3]


async def geocode_nominatim(query: str, country: str = "np") -> dict | None:
    if not query.strip():
        return None
    params = {
        "q": query,
        "format": "jsonv2",
        "addressdetails": 1,
        "limit": 1,
        "countrycodes": country,
    }
    try:
        async with httpx.AsyncClient(timeout=12, headers={"User-Agent": UA}) as client:
            r = await client.get(f"{NOMINATIM}/search", params=params)
            r.raise_for_status()
            rows = r.json()
    except Exception:
        return None
    if not rows:
        return None
    return _place_from_nominatim(rows[0])


async def reverse_nominatim(lat: float, lng: float) -> dict | None:
    params = {"lat": lat, "lon": lng, "format": "jsonv2", "addressdetails": 1}
    try:
        async with httpx.AsyncClient(timeout=12, headers={"User-Agent": UA}) as client:
            r = await client.get(f"{NOMINATIM}/reverse", params=params)
            r.raise_for_status()
            data = r.json()
    except Exception:
        return None
    if not isinstance(data, dict) or data.get("error"):
        return None
    return _place_from_nominatim(data)


def _place_from_nominatim(row: dict) -> dict:
    addr = row.get("address") or {}
    locality = (
        addr.get("suburb")
        or addr.get("neighbourhood")
        or addr.get("quarter")
        or addr.get("village")
        or addr.get("town")
        or ""
    )
    major_city = (
        addr.get("city")
        or addr.get("municipality")
        or addr.get("county")
        or addr.get("state_district")
        or addr.get("town")
        or addr.get("state")
        or ""
    )
    return {
        "lat": float(row["lat"]),
        "lng": float(row["lon"]),
        "display": row.get("display_name", ""),
        "locality": locality,
        "major_city": major_city,
        "country": (addr.get("country_code") or "").lower(),
        "address": row.get("display_name", ""),
    }


def area_from_address(address: str) -> str:
    parts = [s.strip() for s in address.split(",") if s.strip()]
    parts = [
        re.sub(r"\s+\d{4,6}$", "", s)
        for s in parts
        if not re.match(r"^[A-Z0-9]{4,8}\+[A-Z0-9]{2,}", s)
    ]
    if not parts:
        return ""
    if len(parts) > 1 and re.search(
        r"\d|\b(road|rd|street|st|marg|lane)\b", parts[0], re.I
    ):
        return parts[1]
    return parts[0]


class DirectoryQuery:
    """Lightweight stand-in for directory.lookup input."""

    def __init__(self, payload: dict):
        self.name = payload.get("name") or ""
        self.area = payload.get("area") or ""
        self.category = payload.get("category") or ""
        self.website = payload.get("website") or ""
        self.country = payload.get("country") or "np"
        self.choice = payload.get("choice") or ""
        self.local = True
        self.manual = False


async def lookup_directory(payload: dict) -> dict | None:
    """Optional local OSM SQLite match."""
    try:
        import directory

        item = await __import__("asyncio").to_thread(
            directory.lookup, DirectoryQuery(payload)
        )
        return item
    except Exception:
        return None


def apply_maps_discovery(payload: dict, place: dict) -> dict:
    """Normalize Maps discovery payload from extension or SerpApi."""
    name = place.get("name") or payload.get("name") or ""
    return {
        "name": name,
        "category": place.get("category") or payload.get("category") or "",
        "phone": place.get("phone") or "",
        "address": place.get("address") or "",
        "website": place.get("website") or "",
        "rating": place.get("rating"),
        "reviews": place.get("reviews") or place.get("total_reviews"),
        "hours_present": place.get("hours_present"),
        "photo_count": place.get("photo_count") or 0,
        "description": place.get("description") or "",
        "lat": place.get("lat"),
        "lng": place.get("lng"),
        "maps_url": place.get("maps_url") or "",
        "matched": bool(place.get("matched")),
        "social_seeds": place.get("social_seeds") or [],
    }


async def resolve_location(ctx_or_payload, place: dict) -> dict:
    """Fill locality, major_city, lat/lng via Nominatim.

    Accepts either a JobContext (with .payload) or a plain payload dict.
    """
    payload = getattr(ctx_or_payload, "payload", None) or ctx_or_payload or {}
    progress = getattr(ctx_or_payload, "progress", None)
    if callable(progress):
        progress("location", "Resolving major city from address")
    lat, lng = place.get("lat"), place.get("lng")
    geo = None
    if lat is not None and lng is not None:
        geo = await reverse_nominatim(float(lat), float(lng))
    if not geo:
        q = place.get("address") or " ".join(
            filter(
                None,
                [place.get("name"), payload.get("area"), payload.get("country", "np")],
            )
        )
        geo = await geocode_nominatim(q, payload.get("country", "np"))
    locality = (
        payload.get("area")
        or (geo or {}).get("locality")
        or area_from_address(place.get("address") or "")
    )
    major_city = (geo or {}).get("major_city") or locality
    if geo:
        lat = lat if lat is not None else geo.get("lat")
        lng = lng if lng is not None else geo.get("lng")
    categories = expand_categories(
        payload.get("category") or place.get("category") or "",
        extras=[],
    )
    return {
        "locality": locality,
        "major_city": major_city,
        "lat": lat,
        "lng": lng,
        "categories": categories,
        "geo_display": (geo or {}).get("display", ""),
    }
