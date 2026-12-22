import type { PlasmoMessaging } from "@plasmohq/messaging"

import { ensurePaired } from "~lib/api"
import { isCollectionRunning, runCollectionPlan } from "~lib/runner"
import { getRunnerState } from "~lib/storage"
import type { CollectionPlan } from "~lib/types"

export type RequestBody = {
  jobId: string
  plan: CollectionPlan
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
    const jobId = req.body?.jobId
    const plan = req.body?.plan
    if (!jobId || !plan) {
      res.send({ ok: false, error: "jobId and plan are required" })
      return
    }
    await ensurePaired()
    if (isCollectionRunning()) {
      const runner = await getRunnerState()
      if (runner.jobId === jobId) {
        res.send({ ok: true, alreadyRunning: true })
        return
      }
      res.send({ ok: false, error: "A collection is already running" })
      return
    }
    // Respond immediately; long-running work continues in the SW event loop.
    res.send({ ok: true })
    runCollectionPlan(jobId, plan).catch(() => {})
  } catch (e: any) {
    res.send({ ok: false, error: e?.message || String(e) })
  }
}

export default handler
