"use client";

import { useState, useEffect, useCallback } from "react";
import {
  Tool,
  CreateToolRequest,
  UpdateToolRequest,
  DiscoverToolsRequest,
  DiscoverToolsResponse,
} from "@/types/tool";
import { API_ENDPOINTS, getToolUrl } from "@/lib/api-config";
import { toast } from "@/components/ui/toast";

export function useTools() {
  const [tools, setTools] = useState<Tool[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<Error | null>(null);

  const fetchTools = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(API_ENDPOINTS.tools);
      if (!response.ok) {
        throw new Error(`Failed to fetch tools: ${response.statusText}`);
      }
      const data: Tool[] = await response.json();
      setTools(data);
    } catch (e) {
      setError(
        e instanceof Error
          ? e
          : new Error("An unknown error occurred while fetching tools"),
      );
      toast.error("Failed to fetch tools", {
        description:
          e instanceof Error
            ? e.message
            : "An unknown error occurred while fetching tools",
        richColors: true,
      });
    } finally {
      setLoading(false);
    }
  }, []);

  const discoverTools = useCallback(
    async (
      request: DiscoverToolsRequest,
    ): Promise<DiscoverToolsResponse | null> => {
      try {
        const response = await fetch(API_ENDPOINTS.discoverTools, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(request),
        });
        if (!response.ok) {
          const errData = await response.json().catch(() => ({}));
          throw new Error(
            errData.detail ||
              errData.error ||
              `Discovery failed: ${response.statusText}`,
          );
        }
        return await response.json();
      } catch (e) {
        const msg = e instanceof Error ? e.message : "Tool discovery failed";
        toast.error("Discovery failed", { description: msg, richColors: true });
        return null;
      }
    },
    [],
  );

  const createTool = useCallback(
    async (request: CreateToolRequest): Promise<Tool | null> => {
      try {
        const response = await fetch(API_ENDPOINTS.tools, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(request),
        });
        if (!response.ok) {
          const errData = await response.json().catch(() => ({}));
          throw new Error(
            errData.detail ||
              errData.error ||
              `Failed to create tool: ${response.statusText}`,
          );
        }
        const newTool: Tool = await response.json();
        setTools((prev) => [...prev, newTool]);
        toast.success("Tool registered", {
          description: `${newTool.name} has been registered successfully.`,
        });
        return newTool;
      } catch (e) {
        const msg = e instanceof Error ? e.message : "Failed to create tool";
        toast.error("Registration failed", {
          description: msg,
          richColors: true,
        });
        return null;
      }
    },
    [],
  );

  const updateTool = useCallback(
    async (
      toolId: string,
      request: UpdateToolRequest,
    ): Promise<Tool | null> => {
      try {
        const response = await fetch(getToolUrl(toolId), {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(request),
        });
        if (!response.ok) {
          const errData = await response.json().catch(() => ({}));
          throw new Error(
            errData.detail ||
              errData.error ||
              `Failed to update tool: ${response.statusText}`,
          );
        }
        const updatedTool: Tool = await response.json();
        setTools((prev) =>
          prev.map((t) => (t.id === toolId ? updatedTool : t)),
        );
        toast.success("Tool updated", {
          description: `${updatedTool.name} has been updated.`,
        });
        return updatedTool;
      } catch (e) {
        const msg = e instanceof Error ? e.message : "Failed to update tool";
        toast.error("Update failed", { description: msg, richColors: true });
        return null;
      }
    },
    [],
  );

  const deleteTool = useCallback(async (toolId: string): Promise<boolean> => {
    try {
      const response = await fetch(getToolUrl(toolId), {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
      });
      if (!response.ok) {
        throw new Error(`Failed to delete tool: ${response.statusText}`);
      }
      setTools((prev) => prev.filter((t) => t.id !== toolId));
      toast.success("Tool deleted");
      return true;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Failed to delete tool";
      toast.error("Delete failed", { description: msg, richColors: true });
      return false;
    }
  }, []);

  useEffect(() => {
    fetchTools();
  }, [fetchTools]);

  return {
    tools,
    loading,
    error,
    refreshTools: fetchTools,
    discoverTools,
    createTool,
    updateTool,
    deleteTool,
  };
}
