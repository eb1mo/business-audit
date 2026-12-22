import { Storage } from "@plasmohq/storage"

import type { DraftBundle, RunnerState } from "~lib/types"

export const storage = new Storage({ area: "local" })

export function emptyDraft(): DraftBundle {
  return {
    name: "",
    area: "",
    category: "",
    website: "",
    country: "np",
    instagram: "",
    facebook: "",
    tiktok: "",
    grid_size: 5,
    grid_radius_km: 5
  }
}

export async function getSettings() {
  const serverUrl = (await storage.get<string>("serverUrl")) || "http://127.0.0.1:3000"
  const token = (await storage.get<string>("token")) || ""
  return { serverUrl: serverUrl.replace(/\/$/, ""), token }
}

export async function setSettings(serverUrl: string, token: string) {
  await storage.set("serverUrl", serverUrl.replace(/\/$/, ""))
  await storage.set("token", token)
}

export async function getDraft(): Promise<DraftBundle> {
  return (await storage.get<DraftBundle>("draft")) || emptyDraft()
}

export async function setDraft(draft: DraftBundle) {
  await storage.set("draft", draft)
}

export async function getRunnerState(): Promise<RunnerState> {
  return (
    (await storage.get<RunnerState>("runner")) || {
      jobId: null,
      status: "idle",
      message: "",
      step: ""
    }
  )
}

export async function setRunnerState(state: RunnerState) {
  await storage.set("runner", state)
}
