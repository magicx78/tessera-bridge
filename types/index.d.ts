/**
 * Whether Home Assistant announces this session's questions and hints (docs/PROTOCOL.md, "Who rings"): `at` is its last
 * answer, `announcedAt` its last announcement for this session (0 for never), both on this computer's clock.
 */
export type Ring = { question: boolean; hint: boolean; at: number; announcedAt: number; hintDelayMs: number }

declare module 'claude-code' {
  interface PluginState {
    'tessera-bridge': {
      /** null until the first report was answered or failed. */
      ring: Ring | null
    }
  }
}
