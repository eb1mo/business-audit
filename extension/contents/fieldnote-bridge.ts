import type { PlasmoCSConfig } from "plasmo"
import { sendToBackground } from "@plasmohq/messaging"

export const config: PlasmoCSConfig = {
  matches: ["http://127.0.0.1:3000/*", "http://localhost:3000/*"],
  run_at: "document_idle"
}

const SOURCE = "fieldnote-extension"

function post(type: string, payload: Record<string, unknown> = {}) {
  window.postMessage({ source: SOURCE, type, ...payload }, window.location.origin)
}

async function pairFromPage() {
  const res = await fetch("/api/ext/pair-info", { credentials: "same-origin" })
  if (!res.ok) throw new Error("Could not load pairing token from Fieldnote")
  const info = await res.json()
  if (!info?.token) throw new Error("Fieldnote did not return a pairing token")
  const resp = await sendToBackground({
    name: "pair",
    body: {
      serverUrl: info.serverUrl || window.location.origin,
      token: info.token
    }
  })
  if (!resp?.ok) throw new Error(resp?.error || "Pairing failed")
  return resp
}

async function announce(pairedHint?: boolean) {
  let paired = Boolean(pairedHint)
  try {
    const status = await sendToBackground({ name: "get-status" })
    paired = Boolean(status?.settings?.token)
    if (!paired) {
      await pairFromPage()
      paired = true
    }
  } catch (e: any) {
    post("hello", { version: 3, paired: false, error: e?.message || String(e) })
    return
  }
  post("hello", { version: 3, paired })
}

// Announce presence and auto-pair with the local Fieldnote server
announce()
const helloTimer = setInterval(() => announce(), 8000)
window.addEventListener("unload", () => clearInterval(helloTimer))

/**
 * Thin page bridge: the website uses window.postMessage (no chrome.* access).
 * This content script forwards to Plasmo BGSW handlers via sendToBackground.
 */
window.addEventListener("message", async (event) => {
  if (event.source !== window || event.origin !== window.location.origin) return
  const data = event.data
  if (!data || data.target !== SOURCE) return

  try {
    if (data.type === "ping") {
      await announce()
      return
    }

    if (data.type === "pair") {
      try {
        if (data.serverUrl && data.token) {
          const resp = await sendToBackground({
            name: "pair",
            body: { serverUrl: data.serverUrl, token: data.token }
          })
          post("pair-result", { ...(resp || {}) })
        } else {
          await pairFromPage()
          post("pair-result", { ok: true })
        }
      } catch (e: any) {
        post("pair-result", { ok: false, error: e?.message || String(e) })
      }
      return
    }

    if (data.type === "autofill-request") {
      const resp = await sendToBackground({ name: "autofill" })
      post("autofill-result", { ...(resp || {}) })
      return
    }

    if (data.type === "start-collection") {
      try {
        await pairFromPage()
      } catch {
        /* start-collection also auto-pairs in the background worker */
      }
      const resp = await sendToBackground({
        name: "start-collection",
        body: { jobId: data.jobId, plan: data.plan }
      })
      post("collection-started", { ...(resp || {}) })
      return
    }

    if (data.type === "cancel-collection") {
      const resp = await sendToBackground({ name: "cancel" })
      post("collection-cancelled", { ...(resp || {}) })
    }
  } catch (e: any) {
    post("error", { error: e?.message || String(e) })
  }
})

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type === "ensure-pair") {
    pairFromPage()
      .then(() => sendResponse({ ok: true }))
      .catch((e) => sendResponse({ ok: false, error: e?.message || String(e) }))
    return true
  }
  return false
})

export {}
