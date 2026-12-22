"""Pydantic contracts for jobs, extension ingest, and checklist patches."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class JobInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=150)
    area: str = Field(default="", max_length=140)
    category: str = Field(default="", max_length=90)
    website: str = Field(default="", max_length=2048)
    country: str = Field(default="np", pattern="^[a-z]{2}$")
    instagram: str = Field(default="", max_length=300)
    facebook: str = Field(default="", max_length=300)
    tiktok: str = Field(default="", max_length=300)
    grid_size: int = Field(default=5, ge=3, le=7)
    grid_radius_km: float = Field(default=5.0, ge=0.5, le=25)
    choice: str = Field(default="", max_length=500)
    collection_mode: Literal["extension", "fallback"] = "extension"


class ResolveBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str = Field(default="continue", max_length=40)
    choice: str | None = Field(default=None, max_length=500)


class ChecklistItemPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=80)
    checked: bool | None = None
    note: str | None = Field(default=None, max_length=1000)


class ChecklistPatchPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[ChecklistItemPatch] = Field(default_factory=list, max_length=80)


class MapsDiscoveryPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    name: str = ""
    category: str = ""
    phone: str = ""
    address: str = ""
    website: str = ""
    rating: float | None = None
    reviews: int | None = None
    hours_present: bool | None = None
    photo_count: int | None = None
    description: str = ""
    lat: float | None = None
    lng: float | None = None
    maps_url: str = ""
    matched: bool = False
    candidates: list[dict[str, Any]] = Field(default_factory=list)


class GbpReviewItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    stars: float | None = None
    relative: str = ""
    text: str = ""
    reply: str = ""
    photos: int = 0
    date: str | None = None


class GbpPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    profile: dict[str, Any] = Field(default_factory=dict)
    reviews: list[GbpReviewItem] = Field(default_factory=list, max_length=60)


class SocialProfilePayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    found: bool = False
    url: str = ""
    platform: str = ""
    handle: str = ""
    bio: str = ""
    followers: str | int | None = None
    posts_count: str | int | None = None
    following: str | int | None = None
    total_likes: str | int | None = None
    links: list[str] = Field(default_factory=list)
    recent_posts: list[dict[str, Any]] = Field(default_factory=list)
    websites: list[str] = Field(default_factory=list)
    reason: str = ""


class SocialPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    profiles: dict[str, SocialProfilePayload | dict[str, Any]] = Field(default_factory=dict)


class WebsiteRenderedPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    url: str = ""
    desktop: dict[str, Any] = Field(default_factory=dict)
    mobile: dict[str, Any] = Field(default_factory=dict)
    console_errors: int = 0
    http_errors: int = 0
    screenshots: dict[str, str] = Field(default_factory=dict)
    # base64 data URLs or raw base64 for desktop/mobile
    screenshot_desktop_b64: str = ""
    screenshot_mobile_b64: str = ""


class CitySearchItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    query: str = ""
    category: str = ""
    rank: int | None = None
    depth: int = 0
    listings: list[dict[str, Any]] = Field(default_factory=list)
    competitors: list[dict[str, Any]] = Field(default_factory=list)


class CityRankingsPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    city_searches: list[CitySearchItem] = Field(default_factory=list)


class GeoGridPin(BaseModel):
    model_config = ConfigDict(extra="allow")
    row: int = 0
    col: int = 0
    lat: float
    lng: float
    rank: int | None = None
    seen: bool = False
    top3: list[dict[str, Any]] = Field(default_factory=list)
    listings: list[dict[str, Any]] = Field(default_factory=list)
    error: str = ""


class GeoGridPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    category: str = ""
    size: int = 5
    radius_km: float = 5.0
    center: dict[str, float] = Field(default_factory=dict)
    pins: list[GeoGridPin] = Field(default_factory=list)


class ProgressPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step: str = Field(default="", max_length=40)
    message: str = Field(default="", max_length=500)
    current: int | None = None
    total: int | None = None


class FailPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(default="Extension collection failed", max_length=2000)


class PromptPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=80)
    type: Literal["choice", "continue"] = "continue"
    message: str = Field(default="", max_length=500)
    candidates: list[dict[str, Any]] = Field(default_factory=list, max_length=20)


class IngestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    section: Literal[
        "maps_discovery",
        "gbp",
        "social",
        "website_rendered",
        "city_rankings",
        "geo_grid",
    ]
    data: dict[str, Any] = Field(default_factory=dict)
    source: Literal["extension", "serpapi", "manual"] = "extension"


class ManualBundlePayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    name: str = Field(default="", max_length=150)
    area: str = Field(default="", max_length=140)
    category: str = Field(default="", max_length=90)
    website: str = Field(default="", max_length=2048)
    country: str = Field(default="np", pattern="^[a-z]{2}$")
    instagram: str = Field(default="", max_length=300)
    facebook: str = Field(default="", max_length=300)
    tiktok: str = Field(default="", max_length=300)
    grid_size: int = Field(default=5, ge=3, le=7)
    grid_radius_km: float = Field(default=5.0, ge=0.5, le=25)
    maps_discovery: dict[str, Any] | None = None
    gbp: dict[str, Any] | None = None
    social: dict[str, Any] | None = None
    website_rendered: dict[str, Any] | None = None
    city_rankings: dict[str, Any] | None = None
    geo_grid: dict[str, Any] | None = None
