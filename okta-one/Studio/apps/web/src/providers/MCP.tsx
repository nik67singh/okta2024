import React, {
  createContext,
  useContext,
  PropsWithChildren,
  useEffect,
  useRef,
  useState,
} from "react";
import useMCP from "../hooks/use-mcp";

type MCPContextType = ReturnType<typeof useMCP> & { loading: boolean };

const MCPContext = createContext<MCPContextType | null>(null);

export const MCPProvider: React.FC<PropsWithChildren> = ({ children }) => {
  try {
    const mcpState = useMCP({
      name: "Tools Interface",
      version: "1.0.0",
    });
    const firstRequestMade = useRef(false);
    const [loading, setLoading] = useState(false);

    useEffect(() => {
      // Fetch MCP tools from the API instead of using demo tools
      if (mcpState.tools.length || firstRequestMade.current) return;

      firstRequestMade.current = true;
      setLoading(true);

      const fetchMCPTools = async () => {
        try {
          console.log("Fetching MCP tools from PostgreSQL...");
          const response = await fetch("/api/fastapi/tools");

          if (response.ok) {
            const postgresqlTools = await response.json();
            console.log("PostgreSQL Tools Response:", postgresqlTools);

            // Convert PostgreSQL tools to MCP tool format
            const tools = postgresqlTools.map((tool: any) => ({
              name: tool.mcpServerName,
              description: `${tool.mcpServerName} - ${tool.toolNames.join(", ")}`,
              inputSchema: {
                type: "object",
                properties: {},
                required: [],
              },
            }));

            console.log(
              `Successfully loaded ${tools.length} MCP tools from PostgreSQL`,
            );

            // Set the tools in the MCP state
            mcpState.setTools(tools);
          } else {
            console.error(
              "Failed to fetch MCP tools from API, using fallback demo tools",
            );
            setFallbackTools();
          }
        } catch (error) {
          console.error("Error fetching MCP tools:", error);
          // setFallbackTools();
        } finally {
          setLoading(false);
        }
      };

      const setFallbackTools = () => {
        // Provide fallback demo tools if API fails
        const demoTools = [
          {
            name: "create_jira_ticket",
            description:
              "Create a new Jira ticket with title, description, and priority",
            inputSchema: {
              type: "object",
              properties: {
                title: { type: "string", description: "Ticket title" },
                description: {
                  type: "string",
                  description: "Ticket description",
                },
                priority: { type: "string", enum: ["High", "Medium", "Low"] },
              },
              required: ["title", "description"],
            },
          },
          {
            name: "send_email",
            description: "Send an email to specified recipients",
            inputSchema: {
              type: "object",
              properties: {
                to: { type: "string", description: "Email recipient" },
                subject: { type: "string", description: "Email subject" },
                body: { type: "string", description: "Email body" },
              },
              required: ["to", "subject", "body"],
            },
          },
        ];

        mcpState.setTools(demoTools);
        setLoading(false);
      };

      fetchMCPTools();
    }, [mcpState.tools.length]);

    return (
      <MCPContext.Provider value={{ ...mcpState, loading }}>
        {children}
      </MCPContext.Provider>
    );
  } catch (error) {
    console.error("MCP Provider error:", error);
    return <>{children}</>;
  }
};

export const useMCPContext = () => {
  const context = useContext(MCPContext);
  if (context === null) {
    throw new Error("useMCPContext must be used within an MCPProvider");
  }
  return context;
};
