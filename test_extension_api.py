"""API tests for extension ingest, checklist, and auth."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

import httpx

# Point data dir before importing app
_TMP = tempfile.TemporaryDirectory()
os.environ["FIELDNOTE_DATA"] = _TMP.name
os.environ["FIELDNOTE_EXTENSION_TOKEN"] = "test-token-123"

from app import app  # noqa: E402
from engine.auth import get_extension_token
from engine.checklist import apply_checklist_patch, attach_checklist, build_checklist
from engine import store  # noqa: E402


class ChecklistUnitTests(IsolatedAsyncioTestCase):
    def test_autofill_and_override(self):
        result = {
            "matched": True,
            "name": "Bread House",
            "category": "Bakery",
            "address": "Kupandol",
            "major_city": "Lalitpur",
            "phone": "9876543210",
            "phone_match": True,
            "site": "https://bread.example",
            "sources": {"maps_discovery": "extension", "website": "server"},
            "website": {
                "present": True,
                "url": "https://bread.example",
                "static": {
                    "checks": {
                        "Secure HTTPS": True,
                        "Page title": True,
                        "Mobile viewport": True,
                        "Search description": True,
                        "Main heading": True,
                        "Contact or order action": True,
                        "Image alt attributes": True,
                        "Canonical link": True,
                        "Social preview image": True,
                    },
                    "signals": {
                        "Phone or email": True,
                        "Address or directions": True,
                        "Opening hours": True,
                        "Menu, services or shop link": True,
                        "Business details in JSON-LD": True,
                    },
                },
                "rendered": {"mobile": {"overflow": False, "has_cta": True}, "desktop": {"has_cta": True}, "screenshots": {"desktop": "/x.png"}},
                "pagespeed": {"mobile": {"performance": 80, "seo": 90, "lcp": "2.1 s"}},
                "score": {"value": 80, "band": "Good enough"},
            },
            "gbp": {
                "profile": {
                    "categories": ["Bakery"],
                    "address": "Kupandol",
                    "phone": "123",
                    "website": "https://bread.example",
                    "hours_present": True,
                    "description_present": True,
                    "photo_count": 20,
                    "has_posts": True,
                    "has_qa": True,
                    "has_booking_or_menu": True,
                    "claimed": True,
                    "rating": 4.6,
                    "total_reviews": 40,
                },
                "quality": {
                    "days_since_newest": 5,
                    "reply_rate": 0.8,
                    "low_star_reply_rate": 1,
                    "reviews_last_30d": 3,
                    "themes_positive": ["fresh"],
                    "themes_negative": [],
                    "sample": 10,
                },
                "score": {"value": 80, "band": "Good enough"},
            },
            "social": {
                "profiles": {
                    "instagram": {
                        "found": True,
                        "handle": "bread",
                        "engagement": {"followers": 1000, "sampled_posts": 5, "engagement_rate_pct": 2},
                    },
                    "facebook": {"found": False, "reason": "Not found"},
                    "tiktok": {"found": False, "reason": "Not found"},
                }
            },
            "rankings": {
                "city": {
                    "city_searches": [
                        {"query": "bakery in Lalitpur", "rank": 2, "competitors": [{"name": "Peer"}]}
                    ]
                },
                "grid": {"metrics": {"arp": 4.0, "solv_pct": 40, "total_pins": 9}},
                "score": {"value": 70, "band": "Needs work"},
            },
            "pitch": {"title": "Website optimization"},
            "scores": {"overall": {"value": 75}},
            "hours_present": True,
        }
        cl = build_checklist(result, {})
        self.assertGreaterEqual(cl["summary"]["checked"], 10)
        identity = next(i for i in cl["items"] if i["id"] == "id_match")
        self.assertTrue(identity["checked"])
        self.assertEqual(identity["source"], "extension")
        patched = apply_checklist_patch(
            {**cl, "_result": result},
            [{"id": "offer_verify", "checked": True, "note": "Verified"}],
        )
        item = next(i for i in patched["items"] if i["id"] == "offer_verify")
        self.assertTrue(item["checked"])
        self.assertEqual(item["note"], "Verified")

    def test_attach_checklist_is_json_serializable(self):
        result = {"name": "Bread House", "matched": True, "warnings": [], "sources": {}}
        attach_checklist(result)
        dumped = json.dumps(result)
        loaded = json.loads(dumped)
        self.assertIn("checklist", loaded)
        self.assertNotIn("checklist", loaded["checklist"]["_result"])
        patched = apply_checklist_patch(
            loaded["checklist"],
            [{"id": "offer_verify", "checked": True, "note": "Verified"}],
        )
        json.dumps({"result": {**loaded, "checklist": patched}})


class ExtensionApiTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        store.init()
        self.token = get_extension_token()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        )

    async def asyncTearDown(self):
        await self.client.aclose()

    def headers(self, bearer=True):
        h = {"X-Fieldnote": "audit", "Sec-Fetch-Site": "same-origin"}
        if bearer:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    async def test_pair_info_allows_extension_origin(self):
        denied = await self.client.get(
            "/api/ext/pair-info",
            headers={"Sec-Fetch-Site": "cross-site", "Origin": "https://evil.example"},
        )
        self.assertEqual(denied.status_code, 403)
        allowed = await self.client.get(
            "/api/ext/pair-info",
            headers={
                "Sec-Fetch-Site": "cross-site",
                "Origin": "chrome-extension://abcdefghijklmnop",
            },
        )
        self.assertEqual(allowed.status_code, 200)
        self.assertTrue(allowed.json().get("token"))

    async def test_ext_fail_marks_job_failed(self):
        with patch("engine.pipeline.lookup_directory", new=AsyncMock(return_value=None)), patch(
            "engine.pipeline.resolve_location",
            new=AsyncMock(
                return_value={
                    "locality": "Kupandol",
                    "major_city": "Lalitpur",
                    "lat": 27.68,
                    "lng": 85.31,
                    "categories": ["bakery"],
                }
            ),
        ):
            created = await self.client.post(
                "/jobs",
                json={"name": "Fail Co", "collection_mode": "extension"},
                headers=self.headers(bearer=False),
            )
        job_id = created.json()["id"]
        failed = await self.client.post(
            f"/api/ext/jobs/{job_id}/fail",
            headers=self.headers(),
            json={"message": "Extension not paired"},
        )
        self.assertEqual(failed.status_code, 200)
        job = store.get_job(job_id)
        self.assertEqual(job["status"], "failed")
        self.assertEqual(job["error"], "Extension not paired")

    async def test_reject_unauthenticated_ext_post(self):
        r = await self.client.post(
            "/api/ext/jobs/from-bundle",
            json={"name": "X"},
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(r.status_code, 401)

    async def test_same_origin_jobs_still_work(self):
        with patch("engine.pipeline.lookup_directory", new=AsyncMock(return_value=None)), patch(
            "engine.pipeline.resolve_location",
            new=AsyncMock(
                return_value={
                    "locality": "Kupandol",
                    "major_city": "Lalitpur",
                    "lat": 27.68,
                    "lng": 85.31,
                    "categories": ["bakery"],
                }
            ),
        ):
            r = await self.client.post(
                "/jobs",
                json={"name": "Bread House", "collection_mode": "extension"},
                headers=self.headers(bearer=False),
            )
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertIn("id", data)
        self.assertIn("collection_plan", data)

    async def test_ingest_finalize_flow(self):
        with patch("engine.pipeline.lookup_directory", new=AsyncMock(return_value=None)), patch(
            "engine.pipeline.resolve_location",
            new=AsyncMock(
                return_value={
                    "locality": "Kupandol",
                    "major_city": "Lalitpur",
                    "lat": 27.68,
                    "lng": 85.31,
                    "categories": ["bakery"],
                }
            ),
        ):
            created = await self.client.post(
                "/jobs",
                json={"name": "Bread House", "area": "Kupandol", "category": "Bakery"},
                headers=self.headers(bearer=False),
            )
        job_id = created.json()["id"]
        ingest = await self.client.post(
            f"/api/ext/jobs/{job_id}/ingest",
            headers=self.headers(),
            json={
                "section": "maps_discovery",
                "data": {
                    "name": "Bread House",
                    "category": "Bakery",
                    "address": "Kupandol",
                    "phone": "9876543210",
                    "website": "https://bread.example",
                    "rating": 4.5,
                    "reviews": 20,
                    "hours_present": True,
                    "photo_count": 12,
                    "lat": 27.68,
                    "lng": 85.31,
                    "maps_url": "https://maps.google.com/?cid=1",
                    "matched": True,
                },
                "source": "extension",
            },
        )
        self.assertEqual(ingest.status_code, 200)
        body = ingest.json()
        self.assertTrue(body["ok"])
        self.assertTrue(any(t["type"] == "gbp" for t in body["next_tasks"]))

        with patch(
            "engine.pipeline.audit_website_hybrid",
            new=AsyncMock(
                return_value={
                    "present": True,
                    "url": "https://bread.example",
                    "static": {"checks": {"Secure HTTPS": True}, "signals": {}},
                    "rendered": {},
                    "pagespeed": {},
                    "score": {"value": 60, "band": "Needs work", "details": []},
                    "phone_match": True,
                }
            ),
        ), patch("engine.pipeline.serpapi_available", return_value=False):
            fin = await self.client.post(
                f"/api/ext/jobs/{job_id}/finalize",
                headers=self.headers(),
            )
        self.assertEqual(fin.status_code, 200)
        result = fin.json()["result"]
        self.assertFalse(result["partial"])
        self.assertIn("checklist", result)
        self.assertIn("scores", result)

        patch_r = await self.client.patch(
            f"/jobs/{job_id}/checklist",
            headers=self.headers(bearer=False),
            json={"items": [{"id": "offer_verify", "checked": True, "note": "ok"}]},
        )
        self.assertEqual(patch_r.status_code, 200)
        item = next(i for i in patch_r.json()["items"] if i["id"] == "offer_verify")
        self.assertTrue(item["checked"])

    async def test_from_bundle(self):
        with patch(
            "engine.pipeline.audit_website_hybrid",
            new=AsyncMock(
                return_value={
                    "present": False,
                    "url": "",
                    "score": {"value": 0, "band": "No website", "details": []},
                }
            ),
        ), patch("engine.pipeline.lookup_directory", new=AsyncMock(return_value=None)), patch(
            "engine.pipeline.resolve_location",
            new=AsyncMock(
                return_value={
                    "locality": "X",
                    "major_city": "Y",
                    "lat": 1,
                    "lng": 2,
                    "categories": ["bakery"],
                }
            ),
        ), patch("engine.pipeline.serpapi_available", return_value=False):
            r = await self.client.post(
                "/api/ext/jobs/from-bundle",
                headers=self.headers(),
                json={
                    "name": "Bundle Co",
                    "maps_discovery": {
                        "name": "Bundle Co",
                        "matched": True,
                        "address": "Somewhere",
                        "lat": 1,
                        "lng": 2,
                    },
                },
            )
        self.assertEqual(r.status_code, 200)
        self.assertIn("report_url", r.json())
