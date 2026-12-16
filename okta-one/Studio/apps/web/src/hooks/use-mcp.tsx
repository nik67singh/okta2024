import { Tool } from "@/types/tool";
import { useState } from "react";

// Type definition for minimal MCP client
interface MockMCPClient {
  listTools: (options?: {
    cursor?: string;
  }) => Promise<{ tools: Tool[]; nextCursor?: string }>;
  callTool: (options: {
    name: string;
    version?: string;
    arguments: Record<string, any>;
  }) => Promise<{ content: any[] }>;
}

function getMCPUrl() {
  // Always return null to disable MCP for AWS LangGraph deployment
  return null;
}

/**
 * Custom hook for interacting with the Model Context Protocol (MCP).
 * Provides functions to connect to an MCP server and list available tools.
 * For AWS LangGraph deployments, this returns empty tools since MCP is not supported.
 */
export default function useMCP({
  name,
  version,
}: {
  name: string;
  version: string;
}) {
  const [tools, setTools] = useState<Tool[]>([]);
  const [cursor, setCursor] = useState("");

  /**
   * Creates a mock MCP client since AWS LangGraph doesn't support MCP
   */
  const createAndConnectMCPClient = async (): Promise<MockMCPClient | null> => {
    const url = getMCPUrl();

    // If MCP is disabled (which it always is for AWS), return null
    if (!url) {
      return null;
    }

    // This code path is never reached for AWS deployments
    return null;
  };

  /**
   * Returns empty tools array since AWS LangGraph deployment doesn't support MCP
   */
  const getTools = async (nextCursor?: string): Promise<Tool[]> => {
    try {
      const mcp = await createAndConnectMCPClient();

      // Always return empty tools for AWS LangGraph deployment
      if (!mcp) {
        setCursor("");
        return [];
      }

      // This code path is never reached
      const tools = await mcp.listTools({ cursor: nextCursor });
      if (tools.nextCursor) {
        setCursor(tools.nextCursor);
      } else {
        setCursor("");
      }
      return tools.tools;
    } catch (error) {
      console.warn("MCP connection failed, returning empty tools:", error);
      setCursor("");
      return [];
    }
  };

  /**
   * Returns empty response since AWS LangGraph deployment doesn't support MCP tool calls
   */
  const callTool = async ({
    name,
    args,
    version,
  }: {
    name: string;
    args: Record<string, any>;
    version?: string;
  }) => {
    try {
      const mcp = await createAndConnectMCPClient();

      // Always return empty response for AWS LangGraph deployment
      if (!mcp) {
        return { content: [] };
      }

      // This code path is never reached
      const response = await mcp.callTool({
        name,
        version,
        arguments: args,
      });
      return response;
    } catch (error) {
      console.warn("MCP tool call failed:", error);
      return { content: [] };
    }
  };

  return {
    getTools,
    callTool,
    createAndConnectMCPClient,
    tools,
    setTools,
    cursor,
  };
}
