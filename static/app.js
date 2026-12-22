"use strict";
const $ = (id) => document.getElementById(id);
const esc = (text) =>
  String(text ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
function link(url, label = url) {
  return /^https?:\/\//i.test(url)
    ? `<a target="_blank" rel="noopener noreferrer" href="${esc(url)}">${esc(label)} →</a>`
    : "";
}
const google = (q) =>
  "https://www.google.com/search?q=" + encodeURIComponent(q);
const maps = (q) =>
  "https://www.google.com/maps/search/?api=1&query=" + encodeURIComponent(q);
const line = (label, value) =>
  `<div class="row line"><span>${esc(label)}</span><strong>${esc(value ?? "Unknown")}</strong></div>`;
let key = "",
  connected = false,
  current,
  request,
  saved = [];
try {
  saved = JSON.parse(localStorage.getItem("fieldnote-v1") || "[]");
} catch {}
$("count").textContent = saved.length;
const modal = (title, body) => {
  $("dialogTitle").textContent = title;
  $("dialogBody").innerHTML = body;
  $("modal").showModal();
};
$("close").onclick = () => $("modal").close();
let directory,
  provider = "local";
const attribution = () =>
  link(
    "https://www.openstreetmap.org/copyright",
    "© OpenStreetMap contributors (ODbL)",
  );
function mode() {
  const local = provider === "local",
    auto = provider === "serp";
  $("mode").textContent = local
    ? "Automatic"
    : auto
      ? "SerpApi"
      : "Guided mode";
  $("submit").textContent = local || auto ? "Run audit →" : "Start audit →";
  $("hint").innerHTML = local && !directory
    ? "Paste a website to run a free scan. Install a directory under Search setup to find businesses by name."
    : local
    ? `${Number(directory.count).toLocaleString()} places · ${esc(directory.country.toUpperCase())} · Built ${esc(directory.built)} · ${attribution()}<br>Free name lookup. We scan up to four public pages when a website is listed. Paste a domain to skip lookup.`
    : auto
      ? "Uses SerpApi credits. Add an area for businesses with multiple branches."
      : "Add a website for a scan or open Search setup for discovery options.";
}
fetch("/config")
  .then((r) => r.json())
  .then((d) => {
    connected = d.connected;
    if (d.directory?.count) {
      directory = d.directory;
      provider = "local";
      $("lookup").elements.country.value = directory.country;
    }
    mode();
  })
  .catch(mode);
$("mode").onclick = $("settings").onclick = () => {
  modal(
    "Search setup",
    `<h3>Free modes</h3><p>${directory ? "Search the installed directory by name or use guided checks." : "Use a website directly. For name lookup in Docker, run <code>docker compose run --rm --build directory</code> and refresh."}</p>
  <div class="actions"><button class="primary" id="local">Use automatic checks</button><button id="disable">Use guided mode</button></div>
  <details><summary>Optional SerpApi search</summary>
  <p>A typical audit uses 5–7 searches. Check your ${link("https://serpapi.com/pricing", "quota")}.</p>
  <h3>${connected ? "A server key is configured." : key ? "A tab key is active." : "Enable search"}</h3>
  <label>API key<input id="key" type="password" autocomplete="off" placeholder="Paste a key for this tab"></label>
  <p>Sent to this app’s server and SerpApi during audits. Reload to clear a tab key. Use only on a trusted instance.</p>
  <div class="actions"><button class="primary" id="enable">Enable SerpApi</button></div></details>`,
  );
  $("local").onclick = () => {
      key = "";
      $("key").value = "";
      provider = "local";
      mode();
      $("modal").close();
    };
  $("enable").onclick = () => {
    key = $("key").value.trim() || key;
    if (!connected && !key) {
      $("key").focus();
      return;
    }
    $("key").value = "";
    provider = "serp";
    mode();
    $("modal").close();
  };
  $("disable").onclick = () => {
    key = "";
    $("key").value = "";
    provider = "guided";
    mode();
    $("modal").close();
  };
};
$("checklist").onclick = async () => {
  const raw = await (await fetch("/checklist")).text();
  modal(
    "Quick checklist",
    `<a href="/checklist" download="CHECKLIST.md">Download Markdown ↓</a>` +
      raw
        .split("\n")
        .map((s, i) =>
          s.startsWith("## ")
            ? `<h3>${esc(s.slice(3))}</h3>`
            : s.startsWith("- [ ] ")
              ? `<label class="inline"><input type="checkbox" data-item="${i}" ${current?.ticks?.[i] ? "checked" : ""}>${esc(s.slice(6))}</label>`
              : "",
        )
        .join(""),
  );
  $("dialogBody")
    .querySelectorAll("[data-item]")
    .forEach(
      (box) =>
        (box.onchange = () => {
          if (current) {
            current.ticks ??= {};
            current.ticks[box.dataset.item] = box.checked;
          }
        }),
    );
};
$("history").onclick = () => {
  modal(
    "Saved audits",
    "<p>Saved in this browser only. The latest 30 are kept.</p>" +
      saved
        .map(
          (d, i) =>
            `<div class="row line"><button class="choice" data-open="${i}">${esc(d.name)} · ${esc(d.timestamp.slice(0, 10))}</button><button data-remove="${i}">Remove</button></div>`,
        )
        .join(""),
  );
  document.querySelectorAll("[data-open]").forEach(
    (b) =>
      (b.onclick = () => {
        show(structuredClone(saved[b.dataset.open]));
        $("modal").close();
      }),
  );
  document.querySelectorAll("[data-remove]").forEach(
    (b) =>
      (b.onclick = () => {
        if (confirm("Remove this saved assessment from this browser?")) {
          saved.splice(+b.dataset.remove, 1);
          persist();
          $("history").click();
        }
      }),
  );
};
function persist() {
  try {
    localStorage.setItem("fieldnote-v1", JSON.stringify(saved));
    $("count").textContent = saved.length;
    return true;
  } catch {
    alert("Browser storage unavailable. Download the report instead.");
    return false;
  }
}
function home() {
  request?.abort();
  current = null;
  $("report").hidden = true;
  $("landing").hidden = false;
  $("status").textContent = "";
  $("submit").disabled = false;
  mode();
  window.scrollTo(0, 0);
}
$("home").onclick = () => {
  home();
  $("lookup").reset();
  if (directory && provider === "local")
    $("lookup").elements.country.value = directory.country;
  mode();
};
$("lookup").onsubmit = (e) => {
  e.preventDefault();
  const p = Object.fromEntries(new FormData(e.target));
  p.country = p.country.toLowerCase();
  p.local = provider === "local" && (!!directory || !p.website);
  p.manual = provider !== "serp";
  run(p);
};
async function run(p) {
  request?.abort();
  const ctrl = new AbortController();
  request = ctrl;
  $("submit").disabled = true;
  $("status").textContent = "Checking listings and public pages… This can take up to a minute.";
  try {
    const response = await fetch("/audit", {
      method: "POST",
      signal: ctrl.signal,
      headers: {
        "Content-Type": "application/json",
        "X-Fieldnote": "audit",
        "X-Search-Key": p.manual ? "" : key,
      },
      body: JSON.stringify(p),
    });
    const data = await response.json();
    if (!response.ok)
      throw Error(
        typeof data.detail === "string"
          ? data.detail
          : "Check the business name and optional details.",
      );
    if (data.choices) {
      $("status").innerHTML =
        "<h3>Which business did you mean?</h3>" +
        (data.more
          ? "<p>First 20 shown. Add an area or more of the name to narrow your search.</p>"
          : "") +
        data.choices
          .map(
            (x, i) =>
              `<button data-choice="${i}">${esc(x.title)} · ${esc(x.address)}</button>`,
          )
          .join("") +
        '<button id="skip">None of these · continue manually</button>';
      document
        .querySelectorAll("[data-choice]")
        .forEach(
          (b) =>
            (b.onclick = () =>
              run({ ...p, choice: data.choices[b.dataset.choice].choice })),
        );
      $("skip").onclick = () => run({ ...p, local: false, manual: true });
    } else if (p.local && !data.osm && !data.site) {
      $("options").open = true;
      $("status").innerHTML = `<p class="warn">${esc(data.warnings.join(" "))}</p><button id="skip">Continue with the checklist</button>`;
      $("lookup").elements.website.focus();
      $("skip").onclick = () => run({ ...p, local: false, manual: true });
    } else show({ ...data, input: p });
  } catch (err) {
    if (!ctrl.signal.aborted) $("status").textContent = err.message;
  } finally {
    if (request === ctrl) $("submit").disabled = false;
  }
}
$("demo").onclick = () =>
  show({
    mode: "Fictional sample",
    name: "Juniper Bakehouse",
    brand: "Juniper Bakehouse",
    area: "Kupandol",
    category: "Bakery",
    country: "np",
    timestamp: new Date().toISOString(),
    address: "Kupandol, Lalitpur, Nepal",
    query: "Bakery in Kupandol",
    site: "https://juniper.example",
    source: "Illustrative website",
    matched: true,
    hours: true,
    photo: true,
    rating: 4.4,
    total: 86,
    ranks: {
      Maps: { value: 8, depth: 20 },
      "Local pack": { value: null, depth: 3 },
      Organic: { value: 5, depth: 10 },
    },
    reviews: {
      dated: 10,
      sample: 10,
      days: 68,
      gap: 49,
      replies: 2,
      complete: true,
    },
    web: {
      checks: {
        "Secure HTTPS": true,
        "Page title": true,
        "Mobile viewport": true,
        "Search description": true,
        "Main heading": true,
        "Contact or order action": true,
        "Image alt attributes": true,
      },
      contacts: ["hello@juniper.example"],
    },
    social: [],
    peers: [],
    candidates: [],
    warnings: [],
    notes: {
      design: "Good",
      profile: "Hours are outdated",
      likes: "27",
      comments: "3",
      usual: "45",
    },
  });
// Observations are processed in this tab. Raw result lists are discarded.
const surfaces = { Maps: "maps", "Local pack": "pack", Organic: "organic" };
function positionFromList(list, target, organic) {
  const key = (value) => {
    if (!organic)
      return value
        .toLowerCase()
        .normalize("NFC")
        .replace(/[^\p{L}\p{N}\p{M}]/gu, "");
    try {
      const url = new URL(
        /^https?:\/\//i.test(value) ? value : "https://" + value,
      );
      return url.hostname.replace(/^www\./, "");
    } catch {
      return "";
    }
  };
  const wanted = key(target);
  const rows = list
    .split(/\r?\n/)
    .map((x) => x.trim())
    .filter(Boolean);
  if (!wanted || !rows.length)
    return "Enter a target website or name and one result per line.";
  const hits = rows
    .map((row, i) => (key(row) === wanted ? i + 1 : 0))
    .filter(Boolean);
  if (hits.length > 1)
    return "Several matches. Check the branch and enter the position manually.";
  return hits.length
    ? hits[0]
    : `No exact match in ${rows.length} entries. Check the spelling and branch.`;
}
function reviewDates(notes, stamp) {
  if (!notes.dates) return null;
  const dates = notes.dates.split(/[,\s]+/).filter(Boolean);
  const today = stamp.slice(0, 10);
  if (
    !dates.length ||
    dates.length > 10 ||
    dates.some(
      (d) =>
        !/^\d{4}-\d\d-\d\d$/.test(d) ||
        d > today ||
        !Number.isFinite(Date.parse(d)) ||
        new Date(d).toISOString().slice(0, 10) !== d,
    )
  )
    return {
      error: "Use up to ten valid YYYY-MM-DD dates on or before the audit.",
    };
  dates.sort().reverse();
  const days = (a, b) => (Date.parse(a) - Date.parse(b)) / 86400000;
  return {
    complete: true,
    days: days(today, dates[0]),
    gap:
      dates.length < 3
        ? null
        : Math.max(...dates.slice(1).map((d, i) => days(dates[i], d))),
  };
}
function metrics(d) {
  return Object.entries(d.ranks)
    .map(([label, rank]) => {
      const own = Number(d.notes[surfaces[label]]);
      const manual = Number.isInteger(own) && own > 0;
      const value = manual
        ? "#" + own
        : rank?.value
          ? "#" + rank.value
          : rank
            ? "Unseen"
            : "—";
      const source = manual
        ? "Your observation"
        : rank
          ? rank.depth + " checked"
          : "Unknown";
      return `<div>${esc(label)}<strong>${esc(value)}</strong><small>${esc(source)}</small></div>`;
    })
    .join("");
}
function pitch(d) {
  const n = d.notes,
    r = reviewDates(n, d.timestamp) || d.reviews,
    weak = Object.entries(d.web.checks || {})
      .filter(([k, v]) => v === false && !["Canonical link", "Social preview image"].includes(k))
      .map(([k]) => k);
  const maps = Number(n.maps || d.ranks.Maps?.value);
  const local = [];
  if (n.profile) local.push(n.profile);
  if (maps > 3)
    local.push(
      `Maps position #${maps} for “${d.query || "the checked search"}”`,
    );
  if (r.complete && r.days > 45)
    local.push(`newest sampled review was ${r.days} days before this audit`);
  if (r.complete && r.gap > 60)
    local.push(`${r.gap}-day gap between sampled reviews`);
  if (/permanently closed/i.test(d.status) || n.design === "Wrong business")
    return [
      "Pause the audit",
      "Verify the business and branch before reaching out.",
    ];
  if (n.design === "No website confirmed")
    return [
      "New website",
      "You confirmed there is no dedicated website.",
      `Hi ${d.name}, would a simple site showing your services, hours and one clear way to enquire be useful? I can share a sample layout.`,
    ];
  if (d.source === "Possible match from search" && !n.design)
    return [
      "Confirm the website",
      "Verify that this domain belongs to the business before using the findings.",
    ];
  const broken = d.web.pages?.find(p => ["HTTP 404", "HTTP 410"].includes(p.error));
  if (!n.design && broken)
    return ["Repair a customer link", `The ${broken.label.toLowerCase()} link returned ${broken.error}. Check ${broken.url} and update the link if it’s broken.`];
  if (!n.design && d.phone_match === false)
    return ["Verify the contact number", "The listing phone differs from the numbers on the website. Check the branch and confirm where customers should call."];
  if (n.design === "Needs work" || (n.design !== "Good" && weak.length >= 2))
    return [
      "Website optimization",
      n.design === "Needs work"
        ? "You flagged a problem in the customer journey."
        : `Check the live site first. These signals were absent from the HTML — ${weak.join(", ")}.`,
      `Hi ${d.name}, could I show you a few changes to make it easier for mobile visitors to find your offer and get in touch?`,
    ];
  if ((!d.site || d.web.error) && !n.design)
    return [
      "Verify the website",
      "Check Google and social bios. Confirm the site status below or add the URL and rerun.",
    ];
  if (!n.design && d.web.checks?.["Contact or order action"] === false && d.web.signals?.["Phone or email"] === false)
    return ["Check the enquiry path", "No clear action appeared on the starting page and no phone or email link was detected across the scanned pages."];
  if (local.length)
    return [
      "Google Business Profile optimization",
      local.join(" · ") +
        ". Verify the listing and local conditions before pitching.",
      `Hi ${d.name}, I looked at how customers find you${d.area ? " in " + d.area : ""}. Would you like a short plan to improve your Google listing and encourage honest reviews?`,
    ];
  if (
    n.likes &&
    n.comments &&
    +n.usual > 0 &&
    +n.likes + +n.comments < +n.usual * 0.5
  )
    return [
      "Social content test",
      "Recent interactions were below half the comparison figure. Check more posts before generalizing.",
      `Hi ${d.name}, would you like to try two post formats and compare the enquiries they generate?`,
    ];
  return [
    "No clear pitch yet",
    "Review any unchecked areas. Skip outreach if you cannot confirm a customer problem.",
  ];
}
function update() {
  const d = current,
    n = d.notes,
    [title, reason, draft] = pitch(d);
  $("metrics").innerHTML = metrics(d);
  const observed = reviewDates(n, d.timestamp);
  if ($("cadence"))
    $("cadence").textContent =
      observed?.error ||
      (observed
        ? `Newest review was ${observed.days} days before the audit.${observed.gap == null ? "" : " Longest gap was " + observed.gap + " days."}`
        : "");
  $("pitch").innerHTML =
    `<div class="eyebrow">Suggested next step</div><h2>${esc(title)}</h2><p>${esc(reason)}</p>${draft ? `<blockquote>${esc(draft)}</blockquote>` : ""}`;
  $("reactions").textContent =
    n.likes && n.comments
      ? `${+n.likes + +n.comments} interactions${+n.usual > 0 ? " · " + Math.round(((+n.likes + +n.comments) / n.usual) * 100) + "% of typical" : ""}`
      : "";
}
function field(id, label, type = "text") {
  return `<label>${label}<input data-note="${id}" type="${type}" min="0" value="${esc(current.notes[id])}"></label>`;
}
function links(urls) {
  return urls.map((url) => `<p>${link(url)}</p>`).join("");
}
function findings(d) {
  const w = d.web;
  if (!w.pages && !w.error && !d.osm) return "";
  const checks = { ...w.checks, ...w.signals };
  const gaps = Object.entries(checks).filter(([, v]) => v === false);
  const scanned = w.pages?.filter(p => !p.error) || [];
  const absent = Object.entries(d.directory_fields || {}).filter(([, v]) => !v).map(([k]) => k);
  const summary = [
    [scanned.length, "Pages read"],
    [Object.values(checks).filter(v => v === true).length, "Signals found"],
    [gaps.length, "Signals absent"],
  ];
  return `<section class="card findings">
    <div class="eyebrow">Automatic findings</div>
    ${scanned.length ? `<div class="metrics">${summary.map(([count, label]) =>
      `<div><strong>${count}</strong>${label}</div>`).join("")}</div>
      ${gaps.length ? `<h3>Missing from the HTML</h3><p>${gaps.map(([k]) => esc(k)).join(" · ")}</p>` : ""}
      ${w.pages.map(p => `<div class="row line">${link(p.url, p.label)}<strong class="${p.error ? "warn" : ""}">${esc(p.error || (p.sparse ? "Limited text" : "Read"))}</strong></div>`).join("")}
      <small>Checks use public HTML. Scripts and forms weren’t run. Unknown means coverage was limited.</small>`
      : `<h3>${d.site ? "Website unavailable" : "No website in this listing"}</h3><p>Use Edit &amp; rerun to add a website. A missing listing field doesn’t establish that the business has no site.</p>`}
    ${d.phone_match != null ? line("Listing and website phone numbers", d.phone_match ? "Match found" : "Different numbers · verify branch") : ""}
    ${d.osm ? `<h3>OpenStreetMap coverage</h3><p>${absent.length ? "Unlisted fields · " + esc(absent.join(", ")) : "All checked listing fields are present."}</p>` : ""}
    ${d.coverage ? `<p>${d.coverage.sites} of ${d.coverage.total} other “${esc(d.coverage.category)}” listings within about 3 km include a website.</p>` : ""}
  </section>`;
}
function signalRows(values, sources = {}) {
  return Object.entries(values || {}).map(([label, value]) =>
    `<div class="line row"><span>${esc(label)}</span><strong class="${value === false ? "warn" : ""}">${value == null ? "Unknown" : value ? link(sources[label], "Detected") || "Detected" : "Not detected"}</strong></div>`
  ).join("");
}
function show(d) {
  current = d;
  d.notes ??= {};
  const w = d.web,
    r = d.reviews,
    n = d.notes,
    sample = d.mode === "Fictional sample";
  $("landing").hidden = true;
  $("report").hidden = false;
  $("report").innerHTML =
    `<div class="row"><button id="back">← New audit</button><span class="badge">${esc(d.mode)} · ${esc(d.timestamp.slice(0, 10))}</span></div>
  <h1>${esc(d.name)}</h1><p>${esc([d.category, d.address || d.area, d.status].filter(Boolean).join(" · "))}</p>
  <div class="actions">${sample ? "" : '<button id="edit">Edit &amp; rerun</button>'}<button id="save" class="primary">Save audit</button><button id="download">Download report ↓</button><button id="print">Print / PDF</button></div>
  ${d.warnings.map((x) => `<p class="warn">${esc(x)}</p>`).join("")}
  ${findings(d)}
  ${
    d.osm
      ? `<section class="card"><div class="eyebrow">Directory entry</div><h3>${link(d.osm, "Check the original listing")}</h3>
  <p>${esc(d.nearby || "")} ${d.nearby ? "(approximate locality)" : ""}</p>
  ${line("Address on file", d.address || "Unlisted") + line("Listed phone", d.phone || "Unlisted") + line("Opening hours", d.opening_hours || "Unlisted")}
  <small>Index built ${esc(d.directory.built)} · ${attribution()}</small></section>`
      : ""
  }
  <section class="card" id="pitch" aria-live="polite"></section>
  <section class="card"><div class="eyebrow">01 / Customer experience</div><h2>Website</h2>
  ${sample ? "Illustrative website" : link(google(d.brand), "Search business name") + " · " + link(d.listing, "Open Maps")}
  <h3>${sample ? esc(d.site) : link(d.site) || "Website unverified"}</h3><p>${esc(d.source)} ${esc(w.title)}</p>
  ${
    w.checks
      ? "<h3>Starting page</h3>" + signalRows(w.checks) +
        (w.signals ? "<h3>Across scanned pages</h3>" + signalRows(w.signals, w.sources) : "")
      : ""
  }
  ${w.missing ? `<p>${w.missing} of ${w.images} images lack an alt attribute.</p>` : ""}
  ${d.candidates.length ? "<h3>Other search results to verify</h3>" + links(d.candidates) : ""}
  <h3>Peer inspiration</h3>${d.osm ? "<p>Same category, with listed websites. Nearby results appear first when location data is available.</p>" : ""}
  ${d.peers.map((x) => `<p>${link(x.url, x.name)}</p>`).join("")}
  ${sample ? "" : link(google((d.category || d.name) + " " + d.area + " official websites"), "Find similar businesses")}
  <details><summary>Add a website observation</summary><label>Verify the site, appearance and enquiry path<select data-note="design"><option value="">Unchecked</option>${["Good", "Needs work", "No website confirmed", "Wrong business"].map((v) => `<option ${n.design === v ? "selected" : ""}>${v}</option>`).join("")}</select></label></details>
  </section>
  <section class="card"><div class="eyebrow">02 / Discovery</div><h2>Google visibility</h2>
  ${!sample && !d.matched && !r.sample && !Object.values(d.ranks).some(Boolean) ? "<p>Google rankings and review timing require SerpApi in Search setup or your own observations.</p>" : ""}
  <details ${sample || d.matched || r.sample || Object.values(d.ranks).some(Boolean) || n.maps || n.dates || n.organic || n.pack || n.profile ? "open" : ""}><summary>Rankings, reviews and observations</summary>
  <p>${d.query ? `“${esc(d.query)}” · ${esc(d.country.toUpperCase())} · English` : "Add a category and area using Edit & rerun to build the search."}</p>
  <div class="metrics" id="metrics"></div>
  <p>${Object.values(d.ranks).some(Boolean) ? "One search snapshot." : "No verified search results."} Results vary by location and time. Unseen means no verified match in the results checked.</p>
  ${!sample && d.query ? link(google(d.query), "Google Search") + " · " + link(maps(d.query), "Maps search") : ""}
  <details><summary>Record your own positions</summary><div class="fields">${field("maps", "Maps", "number") + field("pack", "Local pack", "number") + field("organic", "Organic", "number") + field("address", "Verified street address")}</div></details>
  ${
    sample
      ? ""
      : `<details class="noprint"><summary>Calculate a position from a list</summary>
  <p>Paste one business name per line in result order, excluding ads. For organic results, paste one website URL per line. Only the position is saved.</p>
  <label>Results<select id="surface"><option>Maps</option><option>Local pack</option><option>Organic</option></select></label>
  <label>Ordered list<textarea id="resultList" rows="4" maxlength="20000"></textarea></label>
  <button id="calculate" class="outline">Find position</button><span role="status" id="listStatus"></span></details>`
  }
  <h3>Google Business Profile</h3>
  ${!d.matched ? "" : line("Listing phone", d.phone) + line("Hours returned", d.hours ? "Yes" : "Verify") + line("Photo returned", d.photo ? "Yes" : "Verify") + line("Rating", d.rating) + line("Total reviews", d.total)}
  ${r.sample ? line("Newest dated review", `${r.latest || ""} · ${r.days} days before audit`) + line("Longest observed gap", r.gap != null ? r.gap + " days" : "Insufficient dates") + line("Dated reviews", r.dated + " of " + r.sample) + line("Replies seen", r.replies + " of " + r.sample) : "<p>Review timing unknown. Sort the listing by newest and check for gaps.</p>"}
  ${!sample && !r.sample ? field("dates", "Latest review dates, separated by commas (YYYY-MM-DD)") + '<p id="cadence"></p>' : ""}
  ${field("profile", "Confirmed listing or review problem")}</details>
  </section>
  <section class="card"><div class="eyebrow">03 / Engagement</div><h2>Social &amp; contacts</h2>
  ${links(d.social)}${sample ? "" : ["Instagram", "Facebook", "TikTok"].map((x) => link(google(d.brand + " site:" + x + ".com"), x)).join(" · ")}
  <p>Verify each account and compare recent posts of the same format. Use published business contacts only.</p>
  ${(w.contacts || []).map((x) => line("Website contact", x)).join("")}
  <details><summary>Add social observations</summary><div class="fields">${field("contact", "Business contact and source") + field("post", "Latest post URL") + field("date", "Post date", "date") + field("likes", "Reactions", "number") + field("comments", "Comments", "number") + field("usual", "Typical reactions + comments", "number")}</div>
  <strong id="reactions"></strong></details><label>Notes, sources and pitch ideas<textarea rows="4" data-note="notes">${esc(n.notes)}</textarea></label></section>`;
  $("back").onclick = $("home").onclick;
  if (!sample)
    $("edit").onclick = () => {
      home();
      for (const k of ["name", "website", "category", "area", "country"])
        $("lookup").elements[k].value = d.input[k] || d[k] || "";
      if (d.mode === "Website scan" && !d.input.website) {
        $("name").value = d.name;
        $("lookup").elements.website.value = d.site;
      } else {
        $("lookup").elements.website.value = d.input.website || "";
      }
      provider =
        d.mode === "Website scan" || d.input.local
          ? "local"
          : !d.input.manual && (key || connected)
            ? "serp"
            : "guided";
      $("options").open = true;
      mode();
    };
  document.querySelectorAll("[data-note]").forEach(
    (el) =>
      (el.oninput = () => {
        n[el.dataset.note] = el.value.trim();
        $("save").textContent = "Save audit";
        update();
      }),
  );
  if ($("calculate"))
    $("calculate").onclick = () => {
      const surface = surfaces[$("surface").value],
        organic = surface === "organic";
      const answer = positionFromList(
        $("resultList").value,
        organic ? d.site : d.name,
        organic,
      );
      if (typeof answer === "number") {
        const target = document.querySelector(`[data-note="${surface}"]`);
        target.value = answer;
        target.dispatchEvent(new Event("input"));
        $("resultList").value = "";
        $("listStatus").textContent =
          `${$("surface").value} #${answer} recorded. Verify the branch.`;
      } else $("listStatus").textContent = answer;
    };
  $("save").onclick = () => {
    saved = [
      structuredClone(d),
      ...saved.filter((x) => x.timestamp !== d.timestamp),
    ].slice(0, 30);
    if (persist()) $("save").textContent = "Saved ✓";
  };
  $("print").onclick = () => window.print();
  $("download").onclick = () => {
    const lines = [d.mode + " audit · " + d.name, d.timestamp, ...pitch(d), ""];
    for (const section of $("report").querySelectorAll("section:not(#pitch)"))
      lines.push(
        section.innerText,
        ...[...section.querySelectorAll("a")].map((a) => a.href),
        "",
      );
    for (const [k, v] of Object.entries(n)) if (v) lines.push(k + " — " + v);
    lines.push(...d.warnings);
    const a = document.createElement("a");
    a.download = "assessment-" + d.timestamp.slice(0, 10) + ".txt";
    a.href = URL.createObjectURL(
      new Blob([lines.join("\n")], { type: "text/plain" }),
    );
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  update();
  window.scrollTo(0, 0);
}
