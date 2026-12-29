import type { AgentInfo, HttpInit, HttpResponse, SessionUsage, TimerCall } from 'claude-code'

import type { Ring } from '../types'
import type { LeitstandRead } from './leitstand'

export type { Ring }

/**
 * The engine as a hook bound it from its `$`, each member spelled `$.noun.event(...)` there (the engine refuses a
 * module that passes `$` itself around); used by every later hook, timer and request.
 */
export type Host = {
  /** `$.http.fetch`. */
  fetch: (url: string, init?: HttpInit) => Promise<HttpResponse>
  /** `$.clock.now`. */
  now: () => Promise<number>
  /** `$.clock.after`. */
  after: TimerCall
  /** `$.clock.every`. */
  every: TimerCall
  /** `$.ui.log`, to the debug log. */
  log: (text: string) => void
  /** `$.ui.toast`. */
  toast: (text: string) => void
  /** `$.store.get`. */
  storeGet: (key: string) => Promise<unknown>
  /** `$.store.set`. */
  storeSet: (key: string, value: unknown) => Promise<void>
  /** `$.session.id`. */
  sessionId: () => Promise<string>
  /** `$.session.cwd`. */
  cwd: () => Promise<string>
  /** `$.session.model`. */
  model: () => Promise<string>
  /** `$.session.usage`. */
  usage: () => Promise<SessionUsage>
  /** `$.agent.list`. */
  agents: () => Promise<AgentInfo[]>
  /** `$.state.get` of the owl-leitstand mod's board, own session, agents and roadmap, as it keeps them. Bound only with the option. */
  leitstand?: () => Promise<LeitstandRead>
  /** Keeps `ring` in this mod's state, where owl-leitstand reads whether the PC has to ring itself. */
  ring?: (ring: Ring) => Promise<void>
}
