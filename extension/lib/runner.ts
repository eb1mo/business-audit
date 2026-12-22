import { failJob, finalize, ingest, progress, promptUser } from "~lib/api"
import { setRunnerState } from "~lib/storage"
import type { CollectionPlan, CollectionTask } from "~lib/types"
import {
  CHALLENGE_JS,
  FB_JS,
  GBP_CLICK_NEWEST_JS,
  GBP_OPEN_REVIEWS_JS,
  GBP_PROFILE_JS,
  GBP_REVIEWS_JS,
  GBP_SORT_NEWEST_JS,
  IG_JS,
  LOGIN_WALL_JS,
  MAPS_CANDIDATES_JS,
  MAPS_DETAILS_JS,
  MAPS_LIST_JS,
  TT_JS,
  WEBSITE_METRICS_JS,
  captureVisible,
  ensureTab,
  waitComplete,
  evalJson,
  scrollReviews,
  sleep
} from "~lib/tabs"

let collectorTabId: number | undefined
let cancelFlag = false
let running = false

async function setStatus(
  jobId: string | null,
  status: "idle" | "running" | "paused" | "done" | "error",
  message: string,
  step = ""
) {
  await setRunnerState({ jobId, status, message, step })
}

export function cancelCollection() {
  cancelFlag = true
}

export function isCollectionRunning() {
  return running
}

async function maybeChallenge(jobId: string, tabId: number, reason: string) {
  const blocked = await evalJson<boolean>(tabId, CHALLENGE_JS)
  if (!blocked) return
  await progress(jobId, "challenge", "Browser challenge detected")
  const answer = await promptUser(jobId, {
    reason,
    type: "continue",
    message: "Solve the CAPTCHA / login in the open tab, then continue."
  })
  if (answer?.action === "skip") throw new Error("Skipped after challenge")
  await sleep(1500)
}

async function runMapsDiscovery(jobId: string, task: CollectionTask) {
  await progress(jobId, "discovery", `Searching Maps for “${task.query || ""}”`)
  collectorTabId = await ensureTab(task.url || "", collectorTabId)
  await maybeChallenge(jobId, collectorTabId, "maps_challenge")
  const candidates = await evalJson<any[]>(collectorTabId, MAPS_CANDIDATES_JS)
  let details: any = null

  if (candidates?.length === 1 && candidates[0].single) {
    details = await evalJson(collectorTabId, MAPS_DETAILS_JS)
  } else if (candidates?.length === 1) {
    collectorTabId = await ensureTab(candidates[0].href, collectorTabId)
    await sleep(1800)
    details = await evalJson(collectorTabId, MAPS_DETAILS_JS)
  } else if (candidates?.length > 1) {
    const answer = await promptUser(jobId, {
      reason: "business_choice",
      type: "choice",
      message: "Multiple businesses matched. Pick the correct one.",
      candidates: candidates.slice(0, 12).map((c, i) => ({
        id: String(i),
        title: c.title,
        address: c.snippet || "",
        url: c.href
      }))
    })
    if (answer?.action === "skip" || answer?.choice == null || answer?.choice === "") {
      return ingest(jobId, "maps_discovery", { matched: false, name: task.query || "" })
    }
    const chosen = candidates[Number(answer.choice)]
    collectorTabId = await ensureTab(chosen.href, collectorTabId)
    await sleep(1800)
    details = await evalJson(collectorTabId, MAPS_DETAILS_JS)
  } else {
    return ingest(jobId, "maps_discovery", { matched: false, name: task.query || "" })
  }

  details.matched = true
  return ingest(jobId, "maps_discovery", details)
}

async function runGbp(jobId: string, task: CollectionTask) {
  await progress(jobId, "gbp", "Collecting GBP & reviews")
  const url = task.maps_url || (task.place as any)?.maps_url || ""
  if (url) collectorTabId = await ensureTab(url, collectorTabId)
  await maybeChallenge(jobId, collectorTabId!, "gbp_challenge")
  const profileExtra = await evalJson<any>(collectorTabId!, GBP_PROFILE_JS)
  await evalJson(collectorTabId!, GBP_OPEN_REVIEWS_JS)
  await sleep(1200)
  await evalJson(collectorTabId!, GBP_SORT_NEWEST_JS)
  await sleep(400)
  await evalJson(collectorTabId!, GBP_CLICK_NEWEST_JS)
  await sleep(1000)
  await scrollReviews(collectorTabId!)
  const reviews = await evalJson<any[]>(collectorTabId!, GBP_REVIEWS_JS)
  const place = (task.place || {}) as Record<string, any>
  return ingest(jobId, "gbp", {
    profile: {
      ...place,
      ...profileExtra,
      categories: profileExtra.categories || (place.category ? [place.category] : []),
      hours_present: profileExtra.hours_present ?? place.hours_present,
      description_present: profileExtra.description_present ?? !!place.description,
      photo_count: place.photo_count || 0
    },
    reviews
  })
}

async function runSocials(jobId: string, task: CollectionTask) {
  const profiles: Record<string, any> = {}
  for (const p of task.profiles || []) {
    await progress(jobId, "socials", `Checking ${p.platform}`)
    if (!p.url) {
      profiles[p.platform] = { found: false, reason: "No URL provided" }
      continue
    }
    collectorTabId = await ensureTab(p.url, collectorTabId)
    await sleep(2000)
    const login = await evalJson<boolean>(collectorTabId, LOGIN_WALL_JS)
    if (login) {
      const answer = await promptUser(jobId, {
        reason: `login_${p.platform}`,
        type: "continue",
        message: `${p.platform} needs login. Sign in in the tab, then continue.`
      })
      if (answer?.action === "skip") {
        profiles[p.platform] = { found: false, url: p.url, reason: "Login skipped" }
        continue
      }
      await sleep(2000)
    }
    const code = p.platform === "instagram" ? IG_JS : p.platform === "facebook" ? FB_JS : TT_JS
    profiles[p.platform] = await evalJson(collectorTabId, code)
  }
  return ingest(jobId, "social", { profiles })
}

