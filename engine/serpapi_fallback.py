"""Optional SerpApi fallbacks when the extension cannot collect a section."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote

import httpx

from website import PLATFORMS, SOCIAL, clean_url, domain_in, host


def rows(data):
    if isinstance(data, dict):
        data = data.get("places", [])
    return [
        x
        for x in data
        if isinstance(x, dict) and not (x.get("ad") or x.get("sponsored"))
    ] if isinstance(data, list) else []


def _normal(text: str) -> str:
    return "".join(
        c for c in str(text).casefold() if c.isalnum() or "\u0900" <= c <= "\u097f"
    )


class SerpClient:
    def __init__(self, key: str, country: str = "np"):
        self.key = key
        self.country = country
        self.warnings: list[str] = []

    async def search(self, label: str, engine: str, **params) -> dict:
        extra = {"gl": self.country} if engine != "google_maps_reviews" else {}
        try:
            async with httpx.AsyncClient(timeout=18) as client:
                response = await client.get(
                    "https://serpapi.com/search.json",
                    params={
                        "engine": engine,
                        "api_key": self.key,
                        "hl": "en",
                        **extra,
                        **params,
                    },
                )
                response.raise_for_status()
                data = response.json()
                if isinstance(data, dict) and not data.get("error"):
                    return data
        except (httpx.HTTPError, ValueError):
            pass
        self.warnings.append(f"{label} unavailable via SerpApi.")
        return {}


def serpapi_available(key: str | None = None) -> bool:
    return bool((key or os.getenv("SERPAPI_KEY") or "").strip())


async def fallback_maps_discovery(payload: dict, key: str | None = None) -> dict | None:
    api_key = (key or os.getenv("SERPAPI_KEY") or "").strip()
    if not api_key:
        return None
    client = SerpClient(api_key, payload.get("country", "np"))
    branded = " ".join(filter(None, [payload.get("name"), payload.get("area")]))
    found = await client.search("Business lookup", "google_maps", q=branded)
    single = found.get("place_results")
    choices = (
        [single]
        if isinstance(single, dict) and single.get("title")
        else rows(found.get("local_results"))
    )
    if not choices:
        return {"matched": False, "name": payload.get("name"), "warnings": client.warnings}
    place = None
    if payload.get("choice"):
        place = next((p for p in choices if _identity(p) == payload["choice"]), None)
    if not place:
        exact = [p for p in choices if _normal(p.get("title", "")) == _normal(payload.get("name", ""))]
        place = exact[0] if len(exact) == 1 else (choices[0] if len(choices) == 1 else None)
    if not place:
        return {
            "matched": False,
            "candidates": [
                {
                    "title": x.get("title"),
                    "address": x.get("address"),
                    "href": x.get("link") or x.get("gps_coordinates"),
                    "choice": _identity(x),
                }
                for x in choices[:12]
            ],
            "warnings": client.warnings,
        }
    if not single and (place.get("place_id") or place.get("data_cid")):
        ref = "place_id" if place.get("place_id") else "data_cid"
        details = await client.search("Listing details", "google_maps", **{ref: place[ref]})
        info = details.get("place_results")
        if isinstance(info, dict):
            place = {**place, **info}
    gps = place.get("gps_coordinates") or {}
    website = clean_url(place.get("website")) or clean_url((place.get("links") or {}).get("website"))
    return {
        "name": place.get("title") or payload.get("name"),
        "category": place.get("type") or payload.get("category") or "",
        "phone": place.get("phone") or "",
        "address": place.get("address") or "",
        "website": website if website and not domain_in(website, PLATFORMS) else (website or ""),
        "rating": place.get("rating"),
        "reviews": place.get("reviews"),
        "hours_present": bool(place.get("hours") or place.get("operating_hours")),
        "photo_count": len(place.get("images") or []) or (1 if place.get("thumbnail") else 0),
        "description": place.get("description") or "",
        "lat": gps.get("latitude"),
        "lng": gps.get("longitude"),
        "maps_url": "https://www.google.com/maps/search/?api=1&query="
        + quote((place.get("title") or "") + " " + (place.get("address") or "")),
        "matched": True,
        "place_id": place.get("place_id"),
        "data_id": place.get("data_id"),
        "data_cid": place.get("data_cid"),
        "warnings": client.warnings,
        "source": "serpapi",
    }


async def fallback_gbp_reviews(place: dict, key: str | None = None, country: str = "np") -> dict | None:
    api_key = (key or os.getenv("SERPAPI_KEY") or "").strip()
    if not api_key:
        return None
    client = SerpClient(api_key, country)
    ref = "data_id" if place.get("data_id") else "place_id"
    if not place.get(ref):
        return None
    data = await client.search(
        "Newest reviews",
        "google_maps_reviews",
        sort_by="newestFirst",
        **{ref: place[ref]},
    )
    reviews = []
    for r in rows(data.get("reviews"))[:40]:
        reviews.append(
            {
                "stars": r.get("rating"),
                "relative": r.get("date") or "",
                "text": (r.get("snippet") or r.get("text") or "")[:500],
                "reply": ((r.get("response") or {}).get("snippet") if isinstance(r.get("response"), dict) else "") or "",
                "photos": len(r.get("images") or []),
                "iso_date": r.get("iso_date"),
                "date": str(r.get("iso_date") or "")[:10] or None,
            }
        )
    profile = {
        "name": place.get("name"),
        "category": place.get("category") or "",
        "categories": [place.get("category")] if place.get("category") else [],
        "address": place.get("address") or "",
        "phone": place.get("phone") or "",
        "website": place.get("website") or "",
        "rating": place.get("rating"),
        "total_reviews": place.get("reviews") or place.get("total_reviews"),
        "hours_present": place.get("hours_present"),
        "description_present": bool(place.get("description")),
        "photo_count": place.get("photo_count") or 0,
        "maps_url": place.get("maps_url") or "",
    }
    return {"profile": profile, "reviews": reviews, "source": "serpapi", "warnings": client.warnings}


async def fallback_city_rankings(
    place: dict,
    location: dict,
    key: str | None = None,
    country: str = "np",
) -> dict | None:
    api_key = (key or os.getenv("SERPAPI_KEY") or "").strip()
    if not api_key:
        return None
    client = SerpClient(api_key, country)
    categories = location.get("categories") or []
    city = location.get("major_city") or location.get("locality") or ""
    name = place.get("name") or ""
    results = []
    for cat in categories[:3]:
        query = f"{cat} in {city}" if city else cat
        data = await client.search("Maps ranking", "google_maps", q=query)
        listings = []
        for i, item in enumerate(rows(data.get("local_results")), 1):
            listings.append(
                {
                    "title": item.get("title"),
                    "href": item.get("link") or "",
                    "rating": item.get("rating"),
                    "position": item.get("position") or i,
                }
            )
        rank = None
        for i, item in enumerate(listings, 1):
            if _normal(item.get("title") or "") == _normal(name) or (
                _normal(name) and _normal(name) in _normal(item.get("title") or "")
            ):
                rank = i
                break
        results.append(
            {
                "query": query,
                "category": cat,
                "rank": rank,
                "depth": len(listings),
                "listings": listings[:20],
                "competitors": [
                    {"name": x["title"], "rating": x.get("rating")}
                    for x in listings[:5]
                    if _normal(x.get("title") or "") != _normal(name)
                ][:5],
            }
        )
    return {"city_searches": results, "source": "serpapi", "warnings": client.warnings}


async def fallback_branded_socials(payload: dict, key: str | None = None) -> dict[str, Any]:
    """Discover candidate social URLs from branded Google search."""
    api_key = (key or os.getenv("SERPAPI_KEY") or "").strip()
    if not api_key:
        return {}
    client = SerpClient(api_key, payload.get("country", "np"))
    branded = " ".join(filter(None, [payload.get("name"), payload.get("area")]))
    data = await client.search("Branded search", "google", q=branded)
    social: dict[str, str] = {}
    websites = []
    for item in rows(data.get("organic_results")):
        link = clean_url(item.get("link"))
        if not link:
            continue
        if domain_in(link, SOCIAL):
            h = host(link)
            if "instagram" in h and "instagram" not in social:
                social["instagram"] = link
            elif ("facebook" in h or h == "fb.com") and "facebook" not in social:
                social["facebook"] = link
            elif "tiktok" in h and "tiktok" not in social:
                social["tiktok"] = link
        elif not domain_in(link, PLATFORMS):
            websites.append(link)
    return {"social_urls": social, "website_candidates": websites[:5], "warnings": client.warnings}


def _identity(item: dict) -> str:
    return str(
        item.get("place_id")
        or item.get("data_id")
        or (str(item.get("title")) + " | " + str(item.get("address")))
    )[:500]
