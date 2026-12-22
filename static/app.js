"use strict";
const $ = (id) => document.getElementById(id);
const esc = (text) =>
  String(text ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
function link(url, label = url) {
  return /^https?:\/\//i.test(url)
    ? `<a target="_blank" rel="noopener noreferrer" href="${esc(url)}">${esc(label)} →</a>`
    : "";
}
const line = (label, value) =>
  `<div class="row line"><span>${esc(label)}</span><strong>${esc(value ?? "Unknown")}</strong></div>`;
const STEP_LABELS = [
  ["discovery", "Find business"],
  ["location", "Resolve city"],
  ["socials", "Social profiles"],
  ["website", "Website audit"],
  ["gbp", "Google Business Profile"],
  ["rankings", "City rankings"],
  ["geogrid", "Rank map"],
  ["finalize", "Score & report"],
];
const EXT_TARGET = "fieldnote-extension";
const EXT_SOURCE = "fieldnote-extension";

let current,
  source,
  jobId,
  extensionConnected = false,
  extensionPaired = false,
  startedCollectionFor = "",
  checklistFilter = "all",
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

function setExtBadge() {
  const el = $("extBadge");
  if (extensionConnected && extensionPaired) {
    el.textContent = "Extension · paired";
    el.className = "badge ok";
  } else if (extensionConnected) {
    el.textContent = "Extension · pairing";
    el.className = "badge warn";
  } else {
    el.textContent = "Extension · not detected";
    el.className = "badge muted";
  }
}

function startExtensionCollection(id, plan) {
  if (!id || !plan || startedCollectionFor === id) return;
  startedCollectionFor = id;
  postExt("start-collection", { jobId: id, plan });
}

function postExt(type, payload = {}) {
  window.postMessage({ target: EXT_TARGET, type, ...payload }, location.origin);
}

window.addEventListener("message", (event) => {
  const data = event.data;
  if (!data || data.source !== EXT_SOURCE) return;
  if (data.type === "hello") {
    extensionConnected = true;
    if (typeof data.paired === "boolean") extensionPaired = data.paired;
    setExtBadge();
  } else if (data.type === "pair-result") {
    extensionPaired = Boolean(data.ok);
    setExtBadge();
    if (!data.auto) {
      modal(
        "Pair extension",
        data.ok
          ? "<p>Extension paired successfully. You can start an audit.</p>"
          : `<p class="warn">${esc(data.error || "Pairing failed")}</p>`,
      );
    }
  } else if (data.type === "error") {
    if (!$("progress").hidden) {
      $("progressMsg").textContent = data.error || "Extension error";
    }
  } else if (data.type === "autofill-result") {
    if (!data.ok) {
      alert(data.error || "Autofill failed");
      return;
    }
    const d = data.data || {};
    for (const key of [
      "name",
      "area",
      "category",
      "website",
      "instagram",
      "facebook",
      "tiktok",
    ]) {
      if (d[key] && $(key)) $(key).value = d[key];
    }
    $("status").textContent = "Form autofilled from open browser tabs.";
  } else if (data.type === "collection-started" && !data.ok) {
    startedCollectionFor = "";
    $("progressMsg").textContent = data.error || "Extension failed to start";
    $("submit").disabled = false;
  }
});

setTimeout(() => postExt("ping"), 300);
setInterval(() => postExt("ping"), 10000);
setExtBadge();

async function refreshConfig() {
  try {
    const d = await (await fetch("/config")).json();
    const dir = d.directory;
    $("hint").innerHTML = dir?.count
      ? `${Number(dir.count).toLocaleString()} OSM places · ${esc(
          (dir.country || "").toUpperCase(),
        )} · pair the extension for Maps/socials; SerpApi is an optional fallback.`
      : "Pair the browser extension, then run an audit. Website can be discovered from social bios.";
    if (dir?.country && $("country")) $("country").value = dir.country;
  } catch {
    /* ignore */
  }
}
refreshConfig();

$("autofillBtn").onclick = () => {
  if (!extensionConnected) {
    modal(
      "Extension required",
      `<p>Install and enable the Fieldnote extension, then click <strong>Setup → Pair extension</strong>.</p>
       <p>Or run a server-only audit with optional SerpApi from Setup.</p>`,
    );
    return;
  }
  postExt("autofill-request");
};

$("settings").onclick = async () => {
  let pair = null;
  let cfg = {};
  try {
    cfg = await (await fetch("/config")).json();
    pair = await (
      await fetch("/api/ext/pair-info", { headers: { "Sec-Fetch-Site": "same-origin" } })
    ).json();
  } catch {}
  modal(
    "Setup",
    `<h3>Browser extension</h3>
    <p>Status: <strong>${
      extensionConnected && extensionPaired
        ? "paired"
        : extensionConnected
          ? "detected, pairing"
          : "not detected"
    }</strong></p>
    <ol>
      <li>Load the Plasmo build from <code>extension/build/chrome-mv3-prod</code> or <code>chrome-mv3-dev</code>.</li>
      <li>Open this website so the extension can auto-pair, or click <strong>Pair extension</strong>.</li>
    </ol>
    <div class="actions">
      <button class="primary" id="pairExt">Pair extension</button>
      <button id="copyToken">Copy token</button>
    </div>
    <p><small>Server: <code>${esc(pair?.serverUrl || location.origin)}</code></small></p>
    <h3>Optional API fallbacks</h3>
    <p>SerpApi: <strong>${cfg.serpapi ? "configured" : "not set"}</strong> · PageSpeed key: <strong>${
      cfg.pagespeed ? "configured" : "optional / free tier"
    }</strong></p>
    <p>Without the extension you can still run <strong>Server / API fallback</strong> mode.</p>
    <div class="actions"><button id="runFallback">Run next audit in fallback mode</button></div>`,
  );
  $("pairExt") &&
    ($("pairExt").onclick = () => {
      if (!pair?.token) {
        alert("Could not load pairing token.");
        return;
      }
      postExt("pair", { serverUrl: pair.serverUrl, token: pair.token });
    });
  $("copyToken") &&
    ($("copyToken").onclick = async () => {
      if (!pair?.token) return;
      await navigator.clipboard.writeText(pair.token);
      $("copyToken").textContent = "Copied ✓";
    });
  $("runFallback") &&
    ($("runFallback").onclick = () => {
      sessionStorage.setItem("fieldnote-mode", "fallback");
      $("modal").close();
      $("status").textContent = "Next audit will use server / API fallback mode.";
    });
};

$("history").onclick = async () => {
  let server = [];
  try {
    server = await (await fetch("/jobs")).json();
  } catch {}
  modal(
    "Saved & recent jobs",
    "<h3>Server jobs</h3>" +
      (server.length
        ? server
            .map(
              (j) =>
                `<div class="row line"><button class="choice" data-job="${esc(j.id)}">${esc(
                  j.name,
                )} · ${esc(j.status)}</button><span>${esc((j.updated_at || "").slice(0, 16))}</span></div>`,
            )
            .join("")
        : "<p>No server jobs yet.</p>") +
      "<h3>Browser saves</h3>" +
      (saved.length
        ? saved
            .map(
              (d, i) =>
                `<div class="row line"><button class="choice" data-open="${i}">${esc(d.name)} · ${esc(
                  (d.timestamp || "").slice(0, 10),
                )}</button><button data-remove="${i}">Remove</button></div>`,
            )
            .join("")
        : "<p>None saved in this browser.</p>"),
  );
  document.querySelectorAll("[data-job]").forEach(
    (b) =>
      (b.onclick = async () => {
        const job = await (await fetch("/jobs/" + b.dataset.job)).json();
        if (job.result) show(job.result, job.id);
        $("modal").close();
      }),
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
        if (confirm("Remove this saved assessment?")) {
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
    alert("Browser storage unavailable.");
    return false;
  }
}

function home() {
  source?.close();
  current = null;
  jobId = null;
  $("report").hidden = true;
  $("progress").hidden = true;
  $("checklistView").hidden = true;
  $("landing").hidden = false;
  $("status").textContent = "";
  $("submit").disabled = false;
  $("promptBox").hidden = true;
  window.scrollTo(0, 0);
}
$("home").onclick = () => {
  home();
  $("lookup").reset();
  refreshConfig();
};
$("checklistBack").onclick = home;

$("checklistNav").onclick = () => {
  $("landing").hidden = true;
  $("progress").hidden = true;
  $("report").hidden = true;
  $("checklistView").hidden = false;
  const cl = current?.checklist;
  renderChecklist($("standaloneChecklist"), cl);
  renderChecklistSummary($("standaloneChecklistSummary"), cl);
};

document.querySelectorAll("#checklistFilters [data-filter]").forEach((btn) => {
  btn.onclick = () => {
    checklistFilter = btn.dataset.filter;
    document
      .querySelectorAll("#checklistFilters [data-filter]")
      .forEach((b) => b.classList.toggle("active", b === btn));
    renderChecklist($("standaloneChecklist"), current?.checklist);
    if (!$("progress").hidden) renderChecklist($("liveChecklist"), current?.checklist);
  };
});

function renderSteps(active) {
  $("steps").innerHTML = STEP_LABELS.map(([id, label]) => {
    let cls = "";
    const idx = STEP_LABELS.findIndex(([x]) => x === active);
    const cur = STEP_LABELS.findIndex(([x]) => x === id);
    if (cur < idx) cls = "done";
    else if (cur === idx) cls = "active";
    return `<li class="${cls}">${esc(label)}</li>`;
  }).join("");
}

function statusClass(st) {
  return (
    { pass: "pass", warn: "warn", fail: "fail", pending: "pending", unknown: "pending" }[
      st
    ] || "pending"
  );
}

function renderChecklistSummary(el, checklist) {
  if (!el) return;
  const s = checklist?.summary || {};
  el.innerHTML = checklist
    ? `<strong>${esc(s.checked || 0)} / ${esc(s.total || 0)}</strong> checked · Gaps ${esc(
        s.gaps || 0,
      )} · Manual left ${esc(s.manual_left || 0)}`
    : "Checklist will autofill as the extension collects data.";
}

function renderChecklist(el, checklist) {
  if (!el) return;
  if (!checklist?.items?.length) {
    el.innerHTML = "<p class='muted'>No checklist data yet.</p>";
    return;
  }
  const titles = Object.fromEntries(
    (checklist.sections || []).map((s) => [s.id, s.title]),
  );
  const items = (checklist.items || []).filter((item) => {
    if (checklistFilter === "gaps") return ["fail", "warn"].includes(item.status);
    if (checklistFilter === "manual") return item.mode === "manual";
    return true;
  });
  const by = {};
  for (const item of items) (by[item.section] ||= []).push(item);
  el.innerHTML = Object.keys(by)
    .map((sid) => {
      return `<div class="checklist-section"><h3>${esc(
        titles[sid] || sid,
      )}</h3>${by[sid]
        .map((item) => {
          return `<div class="check-item" data-id="${esc(item.id)}">
          <label class="check-main">
            <input type="checkbox" ${item.checked ? "checked" : ""} data-check="${esc(item.id)}" />
            <span class="check-label">${esc(item.label)}</span>
            <span class="pill ${statusClass(item.status)}">${esc(item.status)}</span>
            ${item.source ? `<span class="src">${esc(item.source)}</span>` : ""}
          </label>
          ${item.value ? `<div class="check-value">${esc(item.value)}</div>` : ""}
          <input class="check-note" data-note="${esc(item.id)}" placeholder="Note…" value="${esc(
            item.note || "",
          )}" />
        </div>`;
        })
        .join("")}</div>`;
    })
    .join("");

  el.querySelectorAll("[data-check]").forEach((box) => {
    box.onchange = async () => {
      if (!jobId && !current) return;
      const id = jobId || new URLSearchParams(location.search).get("job");
      if (!id) return;
      await fetch(`/jobs/${id}/checklist`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          "X-Fieldnote": "audit",
          "Sec-Fetch-Site": "same-origin",
        },
        body: JSON.stringify({
          items: [{ id: box.dataset.check, checked: box.checked }],
        }),
      })
        .then((r) => r.json())
        .then((cl) => {
          if (current) current.checklist = cl;
          renderChecklistSummary($("liveChecklistSummary"), cl);
          renderChecklistSummary($("standaloneChecklistSummary"), cl);
        });
    };
  });
  el.querySelectorAll("[data-note]").forEach((input) => {
    input.onchange = async () => {
      const id = jobId || new URLSearchParams(location.search).get("job");
      if (!id) return;
      await fetch(`/jobs/${id}/checklist`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          "X-Fieldnote": "audit",
          "Sec-Fetch-Site": "same-origin",
        },
        body: JSON.stringify({
          items: [{ id: input.dataset.note, note: input.value }],
        }),
      });
    };
  });
}

