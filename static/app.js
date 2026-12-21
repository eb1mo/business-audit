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
function mode() {
  const auto = Boolean((key || connected) && !$("manual").checked);
  $("mode").textContent = auto ? "Automatic mode" : "Guided mode";
  $("submit").textContent = auto ? "Run audit →" : "Start audit →";
  $("hint").textContent = auto
    ? "Uses SerpApi search credits. Add an area for businesses with multiple branches."
    : "Add a website for a free homepage check, or enable automatic search in Search setup.";
}
$("manual").onchange = mode;
fetch("/config")
  .then((r) => r.json())
  .then((d) => {
    connected = d.connected;
    mode();
  })
  .catch(mode);
$("mode").onclick = $("settings").onclick = () => {
  modal(
    "Search setup",
    `<p>Guided audits are free and need no account. For automatic discovery, enter a ${link("https://serpapi.com/manage-api-key", "SerpApi key")}. A typical audit uses 5–7 searches. Check your ${link("https://serpapi.com/pricing", "free quota")}.</p>
  <h3>${connected ? "A server key is configured." : key ? "A tab key is active." : "Enable automatic search"}</h3>
  <label>API key<input id="key" type="password" autocomplete="off" placeholder="Paste a key for this tab"></label>
  <p>Sent to this app’s server and SerpApi during audits. Reload to clear a tab key. Use only on a trusted instance.</p>
  <div class="actions"><button class="primary" id="enable">Enable search</button><button id="disable">Use guided mode</button></div>`,
  );
  $("enable").onclick = () => {
    key = $("key").value.trim() || key;
    if (!connected && !key) {
      $("key").focus();
      return;
    }
    $("key").value = "";
    $("manual").checked = false;
    mode();
    $("modal").close();
  };
  $("disable").onclick = () => {
    key = "";
    $("key").value = "";
    $("manual").checked = true;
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
  mode();
};
$("lookup").onsubmit = (e) => {
  e.preventDefault();
  const p = Object.fromEntries(new FormData(e.target));
  p.country = p.country.toLowerCase();
  p.manual = $("manual").checked;
  run(p);
};
async function run(p) {
  request?.abort();
  const ctrl = new AbortController();
  request = ctrl;
  $("submit").disabled = true;
  $("status").textContent = "Checking available sources…";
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
      $("skip").onclick = () => run({ ...p, manual: true });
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
function pitch(d) {
  const n = d.notes,
    r = d.reviews,
    weak = Object.entries(d.web.checks || {})
      .filter(([, v]) => v === false)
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
  <section class="card" id="pitch" aria-live="polite"></section>
  <section class="card"><div class="eyebrow">01 / Customer experience</div><h2>Website</h2>
  ${sample ? "Illustrative website" : link(google(d.brand), "Search business name") + " · " + link(d.listing, "Open Maps")}
  <h3>${sample ? esc(d.site) : link(d.site) || "Website unverified"}</h3><p>${esc(d.source)} ${esc(w.title)}</p>
  ${
    w.checks
      ? Object.entries(w.checks)
          .map(([k, v]) =>
            line(k, v === null ? "Unknown" : v ? "Detected" : "Check manually"),
          )
          .join("") +
        "<p>Homepage HTML only. Verify design, speed and actions on a phone.</p>"
      : ""
  }
  ${w.missing ? `<p>${w.missing} of ${w.images} images lack an alt attribute.</p>` : ""}
  ${d.candidates.length ? "<h3>Other search results to verify</h3>" + links(d.candidates) : ""}
  <h3>Peer inspiration</h3>
  ${d.peers.map((x) => `<p>${link(x.url, x.name)}</p>`).join("")}
  ${sample ? "" : link(google((d.category || d.name) + " " + d.area + " official websites"), "Find similar businesses")}
  <h3>Your website check</h3><label>Verify the site, appearance and enquiry path<select data-note="design"><option value="">Unchecked</option>${["Good", "Needs work", "No website confirmed", "Wrong business"].map((v) => `<option ${n.design === v ? "selected" : ""}>${v}</option>`).join("")}</select></label>
  </section>
  <section class="card"><div class="eyebrow">02 / Discovery</div><h2>Local visibility</h2>
  <p>${d.query ? `“${esc(d.query)}” · ${esc(d.country.toUpperCase())} · English` : "Add a category and area using Edit & rerun to build the search."}</p>
  <div class="metrics">${Object.entries(d.ranks)
    .map(
      ([k, v]) =>
        `<div>${esc(k)}<strong>${v?.value ? "#" + v.value : v ? "Unseen" : "—"}</strong><small>${v ? v.depth + " checked" : "Unknown"}</small></div>`,
    )
    .join("")}</div>
  <p>One search snapshot. Results vary by location and time. Unseen means no verified match in the results checked.</p>
  ${!sample && d.query ? link(google(d.query), "Google Search") + " · " + link(maps(d.query), "Maps search") : ""}
  <details><summary>Record your own positions</summary><div class="fields">${field("maps", "Maps", "number") + field("pack", "Local pack", "number") + field("organic", "Organic", "number") + field("address", "Verified street address")}</div></details>
  <h3>Google Business Profile</h3>
  ${line("Listing phone", d.phone) + line("Hours returned", d.hours ? "Yes" : "Verify") + line("Photo returned", d.photo ? "Yes" : "Verify") + line("Rating", d.rating) + line("Total reviews", d.total)}
  ${r.sample ? line("Newest dated review", `${r.latest || ""} · ${r.days} days before audit`) + line("Longest observed gap", r.gap != null ? r.gap + " days" : "Insufficient dates") + line("Dated reviews", r.dated + " of " + r.sample) + line("Replies seen", r.replies + " of " + r.sample) : "<p>Review timing unknown. Sort the listing by newest and check for gaps.</p>"}
  ${field("profile", "Confirmed listing or review problem")}
  </section>
  <section class="card"><div class="eyebrow">03 / Engagement</div><h2>Social &amp; contacts</h2>
  ${links(d.social)}${sample ? "" : ["Instagram", "Facebook", "TikTok"].map((x) => link(google(d.brand + " site:" + x + ".com"), x)).join(" · ")}
  <p>Verify each account and compare recent posts of the same format. Use published business contacts only.</p>
  ${(w.contacts || []).map((x) => line("Website contact", x)).join("")}
  <div class="fields">${field("contact", "Business contact and source") + field("post", "Latest post URL") + field("date", "Post date", "date") + field("likes", "Reactions", "number") + field("comments", "Comments", "number") + field("usual", "Typical reactions + comments", "number")}</div>
  <strong id="reactions"></strong><label>Notes, sources and pitch ideas<textarea rows="4" data-note="notes">${esc(n.notes)}</textarea></label></section>`;
  $("back").onclick = $("home").onclick;
  if (!sample)
    $("edit").onclick = () => {
      home();
      for (const k of ["name", "website", "category", "area", "country"])
        $("lookup").elements[k].value = d.input[k] || d[k] || "";
      $("lookup").elements.website.value = d.site || "";
      $("manual").checked = d.input.manual;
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
