import type { PlasmoMessaging } from "@plasmohq/messaging"

import { getDraft, setDraft } from "~lib/storage"
import type { DraftBundle } from "~lib/types"
import { captureCurrentTabPayload } from "~lib/tabs"

export type ResponseBody = {
  ok: boolean
  draft?: DraftBundle
  section?: string
  error?: string
}

const handler: PlasmoMessaging.MessageHandler<undefined, ResponseBody> = async (
  _req,
  res
) => {
  try {
    const payload = await captureCurrentTabPayload()
    const draft = await getDraft()
    const next: DraftBundle = { ...draft }

    if (payload.section === "maps_bundle") {
      next.maps_discovery = (payload.data as any).maps_discovery
      next.gbp = (payload.data as any).gbp
      const d = next.maps_discovery as any
      if (d?.name) next.name = d.name
      if (d?.category) next.category = d.category
      if (d?.address) next.area = String(d.address).split(",")[0]
      if (d?.website) next.website = d.website
    } else if (payload.section === "website_rendered") {
      next.website_rendered = payload.data as any
      next.website = (payload.data as any).url || next.website
    } else if (payload.section.startsWith("social_")) {
      const platform = payload.section.replace("social_", "")
      const profiles = { ...((next.social as any)?.profiles || {}) }
      profiles[platform] = payload.data
      next.social = { profiles }
      ;(next as any)[platform] = (payload.data as any).url || (next as any)[platform]
    }

    await setDraft(next)
    res.send({ ok: true, draft: next, section: payload.section })
  } catch (e: any) {
    res.send({ ok: false, error: e?.message || String(e) })
  }
}

export default handler
