# Fieldnote

Local business audit tool (v3). Enter a business name, optional website and socials. The **Plasmo browser extension** collects Google Maps, GBP reviews, social profiles, rankings, and screenshots from your signed-in Chrome/Edge session. The lightweight website server scores the data, runs static website + PageSpeed checks, autofills an interactive checklist, and generates the report.

SerpApi and PageSpeed keys remain optional fallbacks when the extension cannot collect a section.

## Run the website

```sh
# Optional: Nepal OpenStreetMap index for free name lookup
docker compose run --rm --build directory

# Start the lightweight app (no Chromium)
docker compose up --build -d --wait
```

Open [http://127.0.0.1:3000](http://127.0.0.1:3000).

Or locally:

```sh
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 3000
```

## Browser extension

```sh
cd extension
npm install
npm run dev
```

Load the unpacked build from `extension/build/chrome-mv3-dev` in Chrome (`chrome://extensions` → Developer mode → Load unpacked).

1. Open Fieldnote in the same browser. The extension auto-pairs with the local server.
2. If the side panel still says **Not paired**, click **Pair with Fieldnote** (or **Setup → Pair extension**).
3. Use **Autofill from browser** on the form, or run an audit and let the extension collect sections automatically.
4. Or use the extension side panel **Capture current tab** / manual bundle → **Send to Website & Generate Report**.

## What an audit covers

1. **Discovery** — Maps (extension) + optional OSM directory.
2. **City & categories** — Nominatim major city; expands to 2–3 search categories.
3. **Socials** — Instagram, Facebook, TikTok engagement from your signed-in session.
4. **Website** — Static HTML crawl + extension screenshots/render checks + PageSpeed Insights.
5. **GBP** — Listing completeness + review velocity, reply rates, themes.
6. **Rankings** — City searches + Leaflet geo-grid (ARP / SoLV).
7. **Checklist** — Interactive autofilled checklist with manual notes and Markdown export.

## Environment

| Variable | Purpose |
| --- | --- |
| `FIELDNOTE_EXTENSION_TOKEN` | Shared secret for `/api/ext/*` (auto-written to `data/extension-token` if unset) |
| `SERPAPI_KEY` | Optional fallback for Maps / GBP / rankings |
| `PAGESPEED_API_KEY` | Optional PageSpeed quota key |
| `FIELDNOTE_DATA` | Data directory (default `./data`) |

## Tests

```sh
python -m pip install -r requirements.txt
python -m unittest -v
```

## Privacy

Personal / agency tool. Keep on loopback or a trusted host. Do not expose publicly without auth. Reports live under `data/`.
