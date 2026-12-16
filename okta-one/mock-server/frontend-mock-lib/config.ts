/**
 * Returns whether mock-agent mode is enabled for this library.
 *
 * This helper only reads the `MOCK_AGENT` environment variable and does not
 * enforce behavior in app-level modules by itself. It intentionally reads
 * `process.env` at call time so tests can toggle the flag without resetting
 * module state.
 */
export function isMockAgentEnabled(): boolean {
  return process.env.MOCK_AGENT === "1";
}
