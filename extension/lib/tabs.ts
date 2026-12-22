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
  detectPageKind
} from "~lib/extractors"

export async function sleep(ms: number) {
  await new Promise((r) => setTimeout(r, ms + Math.floor(Math.random() * 200)))
}

export async function ensureTab(url: string, existingId?: number): Promise<number> {
  if (existingId) {
    await chrome.tabs.update(existingId, { url, active: false })
    await waitComplete(existingId)
    return existingId
  }
  const tab = await chrome.tabs.create({ url, active: false })
  if (!tab.id) throw new Error("Could not open collector tab")
  await waitComplete(tab.id)
  return tab.id
}

export async function waitComplete(tabId: number, timeout = 45000) {
  const start = Date.now()
  while (Date.now() - start < timeout) {
    const tab = await chrome.tabs.get(tabId)
    if (tab.status === "complete") {
      await sleep(1200)
      return
    }
    await sleep(300)
  }
}

async function assertTabAccess(tabId: number) {
  const tab = await chrome.tabs.get(tabId)
  const url = tab.url || ""
  if (!/^https?:/i.test(url)) {
    throw new Error(`Cannot inspect this tab (${url || "unknown URL"})`)
  }
  const origin = `${new URL(url).origin}/*`
  const allowed = await chrome.permissions.contains({ origins: [origin] })
  if (!allowed) {
    throw new Error(
      `Cannot access ${url}. Reload the Fieldnote extension and allow access to all websites.`
    )
  }
}

export async function evalJson<T = unknown>(tabId: number, code: string): Promise<T> {
  await assertTabAccess(tabId)
  const [{ result }] = await chrome.scripting.executeScript({
    target: { tabId },
    world: "MAIN",
    func: (c: string) => {
      // eslint-disable-next-line no-eval
      return eval(c)
    },
    args: [code]
  })
  return result as T
}

export async function scrollReviews(tabId: number, times = 6) {
  for (let i = 0; i < times; i++) {
    await chrome.scripting.executeScript({
      target: { tabId },
      func: () => window.scrollBy(0, 2400)
    })
    await sleep(700)
  }
}

export async function captureVisible(tabId: number): Promise<string> {
  const tab = await chrome.tabs.get(tabId)
  if (tab.windowId != null) {
    await chrome.windows.update(tab.windowId, { focused: true })
  }
  await chrome.tabs.update(tabId, { active: true })
  await sleep(400)
  const dataUrl = await chrome.tabs.captureVisibleTab(tab.windowId, { format: "png" })
  return dataUrl
}

export async function extractAutofillFromTabs() {
  const tabs = await chrome.tabs.query({})
  const out: Record<string, string> = {
    name: "",
    area: "",
    category: "",
    website: "",
    instagram: "",
    facebook: "",
    tiktok: ""
  }
  for (const tab of tabs) {
    if (!tab.id || !tab.url) continue
    const kind = detectPageKind(tab.url)
    try {
      if (kind === "maps_place") {
        const details = await evalJson<any>(tab.id, MAPS_DETAILS_JS)
        if (details?.name) out.name = details.name
        if (details?.category) out.category = details.category
        if (details?.address) out.area = String(details.address).split(",")[0] || out.area
        if (details?.website && !/instagram|facebook|tiktok/i.test(details.website)) {
          out.website = details.website
        }
      } else if (kind === "instagram") {
        out.instagram = tab.url
      } else if (kind === "facebook") {
        out.facebook = tab.url
      } else if (kind === "tiktok") {
        out.tiktok = tab.url
      } else if (kind === "website") {
        if (!out.website) out.website = tab.url
        const title = tab.title || ""
        if (!out.name && title) out.name = title.split("|")[0].split("-")[0].trim()
      }
    } catch {
      /* skip tab */
    }
  }
  return out
}

export async function captureCurrentTabPayload() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true })
  if (!tab?.id || !tab.url) throw new Error("No active tab")
  const kind = detectPageKind(tab.url)
  if (kind === "maps_place" || kind === "maps_search") {
    if (kind === "maps_search") {
      const candidates = await evalJson<any[]>(tab.id, MAPS_CANDIDATES_JS)
      return { section: "maps_search", data: { candidates } }
    }
    const details = await evalJson<any>(tab.id, MAPS_DETAILS_JS)
    const profile = await evalJson<any>(tab.id, GBP_PROFILE_JS)
    await evalJson(tab.id, GBP_OPEN_REVIEWS_JS)
    await sleep(1000)
    await evalJson(tab.id, GBP_SORT_NEWEST_JS)
    await sleep(500)
    await evalJson(tab.id, GBP_CLICK_NEWEST_JS)
    await sleep(1000)
    await scrollReviews(tab.id)
    const reviews = await evalJson<any[]>(tab.id, GBP_REVIEWS_JS)
    return {
      section: "maps_bundle",
      data: {
        maps_discovery: details,
        gbp: {
          profile: {
            ...profile,
            name: details?.name || profile?.name,
            category: details?.category || "",
            address: details?.address || "",
            phone: details?.phone || "",
            website: details?.website || "",
            rating: details?.rating,
            total_reviews: details?.reviews,
            photo_count: details?.photo_count || 0
          },
          reviews
        }
      }
    }
  }
  if (kind === "instagram") {
    const login = await evalJson<boolean>(tab.id, LOGIN_WALL_JS)
    if (login) throw new Error("Instagram login wall — sign in, then capture again")
    return { section: "social_instagram", data: await evalJson(tab.id, IG_JS) }
  }
  if (kind === "facebook") {
    const login = await evalJson<boolean>(tab.id, LOGIN_WALL_JS)
    if (login) throw new Error("Facebook login wall — sign in, then capture again")
    return { section: "social_facebook", data: await evalJson(tab.id, FB_JS) }
  }
  if (kind === "tiktok") {
    const login = await evalJson<boolean>(tab.id, LOGIN_WALL_JS)
    if (login) throw new Error("TikTok login wall — sign in, then capture again")
    return { section: "social_tiktok", data: await evalJson(tab.id, TT_JS) }
  }
  if (kind === "website") {
    const metrics = await evalJson<any>(tab.id, WEBSITE_METRICS_JS)
    const shot = await captureVisible(tab.id)
    return {
      section: "website_rendered",
      data: {
        url: tab.url,
        desktop: metrics,
        mobile: metrics,
        screenshot_desktop_b64: shot,
        console_errors: 0,
        http_errors: 0
      }
    }
  }
  throw new Error("Unsupported page for capture")
}

export {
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
  WEBSITE_METRICS_JS
}
