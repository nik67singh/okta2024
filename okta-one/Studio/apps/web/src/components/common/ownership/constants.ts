// Shared by every owner picker (agents, data sources) so both search the Okta
// directory with the same debounce, minimum query length, and result cap.
export const OWNER_SEARCH_DEBOUNCE_MS = 300;
export const OWNER_SEARCH_MIN_CHARACTERS = 2;
export const OWNER_SEARCH_LIMIT = 20;
