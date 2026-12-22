"""Build an atomic SQLite snapshot from a regional OpenStreetMap extract."""

import argparse
import json
import re
import shutil
import sqlite3
import tempfile
from collections import defaultdict
from contextlib import closing
from datetime import UTC, datetime
from math import cos, floor, radians
from pathlib import Path
from urllib.request import urlopen

import osmium

from directory import db_path, normalize
from website import PLATFORMS, SOCIAL, clean_url, domain_in

NEPAL = "https://download.geofabrik.de/asia/nepal-latest.osm.pbf"
FIELDS = ("shop", "craft", "office", "amenity", "tourism", "healthcare", "leisure")
SKIP = {
    "bench",
    "parking",
    "parking_space",
    "parking_entrance",
    "shelter",
    "drinking_water",
    "toilets",
    "place_of_worship",
    "waste_basket",
    "recycling",
    "atm",
    "public_building",
    "grave_yard",
    "fountain",
    "bicycle_parking",
    "post_box",
    "memorial",
    "viewpoint",
}
SCHEMA = """
CREATE TABLE places (
 id TEXT PRIMARY KEY, title TEXT, category TEXT, address TEXT, area TEXT,
 nearby_label TEXT, locality TEXT, website TEXT, phone TEXT, hours TEXT, social TEXT,
 latitude REAL, longitude REAL
);
CREATE TABLE names (name TEXT, id TEXT);
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT);
"""


def first(tags, *keys):
    return next((tags[k].strip() for k in keys if tags.get(k, "").strip()), "")


def url(value):
    value = value.split(";")[0].strip()
    return clean_url(value if "://" in value else "https://" + value) if value else ""


def position(obj):
    if obj.is_node():
        return obj.location.lat, obj.location.lon
    if obj.is_way():
        for node in obj.nodes:
            if node.location.valid():
                return node.lat, node.lon
    return None, None


class Localities:
    """Find a nearby named place when explicit address tags are absent."""

    def __init__(self):
        self.grid = defaultdict(list)

    def insert(self, lat, lon, title):
        self.grid[floor(lat * 20), floor(lon * 20)].append((lat, lon, title))

    def closest(self, lat, lon):
        if lat is None:
            return ""
        best, result = 2.0, ""
        x, y = floor(lat * 20), floor(lon * 20)
        for a in range(x - 1, x + 2):
            for b in range(y - 1, y + 2):
                for la, lo, title in self.grid.get((a, b), ()):
                    distance = (
                        111
                        * ((lat - la) ** 2 + ((lon - lo) * cos(radians(lat))) ** 2)
                        ** 0.5
                    )
                    if distance < best:
                        best, result = distance, title
        return result


def add(db, ref, tags, lat, lon, areas):
    label = first(tags, "name:en", "name")
    kind = first(tags, *FIELDS).split(";")[0]
    if not label or not kind or kind in SKIP or kind in {"yes", "no"}:
        return
    category = kind.replace("_", " ").casefold()
    street = " ".join(
        filter(None, [tags.get("addr:housenumber"), tags.get("addr:street")])
    )
    district = first(tags, "addr:neighbourhood", "addr:suburb", "addr:place")
    city = first(tags, "addr:city", "addr:town", "addr:village")
    address = first(tags, "addr:full") or ", ".join(
        dict.fromkeys(filter(None, [street, district, city, tags.get("addr:postcode")]))
    )
    nearby = areas.closest(lat, lon) if not district else ""
    area = district or nearby or city
    hint = (
        "Near " + nearby
        if nearby and normalize(nearby) not in normalize(address)
        else ""
    )
    website = url(first(tags, "contact:website", "website", "url"))
    social = []
    for network in ["facebook", "instagram", "tiktok", "linkedin", "youtube"]:
        value = first(tags, "contact:" + network, network)
        if not value:
            continue
        if re.fullmatch(r"@?[\w.-]+", value) and "." + network + ".com" not in value:
            value = (
                network
                + ".com/"
                + ("@" if network == "tiktok" else "")
                + value.lstrip("@")
            )
        link = url(value)
        if domain_in(link, SOCIAL):
            social.append(link)
    if domain_in(website, SOCIAL):
        social.append(website)
    if domain_in(website, PLATFORMS):
        website = ""
    db.execute(
        "INSERT INTO places VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            ref,
            label,
            category,
            address,
            area,
            hint,
            normalize(address + " " + city + " " + area),
            website,
            first(tags, "contact:phone", "phone"),
            tags.get("opening_hours", ""),
            json.dumps(list(dict.fromkeys(social))),
            lat,
            lon,
        ),
    )
    aliases = {
        normalize(value)
        for k in ["name", "name:en", "name:ne", "alt_name", "short_name"]
        for value in tags.get(k, "").split(";")
    }
    db.executemany(
        "INSERT INTO names VALUES (?,?)", [(alias, ref) for alias in aliases if alias]
    )


def populate(db, path, country):
    db.executescript(SCHEMA)
    areas = Localities()
    for obj in (
        osmium.FileProcessor(str(path), osmium.osm.NODE)
        .with_filter(osmium.filter.KeyFilter("place"))
        .with_filter(osmium.filter.KeyFilter("name", "name:en"))
    ):
        tags = dict(obj.tags)
        lat, lon = position(obj)
        if obj.is_node() and tags.get("place") in {
            "neighbourhood",
            "suburb",
            "town",
            "city",
            "village",
            "hamlet",
            "quarter",
        }:
            areas.insert(lat, lon, first(tags, "name:en", "name"))
    stream = (
        osmium.FileProcessor(str(path))
        .with_locations("sparse_mem_array")
        .with_filter(osmium.filter.KeyFilter("name", "name:en"))
        .with_filter(osmium.filter.KeyFilter(*FIELDS))
    )
    for obj in stream:
        tags = dict(obj.tags)
        lat, lon = position(obj)
        kind = {"n": "node", "w": "way", "r": "relation"}[obj.type_str()]
        add(db, f"{kind}/{obj.id}", tags, lat, lon, areas)
    db.execute("CREATE INDEX categories ON places(category)")
    count, sites = db.execute("SELECT count(*),sum(website!='') FROM places").fetchone()
    if not count:
        raise ValueError("No named places found. Keeping the prior directory.")
    db.executemany(
        "INSERT INTO metadata VALUES (?,?)",
        [
            ("country", country),
            ("count", str(count)),
            ("sites", str(sites)),
            ("built", datetime.now(UTC).date().isoformat()),
        ],
    )
    db.commit()
    print(
        f"{count:,} named places, {sites:,} website fields. Verify ownership before pitching."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--nepal",
        action="store_true",
        help="Download Nepal from Geofabrik and build the local directory",
    )
    source.add_argument("--file", type=Path, help="Local .osm.pbf or .osm file")
    parser.add_argument(
        "--country", default="np", help="Two-letter country code for --file"
    )
    args = parser.parse_args()
    country = args.country.lower()
    if not re.fullmatch("[a-z]{2}", country) or (args.nepal and country != "np"):
        parser.error("Use a two-letter country code. --nepal requires np.")
    target = db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        path = args.file
        if args.nepal:
            path = Path(tmp) / "nepal.osm.pbf"
            print("Downloading the Nepal extract from Geofabrik…", flush=True)
            with urlopen(NEPAL, timeout=90) as response, path.open("wb") as output:
                shutil.copyfileobj(response, output)
        stage = Path(tmp) / "places.sqlite"
        with closing(sqlite3.connect(stage)) as db:
            populate(db, path, country)
        stage.replace(target)


if __name__ == "__main__":
    main()