function showPrompt(payload) {
  const box = $("promptBox");
  box.hidden = false;
  const candidates = payload.candidates || [];
  let body = `<h3>${esc(payload.message || payload.reason || "Action needed")}</h3>`;
  if (payload.type === "choice" && candidates.length) {
    body += candidates
      .map(
        (c, i) =>
          `<label class="choice-row"><input type="radio" name="pick" value="${esc(
            c.id ?? i,
          )}"> <strong>${esc(c.title)}</strong><br><small>${esc(
            c.address || c.url || "",
          )}</small></label>`,
      )
      .join("");
    body += `<div class="actions"><button class="primary" id="resolvePick">Use selection</button><button id="resolveSkip">Skip</button></div>`;
  } else {
    body += `<p>Handle this in the browser tab opened by the extension, then continue.</p>
      <div class="actions"><button class="primary" id="resolveContinue">Continue</button><button id="resolveSkip">Skip</button></div>`;
  }
  box.innerHTML = body;
  const send = async (data) => {
    await fetch(`/jobs/${jobId}/resolve`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Fieldnote": "audit",
        "Sec-Fetch-Site": "same-origin",
      },
      body: JSON.stringify(data),
    });
    box.hidden = true;
  };
  $("resolveContinue") &&
    ($("resolveContinue").onclick = () => send({ action: "continue" }));
  $("resolveSkip") && ($("resolveSkip").onclick = () => send({ action: "skip" }));
  $("resolvePick") &&
    ($("resolvePick").onclick = () => {
      const picked = box.querySelector('input[name="pick"]:checked');
      if (!picked) {
        alert("Pick one option.");
        return;
      }
      send({ action: "choose", choice: picked.value });
    });
}

