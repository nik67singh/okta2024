import { Client } from "@langchain/langgraph-sdk";

const LANGGRAPH_PROXY_URL =
  typeof window !== "undefined"
    ? `${window.location.origin}/api/fastapi/langgraph`
    : "/api/fastapi/langgraph";

export function createClient(deploymentId: string, accessToken?: string) {
  return new Client({
    apiUrl: LANGGRAPH_PROXY_URL,
    defaultHeaders: {
      "x-deployment-id": deploymentId,
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    },
  });
}

export function createLegacyClient(
  _deploymentUrl: string,
  _tenantId?: string,
  accessToken?: string,
) {
  return new Client({
    apiUrl: LANGGRAPH_PROXY_URL,
    defaultHeaders: {
      "x-deployment-id": "legacy-agent",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    },
  });
}
