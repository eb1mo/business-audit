import { getSettings, setSettings } from "~lib/storage"

export async function ensurePaired() {
  let { serverUrl, token } = await getSettings()
  if (serverUrl && token) return { serverUrl, token }
  const base = (serverUrl || "http://127.0.0.1:3000").replace(/\/$/, "")
  const res = await fetch(`${base}/api/ext/pair-info`)
  if (!res.ok) {
    throw new Error("Extension not paired. Open the Fieldnote website, then reload this panel.")
  }
  const info = await res.json()
  if (!info?.token) {
    throw new Error("Extension not paired. Open the Fieldnote website, then reload this panel.")
  }
  await setSettings(info.serverUrl || base, info.token)
  return getSettings()
}

async function request(path: string, init: RequestInit = {}) {
  const { serverUrl, token } = await ensurePaired()
  if (!serverUrl || !token) {
    throw new Error("Extension not paired. Open the Fieldnote website, then reload this panel.")
  }
  const headers: Record<string, string> = {
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string>)
  }
  const res = await fetch(`${serverUrl}${path}`, { ...init, headers })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || `HTTP ${res.status}`)
  }
  return res.json()
}

export async function ingest(jobId: string, section: string, data: unknown, source = "extension") {
  return request(`/api/ext/jobs/${jobId}/ingest`, {
    method: "POST",
    body: JSON.stringify({ section, data, source })
  })
}

export async function progress(jobId: string, step: string, message: string, extra: Record<string, unknown> = {}) {
  return request(`/api/ext/jobs/${jobId}/progress`, {
    method: "POST",
    body: JSON.stringify({ step, message, ...extra })
  })
}

export async function promptUser(jobId: string, payload: Record<string, unknown>) {
  return request(`/api/ext/jobs/${jobId}/prompt`, {
    method: "POST",
    body: JSON.stringify(payload)
  })
}

export async function finalize(jobId: string) {
  return request(`/api/ext/jobs/${jobId}/finalize`, { method: "POST", body: "{}" })
}

export async function failJob(jobId: string, message: string) {
  return request(`/api/ext/jobs/${jobId}/fail`, {
    method: "POST",
    body: JSON.stringify({ message })
  })
}

export async function fromBundle(bundle: Record<string, unknown>) {
  return request(`/api/ext/jobs/from-bundle`, {
    method: "POST",
    body: JSON.stringify(bundle)
  })
}