$("lookup").onsubmit = async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const payload = Object.fromEntries(fd);
  payload.country = payload.country.toLowerCase();
  payload.grid_size = +payload.grid_size;
  payload.grid_radius_km = +payload.grid_radius_km;
  const preferFallback = sessionStorage.getItem("fieldnote-mode") === "fallback";
  if (extensionConnected && !extensionPaired) postExt("pair", {});
  if (!extensionConnected && !preferFallback) {
    const go = confirm(
      "Extension not detected. Run server / API fallback mode instead?\n\nClick Cancel to install/pair the extension first.",
    );
    if (!go) return;
    payload.collection_mode = "fallback";
  } else {
    payload.collection_mode = preferFallback ? "fallback" : "extension";
  }
  sessionStorage.removeItem("fieldnote-mode");

  $("submit").disabled = true;
  startedCollectionFor = "";
  $("landing").hidden = true;
  $("progress").hidden = false;
  $("progressTitle").textContent = payload.name;
  $("progressMsg").textContent = "Queuing audit…";
  renderSteps("discovery");
  renderChecklist($("liveChecklist"), null);
  renderChecklistSummary($("liveChecklistSummary"), null);
  try {
    const r = await fetch("/jobs", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Fieldnote": "audit",
        "Sec-Fetch-Site": "same-origin",
      },
      body: JSON.stringify(payload),
    });
    const data = await r.json();
    if (!r.ok) throw Error(data.detail || "Could not start audit");
    jobId = data.id;
    history.replaceState({}, "", `/?job=${jobId}`);
    if (data.collection_plan && payload.collection_mode === "extension") {
      if (data.checklist) {
        current = { checklist: data.checklist };
        renderChecklist($("liveChecklist"), data.checklist);
        renderChecklistSummary($("liveChecklistSummary"), data.checklist);
      }
      startExtensionCollection(jobId, data.collection_plan);
    }
    listen(jobId);
  } catch (err) {
    $("progressMsg").textContent = err.message;
    $("submit").disabled = false;
  }
};

