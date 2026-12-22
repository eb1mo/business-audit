"""Offline unit tests for Fieldnote v2 engine helpers."""

import unittest
from datetime import UTC, datetime, timedelta

from engine.discovery import expand_categories
from engine.gbp import gbp_strength, review_quality
from engine.rankings import compute_grid_metrics
from engine.site_audit import _score
from engine.socials import unwrap_bio_links
from engine.util import grid_points, parse_count, score_band
from engine import store


class UtilTests(unittest.TestCase):
    def test_parse_count(self):
        self.assertEqual(parse_count("4.2K"), 4200)
        self.assertEqual(parse_count("1.5M"), 1_500_000)
        self.assertEqual(parse_count("12,345"), 12345)

    def test_score_band(self):
        self.assertEqual(score_band(80), "Good enough")
        self.assertEqual(score_band(60), "Needs work")
        self.assertEqual(score_band(20), "Weak / Rebuild")

    def test_grid_points_odd(self):
        pts = grid_points(27.7, 85.3, 5, 5)
        self.assertEqual(len(pts), 25)
        center = next(p for p in pts if p["row"] == 2 and p["col"] == 2)
        self.assertAlmostEqual(center["lat"], 27.7, places=3)
        self.assertAlmostEqual(center["lng"], 85.3, places=3)

    def test_grid_even_bumped(self):
        pts = grid_points(0, 0, 4, 2)
        self.assertEqual(len(pts), 25)  # 4 -> 5


class CategoryTests(unittest.TestCase):
    def test_bakery_expansion(self):
        cats = expand_categories("Bakery")
        self.assertGreaterEqual(len(cats), 2)
        self.assertLessEqual(len(cats), 3)
        self.assertTrue(any("bakery" in c.lower() for c in cats))

    def test_unknown_category(self):
        cats = expand_categories("Custom Widget Shop")
        self.assertEqual(cats, ["Custom Widget Shop"])


class RankingMetricsTests(unittest.TestCase):
    def test_solv(self):
        pins = [
            {"rank": 1},
            {"rank": 2},
            {"rank": 10},
            {"rank": 21},
        ]
        m = compute_grid_metrics(pins)
        self.assertEqual(m["top3_pins"], 2)
        self.assertEqual(m["solv_pct"], 50.0)
        self.assertEqual(m["unseen_pins"], 1)


class ReviewQualityTests(unittest.TestCase):
    def test_themes_and_reply(self):
        today = datetime.now(UTC).date()
        reviews = [
            {
                "stars": 5,
                "text": "Amazing fresh bread and friendly staff, delicious!",
                "reply": "Thanks!",
                "date": today.isoformat(),
                "photos": 2,
            },
            {
                "stars": 2,
                "text": "Slow service and rude cashier, had to wait forever.",
                "reply": "",
                "date": (today - timedelta(days=40)).isoformat(),
                "photos": 0,
            },
            {
                "stars": 4,
                "text": "Great quality.",
                "reply": "Thanks!",
                "date": (today - timedelta(days=10)).isoformat(),
                "photos": 0,
            },
        ]
        q = review_quality(reviews)
        self.assertEqual(q["sample"], 3)
        self.assertIn("fresh", q["themes_positive"])
        self.assertTrue(any(t in q["themes_negative"] for t in ("slow", "rude", "wait")))
        self.assertAlmostEqual(q["reply_rate"], 2 / 3, places=2)
        self.assertEqual(q["low_star_reply_rate"], 0.0)

    def test_gbp_strength_rewards_complete(self):
        profile = {
            "categories": ["Bakery"],
            "address": "Kupandol",
            "phone": "123",
            "website": "https://example.com",
            "hours_present": True,
            "description_present": True,
            "photo_count": 20,
            "has_booking_or_menu": True,
            "has_posts": True,
            "has_qa": True,
            "claimed": True,
            "rating": 4.7,
            "total_reviews": 80,
        }
        quality = {"days_since_newest": 5, "reply_rate": 0.8, "sample": 10}
        s = gbp_strength(profile, quality)
        self.assertGreaterEqual(s["value"], 75)
        self.assertEqual(s["band"], "Good enough")


class WebsiteScoreTests(unittest.TestCase):
    def test_no_site_signals_weak(self):
        score = _score(
            {"error": "Could not read", "checks": {}, "signals": {}},
            {},
            {},
        )
        self.assertEqual(score["band"], "Weak / Rebuild")

    def test_strong_site(self):
        static = {
            "checks": {
                "Secure HTTPS": True,
                "Page title": True,
                "Mobile viewport": True,
                "Canonical link": True,
                "Search description": True,
                "Main heading": True,
                "Contact or order action": True,
                "Social preview image": True,
                "Image alt attributes": True,
            },
            "signals": {
                "Phone or email": True,
                "Address or directions": True,
                "Opening hours": True,
                "Menu, services or shop link": True,
                "Business details in JSON-LD": True,
            },
        }
        rendered = {
            "console_errors": 0,
            "mobile": {"overflow": False, "has_cta": True},
            "desktop": {"has_cta": True},
        }
        pagespeed = {"mobile": {"performance": 85, "seo": 95}}
        score = _score(static, rendered, pagespeed)
        self.assertGreaterEqual(score["value"], 75)


class BioUnwrapTests(unittest.IsolatedAsyncioTestCase):
    async def test_direct_site_passthrough(self):
        urls = await unwrap_bio_links("https://example-bakery.com/menu")
        self.assertEqual(urls, ["https://example-bakery.com/menu"])

    async def test_social_ignored(self):
        urls = await unwrap_bio_links("https://instagram.com/someone")
        self.assertEqual(urls, [])


class StoreTests(unittest.TestCase):
    def test_job_lifecycle(self):
        store.init()
        job_id = store.create_job({"name": "Test Co"})
        store.add_event(job_id, "progress", {"step": "discovery", "message": "hi"})
        store.update_job(job_id, status="running", step="discovery")
        job = store.get_job(job_id)
        self.assertEqual(job["status"], "running")
        self.assertEqual(job["input"]["name"], "Test Co")
        events = store.events_after(job_id, 0)
        self.assertEqual(events[0]["kind"], "progress")


if __name__ == "__main__":
    unittest.main()
