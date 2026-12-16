import React from "react";
import { render, screen } from "@testing-library/react";
import type { Message } from "@langchain/langgraph-sdk";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ChatMessageList } from "@/features/chat/components/thread/ChatMessageList";

const mocks = vi.hoisted(() => {
  return {
    virtualIndexes: [] as number[],
    latestVirtualizerOptions: undefined as any,
    measureElement: vi.fn(),
    measure: vi.fn(),
    scrollElement: {} as HTMLElement,
    assistantRenders: new Map<string, number>(),
    humanRenders: new Map<string, number>(),
    thinkingRenders: 0,
  };
});

vi.mock("@tanstack/react-virtual", () => ({
  useVirtualizer: vi.fn((options) => {
    mocks.latestVirtualizerOptions = options;
    return {
      getTotalSize: () => options.count * 120,
      getVirtualItems: () =>
        mocks.virtualIndexes
          .filter((index) => index < options.count)
          .map((index) => ({
            index,
            key: options.getItemKey(index),
            start: index * 120,
            size: 120,
          })),
      measureElement: mocks.measureElement,
      measure: mocks.measure,
    };
  }),
}));

vi.mock("use-stick-to-bottom", () => ({
  useStickToBottomContext: () => ({
    scrollRef: { current: mocks.scrollElement },
  }),
}));

vi.mock("@/features/chat/components/thread/messages/ai", () => ({
  AssistantMessage: vi.fn(({ message }) => {
    const id = message?.id ?? "interrupt";
    mocks.assistantRenders.set(id, (mocks.assistantRenders.get(id) ?? 0) + 1);
    return (
      <div data-testid={`assistant-${id}`}>
        {message?.content ?? "interrupt"}
      </div>
    );
  }),
  AssistantMessageLoading: vi.fn(() => <div data-testid="assistant-loading" />),
  ThinkingSteps: vi.fn(({ isActive }) => {
    mocks.thinkingRenders += 1;
    return <div data-testid="thinking">{isActive ? "active" : "inactive"}</div>;
  }),
}));

vi.mock("@/features/chat/components/thread/messages/human", () => ({
  HumanMessage: vi.fn(({ message }) => {
    mocks.humanRenders.set(
      message.id,
      (mocks.humanRenders.get(message.id) ?? 0) + 1,
    );
    return <div data-testid={`human-${message.id}`}>{message.content}</div>;
  }),
}));

function aiMessage(id: string, content = id): Message {
  return { id, type: "ai", content } as Message;
}

function humanMessage(id: string, content = id): Message {
  return { id, type: "human", content } as Message;
}

function variedMessageContent(index: number): string {
  if (index % 10 === 0) {
    return Array.from(
      { length: 24 },
      (_, paragraphIndex) =>
        `Long streamed answer ${index}.${paragraphIndex}: this row has enough text to represent markdown-heavy assistant responses and exercise variable-height virtualization.`,
    ).join("\n\n");
  }

  if (index % 3 === 0) {
    return `Medium answer ${index}: includes a few sentences so virtualized rows do not all share the same measured height. It should still be compact enough for fast tests.`;
  }

  return `Short ${index}`;
}

function stream(overrides: Record<string, any> = {}) {
  return {
    threadId: "thread-1",
    interrupt: undefined,
    values: { ui: [] },
    getMessagesMetadata: vi.fn(() => ({
      branch: undefined,
      branchOptions: undefined,
      runId: undefined,
      firstSeenState: { values: {} },
    })),
    ...overrides,
  };
}

function renderList(
  messages: Message[],
  overrides: Partial<React.ComponentProps<typeof ChatMessageList>> = {},
) {
  return render(
    <ChatMessageList
      messages={messages}
      stream={stream()}
      isLoading={false}
      hideToolCalls={true}
      handleRegenerate={vi.fn()}
      {...overrides}
    />,
  );
}

describe("ChatMessageList", () => {
  beforeEach(() => {
    mocks.virtualIndexes = [0, 1, 2, 3, 4];
    mocks.latestVirtualizerOptions = undefined;
    mocks.measureElement.mockClear();
    mocks.measure.mockClear();
    mocks.assistantRenders.clear();
    mocks.humanRenders.clear();
    mocks.thinkingRenders = 0;
  });

  it("renders only the virtualized visible range for long chats", () => {
    const messages = Array.from({ length: 1000 }, (_, index) =>
      aiMessage(`ai-${index}`, variedMessageContent(index)),
    );

    renderList(messages);

    expect(screen.getAllByTestId("chat-message-virtual-row")).toHaveLength(5);
    expect(mocks.assistantRenders.size).toBe(5);
    expect(screen.queryByTestId("assistant-ai-999")).not.toBeInTheDocument();
  });

  it("exposes the message stream as a polite live log", () => {
    renderList([aiMessage("ai-1", "hello")]);

    const log = screen.getByRole("log", { name: "Chat messages" });
    expect(log).toHaveAttribute("aria-live", "polite");
    expect(log).toHaveAttribute("aria-atomic", "false");
    expect(log).toHaveAttribute("aria-relevant", "additions text");
  });

  it("preserves interrupt, loading, and error rows in the virtualized list", () => {
    mocks.virtualIndexes = [0, 1, 2, 3];

    renderList([humanMessage("human-1", "question")], {
      stream: stream({ interrupt: { value: "interrupt" } }),
      isLoading: true,
      errorMessage: "boom",
    });

    expect(screen.getByTestId("human-human-1")).toBeInTheDocument();
    expect(screen.getByTestId("assistant-interrupt")).toBeInTheDocument();
    expect(screen.getByTestId("assistant-loading")).toBeInTheDocument();
    expect(screen.getByText("boom")).toBeInTheDocument();
  });

  it("does not re-render historical rows when only the latest assistant token changes", () => {
    mocks.virtualIndexes = Array.from({ length: 51 }, (_, index) => index);
    const history = Array.from({ length: 50 }, (_, index) =>
      aiMessage(`ai-${index}`, `old ${index}`),
    );
    const { rerender } = renderList([
      ...history,
      aiMessage("ai-live", "hello"),
    ]);

    expect(mocks.assistantRenders.get("ai-0")).toBe(1);
    expect(mocks.assistantRenders.get("ai-live")).toBe(1);

    rerender(
      <ChatMessageList
        messages={[...history, aiMessage("ai-live", "hello world")]}
        stream={stream()}
        isLoading={false}
        hideToolCalls={true}
        handleRegenerate={vi.fn()}
      />,
    );

    expect(mocks.assistantRenders.get("ai-0")).toBe(1);
    expect(mocks.assistantRenders.get("ai-25")).toBe(1);
    expect(mocks.assistantRenders.get("ai-live")).toBe(2);
  });

  it("uses the StickToBottom scroll element and invokes dynamic measurement", () => {
    renderList([aiMessage("ai-1")]);

    expect(mocks.latestVirtualizerOptions.getScrollElement()).toBe(
      mocks.scrollElement,
    );
    expect(mocks.measureElement).toHaveBeenCalled();
    expect(mocks.measure).toHaveBeenCalled();
  });
});