function listen(id) {
  source?.close();
  source = new EventSource(`/jobs/${id}/events`);
  source.onmessage = async (ev) => {
    let msg;
    try {
      msg = JSON.parse(ev.data);
    } catch {
      return;
    }
    if (msg.kind === "progress") {
      $("progressMsg").textContent = msg.message || msg.step;
      if (msg.step) renderSteps(msg.step);
    } else if (msg.kind === "collection_plan") {
      if (msg.checklist) {
        current = { ...(current || {}), checklist: msg.checklist };
        renderChecklist($("liveChecklist"), msg.checklist);
        renderChecklistSummary($("liveChecklistSummary"), msg.checklist);
      }
      if (msg.plan) startExtensionCollection(id, msg.plan);
    } else if (msg.kind === "partial" || msg.kind === "checklist") {
      if (msg.checklist) {
        current = { ...(current || {}), checklist: msg.checklist };
        renderChecklist($("liveChecklist"), msg.checklist);
        renderChecklistSummary($("liveChecklistSummary"), msg.checklist);
      }
    } else if (msg.kind === "awaiting_user") {
      $("progressMsg").textContent = "Waiting for you…";
      showPrompt(msg);
    } else if (msg.kind === "warning") {
      $("progressMsg").textContent = msg.message;
    } else if (msg.kind === "completed" || msg.kind === "failed") {
      source.close();
      const job = await (await fetch("/jobs/" + id)).json();
      if (job.result) show(job.result, id);
      else {
        $("progressMsg").textContent = job.error || "Failed";
        $("submit").disabled = false;
      }
    }
  };
  source.onerror = () => {
    $("progressMsg").textContent =
      ($("progressMsg").textContent || "") + " (reconnecting…)";
  };
}

