"""Structured auto-filling audit checklist."""

from __future__ import annotations

from typing import Any


SECTIONS = [
    ("identity", "Business Identity & Listing"),
    ("website", "Website Discovery & Quality"),
    ("gbp", "Google Business Profile & Reviews"),
    ("social", "Social Presence & Activity"),
    ("visibility", "Local Visibility & Competitors"),
    ("offer", "Offer & Outreach Sign-Off"),
]


def _item(
    item_id: str,
    section: str,
    label: str,
    *,
    mode: str = "auto",
    status: str = "pending",
    checked: bool = False,
    value: str = "",
    source: str = "",
    note: str = "",
) -> dict:
    return {
        "id": item_id,
        "section": section,
        "label": label,
        "mode": mode,
        "status": status,
        "checked": checked,
        "value": value,
        "source": source,
        "note": note,
    }


def _auto(status: str, value: str = "", source: str = "") -> tuple[str, bool, str, str]:
    checked = status in ("pass", "warn")
    return status, checked, value, source


def _src(result: dict, *keys: str, default: str = "") -> str:
    sources = result.get("sources") or {}
    for key in keys:
        if sources.get(key):
            return str(sources[key])
    return default


def snapshot_result(result: dict | None) -> dict:
    """Copy audit fields for checklist rebuild without nesting the checklist itself."""
    return {k: v for k, v in (result or {}).items() if k != "checklist"}


def attach_checklist(result: dict, overrides: dict[str, dict] | None = None) -> dict:
    """Build a checklist onto result using a JSON-safe snapshot (no circular refs)."""
    snapshot = snapshot_result(result)
    checklist = build_checklist(snapshot, overrides or {})
    checklist["_result"] = snapshot
    result["checklist"] = checklist
    return checklist


