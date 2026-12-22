import type { PlasmoMessaging } from "@plasmohq/messaging"

import { cancelCollection } from "~lib/runner"
import { setRunnerState } from "~lib/storage"

export type ResponseBody = {
  ok: boolean
}

const handler: PlasmoMessaging.MessageHandler<undefined, ResponseBody> = async (
  _req,
  res
) => {
  cancelCollection()
  await setRunnerState({
    jobId: null,
    status: "idle",
    message: "Cancelled",
    step: ""
  })
  res.send({ ok: true })
}

export default handler
