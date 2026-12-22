"""City rankings and geo-grid metrics from collected listing data."""

from __future__ import annotations

from engine.util import normal, score_band


def analyze_rankings_data(place: dict, city_raw: dict | None, grid_raw: dict | None) -> dict:
    """Build city + grid ranking analysis from extension or SerpApi payloads."""
    name = place.get("name") or ""
    city_searches = []
    for item in (city_raw or {}).get("city_searches") or []:
        listings = item.get("listings") or []
        rank = item.get("rank")
        if rank is None and listings:
            rank = match_rank(listings, name, place)
        competitors = item.get("competitors") or [
            {"name": x.get("title"), "rating": x.get("rating")}
            for x in listings[:5]
            if normal(x.get("title") or "") != normal(name)
        ][:5]
        city_searches.append(
            {
                "query": item.get("query") or "",
                "category": item.get("category") or "",
                "rank": rank,
                "depth": item.get("depth") or len(listings),
                "competitors": competitors,
                "listings": listings[:20],
            }
        )
    city = {"city_searches": city_searches, "score": _visibility_score(city_searches, None)}

    grid = {"pins": [], "metrics": {}, "skipped": True}
    if grid_raw and not grid_raw.get("skipped"):
        pins = []
        for pin in grid_raw.get("pins") or []:
            listings = pin.get("listings") or []
            rank = pin.get("rank")
            if rank is None and listings:
                rank = match_rank(listings, name, place)
            if rank is None and pin.get("seen") is False:
                rank = 21
            pins.append(
                {
                    **{k: pin.get(k) for k in ("row", "col", "lat", "lng", "offset_km") if k in pin or True},
                    "lat": pin.get("lat"),
                    "lng": pin.get("lng"),
                    "row": pin.get("row", 0),
                    "col": pin.get("col", 0),
                    "rank": rank if rank else 21,
                    "seen": rank is not None and rank < 21,
                    "top3": pin.get("top3")
                    or [
                        {"name": x.get("title"), "rating": x.get("rating")}
                        for x in listings[:3]
                    ],
                    "error": pin.get("error") or "",
                }
            )
        metrics = compute_grid_metrics(pins)
        grid = {
            "category": grid_raw.get("category") or "",
            "size": grid_raw.get("size") or 5,
            "radius_km": grid_raw.get("radius_km") or 5,
            "center": grid_raw.get("center") or {},
            "pins": pins,
            "metrics": metrics,
            "skipped": False,
        }

    visibility = combine_visibility(city, grid)
    city["score"] = visibility
    return {"city": city, "grid": grid, "score": visibility}


def match_rank(listings: list[dict], name: str, place: dict) -> int | None:
    target = normal(name)
    for i, item in enumerate(listings, 1):
        title = item.get("title") or item.get("name") or ""
        if normal(title) == target:
            return i
        if target and target in normal(title):
            return i
    maps = place.get("maps_url") or ""
    if maps:
        for i, item in enumerate(listings, 1):
            href = item.get("href") or item.get("url") or ""
            if href and href.split("?")[0] in maps:
                return i
    return None


def compute_grid_metrics(pins: list[dict]) -> dict:
    if not pins:
        return {}
    ranks = [p.get("rank") or 21 for p in pins]
    arp = round(sum(ranks) / len(ranks), 2)
    top3 = sum(1 for r in ranks if r <= 3)
    top10 = sum(1 for r in ranks if r <= 10)
    solv = round(100 * top3 / len(ranks), 1)
    return {
        "arp": arp,
        "atrp": arp,
        "solv_pct": solv,
        "top3_pins": top3,
        "top10_pins": top10,
        "total_pins": len(ranks),
        "unseen_pins": sum(1 for r in ranks if r >= 21),
    }


def _visibility_score(city_searches: list[dict], grid: dict | None) -> dict:
    score = 50
    details = []
    for s in city_searches:
        r = s.get("rank")
        if r is None:
            score -= 10
            details.append(f"Unseen for “{s.get('query')}”")
        elif r <= 3:
            score += 15
        elif r <= 7:
            score += 8
        elif r <= 15:
            score += 2
        else:
            score -= 5
            details.append(f"#{r} for “{s.get('query')}”")
    if grid and grid.get("metrics"):
        solv = grid["metrics"].get("solv_pct") or 0
        if solv >= 40:
            score += 15
        elif solv >= 20:
            score += 8
        else:
            details.append(f"Share of local voice {solv}%")
        arp = grid["metrics"].get("arp")
        if arp and arp <= 5:
            score += 10
        elif arp and arp >= 15:
            score -= 8
    score = max(0, min(100, score))
    return {"value": score, "band": score_band(score), "details": details}


def combine_visibility(city: dict, grid: dict) -> dict:
    return _visibility_score(city.get("city_searches") or [], grid)
