"""Read the local OSM directory. No search requests leave this process."""

import json
import os
import sqlite3
import unicodedata
from contextlib import closing
from math import cos, radians
from pathlib import Path

from website import host


def db_path():
    return Path(
        os.getenv("FIELDNOTE_DIRECTORY")
        or Path(__file__).with_name("data") / "places.sqlite"
    )


def normalize(text):
    # Keep vowel marks in names written in Devanagari.
    return "".join(
        c
        for c in unicodedata.normalize("NFC", text.casefold())
        if c.isalnum() or unicodedata.category(c).startswith("M")
    )


def connect():
    db = sqlite3.connect(db_path().resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def metadata(db):
    return dict(db.execute("SELECT key, value FROM metadata"))


def status():
    try:
        with closing(connect()) as db:
            return metadata(db)
    except sqlite3.Error:
        return {}


def matches(db, name, area):
    term = normalize(name)
    if not term:
        return []
    locality = normalize(area)
    # Exact name, then prefix, then substring. Do not discard entries with
    # incomplete address tags, but require confirmation for a location mismatch.
    query = """
        SELECT p.*, MIN(CASE WHEN n.name=:term THEN 0
                             WHEN n.name LIKE :prefix THEN 1 ELSE 2 END) AS quality,
               (instr(p.locality,:area)>0) AS nearby
          FROM names n JOIN places p ON p.id=n.id
         WHERE n.name LIKE :pattern
         GROUP BY p.id
         ORDER BY nearby DESC, quality, length(p.title), p.id LIMIT 21
    """
    pattern = "%" + term + "%" if len(term) >= 3 else term
    return db.execute(
        query, {"term": term, "area": locality, "prefix": term + "%", "pattern": pattern}
    ).fetchall()


def peers(db, entry, category, website):
    exclude = {host(entry["website"]), host(website)}
    candidates = db.execute(
        """
        SELECT title, website, latitude, longitude FROM places
        WHERE category=? AND id!=? AND title!=?
    """,
        (category, entry["id"], entry["title"]),
    )

    def distance(row):
        if row["latitude"] is None or entry["latitude"] is None:
            return float("inf")
        dy = row["latitude"] - entry["latitude"]
        dx = (row["longitude"] - entry["longitude"]) * cos(radians(entry["latitude"]))
        return dx * dx + dy * dy

    rows = sorted(candidates, key=distance)
    nearby = [r for r in rows if distance(r) <= (3 / 111) ** 2]
    coverage = {
        "total": len(nearby),
        "sites": sum(bool(r["website"]) for r in nearby),
        "category": category,
    } if nearby else None
    result = []
    for row in rows:
        domain = host(row["website"])
        if domain and domain not in exclude:
            result.append({"name": row["title"], "url": row["website"]})
            exclude.add(domain)
        if len(result) == 3:
            break
    return result, coverage


def lookup(p):
    with closing(connect()) as db:
        info = metadata(db)
        if p.country != info["country"]:
            return {
                "issue": f"The installed directory covers {info['country'].upper()} only."
            }
        rows = matches(db, p.name, p.area)
        if not rows:
            return {
                "issue": "No directory match. Try a shorter name or enter the business website."
            }
        match = next((r for r in rows[:20] if r["id"] == p.choice), None)
        if (
            not p.choice
            and len(rows) == 1
            and rows[0]["nearby"]
            and rows[0]["quality"] == 0
        ):
            match = rows[0]
        if match is None:
            return {
                "choices": [
                    {
                        "choice": r["id"],
                        "title": r["title"],
                        "address": " · ".join(
                            filter(
                                None,
                                [
                                    r["category"],
                                    r["address"],
                                    r["nearby_label"],
                                    r["id"],
                                ],
                            )
                        ),
                    }
                    for r in rows[:20]
                ],
                "directory": info,
                "more": len(rows) > 20,
            }
        item = dict(match)
        item["social"] = json.loads(item["social"])
        item["source_url"] = "https://www.openstreetmap.org/" + item["id"]
        item["info"] = info
        item["peers"], item["coverage"] = peers(
            db, match, (p.category or item["category"]).casefold(), p.website
        )
        for field in ["latitude", "longitude", "locality", "nearby", "quality"]:
            item.pop(field)
        return item