function scoreCard(scores) {
  if (!scores) return "";
  return `<div class="metrics scores">${Object.entries(scores)
    .map(
      ([k, v]) =>
        `<div><strong>${esc(v?.value ?? "—")}</strong>${esc(k)}<small>${esc(
          v?.band || "",
        )}</small></div>`,
    )
    .join("")}</div>`;
}

function sourceBadge(sources, key) {
  const s = (sources || {})[key];
  return s ? `<span class="src">${esc(s)}</span>` : "";
}

function socialCards(social) {
  const profiles = social?.profiles || {};
  return Object.entries(profiles)
    .map(([platform, p]) => {
      if (!p?.found)
        return `<div class="social-card"><h3>${esc(platform)}</h3><p class="warn">${esc(
          p?.reason || "Not found",
        )}</p></div>`;
      const e = p.engagement || {};
      return `<div class="social-card">
        <h3>${link(p.url, platform)}</h3>
        <p>${esc(p.handle || "")}</p>
        ${line("Followers", e.followers ?? p.followers)}
        ${line("Avg likes", e.avg_likes)}
        ${line("Avg comments", e.avg_comments)}
        ${line("Engagement %", e.engagement_rate_pct)}
        ${line("Posts sampled", e.sampled_posts)}
        ${(p.websites || []).length ? `<p>Bio sites: ${(p.websites || []).map((u) => link(u, new URL(u).hostname)).join(" · ")}</p>` : ""}
      </div>`;
    })
    .join("");
}

function renderMap(grid) {
  const el = $("rankMap");
  if (!el || !grid?.center || !window.L) return;
  const map = L.map(el).setView([grid.center.lat, grid.center.lng], 13);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "© OpenStreetMap",
    maxZoom: 18,
    referrerPolicy: "strict-origin-when-cross-origin",
  }).addTo(map);
  const color = (rank) =>
    rank <= 3 ? "#2f7d4a" : rank <= 7 ? "#c4a035" : rank <= 15 ? "#c46a2d" : "#a44a28";
  (grid.pins || []).forEach((p) => {
    const r = p.rank || 21;
    const marker = L.circleMarker([p.lat, p.lng], {
      radius: 10,
      color: color(r),
      fillColor: color(r),
      fillOpacity: 0.85,
      weight: 1,
    }).addTo(map);
    const top = (p.top3 || []).map((t) => esc(t.name)).join("<br>") || "—";
    marker.bindPopup(
      `<strong>${r >= 21 ? "Unseen" : "#" + r}</strong><br>Top 3:<br>${top}`,
    );
  });
  setTimeout(() => map.invalidateSize(), 200);
}

