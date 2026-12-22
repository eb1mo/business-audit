"""Business discovery and independent visibility measurements."""

import asyncio
import itertools
import re
import sqlite3
import ssl
from datetime import UTC, date, datetime
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, Field

import directory
from website import PLATFORMS, SOCIAL, clean_url, domain_in, host, inspect_site


class Prospect(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=150)
    area: str = Field(default="", max_length=140)
    category: str = Field(default="", max_length=90)
    website: str = Field(default="", max_length=2048)
    country: str = Field(default="np", pattern="^[a-z]{2}$")
    choice: str = Field(default="", max_length=500)
    manual: bool = False
    local: bool = False


def normal(text):
    return "".join(
        c for c in str(text).casefold() if c.isalnum() or "\u0900" <= c <= "\u097f"
    )


def rows(data):
    if isinstance(data, dict):
        data = data.get("places", [])
    return (
        [
            x
            for x in data
            if isinstance(x, dict) and not (x.get("ad") or x.get("sponsored"))
        ]
        if isinstance(data, list)
        else []
    )


def identity(item):
    return str(
        item.get("place_id")
        or item.get("data_id")
        or (str(item.get("title")) + " | " + str(item.get("address")))
    )[:500]


def choose(name, places, choice):
    if choice:
        return next((p for p in places if identity(p) == choice), None)
    exact = [p for p in places if normal(p.get("title", "")) == normal(name)]
    return exact[0] if len(exact) == 1 else None


def listing_match(place, other):
    for key in ("data_id", "data_cid", "place_id"):
        if place.get(key) and other.get(key):
            if (
                key == "place_id"
                and str(other[key]).isdigit()
                and place.get("data_cid")
            ):
                return str(place["data_cid"]) == str(other[key])
            if (
                key != "place_id"
                or str(place[key]).isdigit() == str(other[key]).isdigit()
            ):
                return str(place[key]) == str(other[key])
    if not place.get("title") or normal(place["title"]) != normal(
        other.get("title", "")
    ):
        return False
    return any(
        place.get(k) and normal(place[k]) == normal(other.get(k, ""))
        for k in ["phone", "address"]
    )


def position(results, predicate):
    if not results:
        return None
    for i, item in enumerate(results, 1):
        if predicate(item):
            pos = item.get("position")
            return {
                "value": pos if type(pos) is int and pos > 0 else i,
                "depth": len(results),
            }
    return {"value": None, "depth": len(results)}


def review_summary(items, today):
    sample = rows(items)[:10]
    dates = []
    for r in sample:
        try:
            d = date.fromisoformat(str(r.get("iso_date", ""))[:10])
            if d <= today:
                dates.append(d)
        except ValueError:
            pass
    dates.sort(reverse=True)
    if not dates:
        return {}
    gaps = [(a - b).days for a, b in itertools.pairwise(dates)]
    return {
        "latest": dates[0].isoformat(),
        "days": (today - dates[0]).days,
        "dated": len(dates),
        "sample": len(sample),
        "gap": max(gaps) if len(gaps) >= 2 else None,
        "complete": len(dates) == len(sample),
        "replies": sum(bool(r.get("response")) for r in sample),
    }


def area_from(address):
    parts = [s.strip() for s in address.split(",") if s.strip()]
    parts = [
        re.sub(r"\s+\d{4,6}$", "", s)
        for s in parts
        if not re.match(r"^[A-Z0-9]{4,8}\+[A-Z0-9]{2,}", s)
    ]
    if not parts:
        return ""
    if len(parts) > 1 and (
        re.search(r"\d|\b(road|rd|street|st|marg|lane)\b", parts[0], re.IGNORECASE)
    ):
        return parts[1]
    return parts[0]


