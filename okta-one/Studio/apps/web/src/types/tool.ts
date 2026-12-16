import type { ToolAuthMethod, ToolStatus } from "./studio-status";

export type { ToolAuthMethod, ToolStatus };

export type Tool = {
  id: string;
  name: string;
  mcpServerName?: string;
  toolNames?: string[];
  description?: string;
  inputSchema?: ToolInputSchema;
  mcpUrl?: string;
  toolPrompt?: string;
  subAgentPrompt?: string;
  status?: ToolStatus;
  authMethod?: ToolAuthMethod;
  toolCount?: number;
  lastModifiedDate?: string;
  lastModifiedUser?: string;
};

export type DiscoveredTool = {
  name: string;
  description?: string;
  requiredScope?: string;
  inputSchema?: ToolInputSchema;
};

export type ToolInputSchema = {
  properties?: Record<
    string,
    { default?: unknown; description?: string; type?: string }
  >;
  required?: string[];
  type: "object";
};

export type DiscoverToolsResponse = {
  tools: DiscoveredTool[];
  serverName?: string;
};

export type CreateToolRequest = {
  mcpUrl: string;
  mcpServerName: string;
  toolNames: string[];
  toolDetails?: DiscoveredTool[];
  authMethod: ToolAuthMethod;
  auth0ClientId?: string;
  auth0ClientSecret?: string;
  auth0Audience?: string;
  auth0TokenUrl?: string;
  workloadTokenEndpoint?: string;
  workloadAudience?: string;
  workloadScope?: string;
  apiKey?: string;
};

export type UpdateToolRequest = {
  mcpServerName?: string;
  mcpUrl?: string;
  toolNames?: string[];
  toolDetails?: DiscoveredTool[];
  status?: ToolStatus;
  authMethod?: ToolAuthMethod;
};

export type DiscoverToolsRequest = {
  mcpUrl: string;
  authMethod: ToolAuthMethod;
  auth0ClientId?: string;
  auth0ClientSecret?: string;
  auth0Audience?: string;
  auth0TokenUrl?: string;
  workloadTokenEndpoint?: string;
  workloadAudience?: string;
  workloadScope?: string;
  apiKey?: string;
};