function show(d, id) {
  current = d;
  if (id) jobId = id;
  $("landing").hidden = true;
  $("progress").hidden = true;
  $("checklistView").hidden = true;
  $("report").hidden = false;
  const scores = d.scores || {};
  const web = d.website || {};
  const gbp = d.gbp || {};
  const social = d.social || {};
  const rankings = d.rankings || {};
  const grid = rankings.grid || {};
  const city = rankings.city || {};
  const pitch = d.pitch || {};
  const q = gbp.quality || {};
  const sources = d.sources || {};
  const checklist = d.checklist;

  $("report").innerHTML = `
  <div class="row"><button id="back">← New audit</button><span class="badge">${esc(
    d.mode || "v3",
  )} · ${esc((d.timestamp || "").slice(0, 10))}</span></div>
  <h1>${esc(d.name)}</h1>
  <p>${esc([d.category, d.address || d.locality, d.major_city].filter(Boolean).join(" · "))}</p>
  <div class="actions"><button id="save" class="primary">Save audit</button><button id="download">Download report ↓</button><button id="downloadChecklist">Checklist .md ↓</button><button id="print">Print / PDF</button></div>
  ${(d.warnings || []).map((w) => `<p class="warn">${esc(w)}</p>`).join("")}
  <section class="card findings">
    <div class="eyebrow">Scores</div>
    ${scoreCard(scores)}
    <div id="pitchBlock">
      <div class="eyebrow">Suggested next step</div>
      <h2>${esc(pitch.title || "")}</h2>
      <p>${esc(pitch.reason || "")}</p>
      ${pitch.draft ? `<blockquote>${esc(pitch.draft)}</blockquote>` : ""}
    </div>
  </section>
  <section class="card">
    <div class="eyebrow">Checklist ${sourceBadge(sources, "maps_discovery")}</div>
    <div id="reportChecklistSummary" class="checklist-summary"></div>
    <div class="filters" id="reportFilters">
      <button type="button" data-filter="all" class="active">All</button>
      <button type="button" data-filter="gaps">Gaps &amp; warnings</button>
      <button type="button" data-filter="manual">Manual checks</button>
    </div>
    <div id="reportChecklist" class="checklist"></div>
  </section>
  <section class="card">
    <div class="eyebrow">01 / Website ${sourceBadge(sources, "website")}</div>
    <h2>${web.present ? link(web.url || d.site, d.site || web.url) : "No website"}</h2>
    <p>${esc(d.site_source || "")} · ${esc(web.score?.band || "")} (${esc(web.score?.value ?? "—")})</p>
    ${web.score?.breakdown ? `<div class="metrics">${Object.entries(web.score.breakdown).map(([k,v])=>`<div><strong>${esc(v)}</strong>${esc(k)}</div>`).join("")}</div>` : ""}
    ${(web.score?.details || []).map((x) => `<p class="warn">${esc(x)}</p>`).join("")}
    <div class="shots">
      ${web.rendered?.screenshots?.desktop ? `<figure><img src="${esc(web.rendered.screenshots.desktop)}" alt="Desktop screenshot"><figcaption>Desktop</figcaption></figure>` : ""}
      ${web.rendered?.screenshots?.mobile ? `<figure><img src="${esc(web.rendered.screenshots.mobile)}" alt="Mobile screenshot"><figcaption>Mobile</figcaption></figure>` : ""}
    </div>
    ${web.pagespeed?.mobile ? `<h3>PageSpeed (mobile) ${sourceBadge(sources, "pagespeed")}</h3>${line("Performance", web.pagespeed.mobile.performance)}${line("SEO", web.pagespeed.mobile.seo)}${line("LCP", web.pagespeed.mobile.lcp)}` : ""}
  </section>
  <section class="card">
    <div class="eyebrow">02 / Social ${sourceBadge(sources, "social")}</div>
    <h2>Profiles &amp; engagement</h2>
    <div class="social-grid">${socialCards(social)}</div>
  </section>
  <section class="card">
    <div class="eyebrow">03 / Google Business Profile ${sourceBadge(sources, "gbp")}</div>
    <h2>Strength ${esc(gbp.score?.value ?? "—")} · ${esc(gbp.score?.band || "")}</h2>
    ${gbp.profile ? line("Rating", gbp.profile.rating) + line("Reviews", gbp.profile.total_reviews) + line("Phone", gbp.profile.phone) + line("Hours", gbp.profile.hours_present ? "Present" : "Check") + line("Photos (approx)", gbp.profile.photo_count) : ""}
    <h3>Review quality</h3>
    ${line("Sample", q.sample)}${line("Days since newest", q.days_since_newest)}${line("Last 30 days", q.reviews_last_30d)}${line("Reply rate", q.reply_rate)}${line("Low-star reply rate", q.low_star_reply_rate)}
    ${q.themes_positive?.length ? `<p>Praised: ${esc(q.themes_positive.join(", "))}</p>` : ""}
    ${q.themes_negative?.length ? `<p class="warn">Complaints: ${esc(q.themes_negative.join(", "))}</p>` : ""}
    ${(gbp.score?.details || []).map((x) => `<p class="warn">${esc(x)}</p>`).join("")}
  </section>
  <section class="card">
    <div class="eyebrow">04 / Local visibility ${sourceBadge(sources, "rankings")}</div>
    <h2>City rankings &amp; rank map</h2>
    <p>Major city: <strong>${esc(d.major_city || "—")}</strong> · Categories: ${esc((d.categories || []).join(", "))}</p>
    ${(city.city_searches || [])
      .map(
        (s) =>
          `<div class="line row"><span>${esc(s.query)}</span><strong>${s.rank ? "#" + s.rank : "Unseen"}</strong></div>
           <small>Competitors: ${esc((s.competitors || []).map((c) => c.name).join(" · ") || "—")}</small>`,
      )
      .join("")}
    ${
      grid.metrics
        ? `<div class="metrics">
      <div><strong>${esc(grid.metrics.arp ?? "—")}</strong>ARP</div>
      <div><strong>${esc(grid.metrics.solv_pct ?? "—")}</strong>SoLV %</div>
      <div><strong>${esc(grid.metrics.total_pins ?? "—")}</strong>Pins</div>
    </div>`
        : ""
    }
    <div id="rankMap" class="rank-map"></div>
    <small>Green #1–3 · Yellow #4–7 · Orange #8–15 · Red 16+/unseen. Tiles © OpenStreetMap.</small>
  </section>`;

  renderChecklistSummary($("reportChecklistSummary"), checklist);
  renderChecklist($("reportChecklist"), checklist);
  document.querySelectorAll("#reportFilters [data-filter]").forEach((btn) => {
    btn.onclick = () => {
      checklistFilter = btn.dataset.filter;
      document
        .querySelectorAll("#reportFilters [data-filter]")
        .forEach((b) => b.classList.toggle("active", b === btn));
      renderChecklist($("reportChecklist"), checklist);
    };
  });

  $("back").onclick = $("home").onclick;
  $("print").onclick = () => window.print();
  $("save").onclick = () => {
    saved = [structuredClone(d), ...saved.filter((x) => x.timestamp !== d.timestamp)].slice(
      0,
      30,
    );
    if (persist()) $("save").textContent = "Saved ✓";
  };
  $("download").onclick = () => {
    const lines = [
      (d.mode || "v3") + " audit · " + d.name,
      d.timestamp,
      pitch.title,
      pitch.reason,
      pitch.draft,
      "",
      JSON.stringify(scores, null, 2),
      "",
      ...(d.warnings || []),
    ];
    const a = document.createElement("a");
    a.download = "assessment-" + (d.timestamp || "").slice(0, 10) + ".txt";
    a.href = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/plain" }));
    a.click();
  };
  $("downloadChecklist").onclick = () => {
    if (!jobId) return;
    window.open(`/jobs/${jobId}/checklist.md`, "_blank");
  };
  renderMap(grid);
  window.scrollTo(0, 0);
  $("submit").disabled = false;
}