def build_checklist(result: dict | None, overrides: dict[str, dict] | None = None) -> dict:
    """Map audit result into a 6-section checklist, preserving manual overrides."""
    result = result or {}
    overrides = overrides or {}
    items: list[dict] = []

    matched = bool(result.get("matched"))
    category = result.get("category") or ""
    address = result.get("address") or ""
    major_city = result.get("major_city") or ""
    phone = result.get("phone") or ""
    phone_match = result.get("phone_match")
    gbp = result.get("gbp") or {}
    profile = gbp.get("profile") or {}
    quality = gbp.get("quality") or {}
    web = result.get("website") or {}
    static = web.get("static") or {}
    checks = static.get("checks") or {}
    signals = static.get("signals") or {}
    rendered = web.get("rendered") or {}
    pagespeed = (web.get("pagespeed") or {}).get("mobile") or {}
    social = result.get("social") or {}
    profiles = social.get("profiles") or {}
    rankings = result.get("rankings") or {}
    city = rankings.get("city") or {}
    grid = rankings.get("grid") or {}
    pitch = result.get("pitch") or {}
    scores = result.get("scores") or {}

    # --- 1. Identity ---
    st, ch, val, src = _auto(
        "pass" if matched else ("warn" if result.get("name") else "pending"),
        result.get("name") or "",
        _src(result, "maps_discovery", "directory", default=""),
    )
    items.append(_item("id_match", "identity", "Verified business / branch match", status=st, checked=ch, value=val, source=src))

    st, ch, val, src = _auto(
        "pass" if category else "pending",
        category,
        _src(result, "maps_discovery", "directory", default=""),
    )
    items.append(_item("id_category", "identity", "Category & primary service type", status=st, checked=ch, value=val, source=src))

    loc = " · ".join(filter(None, [address, major_city]))
    st, ch, val, src = _auto(
        "pass" if address or major_city else "pending",
        loc,
        _src(result, "maps_discovery", "directory", "nominatim", default=""),
    )
    items.append(_item("id_address", "identity", "Full address & major city", status=st, checked=ch, value=val, source=src))

    if phone_match is True:
        st, ch, val, src = "pass", True, phone, _src(result, "website", "maps_discovery", default="server")
    elif phone_match is False:
        st, ch, val, src = "warn", True, phone or "Mismatch", _src(result, "website", "maps_discovery", default="server")
    elif phone:
        st, ch, val, src = "warn", True, phone, _src(result, "maps_discovery", "directory", default="")
    else:
        st, ch, val, src = "pending", False, "", ""
    items.append(_item("id_phone", "identity", "Public phone (listing ↔ website)", status=st, checked=ch, value=val, source=src))

    claimed = profile.get("claimed")
    hours = profile.get("hours_present") or result.get("hours_present")
    if claimed is True and hours:
        st, ch, val = "pass", True, "Claimed · hours present"
    elif claimed is False:
        st, ch, val = "fail", False, "May be unclaimed"
    elif hours:
        st, ch, val = "warn", True, "Hours present"
    else:
        st, ch, val = "pending", False, ""
    items.append(
        _item(
            "id_claimed_hours",
            "identity",
            "Claimed status & opening hours",
            status=st,
            checked=ch,
            value=val,
            source=_src(result, "gbp", "maps_discovery", default=""),
        )
    )

    # --- 2. Website ---
    site = result.get("site") or web.get("url") or ""
    present = bool(web.get("present") or site)
    st, ch, val, src = _auto(
        "pass" if present else "fail",
        site or "No dedicated website",
        _src(result, "website", "social", "maps_discovery", default=""),
    )
    items.append(_item("web_present", "website", "Dedicated website (not social/marketplace only)", status=st, checked=ch, value=val, source=src))

    https_ok = bool(checks.get("Secure HTTPS"))
    seo_bits = [
        k
        for k, ok in (
            ("title", checks.get("Page title")),
            ("description", checks.get("Search description")),
            ("H1", checks.get("Main heading")),
            ("canonical", checks.get("Canonical link")),
            ("OG", checks.get("Social preview image")),
        )
        if ok
    ]
    st = "pass" if https_ok and len(seo_bits) >= 3 else ("warn" if present else "pending")
    items.append(
        _item(
            "web_seo",
            "website",
            "HTTPS & core SEO meta",
            status=st,
            checked=st in ("pass", "warn"),
            value=("HTTPS · " + ", ".join(seo_bits)) if present else "",
            source=_src(result, "website", default="server"),
        )
    )

    overflow = (rendered.get("mobile") or {}).get("overflow")
    viewport = checks.get("Mobile viewport")
    if overflow is False and viewport:
        st, ch, val = "pass", True, "Viewport OK · no overflow"
    elif overflow is True:
        st, ch, val = "fail", False, "Mobile horizontal overflow"
    elif viewport:
        st, ch, val = "warn", True, "Viewport meta present"
    else:
        st, ch, val = "pending" if not present else "warn", bool(present and viewport), ""
    items.append(
        _item(
            "web_mobile",
            "website",
            "Mobile viewport & no horizontal overflow",
            status=st,
            checked=ch,
            value=val,
            source=_src(result, "website_rendered", "website", default=""),
        )
    )

    cta = checks.get("Contact or order action") or signals.get("Phone or email")
    has_cta = (rendered.get("desktop") or {}).get("has_cta") or (rendered.get("mobile") or {}).get("has_cta")
    st = "pass" if cta or has_cta else ("fail" if present else "pending")
    items.append(
        _item(
            "web_cta",
            "website",
            "Clear CTA / contact / booking / menu journey",
            status=st,
            checked=st in ("pass", "warn"),
            value="CTA found" if (cta or has_cta) else "",
            source=_src(result, "website", "website_rendered", default="server"),
        )
    )

    perf = pagespeed.get("performance")
    seo_ps = pagespeed.get("seo")
    if isinstance(perf, int):
        st = "pass" if perf >= 70 else ("warn" if perf >= 45 else "fail")
        val = f"Perf {perf}" + (f" · SEO {seo_ps}" if isinstance(seo_ps, int) else "")
        if pagespeed.get("lcp"):
            val += f" · LCP {pagespeed['lcp']}"
        items.append(_item("web_pagespeed", "website", "PageSpeed mobile performance & SEO", status=st, checked=True, value=val, source="pagespeed"))
    else:
        items.append(_item("web_pagespeed", "website", "PageSpeed mobile performance & SEO", status="pending", checked=False, value="", source=""))

    alt_ok = checks.get("Image alt attributes")
    jsonld = signals.get("Business details in JSON-LD")
    if alt_ok and jsonld:
        st, ch, val = "pass", True, "Alts + JSON-LD"
    elif alt_ok is False:
        st, ch, val = "warn", True, "Missing image alts"
    elif jsonld:
        st, ch, val = "warn", True, "JSON-LD present"
    else:
        st, ch, val = "pending" if not present else "warn", False, ""
    items.append(
        _item(
            "web_trust",
            "website",
            "Image alts & JSON-LD business data",
            status=st,
            checked=ch,
            value=val,
            source=_src(result, "website", default="server"),
        )
    )

    shots = (rendered.get("screenshots") or {})
    items.append(
        _item(
            "web_visual",
            "website",
            "Desktop/mobile visual & customer-journey check",
            mode="manual",
            status="pass" if shots else "pending",
            checked=bool(shots),
            value=("Screenshots captured" if shots else "Review screenshots / journey"),
            source=_src(result, "website_rendered", default="") if shots else "manual",
        )
    )

    # --- 3. GBP ---
    core = sum(
        bool(profile.get(k))
        for k in ("categories", "address", "phone", "website", "hours_present", "description_present")
    )
    st = "pass" if core >= 5 else ("warn" if core >= 3 else ("pending" if not profile else "fail"))
    items.append(
        _item(
            "gbp_core",
            "gbp",
            "Complete GBP core fields",
            status=st,
            checked=st in ("pass", "warn"),
            value=f"{core}/6 core fields",
            source=_src(result, "gbp", default=""),
        )
    )

    rich = sum(
        [
            (profile.get("photo_count") or 0) >= 10,
            bool(profile.get("has_posts")),
            bool(profile.get("has_qa")),
            bool(profile.get("has_booking_or_menu")),
        ]
    )
    st = "pass" if rich >= 3 else ("warn" if rich >= 1 else ("pending" if not profile else "fail"))
    items.append(
        _item(
            "gbp_rich",
            "gbp",
            "Photos, posts, Q&A, booking/menu",
            status=st,
            checked=st in ("pass", "warn"),
            value=f"{rich}/4 rich signals · photos≈{profile.get('photo_count') or 0}",
            source=_src(result, "gbp", default=""),
        )
    )

    rating = profile.get("rating")
    total = profile.get("total_reviews") or 0
    if isinstance(rating, (int, float)):
        st = "pass" if rating >= 4.3 and total >= 10 else ("warn" if rating >= 3.8 else "fail")
        val = f"{rating} ★ · {total} reviews"
    else:
        st, val = "pending", ""
    items.append(
        _item(
            "gbp_rating",
            "gbp",
            "Star rating & review count",
            status=st,
            checked=st in ("pass", "warn"),
            value=val,
            source=_src(result, "gbp", "maps_discovery", default=""),
        )
    )

    days = quality.get("days_since_newest")
    last30 = quality.get("reviews_last_30d")
    if days is not None:
        st = "pass" if days <= 30 else ("warn" if days <= 90 else "fail")
        val = f"Newest {days}d ago · last30={last30}"
    else:
        st, val = "pending", ""
    items.append(
        _item(
            "gbp_velocity",
            "gbp",
            "Review recency & velocity",
            status=st,
            checked=st in ("pass", "warn"),
            value=val,
            source=_src(result, "gbp", default=""),
        )
    )

    reply = quality.get("reply_rate")
    low = quality.get("low_star_reply_rate")
    if reply is not None:
        st = "pass" if reply >= 0.5 else ("warn" if reply >= 0.2 else "fail")
        val = f"Reply {reply}" + (f" · low-star {low}" if low is not None else "")
    else:
        st, val = "pending", ""
    items.append(
        _item(
            "gbp_replies",
            "gbp",
            "Owner reply rate & low-star handling",
            status=st,
            checked=st in ("pass", "warn"),
            value=val,
            source=_src(result, "gbp", default=""),
        )
    )

    pos = quality.get("themes_positive") or []
    neg = quality.get("themes_negative") or []
    if pos or neg:
        st, ch, val = "pass", True, f"+{', '.join(pos[:3]) or '—'} / −{', '.join(neg[:3]) or '—'}"
    else:
        st, ch, val = "pending", False, ""
    items.append(
        _item(
            "gbp_themes",
            "gbp",
            "Praise & complaint themes",
            status=st,
            checked=ch,
            value=val,
            source=_src(result, "gbp", default=""),
        )
    )

    # --- 4. Social ---
    for platform, label in (
        ("instagram", "Instagram verified + engagement"),
        ("facebook", "Facebook page verified + recent posts"),
        ("tiktok", "TikTok verified + recent views"),
    ):
        p = profiles.get(platform) or {}
        if p.get("found"):
            eng = p.get("engagement") or {}
            bits = [str(p.get("handle") or platform)]
            if eng.get("followers") is not None:
                bits.append(f"{eng['followers']} followers")
            if eng.get("engagement_rate_pct") is not None:
                bits.append(f"{eng['engagement_rate_pct']}% eng")
            if eng.get("avg_views") is not None:
                bits.append(f"avg views {eng['avg_views']}")
            if eng.get("sampled_posts"):
                bits.append(f"{eng['sampled_posts']} posts")
            st = "pass" if (eng.get("sampled_posts") or 0) >= 1 else "warn"
            items.append(
                _item(
                    f"social_{platform}",
                    "social",
                    label,
                    status=st,
                    checked=True,
                    value=" · ".join(bits),
                    source=_src(result, "social", default="extension"),
                )
            )
        else:
            items.append(
                _item(
                    f"social_{platform}",
                    "social",
                    label,
                    status="fail" if p.get("reason") else "pending",
                    checked=False,
                    value=p.get("reason") or "",
                    source=_src(result, "social", default=""),
                )
            )

    items.append(
        _item(
            "social_dm",
            "social",
            "Enquiry / DM responsiveness check",
            mode="manual",
            status="pending",
            checked=False,
            value="Verify replies on a recent enquiry",
            source="manual",
        )
    )

    # --- 5. Visibility ---
    searches = city.get("city_searches") or []
    if searches:
        ranks = [s.get("rank") for s in searches]
        seen = [r for r in ranks if r]
        summary = ", ".join(
            f"{s.get('query')}: {'#' + str(s['rank']) if s.get('rank') else 'unseen'}"
            for s in searches[:3]
        )
        best = min(seen) if seen else None
        st = "pass" if best and best <= 5 else ("warn" if seen else "fail")
        items.append(
            _item(
                "vis_city",
                "visibility",
                "Multi-category city rankings",
                status=st,
                checked=True,
                value=summary,
                source=_src(result, "rankings", default=""),
            )
        )
    else:
        items.append(_item("vis_city", "visibility", "Multi-category city rankings", status="pending", checked=False, value="", source=""))

    comps = []
    for s in searches:
        for c in s.get("competitors") or []:
            name = c.get("name")
            if name and name not in comps:
                comps.append(name)
    st = "pass" if len(comps) >= 2 else ("warn" if comps else "pending")
    items.append(
        _item(
            "vis_competitors",
            "visibility",
            "Top local competitors identified",
            status=st,
            checked=st in ("pass", "warn"),
            value=", ".join(comps[:5]),
            source=_src(result, "rankings", default=""),
        )
    )

    metrics = grid.get("metrics") or {}
    if metrics:
        arp = metrics.get("arp")
        solv = metrics.get("solv_pct")
        st = "pass" if (solv or 0) >= 30 else ("warn" if (solv or 0) >= 10 else "fail")
        items.append(
            _item(
                "vis_grid",
                "visibility",
                "Local geo-grid rank map (ARP & SoLV)",
                status=st,
                checked=True,
                value=f"ARP {arp} · SoLV {solv}% · {metrics.get('total_pins')} pins",
                source=_src(result, "rankings", default=""),
            )
        )
    elif grid.get("skipped"):
        items.append(
            _item(
                "vis_grid",
                "visibility",
                "Local geo-grid rank map (ARP & SoLV)",
                status="warn",
                checked=True,
                value="Skipped (no coordinates)",
                source=_src(result, "rankings", default=""),
            )
        )
    else:
        items.append(_item("vis_grid", "visibility", "Local geo-grid rank map (ARP & SoLV)", status="pending", checked=False, value="", source=""))

    # --- 6. Offer ---
    if pitch.get("title"):
        items.append(
            _item(
                "offer_pitch",
                "offer",
                "Primary pitch angle from verified evidence",
                status="pass",
                checked=True,
                value=pitch.get("title") or "",
                source="server",
            )
        )
    else:
        items.append(
            _item(
                "offer_pitch",
                "offer",
                "Primary pitch angle from verified evidence",
                status="pending",
                checked=False,
                value="",
                source="",
            )
        )

    items.append(
        _item(
            "offer_verify",
            "offer",
            "Final source verification before outreach",
            mode="manual",
            status="pending",
            checked=False,
            value="Confirm sources & draft before sending",
            source="manual",
        )
    )

    # Apply overrides (manual ticks / notes)
    for item in items:
        ov = overrides.get(item["id"]) or {}
        if "checked" in ov and ov["checked"] is not None:
            item["checked"] = bool(ov["checked"])
            if ov.get("checked") and item["status"] == "pending":
                item["status"] = "pass"
            if ov.get("checked") is False and item["mode"] == "manual":
                item["status"] = "pending"
        if "note" in ov and ov["note"] is not None:
            item["note"] = str(ov["note"])[:1000]
        if ov.get("status"):
            item["status"] = ov["status"]

    checked_n = sum(1 for i in items if i["checked"])
    gaps = sum(1 for i in items if i["status"] in ("fail", "warn"))
    manual_left = sum(1 for i in items if i["mode"] == "manual" and not i["checked"])
    return {
        "sections": [{"id": sid, "title": title} for sid, title in SECTIONS],
        "items": items,
        "summary": {
            "total": len(items),
            "checked": checked_n,
            "gaps": gaps,
            "manual_left": manual_left,
            "overall_score": (scores.get("overall") or {}).get("value"),
        },
        "overrides": overrides,
    }


