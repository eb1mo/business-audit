import os
import sqlite3
import tempfile
from contextlib import closing
from importlib.util import find_spec
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, skipUnless
from unittest.mock import patch

from audit import Prospect, build
from directory import lookup, status


@skipUnless(
    find_spec("osmium"), "install requirements-directory.txt for importer tests"
)
class DirectoryTests(IsolatedAsyncioTestCase):
    def setUp(self):
        from build_directory import populate

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        db = root / "directory.sqlite"
        self.enterContext(patch.dict(os.environ, {"FIELDNOTE_DIRECTORY": str(db)}))
        f = root / "fixture.osm"
        f.write_text(
            """<osm version="0.6">
          <node id="1" lat="27.68" lon="85.31">
            <tag k="name" v="Patan Bread"/><tag k="name:ne" v="पाटन बेकरी"/>
            <tag k="shop" v="bakery"/><tag k="contact:instagram" v="@patanbread"/>
            <tag k="addr:street" v="River Road"/><tag k="phone" v="123"/>
          </node>
          <node id="2" lat="27.681" lon="85.31"><tag k="place" v="suburb"/><tag k="name" v="Kupandol"/></node>
          <node id="3" lat="27.70" lon="85.32">
            <tag k="name" v="Cake"/><tag k="shop" v="bakery"/><tag k="website" v="cakes.example"/>
          </node>
          <way id="5"><nd ref="1"/><nd ref="2"/><tag k="name" v="Cake"/>
            <tag k="shop" v="bakery"/><tag k="website" v="https://facebook.com/test"/>
          </way></osm>""",
            encoding="utf-8",
        )
        with closing(sqlite3.connect(db)) as conn:
            populate(conn, f, "np")

    async def test_local_no_credit(self):
        p = Prospect(name="पाटन बेकरी", local=True)
        with (
            patch("audit.Search", side_effect=AssertionError),
            patch("audit.inspect_site", side_effect=AssertionError),
        ):
            d = await build(p, "unused")
        self.assertEqual(d["query"], "bakery in Kupandol")
        self.assertEqual(d["address"], "River Road")
        self.assertEqual(d["coverage"], {"total": 2, "sites": 1, "category": "bakery"})
        self.assertFalse(d["directory_fields"]["Website"])
        self.assertTrue(d["directory_fields"]["Phone"])
        self.assertEqual(d["social"], ["https://instagram.com/patanbread"])
        self.assertEqual(d["peers"], [{"name": "Cake", "url": "https://cakes.example"}])
        self.assertFalse(any(d["ranks"].values()))
        self.assertNotIn("latitude", str(d))

    async def test_choices(self):
        self.assertEqual(status()["count"], "3")
        self.assertEqual(len(lookup(Prospect(name="Cake"))["choices"]), 2)
        self.assertIn("choices", lookup(Prospect(name="Bread")))
        self.assertIn("choices", lookup(Prospect(name="Patan Bread", area="Elsewhere")))
        item = lookup(Prospect(name="Cake", choice="way/5"))
        self.assertEqual(item["area"], "Kupandol")
        self.assertFalse(item["website"])
        with patch("audit.inspect_site", return_value={}) as visit:
            report = await build(
                Prospect(name="Cake", local=True, choice="node/3"), None
            )
        visit.assert_called_once_with("https://cakes.example")
        self.assertEqual(report["osm"], "https://www.openstreetmap.org/node/3")

    async def test_no_match_and_no_db(self):
        with patch("audit.Search", side_effect=AssertionError):
            for p in [
                Prospect(name="No match", local=True),
                Prospect(name="Cake", local=True, country="us"),
            ]:
                self.assertTrue((await build(p, "unused"))["warnings"])
            with patch.dict(
                os.environ, {"FIELDNOTE_DIRECTORY": "/missing-directory/file"}
            ):
                self.assertEqual(status(), {})
                self.assertTrue((await build(p, "unused"))["warnings"])
