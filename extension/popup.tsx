import { useState } from "react"
import { sendToBackground } from "@plasmohq/messaging"
import { useStorage } from "@plasmohq/storage/hook"

import { storage } from "~lib/storage"
import type { RunnerState } from "~lib/types"

import "~style.css"

function IndexPopup() {
  const [runner] = useStorage<RunnerState>({
    key: "runner",
    instance: storage
  })
  const [token] = useStorage<string>({ key: "token", instance: storage })
  const [msg, setMsg] = useState("")

  const paired = Boolean(token)

  const capture = async () => {
    setMsg("Capturing…")
    const resp = await sendToBackground({ name: "capture-current" })
    setMsg(resp?.ok ? `Captured ${resp.section}` : resp?.error || "Failed")
  }

  const openSide = async () => {
    const win = await chrome.windows.getCurrent()
    if (win.id != null && chrome.sidePanel?.open) {
      await chrome.sidePanel.open({ windowId: win.id })
    }
  }

  return (
    <div className="wrap">
      <h1>Fieldnote</h1>
      <span className={`badge ${paired ? "" : "warn"}`}>
        {paired ? "Paired" : "Not paired"}
      </span>
      <p className="status">
        {runner?.status === "running"
          ? runner.message || "Collecting…"
          : runner?.status === "done"
            ? "Last audit complete"
            : "Ready"}
      </p>
      <button className="primary" onClick={capture}>
        Capture current tab
      </button>
      <div className="row">
        <button onClick={openSide}>Open side panel</button>
        <button onClick={() => chrome.runtime.openOptionsPage()}>Settings</button>
      </div>
      {msg ? <small>{msg}</small> : null}
    </div>
  )
}

export default IndexPopup
