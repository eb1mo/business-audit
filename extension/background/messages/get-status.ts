import type { PlasmoMessaging } from "@plasmohq/messaging"

import { getDraft, getRunnerState, getSettings } from "~lib/storage"

export type ResponseBody = {
  ok: boolean
  runner: Awaited<ReturnType<typeof getRunnerState>>
  settings: Awaited<ReturnType<typeof getSettings>>
  draft: Awaited<ReturnType<typeof getDraft>>
}

const handler: PlasmoMessaging.MessageHandler<undefined, ResponseBody> = async (
  _req,
  res
) => {
  res.send({
    ok: true,
    runner: await getRunnerState(),
    settings: await getSettings(),
    draft: await getDraft()
  })
}

export default handler
