import { expect, mock, test } from 'claude-code/testing'

// Written by run.py: what owl-leitstand kept in its own run ({ now, board, self, agents }, each with its shape).
import { KEPT } from './given'

const OPTIONS = { haUrl: 'http://ha.test:8123', haToken: 't', leitstand: 'on', permissionHints: 'on', hintDelay: '8' }

/** tessera-bridge beside that leitstand, asked a question; prints its reports and the `ring` it keeps for it. */
test('what the bridge reports and keeps', { options: OPTIONS }, async ($, on) => {
  const kept = KEPT as Record<string, unknown> & { now: number }
  const clock = mock.clock(on)
  const reports: unknown[] = []
  const known = new Set<string>()
  let ring: unknown = null
  mock.store(on, {})
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.id', () => ({ value: 'engine-a' }))
  on('session.cwd', () => ({ value: '/p' }))
  on('session.model', () => ({ value: 'm' }))
  on('session.usage', () => ({ value: { startedAt: 0, context: { window: 1 }, rateLimits: [] } as never }))
  on('ui.log', () => ({ value: undefined }))
  on('ui.toast', () => ({ value: undefined }))
  on('agent.list', () => ({ value: [] }))
  on('tool.call', () => new Promise(() => {}) as never)
  on('state.get', (_, e, next) => {
    const one = e as unknown as { plugin?: string; key?: string; ref?: { key?: string } }
    const key = String(one.key ?? one.ref?.key)
    return key in kept && key !== 'now' ? ({ value: { value: kept[key], version: 1 } } as never) : next(e)
  })
  on('state.set', (_, e, next) => {
    ring = (e as unknown as { value?: unknown }).value
    return next(e)
  })
  on('http.fetch', (_, e) => {
    const body = JSON.parse(e.init?.body ?? '{}') as { questions?: Array<{ nonce: string }> }
    const fresh = (body.questions ?? []).filter(q => !known.has(q.nonce))
    for (const q of fresh) known.add(q.nonce)
    reports.push(body)
    const reply = { ok: true, questions: {}, rings: { question: true, hint: true }, announced: fresh.length > 0 }
    return { value: { status: 200, ok: true, headers: {}, text: JSON.stringify(reply) } }
  })

  await clock.advance(kept.now)
  await $.session.start({ cwd: '/p', surface: 'desktop', isInteractive: true })
  await clock.advance(5_000)
  void $.tool.call({
    tool: 'AskUserQuestion',
    tool_use_id: 'q1',
    questions: [{ question: 'Weiter?', header: 'Weiter', options: [{ label: 'Ja', description: '' }] }],
  } as never)
  await clock.advance(3_000)
  expect(reports.length).toBeGreaterThan(1)
  console.log(`KEPT ${JSON.stringify({ reports, ring })}`)
})
