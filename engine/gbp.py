"""Google Business Profile strength and review quality analysis."""

from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, datetime, timedelta

from engine.util import score_band


POSITIVE = {
    "delicious", "tasty", "fresh", "friendly", "helpful", "amazing", "great",
    "excellent", "recommend", "clean", "fast", "professional", "beautiful",
    "best", "love", "wonderful", "perfect", "quality", "awesome", "kind",
}
NEGATIVE = {
    "rude", "slow", "dirty", "expensive", "worst", "bad", "terrible", "awful",
    "late", "cold", "wait", "waiting", "poor", "disappointing", "overpriced",
    "closed", "unprofessional", "stale", "mistake", "wrong", "never",
}


def analyze_gbp_data(profile: dict | None, reviews: list[dict] | None) -> dict:
    """Pure analyzer for GBP profile + raw reviews from extension or SerpApi."""
    profile = dict(profile or {})
    raw = list(reviews or [])
    today = datetime.now(UTC).date()
    for r in raw:
        if not r.get("date") and r.get("relative"):
            r["date"] = _relative_to_date(r.get("relative") or "", today)
        elif not r.get("date") and r.get("iso_date"):
            r["date"] = str(r["iso_date"])[:10]
    quality = review_quality(raw)
    strength = gbp_strength(profile, quality)
    return {
        "profile": profile,
        "reviews": raw[:40],
        "quality": quality,
        "score": strength,
    }


def _relative_to_date(text: str, today) -> str | None:
    t = text.lower()
    m = re.search(r"(\d+)\s*(hour|day|week|month|year)s?", t)
    if "yesterday" in t:
        return (today - timedelta(days=1)).isoformat()
    if "hour" in t or "minute" in t or "just now" in t:
        return today.isoformat()
    if not m:
        return None
    n = int(m.group(1))
    unit = m.group(2)
    days = {"hour": 0, "day": n, "week": n * 7, "month": n * 30, "year": n * 365}.get(unit, 0)
    return (today - timedelta(days=days)).isoformat()


def review_quality(reviews: list[dict]) -> dict:
    today = datetime.now(UTC).date()
    dated = []
    for r in reviews:
        if r.get("date"):
            try:
                dated.append(datetime.fromisoformat(str(r["date"])[:10]).date())
            except ValueError:
                pass
    dated.sort(reverse=True)
    gaps = [(a - b).days for a, b in zip(dated, dated[1:])] if len(dated) >= 2 else []
    last30 = sum(1 for d in dated if (today - d).days <= 30)
    last90 = sum(1 for d in dated if (today - d).days <= 90)
    replied = sum(1 for r in reviews if (r.get("reply") or "").strip())
    low = [r for r in reviews if (r.get("stars") or 5) <= 3]
    low_replied = sum(1 for r in low if (r.get("reply") or "").strip())
    replies = [(r.get("reply") or "").strip().casefold() for r in reviews if (r.get("reply") or "").strip()]
    boilerplate = 0
    if replies:
        counts = Counter(replies)
        boilerplate = sum(1 for r in replies if counts[r] >= 2)

    pos, neg = Counter(), Counter()
    detailed = 0
    with_photos = 0
    for r in reviews:
        words = set(re.findall(r"[a-zA-Z']+", (r.get("text") or "").lower()))
        if len(r.get("text") or "") >= 80:
            detailed += 1
        if (r.get("photos") or 0) > 1:
            with_photos += 1
        for w in words & POSITIVE:
            pos[w] += 1
        for w in words & NEGATIVE:
            neg[w] += 1

    return {
        "sample": len(reviews),
        "dated": len(dated),
        "newest": dated[0].isoformat() if dated else None,
        "days_since_newest": (today - dated[0]).days if dated else None,
        "longest_gap_days": max(gaps) if gaps else None,
        "reviews_last_30d": last30,
        "reviews_last_90d": last90,
        "reply_rate": round(replied / len(reviews), 2) if reviews else None,
        "low_star_reply_rate": round(low_replied / len(low), 2) if low else None,
        "boilerplate_replies": boilerplate,
        "detailed_pct": round(100 * detailed / len(reviews)) if reviews else None,
        "with_photos_pct": round(100 * with_photos / len(reviews)) if reviews else None,
        "themes_positive": [w for w, _ in pos.most_common(5)],
        "themes_negative": [w for w, _ in neg.most_common(5)],
    }


def gbp_strength(profile: dict, quality: dict) -> dict:
    score = 0
    details = []
    if profile.get("categories") or profile.get("category"):
        score += 8
    else:
        details.append("Missing category")
    if profile.get("address"):
        score += 8
    if profile.get("phone"):
        score += 6
    if profile.get("website"):
        score += 8
    else:
        details.append("No website on GBP")
    if profile.get("hours_present"):
        score += 8
    else:
        details.append("Hours unclear")
    if profile.get("description_present") or profile.get("description"):
        score += 6
    if (profile.get("photo_count") or 0) >= 10:
        score += 8
    elif (profile.get("photo_count") or 0) >= 3:
        score += 4
    else:
        details.append("Few photos")
    if profile.get("has_booking_or_menu"):
        score += 5
    if profile.get("has_posts"):
        score += 5
    if profile.get("has_qa"):
        score += 4
    if profile.get("claimed") is True:
        score += 6
    elif profile.get("claimed") is False:
        details.append("Listing may be unclaimed")

    rating = profile.get("rating")
    total = profile.get("total_reviews") or profile.get("reviews") or 0
    if isinstance(rating, (int, float)):
        if rating >= 4.5:
            score += 8
        elif rating >= 4.0:
            score += 5
        elif rating < 3.5:
            details.append(f"Low rating ({rating})")
    if total >= 50:
        score += 6
    elif total >= 10:
        score += 3
    days = quality.get("days_since_newest")
    if days is not None:
        if days <= 30:
            score += 6
        elif days <= 60:
            score += 3
        else:
            details.append(f"Newest review {days} days ago")
    if (quality.get("reply_rate") or 0) >= 0.5:
        score += 6
    elif quality.get("sample"):
        details.append("Low owner reply rate")

    score = min(100, score)
    return {"value": score, "band": score_band(score), "details": details}
