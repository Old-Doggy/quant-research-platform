let runResult: Promise<typeof import('../pages/run/RunResult')> | null = null

export function loadRunResult() {
  runResult ??= import('../pages/run/RunResult').catch(error => {
    runResult = null
    throw error
  })
  return runResult
}

