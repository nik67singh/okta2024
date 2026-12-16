export const CREATE_EXPERT_AGENT_QUERY_STALE_MS = 5 * 60 * 1000;
export const DEFAULT_CREATE_EXPERT_AGENT_PAGE_SIZE = 5;
export const MIN_EXPERT_AGENT_UTTERANCES = 10;
// Mirrors MAX_UTTERANCES_PER_SKILL in Studio/apps/api/skills/helpers.py, which
// rejects an over-limit save with a 422.
export const MAX_EXPERT_AGENT_UTTERANCES = 2000;
