# Fieldnote

**Experiment on `experiment/open-directory`** · [Set up free local search and read the research notes](OPEN_DATA.md). This branch supports name lookup from an OpenStreetMap extract, nearby peer suggestions and browser calculations for observed positions and review dates. Use **Search setup** to choose between the installed local directory, guided checks and optional SerpApi.

A quick assessment for local businesses. Check the website, local search visibility, recent reviews and social activity before deciding what to pitch. Start with the [reusable checklist](CHECKLIST.md) or choose **View example** in the app to explore a fictional bakery in Kupandol.

## Run locally

Use Python 3.12 and a modern browser.

```sh
git clone --branch experiment/open-directory https://github.com/eb1mo/business-audit.git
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

**Guided, free without an account** — Enter the business name. The optional details let you supply the website for an automatic homepage audit, plus a category and area to generate search links. For example, enter “Bakery” and “Kupandol”. Follow the Google, Maps and social links and enter your findings. Use **Edit & rerun** before adding notes, or save your current assessment first. Each run starts a new report.

**Automatic, using search credits** — Under **Search setup** enter a [SerpApi key](https://serpapi.com/manage-api-key) for this tab, or configure the server environment variable `SERPAPI_KEY` before startup. Use the free tier and check [current limits](https://serpapi.com/pricing). A normal run makes 5–7 requests. Selecting a branch repeats the initial two searches. Reruns can consume credits. The app never buys a subscription. Choose **Use guided mode** to skip SerpApi.

1. Enter a business name. Choose the branch if prompted. Add the city if the results are ambiguous. The default country code is Nepal (`np`) and the language is English. The country setting influences Google Search and Maps place details. Maps discovery relies on the query text.
2. Check the returned address, category and site. The app guesses an area from the postal address. Override the area to correct it. No coordinates are required. Branded search results supply possible websites and social links. Verify ownership and check peer suggestions for directories or unrelated sites.
3. Review the website and local results. Record your own positions or verified listing issues, and compare the latest social post with similar posts. The suggestion changes as you add observations.
4. Use **Save audit** to keep the report, notes and checklist selections in this browser. Save again after edits. The last 30 saved reports are kept. **Download report** exports text with sources and notes. Use **Print / PDF** for the browser print dialog. No outreach is sent.

## How to interpret findings

- The site check reads one public HTML page, follows up to four redirects and caps the body at 2 MB. It checks HTTPS, mobile viewport, metadata, heading, image alt attributes and likely enquiry actions. It extracts linked business channels. Verify visual quality, mobile usability, speed, form behavior and script-rendered content manually. A missing listing link or blocked page cannot establish that a business has no site.
- Maps, the Google local pack and organic domain rank are separate first-page snapshots. Ads marked by the provider are excluded. Listings match by ID or a matching name plus phone or address. The local pack uses numeric CIDs. Organic rank is domain-wide and may represent another branch. Unseen means no verified match among the results checked. A dash means unavailable. This is a text search for an area, not a geographic rank grid. [Google explains local ranking](https://support.google.com/business/answer/7091).
- Review timing uses up to ten newest reviews and UTC dates. Gaps require at least three dated reviews. Missing dates suppress review-based recommendations. A short sample cannot establish a long-term trend. Verify category, hours, photos and review responses on the live listing.
- Suggestions are editable through your observations. Confirmed site absence takes priority, followed by site friction, local visibility and then a social experiment. Two missing HTML signals prompt a site check. Maps positions below the top three, a newest review older than 45 days, a gap over 60 days or a confirmed listing problem prompt a profile check. These are adjustable heuristics in `static/app.js`, not Google rules. Social comparison uses reactions plus comments below half the typical count. Record only contacts published for business enquiries.
- Provider references include [Maps](https://serpapi.com/google-maps-api), [Google Search](https://serpapi.com/search-api), [local pack](https://serpapi.com/local-pack), [newest reviews](https://serpapi.com/google-maps-reviews-api) and [TikTok authorization](https://developers.tiktok.com/doc/display-api-get-started). The app leaves social post metrics to manual verification.

## Privacy and operation

Run as a personal tool. The server has no user authentication or per-user quotas. Keep it on loopback or behind private authenticated access. Do not expose it publicly. The public repository contains code and fictional examples only.

The browser sends the audit inputs to the app. Local directory mode uses a SQLite file on the server. Observed review dates and rank lists are processed in the browser. Automatic mode sends search terms, listing identifiers and the key to SerpApi. Homepage checks contact the target website. Use only websites and data you are permitted to access. The app does not persist keys or reports on the server. Avoid HTTP debug logging because provider URLs contain credentials. Saved reports are unencrypted in browser storage. Keep exports and credentials out of Git.

For direct connections the scanner checks public DNS addresses and pins the connection while verifying the TLS hostname. Only set `FIELDNOTE_PUBLIC_PROXY` when using a trusted outbound proxy that enforces public-only destinations, since this delegates DNS and address restrictions to that proxy.
