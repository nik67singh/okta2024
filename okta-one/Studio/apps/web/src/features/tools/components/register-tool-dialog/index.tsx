"use client";

import { useState, useCallback } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { Badge } from "@/components/ui/badge";
import { Loader2, Search, CheckCircle2 } from "lucide-react";
import type {
  ToolAuthMethod,
  DiscoverToolsRequest,
  DiscoverToolsResponse,
  DiscoveredTool,
  CreateToolRequest,
  Tool,
} from "@/types/tool";

interface RegisterToolDialogProps {
  open: boolean;
  onClose: () => void;
  onDiscover: (
    request: DiscoverToolsRequest,
  ) => Promise<DiscoverToolsResponse | null>;
  onCreate: (request: CreateToolRequest) => Promise<Tool | null>;
}

export function RegisterToolDialog({
  open,
  onClose,
  onDiscover,
  onCreate,
}: RegisterToolDialogProps) {
  // Form state
  const [mcpUrl, setMcpUrl] = useState("");
  const [authMethod, setAuthMethod] = useState<ToolAuthMethod>("none");
  const [serverName, setServerName] = useState("");

  // M2M Auth0 fields
  const [auth0ClientId, setAuth0ClientId] = useState("");
  const [auth0ClientSecret, setAuth0ClientSecret] = useState("");
  const [auth0Audience, setAuth0Audience] = useState("");
  const [auth0TokenUrl, setAuth0TokenUrl] = useState("");

  // API Key field
  const [apiKey, setApiKey] = useState("");

  // Discovery state
  const [discovering, setDiscovering] = useState(false);
  const [discoveredTools, setDiscoveredTools] = useState<DiscoveredTool[]>([]);
  const [selectedToolNames, setSelectedToolNames] = useState<Set<string>>(
    new Set(),
  );
  const [discoveryDone, setDiscoveryDone] = useState(false);

  // Submit state
  const [submitting, setSubmitting] = useState(false);

  const reset = useCallback(() => {
    setMcpUrl("");
    setAuthMethod("none");
    setServerName("");
    setAuth0ClientId("");
    setAuth0ClientSecret("");
    setAuth0Audience("");
    setAuth0TokenUrl("");
    setApiKey("");
    setDiscoveredTools([]);
    setSelectedToolNames(new Set());
    setDiscoveryDone(false);
    setDiscovering(false);
    setSubmitting(false);
  }, []);

  const handleClose = () => {
    reset();
    onClose();
  };

  const handleDiscover = async () => {
    if (!mcpUrl.trim()) return;
    setDiscovering(true);
    setDiscoveryDone(false);
    setDiscoveredTools([]);

    const request: DiscoverToolsRequest = {
      mcpUrl: mcpUrl.trim(),
      authMethod,
      ...(authMethod === "m2m_auth0"
        ? { auth0ClientId, auth0ClientSecret, auth0Audience, auth0TokenUrl }
        : {}),
      ...(authMethod === "api_key" ? { apiKey } : {}),
    };

    const result = await onDiscover(request);
    setDiscovering(false);
    if (result) {
      setDiscoveredTools(result.tools);
      setSelectedToolNames(new Set(result.tools.map((t) => t.name)));
      setDiscoveryDone(true);
      if (result.serverName && !serverName) {
        setServerName(result.serverName);
      }
    }
  };

  const toggleTool = (name: string) => {
    setSelectedToolNames((prev) => {
      const next = new Set(prev);
      if (next.has(name)) next.delete(name);
      else next.add(name);
      return next;
    });
  };

  const handleRegister = async () => {
    if (!mcpUrl.trim() || !serverName.trim()) return;
    setSubmitting(true);

    const request: CreateToolRequest = {
      mcpUrl: mcpUrl.trim(),
      mcpServerName: serverName.trim(),
      toolNames: Array.from(selectedToolNames),
      toolDetails: discoveredTools.filter((tool) =>
        selectedToolNames.has(tool.name),
      ),
      authMethod,
      ...(authMethod === "m2m_auth0"
        ? { auth0ClientId, auth0ClientSecret, auth0Audience, auth0TokenUrl }
        : {}),
      ...(authMethod === "api_key" ? { apiKey } : {}),
    };

    const result = await onCreate(request);
    setSubmitting(false);
    if (result) {
      handleClose();
    }
  };

  const canDiscover =
    mcpUrl.trim().length > 0 &&
    (authMethod === "none" ||
      authMethod === "okta_bearer" ||
      (authMethod === "m2m_auth0" &&
        auth0ClientId &&
        auth0ClientSecret &&
        auth0TokenUrl) ||
      (authMethod === "api_key" && apiKey));

  const canRegister =
    discoveryDone && serverName.trim().length > 0 && selectedToolNames.size > 0;

  return (
    <Dialog
      open={open}
      onOpenChange={(v) => !v && handleClose()}
    >
      <DialogContent className="max-h-[90vh] w-[95vw] max-w-2xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Register MCP Tool Server</DialogTitle>
        </DialogHeader>

        <div className="space-y-5">
          {/* MCP Server URL */}
          <div className="space-y-2">
            <Label htmlFor="mcp-url">MCP Server URL</Label>
            <Input
              id="mcp-url"
              placeholder="https://your-mcp-server.example.com/mcp"
              value={mcpUrl}
              onChange={(e) => setMcpUrl(e.target.value)}
            />
          </div>

          <Separator />

          {/* Auth Method */}
          <div className="space-y-2">
            <Label>Authentication Method</Label>
            <Select
              value={authMethod}
              onValueChange={(v) => setAuthMethod(v as ToolAuthMethod)}
            >
              <SelectTrigger>
                <SelectValue placeholder="Select auth method" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="none">None (No Authentication)</SelectItem>
                <SelectItem value="m2m_auth0">M2M Auth0 Token</SelectItem>
                <SelectItem value="okta_bearer">
                  Okta Bearer Token (Current Session)
                </SelectItem>
                <SelectItem value="okta_agent_delegated">
                  Okta category token (Dex)
                </SelectItem>

                <SelectItem value="api_key">API Key</SelectItem>
              </SelectContent>
            </Select>
          </div>

          {/* M2M Auth0 Fields */}
          {authMethod === "m2m_auth0" && (
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label
                  htmlFor="client-id"
                  className="text-xs"
                >
                  Client ID
                </Label>
                <Input
                  id="client-id"
                  placeholder="Client ID"
                  value={auth0ClientId}
                  onChange={(e) => setAuth0ClientId(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label
                  htmlFor="client-secret"
                  className="text-xs"
                >
                  Client Secret
                </Label>
                <Input
                  id="client-secret"
                  type="password"
                  placeholder="Client Secret"
                  value={auth0ClientSecret}
                  onChange={(e) => setAuth0ClientSecret(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label
                  htmlFor="audience"
                  className="text-xs"
                >
                  Audience
                </Label>
                <Input
                  id="audience"
                  placeholder="https://api.example.com"
                  value={auth0Audience}
                  onChange={(e) => setAuth0Audience(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label
                  htmlFor="token-url"
                  className="text-xs"
                >
                  Token URL
                </Label>
                <Input
                  id="token-url"
                  placeholder="https://tenant.auth0.com/oauth/token"
                  value={auth0TokenUrl}
                  onChange={(e) => setAuth0TokenUrl(e.target.value)}
                />
              </div>
            </div>
          )}

          {/* Okta Bearer Info */}
          {authMethod === "okta_bearer" && (
            <p className="text-muted-foreground bg-muted rounded-md px-3 py-2 text-sm">
              Your current Okta session token will be forwarded to the MCP
              server for authentication.
            </p>
          )}

          {/* Okta Agent Delegated Info */}
          {authMethod === "okta_agent_delegated" && (
            <p className="text-muted-foreground bg-muted rounded-md px-3 py-2 text-sm">
              Dex sends the user&apos;s category token for the skill&apos;s
              category. The MCP server must trust the Okta One authorization
              server. Tool discovery is not available for this method.
            </p>
          )}

          {/* API Key Field */}
          {authMethod === "api_key" && (
            <div className="space-y-1">
              <Label
                htmlFor="api-key"
                className="text-xs"
              >
                API Key
              </Label>
              <Input
                id="api-key"
                type="password"
                placeholder="Enter API key"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
              />
            </div>
          )}

          {/* Discover Button */}
          <Button
            onClick={handleDiscover}
            disabled={!canDiscover || discovering}
            className="w-full"
            variant="outline"
          >
            {discovering ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Discovering
                tools...
              </>
            ) : (
              <>
                <Search className="mr-2 h-4 w-4" /> Discover Tools
              </>
            )}
          </Button>

          {/* Discovered Tools */}
          {discoveryDone && (
            <>
              <Separator />
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <Label>Discovered Tools ({discoveredTools.length})</Label>
                  {discoveredTools.length > 0 && (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => {
                        if (selectedToolNames.size === discoveredTools.length) {
                          setSelectedToolNames(new Set());
                        } else {
                          setSelectedToolNames(
                            new Set(discoveredTools.map((t) => t.name)),
                          );
                        }
                      }}
                    >
                      {selectedToolNames.size === discoveredTools.length
                        ? "Deselect All"
                        : "Select All"}
                    </Button>
                  )}
                </div>

                {discoveredTools.length === 0 ? (
                  <p className="text-muted-foreground text-sm">
                    No tools found on this server.
                  </p>
                ) : (
                  <div className="bg-muted/30 flex max-h-48 flex-wrap gap-2 overflow-y-auto rounded-md border p-3">
                    {discoveredTools.map((tool) => {
                      const scopeMismatch = false; // scope filtering removed — all tools selectable
                      return (
                        <Badge
                          key={tool.name}
                          variant={
                            selectedToolNames.has(tool.name)
                              ? "default"
                              : "outline"
                          }
                          className={`cursor-pointer select-none ${scopeMismatch ? "opacity-40" : ""}`}
                          onClick={() =>
                            !scopeMismatch && toggleTool(tool.name)
                          }
                          title={
                            scopeMismatch
                              ? `Requires ${tool.requiredScope} — not included in configured scope`
                              : undefined
                          }
                        >
                          {selectedToolNames.has(tool.name) && (
                            <CheckCircle2 className="mr-1 h-3 w-3" />
                          )}
                          {tool.name}
                          {tool.requiredScope && (
                            <span className="bg-muted ml-1.5 rounded px-1 py-0.5 font-mono text-[9px] opacity-70">
                              {tool.requiredScope}
                            </span>
                          )}
                        </Badge>
                      );
                    })}
                  </div>
                )}

                {/* Server Name */}
                <div className="space-y-2">
                  <Label htmlFor="server-name">Server Name</Label>
                  <Input
                    id="server-name"
                    placeholder="e.g., my-mcp-server"
                    value={serverName}
                    onChange={(e) => setServerName(e.target.value)}
                  />
                </div>
              </div>
            </>
          )}
        </div>

        <DialogFooter className="mt-4">
          <Button
            variant="outline"
            onClick={handleClose}
          >
            Cancel
          </Button>
          <Button
            onClick={handleRegister}
            disabled={!canRegister || submitting}
          >
            {submitting ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Registering...
              </>
            ) : (
              "Register Tool"
            )}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
