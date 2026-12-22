import os
from unittest import TestCase
from unittest.mock import patch

from website import clean_url, connection, inspect_html, inspect_site

ROOT = "https://shop.example"
BODY = "<p>" + "Welcome to our shop. " * 6 + "</p>"


class UrlSafetyTests(TestCase):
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
            inspect_html("https://shop.example", "<div></div>")["checks"]["Main heading"]
        )


class ScanTests(TestCase):
    def scan(self, pages, rules=""):
        self.urls = []

        def fetch(url, deadline, robots):
            self.urls.append(url)
            if robots:
                return 200, "", rules.encode()
            page = pages[url.removeprefix(ROOT)]
            if isinstance(page, tuple):
                return page
            return 200, "", (BODY + page).encode()

        with patch("website.request", side_effect=fetch), patch("website.time.sleep"):
            return inspect_site(ROOT + "/")

    def test_page_budget_and_sources(self):
        report = self.scan(
            {
                "/": """<a href="/about">About us</a>
                <a href="/services">Services</a><a href="/book">Book</a>
                <a href="https://other.example/contact">Contact</a>
                <a href="/contact?delete=1">Contact</a>
                <a href="/contact">Contact</a>""",
                "/contact": """<script type="application/ld+json">bad</script>
                <script type="application/ld+json">{"@graph":[{"@type":"Bakery",
                "telephone":"+977 9876543210","sameAs":["https://instagram.com/shop",{}],
                "openingHours":"Mo-Fr 09:00-17:00"}]}</script>""",
                "/book": (404, "", b""),
                "/services": '<a href="mailto:shop@shop.example">Email</a>',
            }
        )
        self.assertEqual(len(report["pages"]), 4)
        self.assertEqual(report["pages"][2]["error"], "HTTP 404")
        self.assertEqual(report["sources"]["Opening hours"], ROOT + "/contact")
        self.assertIsNone(report["signals"]["Address or directions"])
        self.assertEqual(report["social"], ["https://instagram.com/shop"])
        self.assertIn("shop@shop.example", report["contacts"])

    def test_blocked_home(self):
        report = self.scan({}, "User-agent: *\nDisallow: /")
        self.assertIn("robots.txt", report["error"])
        self.assertNotIn("checks", report)
        self.assertEqual(self.urls, [ROOT + "/robots.txt"])

    def test_redirects_recheck_scope_and_robots(self):
        report = self.scan(
            {
                "/": '<a href="/contact">Contact</a><a href="/menu">Menu</a>',
                "/contact": (301, "/blocked/data", b""),
                "/menu": (302, "https://other.example/menu", b""),
            },
            "User-agent: Fieldnote\nDisallow: /blocked/*",
        )
        self.assertEqual(len(self.urls), 4)
        self.assertIn("robots.txt", report["pages"][1]["error"])
        self.assertIn("scope", report["pages"][2]["error"])

    def test_stop_after_rate_limit(self):
        report = self.scan(
            {
                "/": '<a href="/contact">Contact</a><a href="/menu">Menu</a>',
                "/contact": (429, "", b""),
            }
        )
        self.assertEqual(len(report["pages"]), 2)
        self.assertIsNone(report["signals"]["Opening hours"])
