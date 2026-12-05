export const WARMUP_DELAY_MS = 4000
export const WARMUP_MESSAGE =
  'Waking up the free-tier server, the first request can take up to a minute.'

/**
 * Send a fire-and-forget health ping once per page load.
 * Shows the slow-start banner only if the response takes longer than delayMs.
 */
export function startWarmup({
  ping,
  onSlowChange,
  delayMs = WARMUP_DELAY_MS,
  setTimer = setTimeout,
  clearTimer = clearTimeout,
}) {
  const controller = new AbortController()
  let settled = false

  const timerId = setTimer(() => {
    if (!settled) {
      onSlowChange(true)
    }
  }, delayMs)

  let pingPromise
  try {
    pingPromise = Promise.resolve(ping(controller.signal))
  } catch (err) {
    pingPromise = Promise.reject(err)
  }

  pingPromise
    .catch(() => {
      // Silently ignore warm-up errors; real requests surface their own errors.
    })
    .finally(() => {
      settled = true
      clearTimer(timerId)
      onSlowChange(false)
    })

  return () => {
    settled = true
    clearTimer(timerId)
    controller.abort()
    onSlowChange(false)
  }
}
