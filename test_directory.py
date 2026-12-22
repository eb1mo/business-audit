import os
import sqlite3
import tempfile
from contextlib import closing
from importlib.util import find_spec
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, skipUnless
from unittest.mock import patch

from directory import lookup, status
from engine.discovery import DirectoryQuery, lookup_directory


def Q(**kwargs):
    base = {
        "name": "",
        "area": "",
        "category": "",
        "website": "",
        "country": "np",
        "choice": "",
    }
    base.update(kwargs)
    return DirectoryQuery(base)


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

    async def test_lookup_directory_match(self):
        item = await lookup_directory({"name": "पाटन बेकरी", "country": "np"})
        self.assertEqual(item["address"], "River Road")
        self.assertEqual(item["social"], ["https://instagram.com/patanbread"])
        self.assertTrue(item["peers"])

    async def test_choices(self):
        self.assertEqual(status()["count"], "3")
        self.assertEqual(len(lookup(Q(name="Cake"))["choices"]), 2)
        self.assertIn("choices", lookup(Q(name="Bread")))
        self.assertIn("choices", lookup(Q(name="Patan Bread", area="Elsewhere")))
        item = lookup(Q(name="Cake", choice="way/5"))
        self.assertEqual(item["area"], "Kupandol")
        self.assertFalse(item["website"])

    async def test_no_match_and_no_db(self):
        self.assertIn("issue", lookup(Q(name="No match")))
        self.assertIn("issue", lookup(Q(name="Cake", country="us")))
        with patch.dict(os.environ, {"FIELDNOTE_DIRECTORY": "/missing-directory/file"}):
            self.assertEqual(status(), {})
