"""Social profile analysis, bio unwrapping, and engagement scoring."""

from __future__ import annotations

import re
from urllib.parse import urlparse

import httpx

from engine.util import LINK_IN_BIO, host, normal, parse_count, score_band
from website import PLATFORMS, SOCIAL, clean_url, domain_in

PLATFORMS_ORDER = ("instagram", "facebook", "tiktok")


def normalize_handle(value: str, platform: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if "://" in value or "." in value.split("/")[0]:
        url = clean_url(value if "://" in value else "https://" + value)
        return url
    handle = value.lstrip("@")
    bases = {
        "instagram": "https://www.instagram.com/",
        "facebook": "https://www.facebook.com/",
        "tiktok": "https://www.tiktok.com/@",
    }
    return bases[platform] + handle


def platform_of(url: str) -> str | None:
    h = host(url)
    if "instagram" in h:
        return "instagram"
    if "facebook" in h or h == "fb.com":
        return "facebook"
    if "tiktok" in h:
        return "tiktok"
    return None


async def analyze_social_data(profiles: dict | None) -> dict:
    """Score social profiles collected by the extension or SerpApi."""
    result = {p: None for p in PLATFORMS_ORDER}
    websites_from_bio: list[str] = []
    incoming = profiles or {}

    for platform in PLATFORMS_ORDER:
        raw = incoming.get(platform)
        if not raw:
            result[platform] = {"found": False, "reason": "Not collected"}
            continue
        if isinstance(raw, dict) and not raw.get("found"):
            result[platform] = {
                "found": False,
                "url": raw.get("url") or "",
                "reason": raw.get("reason") or "Not found",
                "platform": platform,
            }
            continue
        data = dict(raw)
        data["found"] = True
        data["platform"] = platform
        websites = list(data.get("websites") or [])
        for link in data.get("links") or []:
            websites.extend(await unwrap_bio_links(link))
        data["websites"] = list(dict.fromkeys(w for w in websites if w and not domain_in(w, PLATFORMS)))
        data["engagement"] = _engagement_stats(data)
        result[platform] = data
        for w in data["websites"]:
            websites_from_bio.append(w)

    return {
        "profiles": result,
        "websites_from_bio": list(dict.fromkeys(websites_from_bio)),
        "score": _social_score(result),
    }


async def search_social_candidates(name: str, area: str, platform: str) -> list[dict]:
    """Optional DuckDuckGo candidate search when handles are unknown."""
    query = f"{name} {area} site:{platform}.com".strip()
    out: list[dict] = []
    try:
        from duckduckgo_search import DDGS

        with DDGS() as ddgs:
            for item in ddgs.text(query, max_results=8):
                href = clean_url(item.get("href") or item.get("link") or "")
                if not href or platform_of(href) != platform:
                    continue
                title = item.get("title") or href
                snippet = item.get("body") or item.get("snippet") or ""
                score = 0.4
                if normal(name) in normal(title) or normal(name) in normal(href):
                    score += 0.4
                if area and normal(area) in normal(snippet + title):
                    score += 0.15
                out.append(
                    {
                        "url": href,
                        "title": title,
                        "snippet": snippet[:200],
                        "score": score,
                    }
                )
    except Exception:
        pass
    seen = set()
    uniq = []
    for c in sorted(out, key=lambda x: -x["score"]):
        key = urlparse(c["url"]).path.rstrip("/").lower()
        if key in seen:
            continue
        seen.add(key)
        uniq.append(c)
    return uniq


async def unwrap_bio_links(url: str) -> list[str]:
    """Follow link-in-bio hubs and return candidate business websites."""
    url = clean_url(url)
    if not url:
        return []
    if not domain_in(url, LINK_IN_BIO + ("bit.ly", "tinyurl.com", "t.co")):
        if domain_in(url, SOCIAL + PLATFORMS):
            return []
        return [url]

    found: list[str] = []
    try:
        async with httpx.AsyncClient(
            timeout=12, follow_redirects=True, headers={"User-Agent": "Fieldnote/2.0"}
        ) as client:
            r = await client.get(url)
            final = str(r.url)
            if not domain_in(final, LINK_IN_BIO) and not domain_in(final, SOCIAL):
                found.append(clean_url(final))
            html = r.text
            for m in re.finditer(r'href=["\'](https?://[^"\']+)["\']', html, re.I):
                link = clean_url(m.group(1))
                if (
                    link
                    and not domain_in(link, LINK_IN_BIO + SOCIAL + ("facebook.com",))
                    and host(link)
                ):
                    found.append(link)
    except Exception:
        pass
    return list(dict.fromkeys(x for x in found if x))[:5]


def _engagement_stats(profile: dict) -> dict:
    posts = profile.get("recent_posts") or []
    likes, comments, views = [], [], []
    for p in posts:
        lc = parse_count(p.get("likes"))
        cc = parse_count(p.get("comments"))
        vc = parse_count(p.get("views"))
        if lc is not None:
            likes.append(lc)
        if cc is not None:
            comments.append(cc)
        if vc is not None:
            views.append(vc)
    followers = parse_count(profile.get("followers"))
    avg_likes = sum(likes) / len(likes) if likes else None
    avg_comments = sum(comments) / len(comments) if comments else None
    avg_views = sum(views) / len(views) if views else None
    rate = None
    if followers and followers > 0 and avg_likes is not None:
        rate = round(((avg_likes + (avg_comments or 0)) / followers) * 100, 3)
    return {
        "followers": followers,
        "sampled_posts": len(posts),
        "avg_likes": round(avg_likes, 1) if avg_likes is not None else None,
        "avg_comments": round(avg_comments, 1) if avg_comments is not None else None,
        "avg_views": round(avg_views, 1) if avg_views is not None else None,
        "engagement_rate_pct": rate,
    }


def _social_score(profiles: dict) -> dict:
    score = 0
    max_score = 0
    details = []
    for platform, data in profiles.items():
        max_score += 25
        if not data or not data.get("found"):
            details.append(f"{platform}: missing")
            continue
        pts = 10
        eng = data.get("engagement") or {}
        if eng.get("followers"):
            pts += 5
        if eng.get("sampled_posts", 0) >= 3:
            pts += 5
        if (eng.get("engagement_rate_pct") or 0) >= 1:
            pts += 5
        score += min(25, pts)
        details.append(f"{platform}: {min(25, pts)}/25")
    total = round(100 * score / max_score) if max_score else 0
    return {"value": total, "band": score_band(total), "details": details}
