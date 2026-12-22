# Running without search credits

This experiment uses a regional file and open-source software to search by name on your computer. It works best for businesses that appear in the file with their website or contact details. Website checks still visit the public site, so they need a connection.

## Try Nepal

Use Python 3.12. From the project folder on the experiment branch, run the following commands.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-directory.txt
python build_directory.py --nepal
python -m uvicorn app:app --host 127.0.0.1 --port 3000
```

On Windows PowerShell use `.venv\Scripts\Activate.ps1` for activation. If another instance already uses 3000, choose 3012 instead. Open the corresponding localhost URL. **Local directory** should appear next to the name field. If you built the file with the app open, refresh the page.

* The download is about 400 MiB. Allow several minutes for the build. It uses a memory-backed location index, so start with a small region. The build stages a new file and replaces the existing index after success. Repeat the build when you need fresh data. No background updates run.
* For another region or a saved extract, run `python build_directory.py --file path/to/region.osm.pbf --country np`, replacing the country code as needed. Install one region at a time. `FIELDNOTE_DIRECTORY` can point both commands at the same custom SQLite file. The default is `data/places.sqlite`.
* Type a name in English or Nepali. Exact, unique matches proceed automatically. Choose a branch if multiple names appear. Add an area to prioritize matches or try a shorter spelling. Unlisted businesses still get guided checks. A directory lookup never spends SerpApi credits, even if a server key is configured.
* Check the linked source before pitching. An address may be incomplete. “Near” is an estimate using a named locality within roughly two kilometres. Ways use a representative node. Coordinates are used internally for proximity only. Peer suggestions are businesses in the same category with a listed site. They can be outside the area.
* Open the Google and Maps links to check visibility. Paste a clean ordered list of business names or site URLs, one per line excluding ads. The browser finds an exact normalized name or hostname and records the position. Duplicate matches need manual verification. An unsuccessful attempt leaves earlier observations in place. Enter up to ten most recent review dates, newest first, as YYYY-MM-DD values. The browser calculates recency and gaps relative to the audit date. Do not paste review text or reviewer identities.
* The original guided and optional SerpApi modes remain available under **Search setup**. Run `python -m unittest -v` with both requirements files installed for importer and regression tests.

## Nepal pilot

The [Geofabrik Nepal snapshot](https://download.geofabrik.de/asia/nepal/) yielded 104,747 named places under the importer’s category filters. These are map features and can include duplicate records, institutions and non-commercial amenities. Counts are from this build and may change after refresh.

| Field | Records |
| --- | ---: |
| Address, including partial addresses | 14,410 |
| Phone | 18,848 |
| Website after URL and platform filtering | 3,354 |
| At least one linked social profile | 479 |
| Category tagged as bakery | 620 |
| Bakery with a listed website | 9 |

For a smoke test, search for **UG Cakes**. Its listed site returned a homepage during the pilot. **Mandala Bakery Pvt. Ltd.** returned a directory listing and peer websites but the homepage could not be verified. **Himalayan Java** produced a branch chooser. Sites and listings change. A missing website field cannot support a claim that the business has no website.

## Alternatives considered

| Option | What it provides | Trade-off |
| --- | --- | --- |
| [OpenStreetMap extracts](https://download.geofabrik.de/asia/nepal/) with [pyosmium](https://docs.osmcode.org/pyosmium/latest/) and SQLite | Offline name and category search, tagged websites, phone numbers, social links and hours | Incomplete tags and uneven coverage. This branch implements this option. |
| [SearXNG](https://docs.searxng.org/dev/search_api) | Self-hosted web metasearch for candidate domains | Upstream engines can [throttle or block queries](https://docs.searxng.org/admin/searx.limiter). Aggregated ordering cannot establish Google rank. |
| [Overture Places](https://docs.overturemaps.org/guides/places/) with [DuckDB](https://docs.overturemaps.org/getting-data/duckdb/) | A second bulk source with website and social fields | Worth testing where OSM tags are sparse. Requires regional filtering, source licensing checks and deduplication. |
| [Public Nominatim](https://operations.osmfoundation.org/policies/nominatim/) | Interactive geocoding | The hosted service restricts bulk use and systematic POI searches. Regional extracts suit repeated local lookups. |

[Google Search policies](https://developers.google.com/search/docs/essentials/spam-policies#machine-generated-traffic) explicitly cover automated rank checking. The [Business Profile review endpoint](https://developers.google.com/my-business/reference/rest/v4/accounts.locations.reviews/list) requires authorization for a verified location. An open listing database cannot reproduce these results. Local mode leaves Google data unknown until you supply observations.

## Attribution and handling

The generated database contains © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) data under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/), extracted by Geofabrik for the Nepal download. Retain attribution and follow the licence if redistributing adapted data. Keep the index, source extract, keys and saved reports outside commits. The app is intended for personal use on a trusted computer.
