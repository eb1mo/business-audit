import type { PlasmoMessaging } from "@plasmohq/messaging"

import { extractAutofillFromTabs } from "~lib/tabs"

export type ResponseBody = {
  ok: boolean
  data?: Record<string, string>
  error?: string
}

const handler: PlasmoMessaging.MessageHandler<undefined, ResponseBody> = async (
  _req,
  res
) => {
  try {
    const data = await extractAutofillFromTabs()
    res.send({ ok: true, data })
  } catch (e: any) {
    res.send({ ok: false, error: e?.message || String(e) })
  }
}

export default handler
