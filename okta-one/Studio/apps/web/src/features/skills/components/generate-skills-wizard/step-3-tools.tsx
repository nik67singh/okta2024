"use client";

import { useState, useEffect, useCallback } from "react";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  CheckCircle2,
  AlertTriangle,
  Download,
  Copy,
  Check,
  Server,
  Wrench,
} from "lucide-react";
import { API_ENDPOINTS } from "@/lib/api-config";
import type { GeneratedTool, GeneratedSkill } from "../../types";

interface Props {
  tools: GeneratedTool[];
  skills: GeneratedSkill[];
  onToolsChange: (tools: GeneratedTool[]) => void;
  onNext: () => void;
  onBack: () => void;
}

/** Build a downloadable MCP server spec from the AI-generated tool data. */
function buildMcpSpec(tool: GeneratedTool) {
  return {
    name: tool.tool_name,
    description: tool.description,
    version: "0.1.0",
    tools: tool.operations.map((op) => ({
      name: op.replace(/\s+/g, "_").toLowerCase(),
      description: op,
      inputSchema: { type: "object", properties: {} },
    })),
    requires_confirmation: tool.requires_confirmation,
  };
}

function MissingToolSpecCard({ tool }: { tool: GeneratedTool }) {
  const [copied, setCopied] = useState(false);
  const spec = buildMcpSpec(tool);
  const specJson = JSON.stringify(spec, null, 2);

  const handleCopy = useCallback(() => {
    navigator.clipboard.writeText(specJson);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }, [specJson]);

  const handleDownload = useCallback(() => {
    const blob = new Blob([specJson], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${tool.tool_name.replace(/\s+/g, "-").toLowerCase()}-mcp-spec.json`;
    a.click();
    URL.revokeObjectURL(url);
  }, [specJson, tool.tool_name]);

  return (
    <Card className="border-orange-200 bg-orange-50/30">
      <CardHeader className="pb-2">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-2">
            <Server className="h-4 w-4 text-orange-600" />
            <CardTitle className="text-sm font-semibold">
              {tool.tool_name}
            </CardTitle>
          </div>
          <Badge className="shrink-0 border-orange-200 bg-orange-100 text-xs text-orange-700">
            Missing
          </Badge>
        </div>
        <p className="text-muted-foreground mt-1 text-xs">{tool.description}</p>
      </CardHeader>
      <CardContent className="space-y-3 pt-0">
        {/* Operations list */}
        {tool.operations?.length > 0 && (
          <div className="space-y-1">
            <span className="flex items-center gap-1 text-xs font-medium">
              <Wrench className="h-3 w-3" /> Operations
            </span>
            <div className="flex flex-wrap gap-1">
              {tool.operations.map((op, i) => (
                <Badge
                  key={i}
                  variant="outline"
                  className="bg-white text-xs font-normal"
                >
                  {op}
                </Badge>
              ))}
            </div>
          </div>
        )}

        {tool.requires_confirmation && (
          <p className="text-xs text-amber-600">
            Requires user confirmation before write actions
          </p>
        )}

        {/* MCP Spec preview */}
        <div className="rounded-md border border-orange-200 bg-white">
          <div className="flex items-center justify-between border-b border-orange-100 bg-orange-50/50 px-3 py-1.5">
            <span className="text-xs font-medium text-orange-700">
              MCP Server Spec
            </span>
            <div className="flex gap-1">
              <Button
                size="sm"
                variant="ghost"
                className="text-muted-foreground hover:text-foreground h-6 px-1.5 text-xs"
                onClick={handleCopy}
              >
                {copied ? (
                  <Check className="h-3 w-3 text-green-600" />
                ) : (
                  <Copy className="h-3 w-3" />
                )}
              </Button>
              <Button
                size="sm"
                variant="ghost"
                className="text-muted-foreground hover:text-foreground h-6 px-1.5 text-xs"
                onClick={handleDownload}
              >
                <Download className="h-3 w-3" />
              </Button>
            </div>
          </div>
          <pre className="text-muted-foreground max-h-32 overflow-auto p-3 font-mono text-xs leading-relaxed">
            {specJson}
          </pre>
        </div>
      </CardContent>
    </Card>
  );
}

export function Step3ReviewTools({
  tools,
  skills,
  onToolsChange,
  onNext,
  onBack,
}: Props) {
  const [crossRefDone, setCrossRefDone] = useState(false);

  // Cross-reference tools against the DB on mount.
  // Matches on: name, mcpServerName, any entry in toolNames[] (sub-tools),
  // or substring match against toolPrompt (description).
  useEffect(() => {
    if (crossRefDone || tools.length === 0) return;

    fetch(API_ENDPOINTS.tools)
      .then((r) => (r.ok ? r.json() : []))
      .then(
        (
          dbTools: Array<{
            id: string;
            name?: string;
            mcpServerName?: string;
            toolNames?: string[];
            toolPrompt?: string;
          }>,
        ) => {
          /** Try to find a matching DB tool for a given AI-suggested tool name. */
          function findMatch(toolName: string) {
            const needle = toolName.toLowerCase();
            for (const dt of dbTools) {
              // Exact match on name or mcpServerName
              const dtName = (dt.name || dt.mcpServerName || "").toLowerCase();
              if (dtName === needle) return dt;
              // Match against any sub-tool in toolNames[]
              if (dt.toolNames?.some((tn) => tn.toLowerCase() === needle))
                return dt;
              // Substring match: AI name contained in DB name or vice-versa
              if (
                dtName &&
                (dtName.includes(needle) || needle.includes(dtName))
              )
                return dt;
              // Substring match against sub-tool names
              if (
                dt.toolNames?.some((tn) => {
                  const lower = tn.toLowerCase();
                  return lower.includes(needle) || needle.includes(lower);
                })
              )
                return dt;
            }
            return null;
          }

          const updated = tools.map((tool) => {
            const match = findMatch(tool.tool_name);
            return {
              ...tool,
              status: match ? ("available" as const) : ("missing" as const),
              existing_tool_id: match?.id,
            };
          });
          onToolsChange(updated);
          setCrossRefDone(true);
        },
      )
      .catch(() => setCrossRefDone(true));
  }, [tools, crossRefDone, onToolsChange]);

  const missingTools = tools.filter((t) => t.status === "missing");
  const availableTools = tools.filter((t) => t.status === "available");

  if (tools.length === 0) {
    return (
      <div className="max-w-3xl space-y-6">
        <div className="text-muted-foreground bg-muted flex items-center gap-3 rounded-md p-4 text-sm">
          <CheckCircle2 className="h-5 w-5 shrink-0 text-green-600" />
          <p>
            These skills don't require any external tools. Ready to proceed.
          </p>
        </div>
        <div className="flex justify-between border-t pt-4">
          <Button
            variant="outline"
            onClick={onBack}
          >
            ← Back
          </Button>
          <Button onClick={onNext}>Review Summary →</Button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Summary */}
      <div className="flex gap-4 text-sm">
        <div className="flex items-center gap-1.5 text-green-700">
          <CheckCircle2 className="h-4 w-4" />
          {availableTools.length} available in DB
        </div>
        {missingTools.length > 0 && (
          <div className="flex items-center gap-1.5 text-orange-600">
            <AlertTriangle className="h-4 w-4" />
            {missingTools.length} need to be created
          </div>
        )}
      </div>

      {/* Available tools */}
      {availableTools.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-muted-foreground text-xs font-medium tracking-wide uppercase">
            Available Tools
          </h3>
          <div className="grid gap-3 md:grid-cols-2">
            {availableTools.map((tool, i) => (
              <Card key={i}>
                <CardHeader className="pb-3">
                  <div className="flex items-start justify-between gap-2">
                    <CardTitle className="text-sm font-semibold">
                      {tool.tool_name}
                    </CardTitle>
                    <Badge className="shrink-0 border-green-200 bg-green-100 text-xs text-green-700">
                      Available
                    </Badge>
                  </div>
                  <p className="text-muted-foreground mt-1 text-xs">
                    {tool.description}
                  </p>
                  {tool.operations?.length > 0 && (
                    <p className="mt-1.5 text-xs">
                      <span className="font-medium">Operations: </span>
                      {tool.operations.join(", ")}
                    </p>
                  )}
                </CardHeader>
              </Card>
            ))}
          </div>
        </div>
      )}

      {/* Missing tools — full spec cards */}
      {missingTools.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-xs font-medium tracking-wide text-orange-700 uppercase">
            Missing Tools — MCP Server Specs
          </h3>
          <p className="text-muted-foreground text-xs">
            Download the spec below as a starting point for building each MCP
            server.
          </p>
          <div className="grid gap-4 md:grid-cols-2">
            {missingTools.map((tool, i) => (
              <MissingToolSpecCard
                key={i}
                tool={tool}
              />
            ))}
          </div>
        </div>
      )}

      {/* Warning banner for missing tools */}
      {missingTools.length > 0 && (
        <Alert className="border-orange-200 bg-orange-50">
          <AlertTriangle className="h-4 w-4 text-orange-600" />
          <AlertDescription className="ml-2 text-sm">
            <strong>
              {missingTools.length} tool
              {missingTools.length > 1 ? "s are" : " is"} not yet in the
              database.
            </strong>{" "}
            Skills will be saved as <strong>Draft</strong> and won't be active
            until these tools are added. Navigate to the <strong>Tools</strong>{" "}
            page to configure the missing tools.
          </AlertDescription>
        </Alert>
      )}

      {/* Navigation */}
      <div className="flex justify-between border-t pt-4">
        <Button
          variant="outline"
          onClick={onBack}
        >
          ← Back
        </Button>
        <Button onClick={onNext}>Review Summary →</Button>
      </div>
    </div>
  );
}
