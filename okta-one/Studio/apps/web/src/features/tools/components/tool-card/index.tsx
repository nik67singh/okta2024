import * as React from "react";

import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Tool } from "@/types/tool";
import { useTools } from "@/features/tools/hooks/use-tools";
import { cn } from "@/lib/utils";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";

export default function ToolsShowcase() {
  const { tools, loading, error } = useTools();
  const [selectedTool, setSelectedTool] = React.useState<Tool | null>(null);

  if (loading) {
    return (
      <Card className="mb-8 w-full p-6">
        <CardHeader>
          <CardTitle>
            <Skeleton className="h-8 w-1/3" />
          </CardTitle>
        </CardHeader>
        <CardContent className="flex gap-4">
          {[...Array(4)].map((_, i) => (
            <Skeleton
              key={i}
              className="h-16 w-40 rounded-md"
            />
          ))}
        </CardContent>
      </Card>
    );
  }
  if (error) {
    return <div className="text-red-500">Failed to load tools.</div>;
  }
  if (!tools || tools.length === 0) {
    return <div className="text-muted-foreground">No tools found.</div>;
  }

  return (
    <div>
      {/* Top full-width card with all tools */}
      <Card className="bg-muted/40 mb-8 w-full border shadow-sm">
        <CardHeader>
          <CardTitle className="text-primary text-xl font-semibold">
            Tools
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex min-h-[400px] w-full">
            {/* Left panel: Tool list (35%) */}
            <div className="border-muted-200 max-w-[420px] min-w-[260px] basis-[35%] overflow-y-auto border-r pr-4">
              <div className="flex flex-col gap-2">
                {tools.map((tool) => (
                  <Button
                    key={tool.id}
                    variant={
                      selectedTool?.id === tool.id ? "default" : "outline"
                    }
                    className={cn(
                      "w-full justify-start rounded-md border px-4 py-3 text-left transition",
                      selectedTool?.id === tool.id
                        ? "border-[var(--ods-blue-500)] bg-[var(--ods-blue-500)] text-white"
                        : "hover:bg-muted/60 border-gray-200 bg-white",
                    )}
                    onClick={() => setSelectedTool(tool)}
                    aria-pressed={selectedTool?.id === tool.id}
                  >
                    <div className="truncate font-medium">{tool.name}</div>
                  </Button>
                ))}
              </div>
            </div>
            {/* Right panel: Tool details (65%) */}
            <div className="flex-1 basis-[65%] pl-8">
              {selectedTool ? (
                <div>
                  <div className="mb-2 text-2xl font-semibold">
                    {selectedTool.name}
                  </div>
                  <div className="space-y-2">
                    <div>
                      <span className="font-semibold">MCP Url</span>{" "}
                      <div className="bg-muted text-primary rounded border px-3 py-2 font-mono text-sm whitespace-pre-line">
                        {selectedTool.mcpUrl || "—"}
                      </div>
                    </div>
                    <div>
                      <span className="font-semibold">Agent Prompt</span>{" "}
                      <div className="bg-muted text-primary rounded border px-3 py-2 font-mono text-sm whitespace-pre-line">
                        {selectedTool.subAgentPrompt || "—"}
                      </div>
                    </div>
                    {/* Add more fields as needed */}
                  </div>
                </div>
              ) : (
                <div className="text-muted-foreground">
                  Select a tool to view details
                </div>
              )}
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
