import {
  ConfigurableFieldUIMetadata,
  ConfigurableFieldMCPMetadata,
  ConfigurableFieldRAGMetadata,
  ConfigurableFieldAgentsMetadata,
} from "@/types/configurable";

/**
 * Creates default basic configuration fields for new agents
 */
export function createDefaultBasicConfigs(
  modelOptions: { value: string; label: string }[],
): ConfigurableFieldUIMetadata[] {
  return [
    {
      label: "systemPrompt",
      type: "textarea",
      default:
        "You are a helpful AI assistant with access to external tools and document knowledge.",
      description: "System prompt for the agent",
      placeholder: "Enter the system prompt for your agent...",
    },
    {
      label: "modelName",
      type: "select",
      default: modelOptions.length > 0 ? modelOptions[0].value : "",
      description: "AI model to use",
      options: modelOptions,
    },
    {
      label: "temperature",
      type: "slider",
      default: 0.7,
      description: "Controls randomness in responses",
      min: 0,
      max: 1,
      step: 0.1,
    },
    {
      label: "maxTokens",
      type: "number",
      default: 1000,
      description: "Maximum tokens in response",
      min: 1,
      max: 4000,
    },
  ];
}

/**
 * Creates configuration fields from agent details (for editing existing agents)
 */
export function createConfigsFromAgentDetails(
  agentDetails: any,
  modelOptions: { value: string; label: string }[],
): ConfigurableFieldUIMetadata[] {
  return [
    {
      label: "systemPrompt",
      type: "textarea",
      default:
        agentDetails.llmConfig?.prompt || "You are a helpful AI assistant.",
      description: "System prompt for the agent",
      placeholder: "Enter the system prompt for your agent...",
    },
    {
      label: "modelName",
      type: "select",
      default:
        agentDetails.llmConfig?.modelName ||
        modelOptions[0]?.value ||
        "gpt-4.1-2025-04-14",
      description: "AI model to use",
      options: modelOptions,
    },
    {
      label: "temperature",
      type: "slider",
      default:
        agentDetails.llmConfig?.temperature !== undefined
          ? parseFloat(agentDetails.llmConfig.temperature.toString())
          : 0.7,
      description: "Controls randomness in responses",
      min: 0,
      max: 1,
      step: 0.1,
    },
    {
      label: "max_tokens",
      type: "number",
      default:
        agentDetails.llmConfig?.max_tokens !== undefined
          ? parseInt(agentDetails.llmConfig.max_tokens.toString())
          : 1000,
      description: "Maximum tokens in response",
      min: 1,
      max: 4000,
    },
  ];
}

/**
 * Creates RAG configuration metadata
 */
export function createRAGConfig(
  selectedCollections: string[] = [],
): ConfigurableFieldRAGMetadata[] {
  return [
    {
      label: "ragConfig",
      type: "rag",
      default: {
        collections: selectedCollections,
        rag_url:
          (globalThis as any).process?.env?.NEXT_PUBLIC_RAG_API_URL || "",
      },
    },
  ];
}

/**
 * Creates MCP tool configuration metadata
 */
export function createMCPConfig(
  selectedTools: string[] = [],
): ConfigurableFieldMCPMetadata[] {
  return [
    {
      label: "mcpConfig",
      type: "mcp",
      default: {
        tools: selectedTools,
        url: (globalThis as any).process?.env?.NEXT_PUBLIC_MCP_URL || "",
        auth_required:
          (globalThis as any).process?.env?.NEXT_PUBLIC_MCP_AUTH_REQUIRED ===
          "true",
      },
    },
  ];
}

/**
 * Creates agents configuration metadata (for supervisor mode)
 */
export function createAgentsConfig(): ConfigurableFieldAgentsMetadata[] {
  return [
    {
      label: "agentsConfig",
      type: "agents",
      default: [],
    },
  ];
}

/**
 * Parses configuration from template agents
 */
export function parseTemplateConfig(
  templateConfig: any,
): ConfigurableFieldUIMetadata[] {
  return Object.entries(templateConfig || {})
    .filter(
      ([_, value]) =>
        typeof value === "object" && value !== null && "type" in value,
    )
    .map(([key, value]: [string, any]) => ({
      label: key,
      type: value.type,
      default: value.default,
      description: value.description,
      placeholder: value.placeholder,
      options: value.options,
      min: value.min,
      max: value.max,
      step: value.step,
    }))
    .filter((config) => !["rag", "mcp", "agents"].includes(config.type));
}
