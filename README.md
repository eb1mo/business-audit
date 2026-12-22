# Fieldnote

Run a free audit by entering a business name or public website. Fieldnote looks up names in a local OpenStreetMap index, checks published listing fields and compares nearby businesses in the same category. It scans a listed or supplied site automatically. Use the [checklist](CHECKLIST.md) for follow-up observations.

## Run with Docker

```sh
# One-time Nepal index setup, also used for refreshes. Skip for website-only scans.
docker compose run --rm --build directory
docker compose up --build -d --wait
```

Open [Fieldnote](http://127.0.0.1:3000). Try **UG Cakes**, or paste a domain to scan it directly. The importer downloads about 400 MiB and builds `data/places.sqlite` on the host. Only the importer writes to this folder. The application reads it on each lookup. See [data coverage and other regions](OPEN_DATA.md).

## Run locally

Use Python 3.12 and a modern browser.

```sh
git clone https://github.com/eb1mo/business-audit.git
cd business-audit
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-directory.txt
# Skip the next command if data/places.sqlite is already available.
python build_directory.py --nepal
python -m uvicorn app:app --host 127.0.0.1 --port 3000
```

On Windows PowerShell, replace the activation command with `.venv\Scripts\Activate.ps1`. Open [Fieldnote](http://127.0.0.1:3000). Run the offline test suite with `python -m unittest -v`.

## Choose a workflow

**Automatic, free by default** — Paste a domain to bypass search, or enter a name to use the installed index. Confirm ambiguous matches. If a website is missing, add it under Location, category & website. The report distinguishes fields absent from the index, missing HTML signals and inaccessible pages. The peer count uses other listings in the same category within approximately 3 km, excluding identical titles. It measures the available data only.

**Guided, under Search setup** — Enter the business name. The optional details let you supply the website for an automatic site audit, plus a category and area to generate search links. For example, enter “Bakery” and “Kupandol”. Follow the Google, Maps and social links and enter your findings. Use **Edit & rerun** before adding notes, or save your current assessment first. Each run starts a new report.

**Google results, using search credits** — Under **Search setup** enter a [SerpApi key](https://serpapi.com/manage-api-key) for this tab, or configure the server environment variable `SERPAPI_KEY` before startup. Use the free tier and check [current limits](https://serpapi.com/pricing). A normal run makes 5–7 requests. Selecting a branch repeats the initial two searches. Reruns can consume credits. The app never buys a subscription. Choose **Use guided mode** to skip SerpApi.

1. Enter a business name. Choose the branch if prompted. Add the city if the results are ambiguous. The default country code is Nepal (`np`) and the language is English. The country setting influences Google Search and Maps place details. Maps discovery relies on the query text.
2. Check the returned address, category and site. The app guesses an area from the postal address. Override the area to correct it. No coordinates are required. Branded search results supply possible websites and social links. Verify ownership and check peer suggestions for directories or unrelated sites.
3. Review the website and local results. Record your own positions or verified listing issues, and compare the latest social post with similar posts. The suggestion changes as you add observations.
4. Use **Save audit** to keep the report, notes and checklist selections in this browser. Save again after edits. The last 30 saved reports are kept. **Download report** exports text with sources and notes. Use **Print / PDF** for the browser print dialog. No outreach is sent.

## How to interpret findings

- Fieldnote checks robots.txt with Protego, spaces requests by at least one second per scan, and uses a 12-request budget including redirects and policy checks. It reads up to four public HTML pages (2 MB each) within a 32-second crawl budget. It follows selected contact, booking, service and about links on the same site. No forms are submitted and no scripts run.
- The starting page is checked for HTTPS, title, mobile viewport, description, heading, contact actions, image alt attributes, canonical link and social preview image. Cross-page checks include linked contacts, directions or address, opening hours, offer links, social profiles and JSON-LD details. Phone comparison allows country prefixes. Check differing numbers and broken links before outreach. A blocked or sparse page can leave findings unknown.
- Maps, the Google local pack and organic domain rank are separate first-page snapshots. Ads marked by the provider are excluded. Listings match by ID or a matching name plus phone or address. The local pack uses numeric CIDs. Organic rank is domain-wide and may represent another branch. Unseen means no verified match among the results checked. A dash means unavailable. This is a text search for an area, not a geographic rank grid. [Google explains local ranking](https://support.google.com/business/answer/7091).
- Review timing uses up to ten newest reviews and UTC dates. Gaps require at least three dated reviews. Missing dates suppress review-based recommendations. A short sample cannot establish a long-term trend. Verify category, hours, photos and review responses on the live listing.
- Suggestions are editable through your observations. Confirmed site absence takes priority, followed by site friction, local visibility and then a social experiment. Two missing HTML signals prompt a site check. Maps positions below the top three, a newest review older than 45 days, a gap over 60 days or a confirmed listing problem prompt a profile check. These are adjustable heuristics in `static/app.js`, not Google rules. Social comparison uses reactions plus comments below half the typical count. Record only contacts published for business enquiries.
- Provider references include [Maps](https://serpapi.com/google-maps-api), [Google Search](https://serpapi.com/search-api), [local pack](https://serpapi.com/local-pack), [newest reviews](https://serpapi.com/google-maps-reviews-api) and [TikTok authorization](https://developers.tiktok.com/doc/display-api-get-started). The app leaves social post metrics to manual verification.

## Privacy and operation

Run as a personal tool. The server has no user authentication or per-user quotas. Keep it on loopback or behind private authenticated access. Do not expose it publicly. The public repository contains code and fictional examples only.

The browser sends the audit inputs to the app. Local directory mode uses a SQLite file on the server. Observed review dates and rank lists are processed in the browser. SerpApi mode sends search terms, listing identifiers and the key to SerpApi. Website scans contact the target website. Use only websites and data you are permitted to access. The app does not persist keys or reports on the server. Avoid HTTP debug logging because provider URLs contain credentials. Saved reports are unencrypted in browser storage. Keep exports and credentials out of Git.

For direct connections the scanner checks public DNS addresses and pins the connection while verifying the TLS hostname. Only set `FIELDNOTE_PUBLIC_PROXY` when using a trusted outbound proxy that enforces public-only destinations, since this delegates DNS and address restrictions to that proxy.
