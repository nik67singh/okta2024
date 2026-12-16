import { cn } from "@/lib/utils";
import { useEffect, forwardRef, ForwardedRef } from "react";
import { useQueryState } from "nuqs";
import { Skeleton } from "@/components/ui/skeleton";
import { format } from "date-fns";
import { useAuthContext } from "@/providers/Auth";
import { useSession } from "next-auth/react";
import { MessageContent } from "@langchain/core/messages";
import { FileClock, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useUserHistory, ThreadWithMessages } from "@/features/chat/hooks";

const _getMessageStringContent = (
  content: MessageContent | undefined,
): string => {
  if (!content) return "";
  if (typeof content === "string") return content;
  const texts = content
    .filter((c): c is { type: "text"; text: string } => c.type === "text")
    .map((c) => c.text);
  return texts.join(" ");
};

/**
 * SIMPLIFIED: Get thread title from metadata or use fallback
 * No longer relies on fetching thread state/messages
 * @param thread The thread object
 * @returns A simple thread title
 */
function _getThreadTitle(thread: any) {
  // Try metadata first
  if (thread.metadata?.title) {
    return thread.metadata.title;
  }

  // Try first message from metadata (if we stored it)
  if (thread.metadata?.first_message) {
    return (
      thread.metadata.first_message.substring(0, 50) +
      (thread.metadata.first_message.length > 50 ? "..." : "")
    );
  }

  // Fallback to date-based title
  const date = new Date(thread.created_at).toLocaleDateString();
  return `Chat ${date}`;
}

const formatDate = (date: string) => {
  try {
    return format(new Date(date), "MM/dd/yyyy - h:mm a");
  } catch (e) {
    console.error("Failed to format date", { date, error: e });
    return "";
  }
};

export interface ThreadHistorySidebarProps {
  className?: string;
  open: boolean;
  setOpen: (open: boolean) => void;
}

export const ThreadHistorySidebar = forwardRef<
  HTMLDivElement,
  ThreadHistorySidebarProps
>(({ className, open, setOpen }, ref: ForwardedRef<HTMLDivElement>) => {
  const { session } = useAuthContext();
  const { data: nextAuthSession } = useSession();
  const [threadId, setThreadId] = useQueryState("threadId");
  const [_agentId] = useQueryState("agentId");
  const [sourceId] = useQueryState("sourceId");
  const [deploymentId] = useQueryState("deploymentId");

  // Get user ID from session
  const userId = nextAuthSession?.user?.id || null;

  // Use the new hook for fetching threads with messages
  const { threads, loading, error, loadHistory } = useUserHistory({
    deploymentId: deploymentId || "",
    accessToken: session?.accessToken,
    limit: 50,
  });

  useEffect(() => {
    if (!userId || !sourceId || !deploymentId || !session?.accessToken) {
      return;
    }
    loadHistory(userId, sourceId);
  }, [userId, sourceId, deploymentId, session?.accessToken, loadHistory]);

  const handleChangeThread = (id: string) => {
    if (threadId === id) return;
    setThreadId(id);
    setOpen(false);
  };

  const handleNewThread = () => {
    // Clear the current threadId to start a new thread
    setThreadId(null);
    setOpen(false);
  };

  return (
    <div
      ref={ref}
      className={cn(
        "fixed top-0 right-0 z-10 h-screen border-l border-gray-200 bg-white shadow-lg transition-all duration-300",
        open ? "w-80 md:w-xl" : "w-0 overflow-hidden border-l-0",
        className,
      )}
    >
      {open && (
        <div className="flex h-full flex-col">
          <div className="flex flex-shrink-0 items-center justify-between border-b border-gray-200 p-4">
            <h2 className="text-lg font-semibold">History</h2>
            <Button
              variant="outline"
              size="sm"
              onClick={handleNewThread}
              className="flex items-center gap-2"
            >
              <Plus className="size-4" />
              New
            </Button>
          </div>

          {loading ? (
            <div className="flex flex-1 items-center justify-center p-4">
              {Array.from({ length: 10 }).map((_, index) => (
                <Skeleton
                  key={`thread-loading-${index}`}
                  className="h-8 w-full"
                />
              ))}
            </div>
          ) : error ? (
            <div className="flex h-full flex-1 items-center justify-center gap-2 p-4">
              <FileClock className="size-6 text-red-500" />
              <div className="text-center">
                <p className="text-sm font-medium text-red-600">
                  Failed to load history
                </p>
                <p className="text-xs text-gray-500">{error}</p>
              </div>
            </div>
          ) : (
            <div className="flex-1 overflow-y-auto">
              {threads.length === 0 && (
                <div className="flex h-full flex-1 items-center justify-center gap-2">
                  <FileClock className="size-6" />
                  <p>No conversation history found</p>
                </div>
              )}
              {threads.map((thread: ThreadWithMessages, index: number) => {
                const isSelected = thread.thread_id === threadId;

                // Get preview from last message
                const getPreview = () => {
                  if (!thread.lastMessage) return "No messages";

                  if (thread.lastMessage.type === "human") {
                    const content =
                      typeof thread.lastMessage.content === "string"
                        ? thread.lastMessage.content
                        : thread.lastMessage.content?.[0]?.text || "";
                    return (
                      content.slice(0, 50) + (content.length > 50 ? "..." : "")
                    );
                  } else if (thread.lastMessage.type === "ai") {
                    return "AI responded";
                  }
                  return "System message";
                };

                return (
                  <div
                    key={thread.thread_id}
                    className={cn(
                      "flex items-center justify-between p-4 transition-all duration-300 hover:cursor-pointer hover:bg-gray-50",
                      isSelected
                        ? "bg-gray-100 hover:cursor-default hover:bg-gray-100"
                        : "",
                    )}
                    onClick={() => handleChangeThread(thread.thread_id)}
                  >
                    <div className="flex items-center gap-2">
                      <div className="size-2 rounded-full bg-gray-200" />
                      <div className="flex flex-col">
                        <p className="line-clamp-1 truncate text-sm font-medium">
                          {thread.title}
                        </p>
                        <p className="line-clamp-1 truncate text-xs text-gray-500">
                          {getPreview()}
                        </p>
                        <p className="text-xs text-gray-400">
                          {formatDate(thread.updated_at)} •{" "}
                          {thread.messages.length} messages
                        </p>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
});

ThreadHistorySidebar.displayName = "ThreadHistorySidebar";
