// API Configuration for Open Agent Platform
// Centralized configuration for all API endpoints

// Get the base URL for FastAPI backend
function getApiBaseUrl(): string {
  // Use Next.js API routes as proxy to FastAPI backend
  if (typeof window !== "undefined") {
    // Client-side: use Next.js API proxy routes
    return `${window.location.origin}/api/fastapi`;
  }

  // Server-side: use environment variable for Docker Compose or fallback to localhost for ECS
  const fastApiUrl =
    typeof globalThis !== "undefined" &&
    (globalThis as any).process?.env?.FASTAPI_BASE_URL;
  return fastApiUrl || "http://localhost:8000";
}

// Export the base API URL
export const API_BASE_URL = getApiBaseUrl();

// API endpoints
export const API_ENDPOINTS = {
  tools: `${API_BASE_URL}/tools`,
  discoverTools: `${API_BASE_URL}/tools/discover`,
  collections: `${API_BASE_URL}/collections`,
  datatypemappings: `${API_BASE_URL}/api/datatypemappings`,
  skills: `${API_BASE_URL}/expert-agents`,
  generateSkills: `${API_BASE_URL}/expert-agents/generate`,
  // Shape-only companions to the okta-one calls the browser makes through
  // /api/okta-one/** — see oktaOneApi.streamRun / .threadHistory. Studio-owned eval
  // endpoints (datasets, run-routing, status, cancel, experiments, results)
  // go through apiClient.eval.* (lib/studioApi/client.ts) instead.
  evalFeedbackParse: `${API_BASE_URL}/api/eval/feedback/parse`,
  feedbackOwnedSkills: `${API_BASE_URL}/rbac/owned-skills`,
} as const;

// Helper function to get full URL for a specific tool
export function getToolUrl(toolId: string): string {
  return `${API_BASE_URL}/tools/${toolId}`;
}

// Helper function to get full URL for a specific collection
export function getCollectionUrl(collectionId: string): string {
  return `${API_BASE_URL}/collections/${collectionId}`;
}

export function getSkillsUrl(): string {
  return `${API_BASE_URL}/expert-agents`;
}

export function getSkillUrl(skillId: string): string {
  return `${API_BASE_URL}/expert-agents/${skillId}`;
}

// UDP-owned RAG module — separate namespace from the legacy collections API
// that the existing Data tab still uses. The /udp-rag tab targets these.
export const RAG_API_ENDPOINTS = {
  collections: `${API_BASE_URL}/rag/collections`,
  connectors: `${API_BASE_URL}/rag/connectors`,
  dataSources: `${API_BASE_URL}/rag/data-sources`,
} as const;

export function getRagCollectionUrl(collectionId: string): string {
  return `${API_BASE_URL}/rag/collections/${collectionId}`;
}

export function getRagCollectionTransitionUrl(collectionId: string): string {
  return `${API_BASE_URL}/rag/collections/${collectionId}/transition`;
}

export function getRagDataSourceUrl(dataSourceId: string): string {
  return `${API_BASE_URL}/rag/data-sources/${dataSourceId}`;
}

export function getRagDataSourceTransitionUrl(dataSourceId: string): string {
  return `${API_BASE_URL}/rag/data-sources/${dataSourceId}/transition`;
}

export function getRagDataSourceDocumentsUrl(
  dataSourceId: string,
  limit = 25,
  offset = 0,
  status?: string,
): string {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  if (status) params.set("status", status);
  return `${API_BASE_URL}/rag/data-sources/${dataSourceId}/documents?${params}`;
}

export function getRagDocumentChunksUrl(sourceItemId: string): string {
  return `${API_BASE_URL}/rag/documents/${sourceItemId}/chunks`;
}

export function getRagDocumentPermissionsUrl(sourceItemId: string): string {
  return `${API_BASE_URL}/rag/documents/${sourceItemId}/permissions`;
}