def apply_checklist_patch(checklist: dict, patches: list[dict]) -> dict:
    overrides = dict(checklist.get("overrides") or {})
    for patch in patches:
        item_id = patch.get("id")
        if not item_id:
            continue
        current = dict(overrides.get(item_id) or {})
        if "checked" in patch and patch["checked"] is not None:
            current["checked"] = patch["checked"]
        if "note" in patch and patch["note"] is not None:
            current["note"] = patch["note"]
        overrides[item_id] = current
    # Rebuild from last known result stored alongside checklist if present
    result = snapshot_result(checklist.get("_result") or {})
    built = build_checklist(result, overrides)
    built["_result"] = result
    return built


def checklist_to_markdown(checklist: dict) -> str:
    lines = ["# Fieldnote audit checklist", ""]
    summary = checklist.get("summary") or {}
    lines.append(
        f"Checked {summary.get('checked', 0)}/{summary.get('total', 0)} · "
        f"Gaps {summary.get('gaps', 0)} · Manual left {summary.get('manual_left', 0)}"
    )
    lines.append("")
    by_section: dict[str, list] = {}
    for item in checklist.get("items") or []:
        by_section.setdefault(item["section"], []).append(item)
    titles = {s["id"]: s["title"] for s in checklist.get("sections") or []}
    for sid, title in SECTIONS:
        rows = by_section.get(sid) or []
        if not rows:
            continue
        lines.append(f"## {titles.get(sid, title)}")
        for item in rows:
            mark = "x" if item.get("checked") else " "
            extra = []
            if item.get("value"):
                extra.append(str(item["value"]))
            if item.get("source"):
                extra.append(f"[{item['source']}]")
            if item.get("note"):
                extra.append(f"note: {item['note']}")
            suffix = f" — {' · '.join(extra)}" if extra else ""
            lines.append(f"- [{mark}] {item['label']}{suffix}")
        lines.append("")
    return "\n".join(lines)
