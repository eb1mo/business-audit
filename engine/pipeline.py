"""Server-side audit orchestration for extension ingest and fallback modes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

from engine.checklist import attach_checklist
from engine.discovery import (
    apply_maps_discovery,
    expand_categories,
    lookup_directory,
    resolve_location,
)
from engine.gbp import analyze_gbp_data
from engine.rankings import analyze_rankings_data
from engine.serpapi_fallback import (
    fallback_branded_socials,
    fallback_city_rankings,
    fallback_gbp_reviews,
    fallback_maps_discovery,
    serpapi_available,
)
from engine.site_audit import audit_website_hybrid
from engine.socials import analyze_social_data, normalize_handle
from engine.util import grid_points, score_band
from website import PLATFORMS, clean_url, domain_in, host


def empty_result(payload: dict) -> dict:
    return {
        "warnings": [],
        "scores": {},
        "partial": True,
        "name": payload.get("name") or "",
        "category": payload.get("category") or "",
        "address": "",
        "phone": "",
        "matched": False,
        "sources": {},
        "collected": {},
        "input": payload,
    }


async def bootstrap_job(payload: dict) -> dict:
    """Fast server pre-steps before extension collection."""
    result = empty_result(payload)
    stamp = datetime.now(UTC).isoformat()
    result["timestamp"] = stamp
    result["mode"] = (
        "Extension + server"
        if payload.get("collection_mode") != "fallback"
        else "Server / API fallback"
    )

    directory_hit = await lookup_directory(payload)
    if directory_hit and "choices" in directory_hit:
        result["directory_choices"] = directory_hit["choices"]
        result["sources"]["directory"] = "osm"
    elif directory_hit and "issue" not in directory_hit and "choices" not in directory_hit:
        result.update(
            {
                "name": directory_hit.get("title") or result["name"],
                "category": payload.get("category") or directory_hit.get("category") or "",
                "address": directory_hit.get("address") or "",
                "phone": directory_hit.get("phone") or "",
                "matched": True,
                "osm": directory_hit.get("source_url"),
                "social_seeds": directory_hit.get("social") or [],
                "hours_present": bool(directory_hit.get("hours")),
            }
        )
        if directory_hit.get("website") and not payload.get("website"):
            result["site"] = clean_url(directory_hit["website"])
            result["site_source"] = "OpenStreetMap"
        result["sources"]["directory"] = "osm"
        result["directory"] = directory_hit.get("info")

    categories = expand_categories(
        payload.get("category") or result.get("category") or "business"
    )
    result["categories"] = categories
    if payload.get("website"):
        result["site"] = clean_url(
            payload["website"]
            if "://" in payload["website"]
            else "https://" + payload["website"]
        )
        result["site_source"] = "Entered"

    place = {
        "name": result.get("name"),
        "category": result.get("category"),
        "address": result.get("address"),
        "lat": result.get("lat"),
        "lng": result.get("lng"),
    }
    location = await resolve_location(payload, place)
    result.update(
        {
            "locality": location.get("locality"),
            "major_city": location.get("major_city"),
            "lat": location.get("lat"),
            "lng": location.get("lng"),
            "categories": location.get("categories") or categories,
        }
    )
    if location.get("geo_display"):
        result["sources"]["nominatim"] = "nominatim"

    plan = build_collection_plan(payload, result)
    checklist = attach_checklist(result)
    return {"result": result, "collection_plan": plan, "checklist": checklist}


def build_collection_plan(payload: dict, result: dict) -> dict:
    name = result.get("name") or payload.get("name") or ""
    area = payload.get("area") or result.get("locality") or result.get("major_city") or ""
    tasks = [
        {
            "id": "maps_discovery",
            "type": "maps_discovery",
            "query": " ".join(filter(None, [name, area])).strip(),
            "url": "https://www.google.com/maps/search/"
            + quote(" ".join(filter(None, [name, area])).strip()),
        }
    ]
    socials = []
    for platform in ("instagram", "facebook", "tiktok"):
        handle = normalize_handle(payload.get(platform, ""), platform)
        socials.append({"platform": platform, "url": handle or ""})
    tasks.append({"id": "socials", "type": "socials", "profiles": socials})
    site = result.get("site") or payload.get("website") or ""
    if site:
        tasks.append({"id": "website_rendered", "type": "website_rendered", "url": site})
    return {
        "mode": payload.get("collection_mode") or "extension",
        "tasks": tasks,
        "grid_size": int(payload.get("grid_size") or 5),
        "grid_radius_km": float(payload.get("grid_radius_km") or 5),
    }


async def ingest_section(result: dict, payload: dict, section: str, data: dict, source: str = "extension") -> dict:
    """Merge one collected section and return next_tasks + updated checklist fields."""
    result = dict(result or empty_result(payload))
    result.setdefault("collected", {})
    result.setdefault("sources", {})
    result.setdefault("warnings", [])
    next_tasks: list[dict] = []

    if section == "maps_discovery":
        place = apply_maps_discovery(payload, data)
        result.update(
            {
                "name": place.get("name") or result.get("name"),
                "category": place.get("category") or result.get("category"),
                "address": place.get("address") or result.get("address"),
                "phone": place.get("phone") or result.get("phone"),
                "matched": bool(place.get("matched")),
                "maps_url": place.get("maps_url"),
                "rating": place.get("rating"),
                "total_reviews": place.get("reviews"),
                "hours_present": place.get("hours_present"),
                "photo_count": place.get("photo_count"),
                "description": place.get("description"),
                "lat": place.get("lat") if place.get("lat") is not None else result.get("lat"),
                "lng": place.get("lng") if place.get("lng") is not None else result.get("lng"),
                "place_id": data.get("place_id"),
                "data_id": data.get("data_id"),
                "data_cid": data.get("data_cid"),
            }
        )
        if place.get("website") and not result.get("site"):
            site = clean_url(place["website"])
            if site and not domain_in(site, PLATFORMS):
                result["site"] = site
                result["site_source"] = "Maps listing"
        seeds = list(result.get("social_seeds") or [])
        if place.get("website") and domain_in(place["website"], ("instagram.com", "facebook.com", "tiktok.com")):
            seeds.append(place["website"])
        result["social_seeds"] = seeds
        result["collected"]["maps_discovery"] = True
        result["sources"]["maps_discovery"] = source

        location = await resolve_location(payload, result)
        result.update(
            {
                "locality": location.get("locality") or result.get("locality"),
                "major_city": location.get("major_city") or result.get("major_city"),
                "lat": location.get("lat") if location.get("lat") is not None else result.get("lat"),
                "lng": location.get("lng") if location.get("lng") is not None else result.get("lng"),
                "categories": location.get("categories") or result.get("categories"),
            }
        )
        if location.get("geo_display"):
            result["sources"]["nominatim"] = "nominatim"

        next_tasks.append(
            {
                "id": "gbp",
                "type": "gbp",
                "maps_url": result.get("maps_url") or "",
                "place": {
                    "name": result.get("name"),
                    "category": result.get("category"),
                    "address": result.get("address"),
                    "phone": result.get("phone"),
                    "website": result.get("site") or place.get("website"),
                    "rating": result.get("rating"),
                    "reviews": result.get("total_reviews"),
                    "hours_present": result.get("hours_present"),
                    "photo_count": result.get("photo_count"),
                    "description": result.get("description"),
                    "maps_url": result.get("maps_url"),
                },
            }
        )
        city = result.get("major_city") or result.get("locality") or payload.get("area") or ""
        for cat in (result.get("categories") or [])[:3]:
            query = f"{cat} in {city}" if city else cat
            next_tasks.append(
                {
                    "id": f"city_{cat}",
                    "type": "city_ranking",
                    "query": query,
                    "category": cat,
                    "url": "https://www.google.com/maps/search/" + quote(query),
                }
            )
        lat, lng = result.get("lat"), result.get("lng")
        if lat is not None and lng is not None:
            size = int(payload.get("grid_size") or 5)
            radius = float(payload.get("grid_radius_km") or 5)
            category = (result.get("categories") or [payload.get("category") or "business"])[0]
            pins = grid_points(float(lat), float(lng), size, radius)
            next_tasks.append(
                {
                    "id": "geo_grid",
                    "type": "geo_grid",
                    "category": category,
                    "size": size,
                    "radius_km": radius,
                    "center": {"lat": lat, "lng": lng},
                    "pins": pins,
                }
            )

    elif section == "gbp":
        profile = dict(data.get("profile") or {})
        # Fill gaps from known place fields
        for key in ("name", "category", "address", "phone", "website", "rating", "maps_url"):
            profile.setdefault(key, result.get(key) if key != "website" else result.get("site"))
        if "total_reviews" not in profile:
            profile["total_reviews"] = result.get("total_reviews")
        if "hours_present" not in profile:
            profile["hours_present"] = result.get("hours_present")
        if "photo_count" not in profile:
            profile["photo_count"] = result.get("photo_count") or 0
        if "description_present" not in profile:
            profile["description_present"] = bool(result.get("description") or profile.get("description"))
        if not profile.get("categories") and profile.get("category"):
            profile["categories"] = [profile["category"]]
        gbp = analyze_gbp_data(profile, data.get("reviews") or [])
        result["gbp"] = gbp
        result["collected"]["gbp"] = True
        result["sources"]["gbp"] = source

    elif section == "social":
        social = await analyze_social_data(data.get("profiles") or data)
        result["social"] = social
        result["collected"]["social"] = True
        result["sources"]["social"] = source
        bios = social.get("websites_from_bio") or []
        if bios and not result.get("site"):
            result["site"] = bios[0]
            result["site_source"] = "Social bio"
            next_tasks.append(
                {"id": "website_rendered", "type": "website_rendered", "url": bios[0]}
            )
        elif result.get("site") and not result.get("collected", {}).get("website_rendered"):
            next_tasks.append(
                {
                    "id": "website_rendered",
                    "type": "website_rendered",
                    "url": result["site"],
                }
            )

    elif section == "website_rendered":
        result["website_rendered_raw"] = data
        result["collected"]["website_rendered"] = True
        result["sources"]["website_rendered"] = source
        if data.get("url") and not result.get("site"):
            result["site"] = clean_url(data["url"])
            result["site_source"] = "Extension"

    elif section == "city_rankings":
        result["city_rankings_raw"] = data
        result["collected"]["city_rankings"] = True
        result["sources"]["rankings"] = source

    elif section == "geo_grid":
        result["geo_grid_raw"] = data
        result["collected"]["geo_grid"] = True
        result["sources"]["rankings"] = source or result["sources"].get("rankings") or "extension"

    return {"result": result, "next_tasks": next_tasks}


async def finalize_job(job_id: str, result: dict, payload: dict, serp_key: str | None = None) -> dict:
    """Run server checks, optional SerpApi fill, scores, pitch, checklist."""
    result = dict(result or empty_result(payload))
    result.setdefault("warnings", [])
    result.setdefault("sources", {})
    result.setdefault("collected", {})
    key = (serp_key or "").strip() or None

    # Optional SerpApi fill for missing sections
    if serpapi_available(key):
        if not result["collected"].get("maps_discovery"):
            maps = await fallback_maps_discovery(payload, key)
            if maps and maps.get("matched"):
                merged = await ingest_section(result, payload, "maps_discovery", maps, "serpapi")
                result = merged["result"]
            elif maps and maps.get("candidates"):
                result["warnings"].append("Multiple Maps matches via SerpApi; pick one in a re-run.")
            if maps and maps.get("warnings"):
                result["warnings"].extend(maps["warnings"])

        if not result["collected"].get("gbp") and (
            result.get("place_id") or result.get("data_id") or result.get("maps_url")
        ):
            gbp_raw = await fallback_gbp_reviews(result, key, payload.get("country", "np"))
            if gbp_raw:
                merged = await ingest_section(result, payload, "gbp", gbp_raw, "serpapi")
                result = merged["result"]

        if not result["collected"].get("city_rankings"):
            city_raw = await fallback_city_rankings(
                result,
                {
                    "categories": result.get("categories"),
                    "major_city": result.get("major_city"),
                    "locality": result.get("locality"),
                },
                key,
                payload.get("country", "np"),
            )
            if city_raw:
                merged = await ingest_section(result, payload, "city_rankings", city_raw, "serpapi")
                result = merged["result"]

        if not result["collected"].get("social"):
            branded = await fallback_branded_socials(payload, key)
            profiles = {}
            for platform, url in (branded.get("social_urls") or {}).items():
                profiles[platform] = {"found": True, "url": url, "platform": platform, "links": [], "recent_posts": []}
            if profiles:
                merged = await ingest_section(result, payload, "social", {"profiles": profiles}, "serpapi")
                result = merged["result"]
            if branded.get("website_candidates") and not result.get("site"):
                result["site"] = branded["website_candidates"][0]
                result["site_source"] = "SerpApi branded search"

    # Ensure social object exists
    if "social" not in result:
        result["social"] = await analyze_social_data({})

    # Website hybrid audit
    site = (
        clean_url(result.get("site") or "")
        or clean_url(payload.get("website") or "")
        or ((result.get("social") or {}).get("websites_from_bio") or [None])[0]
        or ""
    )
    if site and domain_in(site, PLATFORMS):
        site = ""
    result["site"] = site
    rendered = result.pop("website_rendered_raw", None) or {}
    if site:
        web = await audit_website_hybrid(job_id, site, rendered, phone=result.get("phone"))
        result["website"] = web
        result["phone_match"] = web.get("phone_match")
        result["sources"]["website"] = "server"
        if rendered:
            result["sources"]["website_rendered"] = result["sources"].get("website_rendered") or "extension"
        if web.get("pagespeed") and not (web["pagespeed"].get("mobile") or {}).get("error"):
            result["sources"]["pagespeed"] = "pagespeed"
    else:
        result["website"] = {
            "present": False,
            "url": "",
            "score": {"value": 0, "band": "No website", "details": ["No website found"]},
        }

    # Rankings
    city_raw = result.pop("city_rankings_raw", None)
    grid_raw = result.pop("geo_grid_raw", None)
    if not result.get("gbp"):
        result["gbp"] = analyze_gbp_data(
            {
                "name": result.get("name"),
                "category": result.get("category"),
                "address": result.get("address"),
                "phone": result.get("phone"),
                "website": result.get("site"),
                "rating": result.get("rating"),
                "total_reviews": result.get("total_reviews"),
                "hours_present": result.get("hours_present"),
                "photo_count": result.get("photo_count") or 0,
                "description_present": bool(result.get("description")),
                "maps_url": result.get("maps_url"),
            },
            [],
        )
    rankings = analyze_rankings_data(result, city_raw, grid_raw)
    result["rankings"] = rankings

    # Scores + pitch
    web = result.get("website") or {}
    gbp = result.get("gbp") or {}
    social = result.get("social") or {}
    visibility = rankings.get("score") or {"value": 0, "band": "Unknown"}
    scores = {
        "website": web.get("score") or {"value": 0, "band": "No website"},
        "gbp": gbp.get("score") or {"value": 0, "band": "Unknown"},
        "social": social.get("score") or {"value": 0, "band": "Unknown"},
        "visibility": visibility,
    }
    values = [s.get("value") for s in scores.values() if isinstance(s.get("value"), int)]
    overall = round(sum(values) / len(values)) if values else 0
    scores["overall"] = {"value": overall, "band": score_band(overall)}
    result["scores"] = scores
    result["pitch"] = recommend(scores, result)
    result["partial"] = False
    result["timestamp"] = result.get("timestamp") or datetime.now(UTC).isoformat()
    result["mode"] = result.get("mode") or "Fieldnote v3"
    result["input"] = payload

    overrides = (result.get("checklist") or {}).get("overrides") or {}
    attach_checklist(result, overrides)
    return result


def recommend(scores: dict, result: dict) -> dict:
    web = scores.get("website") or {}
    gbp = scores.get("gbp") or {}
    social = scores.get("social") or {}
    vis = scores.get("visibility") or {}
    name = result.get("name") or "there"

    if not result.get("site") or web.get("band") == "No website":
        return {
            "title": "New website",
            "reason": "No dedicated website was verified. Social bios and Maps were checked.",
            "draft": f"Hi {name}, would a simple site showing your services, hours and one clear way to enquire help? I can share a sample layout.",
        }
    if (web.get("value") or 0) < 50:
        return {
            "title": "Website rebuild / major fix",
            "reason": "; ".join((web.get("details") or [])[:3])
            or "Website scored weak on mobile, trust or conversion signals.",
            "draft": f"Hi {name}, I reviewed your site on mobile and found friction that likely costs enquiries. Can I show a short before/after?",
        }
    if (web.get("value") or 0) < 75:
        return {
            "title": "Website optimization",
            "reason": "; ".join((web.get("details") or [])[:3])
            or "Site needs work on conversion or technical basics.",
            "draft": f"Hi {name}, could I show a few changes to make it easier for mobile visitors to find your offer and get in touch?",
        }
    if (gbp.get("value") or 0) < 70 or (vis.get("value") or 0) < 55:
        return {
            "title": "Google Business Profile optimization",
            "reason": "; ".join((gbp.get("details") or vis.get("details") or [])[:3])
            or "Listing completeness or local visibility has clear gaps.",
            "draft": f"Hi {name}, I looked at how customers find you locally. Would you like a short plan to improve your Google listing and reviews?",
        }
    if (social.get("value") or 0) < 50:
        return {
            "title": "Social content test",
            "reason": "Social presence is thin or engagement is low relative to followers.",
            "draft": f"Hi {name}, would you like to try two post formats and compare the enquiries they generate?",
        }
    return {
        "title": "No clear pitch yet",
        "reason": "Scores look solid. Verify anything unchecked before outreach.",
        "draft": "",
    }


async def run_fallback_pipeline(job_id: str, payload: dict, emit=None, serp_key: str | None = None) -> dict:
    """Server-only path using OSM + SerpApi + static website checks."""
    boot = await bootstrap_job({**payload, "collection_mode": "fallback"})
    result = boot["result"]
    if emit:
        emit("progress", step="discovery", message="Running server / API fallback")
    result = await finalize_job(job_id, result, payload, serp_key=serp_key)
    return result
