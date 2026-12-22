import { useState } from "react"
import { sendToBackground } from "@plasmohq/messaging"
import { useStorage } from "@plasmohq/storage/hook"

import { storage } from "~lib/storage"

import "~style.css"

function OptionsPage() {
  const [serverUrl, setServerUrl] = useStorage<string>(
    { key: "serverUrl", instance: storage },
    "http://127.0.0.1:3000"
  )
  const [token, setToken] = useStorage<string>({ key: "token", instance: storage }, "")
  const [msg, setMsg] = useState("")

  const save = async () => {
    const resp = await sendToBackground({
      name: "pair",
      body: {
        serverUrl: serverUrl || "http://127.0.0.1:3000",
        token: token || ""
      }
    })
    setMsg(resp?.ok ? "Saved" : resp?.error || "Failed")
  }

  const requestDebugger = async () => {
    try {
      await chrome.permissions.request({ permissions: ["debugger"] })
      setMsg("Debugger permission granted (optional geo override)")
    } catch {
      setMsg("Debugger permission denied")
    }
  }

  return (
    <div className="wrap">
      <h1>Fieldnote settings</h1>
      <label>Server URL</label>
      <input
        value={serverUrl || ""}
        onChange={(e) => setServerUrl(e.target.value)}
      />
      <label>Pairing token</label>
      <input value={token || ""} onChange={(e) => setToken(e.target.value)} />
      <p>
        On the Fieldnote website, open <strong>Setup → Pair extension</strong> for one-click
        pairing, or paste the token from <code>data/extension-token</code>. After reloading the
        extension, allow access to websites so audits can read business pages.
      </p>
      <button className="primary" onClick={save}>
        Save
      </button>
      <button onClick={requestDebugger}>Enable debugger (optional geo-grid)</button>
      {msg ? <small>{msg}</small> : null}
    </div>
  )
}

export default OptionsPage
