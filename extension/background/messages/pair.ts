import type { PlasmoMessaging } from "@plasmohq/messaging"

import { setSettings } from "~lib/storage"

export type RequestBody = {
  serverUrl: string
  token: string
}

export type ResponseBody = {
  ok: boolean
  error?: string
}

const handler: PlasmoMessaging.MessageHandler<RequestBody, ResponseBody> = async (
  req,
  res
) => {
  try {
    const serverUrl = (req.body?.serverUrl || "").trim()
    const token = (req.body?.token || "").trim()
    if (!serverUrl || !token) {
      res.send({ ok: false, error: "serverUrl and token are required" })
      return
    }
    await setSettings(serverUrl, token)
    res.send({ ok: true })
  } catch (e: any) {
    res.send({ ok: false, error: e?.message || String(e) })
  }
}

export default handler
