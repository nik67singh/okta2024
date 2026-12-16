"use client";

import { useCallback } from "react";
import { createClient } from "@/lib/client";
import { Agent } from "@/types/agent";
import { useAuthContext } from "@/providers/Auth";
import { toast } from "@/components/ui/toast";

/**
 * Hook for agent CRUD operations (Create, Read, Update, Delete)
 * Split from use-agents.tsx for focused responsibility
 */
export function useAgentCRUD() {
  const { session } = useAuthContext();

  const getAgent = useCallback(
    async (agentId: string, deploymentId: string): Promise<Agent | null> => {
      try {
        const accessToken = session?.accessToken || session?.access_token;

        if (!accessToken) {
          console.error("No access token available");
          return null;
        }

        const client = createClient(deploymentId, accessToken);
        const agent = await client.assistants.get(agentId);

        return agent as Agent;
      } catch (e) {
        console.error("Failed to get agent", e);
        return null;
      }
    },
    [session?.accessToken],
  );

  const createAgent = useCallback(
    async (
      name: string,
      description: string,
      config: any,
      deploymentId: string,
      spaceId?: string,
    ): Promise<Agent | null> => {
      try {
        if (!session?.accessToken) {
          console.error("No access token available for agent creation");
          toast.error("Authentication required");
          return null;
        }

        const client = createClient(deploymentId, session.accessToken);
        const agent = await client.assistants.create({
          name,
          description,
          config,
          ...(spaceId && { metadata: { space_id: spaceId } }),
        });

        toast.success("Agent created successfully!");
        return agent as Agent;
      } catch (e) {
        console.error("Failed to create agent", e);
        toast.error("Failed to create agent");
        return null;
      }
    },
    [session?.accessToken],
  );

  const updateAgent = useCallback(
    async (
      agentId: string,
      name: string,
      description: string,
      config: any,
      deploymentId: string,
      spaceId?: string,
    ): Promise<Agent | null> => {
      try {
        if (!session?.accessToken) {
          console.error("No access token available for agent update");
          toast.error("Authentication required");
          return null;
        }

        const client = createClient(deploymentId, session.accessToken);
        const agent = await client.assistants.update(agentId, {
          name,
          description,
          config,
          ...(spaceId && { metadata: { space_id: spaceId } }),
        });

        toast.success("Agent updated successfully!");
        return agent as Agent;
      } catch (e) {
        console.error("Failed to update agent", e);
        toast.error("Failed to update agent");
        return null;
      }
    },
    [session?.accessToken],
  );

  const deleteAgent = useCallback(
    async (agentId: string, deploymentId: string): Promise<boolean> => {
      try {
        if (!session?.accessToken) {
          console.error("No access token available for agent deletion");
          toast.error("Authentication required");
          return false;
        }

        const client = createClient(deploymentId, session.accessToken);
        await client.assistants.delete(agentId);

        toast.success("Agent deleted successfully!");
        return true;
      } catch (e) {
        console.error("Failed to delete agent", e);
        toast.error("Failed to delete agent");
        return false;
      }
    },
    [session?.accessToken],
  );

  return {
    getAgent,
    createAgent,
    updateAgent,
    deleteAgent,
  };
}
