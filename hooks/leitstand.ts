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
export type LeitstandReport = { self: string; fetched: number; rows: LeitstandRow[] }

/** The most rows a report carries, and the bounds of each text: the integration keeps no more. */
export const LEITSTAND_ROWS = 40
const ID_MAX = 64
const TITLE_MAX = 48
/**
 * A folder goes far longer than the integration keeps (256): it cuts this and the session's own `cwd` the same way, so
 * the two still match. Cut here, a long folder would end otherwise than the session's.
 */
const CWD_MAX = 1024

const BEFUNDE = new Set(['geprueft', 'haengt', 'archivierbar'])

type Loose = Record<string, unknown>

const isObject = (v: unknown): v is Loose => typeof v === 'object' && v !== null && !Array.isArray(v)
const text = (v: unknown, max: number): string => (typeof v === 'string' ? v.slice(0, max) : '')

/**
 * The report of a board as owl-leitstand keeps it (`{ shape, value }`, or the value bare); null when there is none, or
 * it read no list (an error, or not yet read): an empty board would tell the integration nothing true.
 */
export function leitstandReport(raw: unknown): LeitstandReport | null {
  const board = isObject(raw) && isObject(raw.value) ? raw.value : raw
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
  return { self: selfOf(board, rows), fetched: board.fetchedAt, rows }
}

/** The parent all of this session's own children name, when they name one and the same. */
function selfOf(board: Loose, rows: readonly LeitstandRow[]): string {
  const own = new Set(Array.isArray(board.ownChildren) ? board.ownChildren.filter(id => typeof id === 'string') : [])
  const parents = new Set(rows.filter(r => own.has(r.id) && r.parent).map(r => r.parent))
  return parents.size === 1 ? [...parents][0]! : ''
}
