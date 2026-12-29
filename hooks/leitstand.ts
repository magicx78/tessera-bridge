/**
 * What the owl-leitstand mod (a Claude Code mod for planning and session management) knows of the Desktop app's
 * sessions: who started whom, and the finding (`befund`) its Hausmeister wrote for a session. The bridge reads the
 * leitstand's board from its state, when the person says they have that mod (the option `leitstand`), and reports it
 * with the session (docs/PROTOCOL.md, `leitstand`). Nothing of the leitstand is changed, and without it nothing is sent.
 */

/** One Desktop session of the board: its id in the app, its title and folder, who started it, its finding. */
export type LeitstandRow = { id: string; title: string; cwd: string; parent: string; befund: string }

/**
 * The board as the integration takes it. `self` is this session's own id in the app when its children name it as
 * their parent ("" otherwise): the app never lists the session that asks, so the board has no row of its own.
 * `fetched` is when the leitstand read its list (this computer's milliseconds): a board read earlier than another may
 * still list a session archived in between, so the integration trusts the newer.
 */
export type LeitstandReport = {
  self: string
  fetched: number
  rows: LeitstandRow[]
  /** Set when the app itself named this session (`leitstandSelf`): then `self` is sure, and this is who started it. */
  known?: true
  parent?: string
}

/** This session as the app names it to the leitstand: its id, and the session that started it ("" for a main one). */
export type LeitstandSelf = { id: string; parent: string }

/** What the bridge reads of the leitstand in one go: four values of its state, each as it keeps them. */
export type LeitstandRead = { board: unknown; self: unknown; agents: unknown; roadmap?: unknown }

/** The project's roadmap (its docs/roadmap.json) as the leitstand's card shows it: the count, and the stages ahead. */
export type LeitstandRoadmap = { title: string; done: number; total: number; running: string[]; next: string[] }

/** An agent of this session as the leitstand's card shows it, so the screens show the same. */
export type LeitstandAgent = {
  id: string
  name: string
  title: string
  /** `work` while it runs, else how it ended. */
  state: 'work' | AgentEnd
  startedAt: number
  endedAt: number
  /** How long it took in milliseconds; null when its end was not heard. */
  took: number | null
  percent: number | null
  done: number | null
  total: number | null
  note: string
}
export type AgentEnd = 'done' | 'failed' | 'stopped' | 'over'

/** What the leitstand's pane shows (its hooks/agents.ts, `visibleAgents`): so many at work, and so many ended lately. */
export const MAX_AGENTS = 8
export const MAX_ENDED = 3
export const LINGER_MS = 30 * 60_000

/** The most rows a report carries, and the bounds of each text: the integration keeps no more. */
export const LEITSTAND_ROWS = 40
const ID_MAX = 64
const TITLE_MAX = 48
/**
 * A folder goes far longer than the integration keeps (256): it cuts this and the session's own `cwd` the same way, so
 * the two still match. Cut here, a long folder would end otherwise than the session's.
 */
const CWD_MAX = 1024
const NAME_MAX = 48
const NOTE_MAX = 80
const STEPS_MAX = 10_000
const AGENT_STATES: Record<string, LeitstandAgent['state']> = {
  arbeitet: 'work',
  fertig: 'done',
  fehler: 'failed',
  abgebrochen: 'stopped',
  beendet: 'over',
}

/** The stages the leitstand's card names (its hooks/fahrplan.ts, `viewOf`), and the bounds of each text. */
const ROADMAP_RUNNING = 2
const ROADMAP_NEXT = 3
const ROADMAP_STAGES = 100
const STAGE_MAX = 80

const BEFUNDE = new Set(['geprueft', 'haengt', 'archivierbar'])

type Loose = Record<string, unknown>

const isObject = (v: unknown): v is Loose => typeof v === 'object' && v !== null && !Array.isArray(v)
const text = (v: unknown, max: number): string => (typeof v === 'string' ? v.slice(0, max) : '')

/**
 * The report of a board as owl-leitstand keeps it (`{ shape, value }`, or the value bare); null when there is none, or
 * it read no list (an error, or not yet read): an empty board would tell the integration nothing true.
 */