$("demo").onclick = () =>
  show({
    mode: "Fictional sample",
    name: "Juniper Bakehouse",
    category: "Bakery",
    address: "Kupandol, Lalitpur, Nepal",
    locality: "Kupandol",
    major_city: "Lalitpur",
    categories: ["bakery", "cake shop", "pastry shop"],
    lat: 27.686,
    lng: 85.316,
    timestamp: new Date().toISOString(),
    site: "https://juniper.example",
    site_source: "Illustrative",
    warnings: [],
    sources: { maps_discovery: "extension", website: "server", pagespeed: "pagespeed" },
    scores: {
      website: { value: 78, band: "Good enough" },
      gbp: { value: 64, band: "Needs work" },
      social: { value: 55, band: "Needs work" },
      visibility: { value: 48, band: "Weak / Rebuild" },
      overall: { value: 61, band: "Needs work" },
    },
    pitch: {
      title: "Google Business Profile optimization",
      reason: "Newest review was 68 days ago · Maps position weak in city search",
      draft:
        "Hi Juniper Bakehouse, I looked at how customers find you in Lalitpur. Would you like a short plan to improve your Google listing?",
    },
    website: {
      present: true,
      url: "https://juniper.example",
      score: {
        value: 78,
        band: "Good enough",
        breakdown: { technical: 18, mobile_speed: 22, conversion: 20, seo_trust: 18 },
        details: [],
      },
      pagespeed: { mobile: { performance: 72, seo: 90, lcp: "2.4 s" } },
      rendered: { screenshots: {} },
      static: {
        checks: {
          "Secure HTTPS": true,
          "Page title": true,
          "Mobile viewport": true,
          "Search description": true,
          "Main heading": true,
          "Contact or order action": true,
          "Image alt attributes": true,
          "Canonical link": true,
          "Social preview image": true,
        },
        signals: {
          "Phone or email": true,
          "Address or directions": true,
          "Opening hours": true,
          "Menu, services or shop link": true,
          "Business details in JSON-LD": true,
        },
      },
    },
    social: {
      profiles: {
        instagram: {
          found: true,
          url: "https://instagram.com/juniper",
          handle: "juniper",
          engagement: {
            followers: 4200,
            avg_likes: 86,
            avg_comments: 4,
            engagement_rate_pct: 2.1,
            sampled_posts: 8,
          },
          websites: [],
        },
        facebook: { found: false, reason: "Not found" },
        tiktok: { found: false, reason: "Not found" },
      },
    },
    gbp: {
      score: { value: 64, band: "Needs work", details: ["Newest review 68 days ago"] },
      profile: {
        rating: 4.4,
        total_reviews: 86,
        phone: "+977…",
        hours_present: true,
        photo_count: 24,
        categories: ["Bakery"],
        address: "Kupandol",
        website: "https://juniper.example",
        description_present: true,
      },
      quality: {
        sample: 10,
        days_since_newest: 68,
        reviews_last_30d: 0,
        reply_rate: 0.2,
        low_star_reply_rate: 0,
        themes_positive: ["fresh", "friendly"],
        themes_negative: ["slow", "wait"],
      },
    },
    rankings: {
      city: {
        city_searches: [
          {
            query: "bakery in Lalitpur",
            rank: 8,
            competitors: [{ name: "Peer A" }, { name: "Peer B" }],
          },
          { query: "cake shop in Lalitpur", rank: null, competitors: [] },
        ],
      },
      grid: {
        center: { lat: 27.686, lng: 85.316 },
        metrics: { arp: 9.2, solv_pct: 22, total_pins: 9 },
        pins: [
          { lat: 27.686, lng: 85.316, rank: 3, top3: [{ name: "Juniper Bakehouse" }] },
          { lat: 27.69, lng: 85.32, rank: 11, top3: [{ name: "Peer A" }] },
          { lat: 27.682, lng: 85.31, rank: 21, top3: [] },
        ],
      },
      score: { value: 48, band: "Weak / Rebuild", details: [] },
    },
    matched: true,
    phone: "+977…",
    phone_match: true,
    checklist: null,
  });

// Deep-link /?job=
(async () => {
  const id = new URLSearchParams(location.search).get("job");
  if (!id) return;
  try {
    const job = await (await fetch("/jobs/" + id)).json();
    if (job.result && job.status === "completed") show(job.result, id);
    else if (job.status === "collecting" || job.status === "running" || job.status === "awaiting_user") {
      jobId = id;
      $("landing").hidden = true;
      $("progress").hidden = false;
      $("progressTitle").textContent = job.input?.name || "Audit";
      if (job.result?.checklist) {
        current = { checklist: job.result.checklist };
        renderChecklist($("liveChecklist"), job.result.checklist);
        renderChecklistSummary($("liveChecklistSummary"), job.result.checklist);
      }
      listen(id);
    }
  } catch {
    /* ignore */
  }
})();
