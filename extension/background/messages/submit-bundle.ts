import type { PlasmoMessaging } from "@plasmohq/messaging"

import { fromBundle } from "~lib/api"
import { emptyDraft, getDraft, setDraft } from "~lib/storage"
import type { DraftBundle } from "~lib/types"

export type RequestBody = {
  draft?: DraftBundle
}

export type ResponseBody = {
  ok: boolean
  id?: string
  report_url?: string
  status?: string
  error?: string
}

const handler: PlasmoMessaging.MessageHandler<RequestBody, ResponseBody> = async (
  req,
  res
) => {
  try {
    const draft = req.body?.draft || (await getDraft())
    const out = await fromBundle(draft as Record<string, unknown>)
    await setDraft(emptyDraft())
    res.send({ ok: true, ...out })
  } catch (e: any) {
    res.send({ ok: false, error: e?.message || String(e) })
  }
}

export default handler
