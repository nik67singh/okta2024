"use client";

import { cn } from "@/lib/utils";
import { Thread } from "@langchain/langgraph-sdk";
import { useEffect, useState, useCallback } from "react";
import { useQueryState } from "nuqs";
import { createClient } from "@/lib/client";
import { toast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/skeleton";
import { format } from "date-fns";
import { useAuthContext } from "@/providers/Auth";
import { MessageCircle } from "lucide-react";
import {
  SidebarGroup,
  SidebarGroupLabel,
  SidebarGroupContent,
  SidebarMenu,
  SidebarMenuItem,
  SidebarMenuButton,
} from "@/components/ui/sidebar";
import {
  createLangGraphMetadata,
  extractThreadTitle,
} from "@/lib/langgraph-constants";
import { useThreadUpdate } from "@/contexts/ThreadUpdateContext";

/**
 * Get thread title from metadata with smart fallback
 */
function getThreadTitle(thread: Thread): string {
  try {
    // Check metadata first (this is where we set the title during creation)
    if (thread.metadata && thread.metadata.title) {
      return thread.metadata.title as string;
    }

    // Fallback: Try to extract from messages if available
    if (
      thread.values &&
      typeof thread.values === "object" &&
      !Array.isArray(thread.values)
    ) {
      if (
        "messages" in thread.values &&
        Array.isArray(thread.values.messages)
      ) {
        const messages = thread.values.messages;
        const firstHumanMsg = messages.find((msg: any) => msg.type === "human");
        if (firstHumanMsg && firstHumanMsg.content) {
          return extractThreadTitle(firstHumanMsg.content);
        }
      }
    }

    // Default for threads without title or messages
    return "New conversation";
  } catch (e) {
    console.error("Failed to get thread title", {
      threadId: thread.thread_id,
      error: e,
    });
    return "New conversation";
  }
}

export function AssistantThreads() {
  const [sourceId] = useQueryState("sourceId");
  const [deploymentId] = useQueryState("deploymentId");
  const [threadId] = useQueryState("threadId");
  const [threads, setThreads] = useState<Thread[]>([]);
  const [loading, setLoading] = useState(false);
  const { session } = useAuthContext();
  const userId = session?.user?.id ?? null;
  const { refreshTrigger } = useThreadUpdate();

  // Fetch threads from LangGraph
  const getSourceThreads = useCallback(
    async (_sourceId: string, _deploymentId: string, accessToken: string) => {
      setLoading(true);

      try {
        const client = createClient(_deploymentId, accessToken);

        const searchPayload = {
          metadata: createLangGraphMetadata(userId ?? "", _sourceId),
          graphId: "react_agent",
          limit: 100,
          offset: 0,
        };

        console.log(
          "🔍 AssistantThreads searching with payload:",
          JSON.stringify(searchPayload, null, 2),
        );

        // Search for threads using metadata
        const foundThreads = await client.threads.search(searchPayload);

        console.log("📋 Found ", foundThreads.length, " threads from search");

        // Sort threads by creation date (newest first)
        // Don't filter by messages - show all threads with metadata
        const sortedThreads = foundThreads.sort((a, b) => {
          return (
            new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
          );
        });

        console.log(
          "✅ Successfully loaded ",
          sortedThreads.length,
          " threads",
        );
        setThreads(sortedThreads);
      } catch (e) {
        console.error("Failed to fetch threads", e);
        toast.error("Failed to fetch threads");
      } finally {
        setLoading(false);
      }
    },
    [userId],
  );

  // Fetch threads when dependencies change OR when refresh is triggered
  useEffect(() => {
    if (!sourceId || !deploymentId || !session?.accessToken || !userId) {
      setThreads([]);
      return;
    }

    console.log("🔄 Fetching threads due to:", {
      sourceId,
      deploymentId,
      hasToken: !!session?.accessToken,
      userId,
      refreshTrigger,
    });

    getSourceThreads(sourceId, deploymentId, session.accessToken);
  }, [
    sourceId,
    deploymentId,
    session?.accessToken,
    userId,
    refreshTrigger,
    getSourceThreads,
  ]);

  // Group threads by date
  const groupedThreads = threads.reduce(
    (acc, thread) => {
      const date = new Date(thread.created_at);
      const today = new Date();
      const yesterday = new Date(today);
      yesterday.setDate(yesterday.getDate() - 1);

      let key: string;
      if (date.toDateString() === today.toDateString()) {
        key = "Today";
      } else if (date.toDateString() === yesterday.toDateString()) {
        key = "Yesterday";
      } else {
        key = format(date, "MMMM dd, yyyy");
      }

      if (!acc[key]) {
        acc[key] = [];
      }
      acc[key].push(thread);
      return acc;
    },
    {} as Record<string, Thread[]>,
  );

  const handleThreadClick = (thread: Thread) => {
    const url = new URL(window.location.href);
    url.searchParams.set("threadId", thread.thread_id);
    window.history.pushState({}, "", url.toString());

    // Trigger page navigation to reload chat with the selected thread
    window.dispatchEvent(new PopStateEvent("popstate"));
  };

  if (!sourceId) {
    return (
      <SidebarGroup>
        <SidebarGroupLabel>Thread History</SidebarGroupLabel>
        <SidebarGroupContent>
          <div className="text-muted-foreground flex items-center justify-center py-6 text-sm">
            Select a source to view threads
          </div>
        </SidebarGroupContent>
      </SidebarGroup>
    );
  }

  if (loading) {
    return (
      <SidebarGroup>
        <SidebarGroupLabel>Thread History</SidebarGroupLabel>
        <SidebarGroupContent>
          <SidebarMenu>
            {Array.from({ length: 5 }).map((_, i) => (
              <SidebarMenuItem key={i}>
                <Skeleton className="h-10 w-full" />
              </SidebarMenuItem>
            ))}
          </SidebarMenu>
        </SidebarGroupContent>
      </SidebarGroup>
    );
  }

  if (threads.length === 0) {
    return (
      <SidebarGroup>
        <SidebarGroupLabel>Thread History</SidebarGroupLabel>
        <SidebarGroupContent>
          <div className="text-muted-foreground flex items-center justify-center py-6 text-sm">
            No threads found for this source
          </div>
        </SidebarGroupContent>
      </SidebarGroup>
    );
  }

  return (
    <SidebarGroup>
      <SidebarGroupLabel>Thread History</SidebarGroupLabel>
      <SidebarGroupContent>
        <SidebarMenu>
          {Object.entries(groupedThreads).map(([dateGroup, groupThreads]) => (
            <div key={dateGroup}>
              <div className="text-muted-foreground px-2 py-1 text-xs font-medium">
                {dateGroup}
              </div>
              {groupThreads.map((thread: Thread) => {
                const threadTitle = getThreadTitle(thread);
                const isActive = threadId === thread.thread_id;

                return (
                  <SidebarMenuItem key={thread.thread_id}>
                    <SidebarMenuButton
                      onClick={() => handleThreadClick(thread)}
                      className={cn(
                        "w-full justify-start",
                        isActive && "bg-accent text-accent-foreground",
                      )}
                    >
                      <MessageCircle className="mr-2 h-4 w-4" />
                      <span className="truncate text-sm">
                        {threadTitle.length > 50
                          ? `${threadTitle.substring(0, 50)}...`
                          : threadTitle}
                      </span>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                );
              })}
            </div>
          ))}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  );
}
