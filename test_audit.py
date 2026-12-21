import os
from datetime import date
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import patch

import httpx

from app import app
from audit import Prospect, Search, assess, choose, listing_match, review_summary
from website import clean_url, connection, inspect_html


class PipelineTests(IsolatedAsyncioTestCase):
    async def test_name_to_report(self):
        place = {
            "title": "Bread House",
            "type": "Bakery",
            "address": "Kupandol, Lalitpur, Nepal",
            "data_id": "data",
            "place_id": "ChIJabc",
            "data_cid": "123",
            "website": "https://bread.example",
        }
        peer = {"title": "Cakes", "website": "https://cakes.example", "data_id": "yy"}

        async def search(label, engine, **params):
            if label == "Business lookup":
                return {"place_results": place}
            if label == "Maps ranking":
                self.assertEqual(params["q"], "Bakery in Kupandol")
                return {"local_results": [{"ad": True}, peer, place]}
            if label == "Search ranking":
                return {
                    "local_results": {"places": [{"place_id": "123", "position": 1}]},
                    "organic_results": [
                        {"link": "https://www.bread.example/menu", "position": 5}
                    ],
                }
            if engine == "google_maps_reviews":
                self.assertEqual(params, {"sort_by": "newestFirst", "data_id": "data"})
                return {"reviews": [{"iso_date": "2025-01-01T00:00:00Z"}]}
            return {"organic_results": [{"link": "https://tiktok.com/@bread"}]}

        with patch(
            "audit.inspect_site", return_value={"contacts": ["hello@bread.example"]}
        ):
            d = await assess(Prospect(name="Bread House"), search, [])
        self.assertEqual([r["value"] for r in d["ranks"].values()], [2, 1, 5])
        self.assertEqual(d["peers"][0]["name"], "Cakes")
        self.assertEqual(d["reviews"]["latest"], "2025-01-01")
        self.assertEqual(d["social"], ["https://tiktok.com/@bread"])

    async def test_no_website(self):
        async def search(label, engine, **params):
            if label == "Business lookup":
                return {
                    "place_results": {
                        "title": "Bread",
                        "type": "Bakery",
                        "address": "Patan",
                        "website": "https://facebook.com/bread",
                    }
                }
            if label == "Peer websites":
                return {
                    "organic_results": [
                        {"link": "https://cakes.example", "title": "Cakes"}
                    ]
                }
            return {}

        d = await assess(Prospect(name="Bread"), search, [])
        self.assertFalse(d["site"])
        self.assertIsNone(d["ranks"]["Organic"])
        self.assertTrue(d["peers"])
        self.assertTrue(d["warnings"])

    async def test_key_error_redacted(self):
        warnings = []
        transport = httpx.MockTransport(
            lambda request: httpx.Response(401, text=str(request.url))
        )
        async with httpx.AsyncClient(transport=transport) as client:
            result = await Search(client, "hidden-test-key", "np", warnings)(
                "Maps", "google_maps", q="Bakery"
            )
        self.assertFalse(result)
        self.assertTrue(warnings)
        self.assertNotIn("hidden-test-key", str(warnings))


class Checks(TestCase):
    def test_branch(self):
        a, b = [{"title": "Bread", "place_id": i} for i in ["first", "second"]]
        self.assertIsNone(choose("Bread", [a, b], ""))
        self.assertEqual(choose("Bread", [a, b], "second"), b)
        self.assertFalse(listing_match(a, b))

    def test_partial_dates(self):
        dates = [
            {"iso_date": x} for x in ["2025-03-02", "2025-02-01", "bad", "2025-01-01"]
        ]
        stats = review_summary(dates, date(2025, 3, 3))
        self.assertEqual((stats["gap"], stats["days"]), (31, 1))
        self.assertFalse(stats["complete"])
        self.assertFalse(review_summary([], date.today()))

    def test_public_only(self):
        for url in [
            "http://127.0.0.1",
            "file:///etc/hosts",
            "http://localhost",
            "https://user@bad.example",
            "http://a.example:5000",
            "http://[::1]",
        ]:
            self.assertFalse(clean_url(url))
        with (
            patch.dict(os.environ, {"FIELDNOTE_PUBLIC_PROXY": ""}),
            patch("socket.getaddrinfo", return_value=[(0, 0, 0, 0, ("10.0.0.1", 443))]),
            self.assertRaises(ValueError),
        ):
            connection("https://private.example")

    def test_markup(self):
        result = inspect_html(
            "https://shop.example",
            '<title>Shop</title><img alt=""><img><a href="tel:123">Call</a><a href="https://instagram.com/shop/">Social</a><p>'
            + "text " * 30
            + "</p>",
        )
        self.assertEqual(result["contacts"], ["123"])
        self.assertTrue(result["checks"]["Contact or order action"])
        self.assertEqual(result["missing"], 1)
        self.assertIsNone(
            inspect_html("https://shop.example", "<div></div>")["checks"][
                "Main heading"
            ]
        )


class ApiTest(IsolatedAsyncioTestCase):
    async def test_guided(self):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.post("/audit", json={"name": "Test"})
            self.assertEqual(response.status_code, 403)
            headers = {"X-Fieldnote": "audit"}
            response = await client.post(
                "/audit", json={"name": "   "}, headers=headers
            )
            self.assertEqual(response.status_code, 422)
            response = await client.post(
                "/audit", json={"name": "Test", "manual": True}, headers=headers
            )
            report = response.json()
            self.assertEqual(report["mode"], "Guided")
            self.assertFalse(report["matched"])
