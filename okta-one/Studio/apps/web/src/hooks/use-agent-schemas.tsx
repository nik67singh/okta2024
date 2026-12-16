"use client";

/**
 * Hook for managing demo agent schemas and templates
 * Split from use-agents.tsx for focused responsibility
 */

/**
 * Get demo configuration schema for template agents
 */
function getDemoAgentSchema(agentId: string) {
  const schemas = {
    "basic-chat-template": {
      type: "object",
      properties: {
        modelName: {
          type: "string",
          default: "anthropic/claude-3-5-sonnet-latest",
          enum: [
            "anthropic/claude-3-5-sonnet-latest",
            "openai/gpt-4o",
            "openai/gpt-4o-mini",
          ],
          x_oap_ui_config: {
            type: "select",
            label: "Model",
            default: "us.anthropic.claude-3-7-sonnet-20250219-v1:0",
            description: "The model to use for generation",
            options: [
              {
                value: "us.anthropic.claude-3-7-sonnet-20250219-v1:0",
                label: "Claude 3.7",
              },
              { value: "gpt-4.1-2025-04-14", label: "GPT-4.1" },
            ],
          },
        },
        temperature: {
          type: "number",
          default: 0.7,
          minimum: 0,
          maximum: 2,
          x_oap_ui_config: {
            type: "slider",
            label: "Temperature",
            default: 0.7,
            min: 0,
            max: 2,
            step: 0.1,
            description:
              "Controls randomness (0 = deterministic, 2 = creative)",
          },
        },
        maxTokens: {
          type: "integer",
          default: 1000,
          minimum: 1,
          x_oap_ui_config: {
            type: "number",
            label: "Max Tokens",
            default: 1000,
            min: 1,
            description: "The maximum number of tokens to generate",
          },
        },
        systemPrompt: {
          type: "string",
          x_oap_ui_config: {
            type: "textarea",
            label: "System Prompt",
            placeholder: "Enter a system prompt...",
            description: "The system prompt to use in all generations",
          },
        },
      },
    },
    "rag-agent-template": {
      type: "object",
      properties: {
        modelName: {
          type: "string",
          default: "anthropic/claude-3-5-sonnet-latest",
          enum: ["anthropic/claude-3-5-sonnet-latest", "openai/gpt-4o"],
          x_oap_ui_config: {
            type: "select",
            label: "Model",
            default: "us.anthropic.claude-3-7-sonnet-20250219-v1:0",
            description: "The model to use for generation",
            options: [
              {
                value: "us.anthropic.claude-3-7-sonnet-20250219-v1:0",
                label: "Claude 3.7",
              },
              { value: "gpt-4.1-2025-04-14", label: "GPT-4.1" },
            ],
          },
        },
        temperature: {
          type: "number",
          default: 0.3,
          minimum: 0,
          maximum: 1,
          x_oap_ui_config: {
            type: "slider",
            label: "Temperature",
            default: 0.3,
            min: 0,
            max: 1,
            step: 0.1,
            description: "Controls randomness in responses",
          },
        },
        systemPrompt: {
          type: "string",
          default:
            "You are a helpful assistant that can search through documents to provide accurate information.",
          x_oap_ui_config: {
            type: "textarea",
            label: "System Prompt",
            default:
              "You are a helpful assistant that can search through documents to provide accurate information.",
            placeholder: "Enter a system prompt...",
            description: "The system prompt for RAG-enabled interactions",
          },
        },
      },
    },
    "tools-agent-template": {
      type: "object",
      properties: {
        modelName: {
          type: "string",
          default: "anthropic/claude-3-5-sonnet-latest",
          enum: ["anthropic/claude-3-5-sonnet-latest", "openai/gpt-4o"],
          x_oap_ui_config: {
            type: "select",
            label: "Model",
            default: "us.anthropic.claude-3-7-sonnet-20250219-v1:0",
            description: "The model to use for generation",
            options: [
              {
                value: "us.anthropic.claude-3-7-sonnet-20250219-v1:0",
                label: "Claude 3.7",
              },
              { value: "gpt-4.1-2025-04-14", label: "GPT-4.1" },
            ],
          },
        },
        temperature: {
          type: "number",
          default: 0.1,
          minimum: 0,
          maximum: 1,
          x_oap_ui_config: {
            type: "slider",
            label: "Temperature",
            default: 0.1,
            min: 0,
            max: 1,
            step: 0.1,
            description: "Lower temperature for more precise tool usage",
          },
        },
        systemPrompt: {
          type: "string",
          default:
            "You are a helpful assistant with access to various tools. Use them appropriately to help users accomplish their tasks.",
          x_oap_ui_config: {
            type: "textarea",
            label: "System Prompt",
            default:
              "You are a helpful assistant with access to various tools. Use them appropriately to help users accomplish their tasks.",
            placeholder: "Enter a system prompt...",
            description: "The system prompt for tool-enabled interactions",
          },
        },
      },
    },
    "multi-agent-supervisor-template": {
      type: "object",
      properties: {
        modelName: {
          type: "string",
          default: "anthropic/claude-3-5-sonnet-latest",
          enum: ["anthropic/claude-3-5-sonnet-latest", "openai/gpt-4o"],
          x_oap_ui_config: {
            type: "select",
            label: "Supervisor Model",
            default: "us.anthropic.claude-3-7-sonnet-20250219-v1:0",
            description: "The model for the supervisor agent",
            options: [
              {
                value: "us.anthropic.claude-3-7-sonnet-20250219-v1:0",
                label: "Claude 3.7",
              },
              { value: "gpt-4.1-2025-04-14", label: "GPT-4.1" },
            ],
          },
        },
        temperature: {
          type: "number",
          default: 0.2,
          minimum: 0,
          maximum: 1,
          x_oap_ui_config: {
            type: "slider",
            label: "Temperature",
            default: 0.2,
            min: 0,
            max: 1,
            step: 0.1,
            description: "Lower temperature for better task delegation",
          },
        },
        systemPrompt: {
          type: "string",
          default:
            "You are a supervisor AI that coordinates multiple specialist agents to help users accomplish complex tasks. Analyze the user's request and delegate to the most appropriate agent.",
          x_oap_ui_config: {
            type: "textarea",
            label: "Supervisor Prompt",
            default:
              "You are a supervisor AI that coordinates multiple specialist agents to help users accomplish complex tasks. Analyze the user's request and delegate to the most appropriate agent.",
            placeholder: "Enter a supervisor prompt...",
            description: "The system prompt for coordinating sub-agents",
          },
        },
      },
    },
  };

  return schemas[agentId as keyof typeof schemas] || null;
}

export function useAgentSchemas() {
  return {
    getDemoAgentSchema,
  };
}
