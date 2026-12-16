"use client";

import { useMemo } from "react";
import { StickToBottom } from "use-stick-to-bottom";
import type { Message } from "@langchain/langgraph-sdk";
import { AuthProvider } from "@/providers/Auth";
import { ChatMessageList } from "@/features/chat/components/thread/ChatMessageList";
import { StickyToBottomContent } from "@/features/chat/components/thread/StickyToBottomContent";
import chatMock from "../../../../tests/fixtures/chat/e2e/chat-mock.json";

type ChatFixtureMessage = {
  id: string;
  type: "human" | "ai" | "tool";
  content: string;
};

const TARGET_MESSAGE_COUNT = 1000;

function variedContent(message: ChatFixtureMessage, index: number): string {
  if (index % 10 === 0) {
    return Array.from(
      { length: 8 },
      (_, paragraphIndex) =>
        `${message.content}\n\nVirtualization paragraph ${index}.${paragraphIndex}: this intentionally creates a taller markdown-like chat row for browser measurement.`,
    ).join("\n\n");
  }

  if (index % 3 === 0) {
    return `${message.content}\n\nAdditional medium-length context for row ${index}.`;
  }

  return message.content;
}

function buildMessages(): Message[] {
  const fixture = chatMock as ChatFixtureMessage[];

  return Array.from({ length: TARGET_MESSAGE_COUNT }, (_, index) => {
    const source = fixture[index % fixture.length];
    return {
      id: `${source.id}-${index}`,
      type: source.type,
      content: variedContent(source, index),
    } as Message;
  });
}

function createMockStream(messages: Message[]) {
  return {
    threadId: "e2e-chat-virtualization-thread",
    interrupt: undefined,
    values: { ui: [] },
    getMessagesMetadata: () => ({
      branch: undefined,
      branchOptions: undefined,
      runId: undefined,
      firstSeenState: {
        parent_checkpoint: undefined,
        values: { messages },
      },
    }),
    setBranch: () => {},
  };
}

export default function ChatVirtualizationHarnessPage() {
  const messages = useMemo(() => buildMessages(), []);
  const stream = useMemo(() => createMockStream(messages), [messages]);

  return (
    <AuthProvider>
      <main className="h-screen bg-white p-6">
        <h1 className="mb-4 text-xl font-semibold">
          Chat Virtualization Harness
        </h1>
        <div
          className="h-[720px] overflow-hidden rounded-lg border"
          data-testid="chat-virtualization-harness"
          data-message-count={messages.length}
        >
          <StickToBottom className="h-full overflow-hidden">
            <StickyToBottomContent
              className="h-full overflow-y-auto px-4 py-6"
              contentClassName="mx-auto flex w-full max-w-3xl flex-col gap-4"
              content={
                <ChatMessageList
                  messages={messages}
                  stream={stream}
                  isLoading={false}
                  hideToolCalls={true}
                  handleRegenerate={() => {}}
                />
              }
            />
          </StickToBottom>
        </div>
      </main>
    </AuthProvider>
  );
}