class Search:
    def __init__(self, client, key, country, warnings):
        self.client, self.key, self.country, self.warnings = (
            client,
            key,
            country,
            warnings,
        )

    async def __call__(self, label, engine, **params):
        extra = {"gl": self.country} if engine != "google_maps_reviews" else {}
        try:
            response = await self.client.get(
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
        self.warnings.append(
            f"{label} unavailable. Check the API key, quota, query and network."
        )
        return {}


async def empty():
    return {}


def phone_check(listed, web):
    def digits(value):
        return re.sub(r"\D", "", value or "")

    numbers = [digits(c) for c in web.get("contacts", []) if "@" not in c]
    phones = [digits(p) for p in re.split(r"[,;]", listed or "")]
    # Allow a country prefix on either side. A different number needs review.
    comparisons = [
        a.endswith(b) or b.endswith(a)
        for a in phones for b in numbers
        if min(len(a), len(b)) >= 7
    ]
    return any(comparisons) if comparisons else None


async def build(p, key):
    if p.local or (not p.manual and not key and not p.website):
        # Never fall back to a metered provider, even when a server key exists.
        try:
            item = await asyncio.to_thread(directory.lookup, p)
        except sqlite3.Error:
            item = {
                "issue": "Directory unavailable. Enter a website to scan it directly."
            }
        if "choices" in item:
            return item
        if "issue" in item:
            report = await assess(p, None, [item["issue"]])
            report["mode"] = "Website scan" if p.website else "Directory search"
            return report
        enriched = p.model_copy(
            update={
                "name": item["title"],
                "area": p.area or item["area"],
                "category": p.category or item["category"],
                "website": p.website or item["website"],
            }
        )
        report = await assess(enriched, None, [])
        report.update(
            {
                "mode": "Local directory",
                "directory": item["info"],
                "directory_fields": {
                    label: bool(item[field])
                    for label, field in (
                        ("Address", "address"), ("Phone", "phone"), ("Hours", "hours"),
                        ("Website", "website"), ("Social profiles", "social")
                    )
                },
                "osm": item["source_url"],
                "address": item["address"],
                "nearby": item["nearby_label"],
                "phone": item["phone"],
                "phone_match": phone_check(item["phone"], report["web"]),
                "opening_hours": item["hours"],
                "peers": item["peers"],
                "coverage": item["coverage"],
                "social": list(dict.fromkeys(report["social"] + item["social"])),
                "listing": "https://www.google.com/maps/search/?api=1&query="
                + quote(report["brand"]),
            }
        )
        if item["website"] and not p.website:
            report["source"] = "OpenStreetMap · verify ownership"
        return report
    if not key or p.manual:
        return await assess(p, None, [])
    async with httpx.AsyncClient(
        timeout=18, verify=ssl.create_default_context()
    ) as client:
        warnings = []
        search = Search(client, key, p.country, warnings)
        return await assess(p, search, warnings)


async def assess(p, search, warnings):
    stamp = datetime.now(UTC)
    branded = " ".join(filter(None, [p.name, p.area]))
    place, brand = {}, {}
    if search:
        found, brand = await asyncio.gather(
            search("Business lookup", "google_maps", q=branded),
            search("Branded search", "google", q=branded),
        )
        single = found.get("place_results")
        choices = (
            [single]
            if isinstance(single, dict) and single.get("title")
            else rows(found.get("local_results"))
        )
        place = choose(p.name, choices, p.choice) or {}
        if choices and not place:
            return {
                "choices": [
                    {
                        "title": x.get("title"),
                        "address": x.get("address"),
                        "choice": identity(x),
                    }
                    for x in choices[:20]
                ]
            }
        if not place:
            warnings.append(
                "No confirmed Maps listing. Check the spelling or add an area."
            )
        elif not single and (place.get("place_id") or place.get("data_cid")):
            ref = "place_id" if place.get("place_id") else "data_cid"
            details = await search(
                "Listing details", "google_maps", **{ref: place[ref]}
            )
            info = details.get("place_results")
            if isinstance(info, dict) and listing_match(place, info):
                place = {**place, **info}
    name = place.get("title") or p.name
    category = p.category or place.get("type") or ""
    address = place.get("address") or ""
    area = p.area or area_from(address)
    query = f"{category} in {area}" if category and area else ""
    linked = clean_url(place.get("website")) or clean_url(
        (place.get("links") or {}).get("website")
    )
    social = [linked] if domain_in(linked, SOCIAL) else []
    site = p.website or (linked if not domain_in(linked, PLATFORMS) else "")
    source = "Entered" if p.website else "Maps listing" if site else ""
    candidates = []
    for item in rows(brand.get("organic_results")):
        link = clean_url(item.get("link"))
        if not link:
            continue
        if domain_in(link, SOCIAL):
            social.append(link)
        elif not domain_in(link, PLATFORMS) and host(link) != host(site):
            candidates.append(link)
            if (
                not site
                and len(normal(name)) >= 5
                and normal(name) == normal(host(link).split(".")[0])
                and normal(name) in normal(item.get("title", ""))
            ):
                site, source = link, "Possible match from search"
    if not site and search:
        warnings.append(
            "No dedicated website verified. Check branded search and social bios before proposing a new site."
        )
    ref = "data_id" if place.get("data_id") else "place_id"
    if search and not query:
        warnings.append("Add a category and area to measure local visibility.")
    maps, google, reviews, web = await asyncio.gather(
        search("Maps ranking", "google_maps", q=query) if search and query else empty(),
        search("Search ranking", "google", q=query) if search and query else empty(),
        search(
            "Newest reviews",
            "google_maps_reviews",
            sort_by="newestFirst",
            **{ref: place[ref]},
        )
        if search and place.get(ref)
        else empty(),
        asyncio.to_thread(inspect_site, site) if site else empty(),
    )
    listings = rows(maps.get("local_results"))
    pack = rows(google.get("local_results"))
    organic = rows(google.get("organic_results"))
    ranks = {
        "Maps": position(listings, lambda x: listing_match(place, x))
        if place
        else None,
        "Local pack": position(pack, lambda x: listing_match(place, x))
        if place
        else None,
        "Organic": position(
            organic,
            lambda x: host(x.get("link")) in {host(site), host(web.get("url") or site)},
        )
        if site
        else None,
    }
    peers = []
    for item in listings + pack:
        url = clean_url(item.get("website")) or clean_url(
            (item.get("links") or {}).get("website")
        )
        if (
            not url
            or domain_in(url, PLATFORMS)
            or host(url) == host(site)
            or listing_match(place, item)
            or normal(item.get("title", "")) == normal(name)
        ):
            continue
        if not any(host(peer["url"]) == host(url) for peer in peers):
            peers.append({"name": item.get("title") or host(url), "url": url})
    if search and category and not site and len(peers) < 2:
        inspiration = await search(
            "Peer websites", "google", q=f"{category} {area} official website"
        )
        for item in rows(inspiration.get("organic_results")):
            url = clean_url(item.get("link"))
            if (
                url
                and not domain_in(url, PLATFORMS)
                and normal(name) not in normal(item.get("title", ""))
                and not any(host(x["url"]) == host(url) for x in peers)
            ):
                peers.append({"name": item.get("title") or host(url), "url": url})
    if web.get("error"):
        warnings.append(web["error"])
    maps_link = "https://www.google.com/maps/search/?api=1&query=" + quote(
        name + " " + address
    )
    if place.get("place_id"):
        maps_link += "&query_place_id=" + quote(str(place["place_id"]))
    return {
        "mode": "SerpApi" if search else "Website scan" if site else "Guided",
        "timestamp": stamp.isoformat(),
        "name": name,
        "category": category,
        "area": area,
        "query": query,
        "country": p.country,
        "address": address,
        "site": site,
        "source": source,
        "brand": branded,
        "listing": maps_link,
        "matched": bool(place),
        "phone": place.get("phone"),
        "phone_match": phone_check(place.get("phone"), web),
        "hours": bool(place.get("hours") or place.get("operating_hours")),
        "photo": bool(place.get("thumbnail") or place.get("images")),
        "rating": place.get("rating"),
        "total": place.get("reviews"),
        "status": place.get("open_state") or "",
        "ranks": ranks,
        "reviews": review_summary(reviews.get("reviews"), stamp.date()),
        "web": web,
        "peers": peers[:3],
        "candidates": list(
            dict.fromkeys(x for x in candidates if host(x) != host(site))
        )[:3],
        "social": list(dict.fromkeys(web.get("social", []) + social))[:10],
        "warnings": warnings,
    }
