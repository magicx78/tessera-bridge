import { expect, mock, test } from 'claude-code/testing'

// Replaced by run.py: the state tessera-bridge kept last (`ring`), null in the first round.
import { RING } from './given'

const START = { cwd: '/p', surface: 'desktop', isInteractive: true } as const

/** owl-leitstand in a sub-session with one agent at work and one ended; prints the state tessera-bridge reads. */
test('what the leitstand keeps, and whether it rings', async ($, on) => {
  const clock = mock.clock(on)
  const played: string[] = []
  let parent: string | null = 'local_m'
  let spawned = 0
  let announcedAt = 0
  on('command.register', (_, e) => ({ value: { command: e.name } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('tool.register', () => ({ value: { tool: 'x' } }))
  on('store.keys', () => ({ value: [] }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.usage', () => ({ value: { startedAt: 0, context: { window: 1 }, rateLimits: [] } as never }))
  on('session.info', () => ({ value: { platform: 'linux', isHosted: false } as never }))
  on('process.hookEnv', () => ({ value: { CLAUDE_PLUGIN_ROOT: '/mod' } }))
  on('process.run', (_, e) => {
    played.push(String((e as unknown as { argv: string[] }).argv[1]))
    return { value: { exitCode: 0, stdout: '', stderr: '' } as never }
  })
  on('agent.list', () => ({ value: [{ id: 'a1', status: 'running' }] as never }))
  on('agent.spawn', () => ({ model: 'm', agentId: `a${++spawned}` }))
  on('turn.complete', (_, e) => ({ text: e.answer }))
  on('turn.step', async function* () {
    return { turnId: 't', index: 0, answer: '', toolUses: [{ name: 'mcp__clawd-hq__step', input: { done: 2, total: 5, note: 'Tests' } }] } as never
  } as never)
  const seen: Record<string, unknown> = {}
  on('state.get', (_, e, next) => {
    const ref = JSON.stringify(e)
    if (!ref.includes('tessera-bridge')) return next(e)
    return { value: { value: RING === null ? undefined : { ...(RING as object), at: clock.now(), announcedAt }, version: 1 } } as never
  })
  on('state.set', async (_, e, next) => {
    const one = e as unknown as { key?: string; ref?: { key?: string }; value?: unknown }
    seen[String(one.key ?? one.ref?.key)] = one.value
    return next(e)
  })
  on('tool.call', (_, e) => {
    const { tool } = e as unknown as { tool: string }
    if (tool === 'AskUserQuestion') return new Promise(() => {}) as never
    if (tool.endsWith('get_session')) return { result: {}, text: JSON.stringify({ sessionId: 'local_a', title: 'Tests', parentSessionId: parent }) }
    if (tool.endsWith('list_sessions')) {
      return { result: {}, text: JSON.stringify([{ sessionId: 'local_m', title: 'Plan', cwd: '/p', isRunning: false, lastActivityAt: 5 }]) }
    }
    return { result: {}, text: '[]' }
  })

  await $.session.start(START)
  await clock.advance(61_000)
  const spawn = (description: string) =>
    $.agent.spawn({ tool_use_id: description, prompt: 'p', description, subagentType: 'x:sucher', provider: { plugin: 'engine', tier: 'core' }, parentModel: 'm', background: true, fork: false } as never)
  await spawn('Fehler suchen')
  await spawn('Tests lesen')
  await clock.advance(30_000)
  const step = $.turn.step({ turnId: 't', index: 0, agentId: 'a1', model: 'm' } as never) as unknown as AsyncIterator<unknown>
  while (!(await step.next()).done);
  await $.turn.complete({ answer: '', durationMs: 1, isAborted: false, turnId: 't', agentId: 'a2', reason: 'answer' } as never)
  await clock.settle()
  console.log(`KEPT ${JSON.stringify({ now: clock.now(), ...seen })}`)

  if (RING !== null) {
    // A main session now; the question is announced as the bridge's last state says.
    parent = null
    await clock.advance(61_000)
    announcedAt = 0
    void $.tool.call({ tool: 'AskUserQuestion', questions: [] } as never)
    await clock.settle()
    announcedAt = clock.now()
    await clock.advance(30_000)
    expect(played).toEqual([])
  }
})