async function runWebsite(jobId: string, task: CollectionTask) {
  await progress(jobId, "website", `Rendering ${task.url}`)
  if (!task.url) return { ok: true, next_tasks: [] }
  const desk = await chrome.windows.create({
    url: task.url,
    type: "popup",
    width: 1366,
    height: 768,
    focused: false
  })
  const deskTabId = desk.tabs?.[0]?.id
  if (!deskTabId) throw new Error("No desktop render tab")
  await waitComplete(deskTabId)
  const desktop = await evalJson<any>(deskTabId, WEBSITE_METRICS_JS)
  const shotDesk = await captureVisible(deskTabId)
  await chrome.windows.update(desk.id!, { width: 390, height: 844 })
  await sleep(1200)
  const mobile = await evalJson<any>(deskTabId, WEBSITE_METRICS_JS)
  const shotMobile = await captureVisible(deskTabId)
  try {
    if (desk.id) await chrome.windows.remove(desk.id)
  } catch {
    /* ignore */
  }
  return ingest(jobId, "website_rendered", {
    url: task.url,
    desktop,
    mobile,
    screenshot_desktop_b64: shotDesk,
    screenshot_mobile_b64: shotMobile,
    console_errors: 0,
    http_errors: 0
  })
}

async function runCityRanking(jobId: string, task: CollectionTask, collected: any[]) {
  await progress(jobId, "rankings", `City search: ${task.query}`)
  collectorTabId = await ensureTab(task.url || "", collectorTabId)
  await maybeChallenge(jobId, collectorTabId, "rankings_challenge")
  await sleep(1800)
  const listings = await evalJson<any[]>(collectorTabId, MAPS_LIST_JS)
  collected.push({
    query: task.query,
    category: task.category,
    listings,
    depth: listings.length
  })
}

async function runGeoGrid(jobId: string, task: CollectionTask) {
  await progress(jobId, "geogrid", `Rank map ${task.size}×${task.size}`)
  const pinsOut: any[] = []
  const pins = task.pins || []
  for (let i = 0; i < pins.length; i++) {
    if (cancelFlag) break
    const pin = pins[i]
    await progress(jobId, "geogrid", `Pin ${i + 1}/${pins.length}`, {
      current: i + 1,
      total: pins.length
    })
    const url = `https://www.google.com/maps/search/${encodeURIComponent(
      task.category || "business"
    )}/@${pin.lat},${pin.lng},14z`
    collectorTabId = await ensureTab(url, collectorTabId)
    await sleep(1600)
    try {
      const blocked = await evalJson<boolean>(collectorTabId, CHALLENGE_JS)
      if (blocked) {
        const answer = await promptUser(jobId, {
          reason: "geogrid_challenge",
          type: "continue",
          message: "Geo-grid challenged. Solve it, then continue (or skip)."
        })
        if (answer?.action === "skip") break
      }
      const listings = await evalJson<any[]>(collectorTabId, MAPS_LIST_JS)
      pinsOut.push({
        ...pin,
        listings,
        top3: listings.slice(0, 3).map((x) => ({ name: x.title, rating: x.rating }))
      })
    } catch (e: any) {
      pinsOut.push({ ...pin, rank: 21, seen: false, error: String(e) })
    }
    await sleep(400)
  }
  return ingest(jobId, "geo_grid", {
    category: task.category,
    size: task.size,
    radius_km: task.radius_km,
    center: task.center,
    pins: pinsOut
  })
}

export async function runCollectionPlan(jobId: string, plan: CollectionPlan) {
  if (running) throw new Error("A collection is already running")
  running = true
  cancelFlag = false
  await setStatus(jobId, "running", "Starting collection", "discovery")
  let queue = [...(plan.tasks || [])]
  const cityCollected: any[] = []

  try {
    while (queue.length && !cancelFlag) {
      const task = queue.shift()!
      let resp: any = { next_tasks: [] }
      if (task.type === "maps_discovery") resp = await runMapsDiscovery(jobId, task)
      else if (task.type === "gbp") resp = await runGbp(jobId, task)
      else if (task.type === "socials") resp = await runSocials(jobId, task)
      else if (task.type === "website_rendered") resp = await runWebsite(jobId, task)
      else if (task.type === "city_ranking") {
        await runCityRanking(jobId, task, cityCollected)
        const moreCity = queue.some((t) => t.type === "city_ranking")
        if (!moreCity) {
          resp = await ingest(jobId, "city_rankings", { city_searches: cityCollected })
        }
      } else if (task.type === "geo_grid") resp = await runGeoGrid(jobId, task)

      for (const next of resp?.next_tasks || []) {
        if (!queue.find((t) => t.id === next.id)) queue.push(next)
      }
    }

    if (cancelFlag) {
      await setStatus(jobId, "idle", "Cancelled", "cancelled")
      return { ok: false, cancelled: true }
    }

    await progress(jobId, "finalize", "Finalizing on server…")
    await finalize(jobId)
    await setStatus(jobId, "done", "Audit complete", "done")
    return { ok: true }
  } catch (e: any) {
    const message = e?.message || String(e)
    await setStatus(jobId, "error", message, "failed")
    try {
      await failJob(jobId, message)
    } catch {
      /* website still shows the side-panel error if the API is unreachable */
    }
    throw e
  } finally {
    running = false
    if (collectorTabId) {
      try {
        await chrome.tabs.remove(collectorTabId)
      } catch {
        /* ignore */
      }
      collectorTabId = undefined
    }
  }
}
