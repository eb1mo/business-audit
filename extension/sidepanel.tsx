import { useState } from "react"
import { sendToBackground } from "@plasmohq/messaging"
import { useStorage } from "@plasmohq/storage/hook"

import { storage } from "~lib/storage"
import type { DraftBundle, RunnerState } from "~lib/types"

import "~style.css"

function SidePanel() {
  const [runner] = useStorage<RunnerState>({
    key: "runner",
    instance: storage
  })
  const [draft] = useStorage<DraftBundle>({
    key: "draft",
    instance: storage
  })
  const [serverUrl] = useStorage<string>({
    key: "serverUrl",
    instance: storage
  })
  const [token] = useStorage<string>({ key: "token", instance: storage })
  const [msg, setMsg] = useState("")
  const paired = Boolean(token)

  const current = draft || {
    name: "",
    website: "",
    maps_discovery: undefined,
    gbp: undefined,
    social: undefined,
    website_rendered: undefined,
    city_rankings: undefined,
    geo_grid: undefined
  }

  const captured = [
    current.maps_discovery && "Maps",
    current.gbp && "GBP",
    current.social && "Social",
    current.website_rendered && "Website",
    current.city_rankings && "City ranks",
    current.geo_grid && "Geo-grid"
  ].filter(Boolean)

  const pairNow = async () => {
    setMsg("Pairing…")
    try {
      const base = (serverUrl || "http://127.0.0.1:3000").replace(/\/$/, "")
      const res = await fetch(`${base}/api/ext/pair-info`)
      if (!res.ok) throw new Error("Could not reach Fieldnote on " + base)
      const info = await res.json()
      const resp = await sendToBackground({
        name: "pair",
        body: { serverUrl: info.serverUrl || base, token: info.token }
      })
      setMsg(resp?.ok ? "Paired with Fieldnote" : resp?.error || "Pairing failed")
    } catch (e: any) {
      setMsg(e?.message || "Pairing failed")
    }
  }

  const capture = async () => {
    setMsg("Capturing…")
    const resp = await sendToBackground({ name: "capture-current" })
    setMsg(resp?.ok ? `Captured ${resp.section}` : resp?.error || "Failed")
  }

  const submit = async () => {
    setMsg("Sending to website…")
    const resp = await sendToBackground({
      name: "submit-bundle",
      body: { draft: current as DraftBundle }
    })
    if (resp?.ok && resp.report_url) {
      const base = (serverUrl || "http://127.0.0.1:3000").replace(/\/$/, "")
      await chrome.tabs.create({ url: base + resp.report_url })
      setMsg("Report opened")
    } else {
      setMsg(resp?.error || "Submit failed")
    }
  }

  const cancel = async () => {
    await sendToBackground({ name: "cancel" })
  }

  return (
    <div className="wrap">
      <h1>Fieldnote collector</h1>
      <span className={`badge ${paired ? "" : "warn"}`}>
        {paired ? "Paired" : "Not paired"}
      </span>
      <div className="card">
        <h2>Automated run</h2>
        <p className="status">
          {runner?.status || "idle"}
          {runner?.message ? ` · ${runner.message}` : ""}
        </p>
        {!paired ? (
          <>
            <small>
              The website badge only means the extension is installed. Pair it with the local
              Fieldnote server to collect Maps, socials and screenshots.
            </small>
            <button className="primary" onClick={pairNow}>
              Pair with Fieldnote
            </button>
          </>
        ) : runner?.status === "running" ? (
          <button className="danger" onClick={cancel}>
            Cancel
          </button>
        ) : (
          <small>Start audits from the Fieldnote website with the extension paired.</small>
        )}
      </div>

      <div className="card">
        <h2>Manual capture</h2>
        <p>
          Open Maps / GBP / IG / FB / TikTok / website tabs, then capture. Send the bundle when
          ready.
        </p>
        <ul className="list">
          <li>Name: {current.name || "—"}</li>
          <li>Website: {current.website || "—"}</li>
          <li>Captured: {captured.length ? captured.join(", ") : "nothing yet"}</li>
        </ul>
        <button className="primary" onClick={capture}>
          Capture current tab
        </button>
        <button onClick={submit} disabled={!captured.length}>
          Send to Website & Generate Report
        </button>
      </div>
      {msg ? <small>{msg}</small> : null}
    </div>
  )
}

export default SidePanel
