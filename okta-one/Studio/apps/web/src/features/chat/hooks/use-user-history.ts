import { useState, useCallback } from "react";
import { createClient } from "@/lib/client";
import { createLangGraphMetadata } from "@/lib/langgraph-constants";

export interface ThreadWithMessages {
  thread_id: string;
  metadata?: Record<string, any>;
  created_at: string;
  updated_at: string;
  messages: any[];
  lastMessage: any | null;
  title?: string;
}

interface UseUserHistoryOptions {
  deploymentId: string;
  accessToken?: string;
  limit?: number;
}

export const useUserHistory = ({
  deploymentId,
  accessToken,
  limit = 50,
}: UseUserHistoryOptions) => {
  const [threads, setThreads] = useState<ThreadWithMessages[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = useCallback(
    async (userId: string, sourceId: string) => {
      if (!userId || !sourceId) {
        console.warn("Missing userId or sourceId for history loading");
        return;
      }

      setLoading(true);
      setError(null);

      try {
        const client = createClient(deploymentId, accessToken || "");

        const searchPayload = {
          metadata: createLangGraphMetadata(userId, sourceId),
          limit,
          offset: 0,
        };

        const foundThreads = await client.threads.search(searchPayload);

        const threadsWithMessages = foundThreads.map((thread) => {
          let title = thread.metadata?.title;
          if (!title) {
            title =
              thread.metadata?.source_id ||
              `Chat ${new Date(thread.created_at).toLocaleDateString()}`;
          }

          return {
            thread_id: thread.thread_id,
            metadata: thread.metadata,
            created_at: thread.created_at,
            updated_at: thread.updated_at,
            messages: [],
            lastMessage: null,
            title: title || "New conversation",
          } as ThreadWithMessages;
        });

        const sortedThreads = threadsWithMessages.sort(
          (a, b) =>
            new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime(),
        );

        setThreads(sortedThreads);
      } catch (error) {
        console.error("❌ Error loading history:", error);
        setError(
          error instanceof Error
            ? error.message
            : "Failed to load conversation history",
        );
      } finally {
        setLoading(false);
      }
    },
    [deploymentId, accessToken, limit],
  );

  const clearHistory = useCallback(() => {
    setThreads([]);
    setError(null);
  }, []);

  return {
    threads,
    loading,
    error,
    loadHistory,
    clearHistory,
  };
};