export function leitstandReport(raw: unknown, own: LeitstandSelf | null = null): LeitstandReport | null {
  const board = bare(raw)
  if (!isObject(board) || !Array.isArray(board.rows)) return null
  if (board.error !== null && board.error !== undefined) return null
  if (typeof board.fetchedAt !== 'number' || board.fetchedAt <= 0) return null
  const befunde = isObject(board.befunde) ? board.befunde : {}
  const rows: LeitstandRow[] = []
  for (const one of board.rows as unknown[]) {
    if (rows.length >= LEITSTAND_ROWS) break
    if (!isObject(one)) continue
    const id = text(one.id, ID_MAX)
    if (!id) continue
    const befund = befunde[id]
    const status = isObject(befund) ? text(befund.status, 16) : ''
    rows.push({
      id,
      title: text(one.title, TITLE_MAX),
      cwd: text(one.cwd, CWD_MAX),
      parent: text(one.startedBy, ID_MAX),
      befund: BEFUNDE.has(status) ? status : '',
    })
  }
  const fetched = board.fetchedAt
  return own ? { self: own.id, known: true, parent: own.parent, fetched, rows } : { self: selfOf(board, rows), fetched, rows }
}

/** A value of the leitstand's state without its shape (`{ shape, value }`). */
const bare = (raw: unknown): unknown => (isObject(raw) && 'value' in raw && 'shape' in raw ? raw.value : raw)

/** Who the app says this session is; null while the leitstand has not heard it (or keeps none, an older one). */
export function leitstandSelf(raw: unknown): LeitstandSelf | null {
  const self = bare(raw)
  const id = isObject(self) ? text(self.id, ID_MAX) : ''
  return isObject(self) && id ? { id, parent: text(self.parent, ID_MAX) } : null
}

/**
 * The agents of the leitstand's cards, oldest first; none for a value that is no list. A percent of 0 to 100, and
 * steps only when both numbers make sense; whatever the leitstand does not know stays null.
 */
export function leitstandAgents(raw: unknown): LeitstandAgent[] {
  const list = bare(raw)
  if (!Array.isArray(list)) return []
  const agents: LeitstandAgent[] = []
  for (const one of list as unknown[]) {
    if (!isObject(one)) continue
    const id = text(one.id, ID_MAX)
    const state = AGENT_STATES[text(one.state, 16)]
    if (!id || !state || !isTime(one.startedAt)) continue
    const endedAt = isTime(one.endedAt) ? one.endedAt : 0
    const steps = isCount(one.done) && isCount(one.total) && one.total >= 1 && one.done <= one.total
    const percent = typeof one.percent === 'number' && Number.isFinite(one.percent) ? Math.round(one.percent) : null
    agents.push({
      id,
      name: text(one.name, NAME_MAX),
      title: text(one.task, 80),
      state,
      startedAt: one.startedAt,
      endedAt,
      took: state !== 'work' && one.isTimed === true && endedAt >= one.startedAt ? endedAt - one.startedAt : null,
      percent: percent === null ? null : Math.max(0, Math.min(100, percent)),
      done: steps ? (one.done as number) : null,
      total: steps ? (one.total as number) : null,
      note: text(one.doing, NOTE_MAX),
    })
  }
  return agents
}

/** The roadmap of the leitstand's card; null without a file, with one it could not read, or with no stage in it. */
export function leitstandRoadmap(raw: unknown): LeitstandRoadmap | null {
  const plan = bare(raw)
  if (!isObject(plan) || typeof plan.error === 'string' || !Array.isArray(plan.etappen)) return null
  const stages: Array<{ title: string; state: string }> = []
  for (const one of (plan.etappen as unknown[]).slice(0, ROADMAP_STAGES)) {
    const title = isObject(one) ? text(one.titel, STAGE_MAX) : ''
    if (isObject(one) && title) stages.push({ title, state: text(one.stand, 16) })
  }
  if (stages.length === 0) return null
  const named = (state: string) => stages.filter(s => s.state === state).map(s => s.title)
  return {
    title: text(plan.titel, TITLE_MAX),
    done: named('fertig').length,
    total: stages.length,
    running: named('laeuft').slice(0, ROADMAP_RUNNING),
    next: named('offen').slice(0, ROADMAP_NEXT),
  }
}

const isTime = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v) && v > 0
const isCount = (v: unknown): v is number => Number.isInteger(v) && (v as number) >= 0 && (v as number) <= STEPS_MAX

/** The parent all of this session's own children name, when they name one and the same. */
function selfOf(board: Loose, rows: readonly LeitstandRow[]): string {
  const own = new Set(Array.isArray(board.ownChildren) ? board.ownChildren.filter(id => typeof id === 'string') : [])
  const parents = new Set(rows.filter(r => own.has(r.id) && r.parent).map(r => r.parent))
  return parents.size === 1 ? [...parents][0]! : ''
}
