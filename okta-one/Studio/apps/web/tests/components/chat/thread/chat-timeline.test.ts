import { describe, expect, it } from "vitest";
import type { Message } from "@langchain/langgraph-sdk";
import { DO_NOT_RENDER_ID_PREFIX } from "@/constants";
import { buildChatTimelineItems } from "@/features/chat/components/thread/chat-timeline";

function message(
  type: Message["type"],
  content: Message["content"],
  id?: string,
): Message {
  return { type, content, id } as Message;
}

describe("buildChatTimelineItems", () => {
  it("filters do-not-render message ids without adding blank rows", () => {
    const items = buildChatTimelineItems({
      messages: [
        message("human", "visible", "human-1"),
        message("ai", "hidden", `${DO_NOT_RENDER_ID_PREFIX}ai-1`),
        message("ai", "answer", "ai-2"),
      ],
      hideToolCalls: false,
      isLoading: false,
      interrupt: undefined,
    });

    expect(items.map((item) => item.key)).toEqual(["human:human-1", "ai:ai-2"]);
  });

  it("pairs human messages with thinking metadata and marks only the latest unanswered human active", () => {
    const items = buildChatTimelineItems({
      messages: [
        message("human", "first", "human-1"),
        message("human", "second", "human-2"),
      ],
      hideToolCalls: true,
      isLoading: false,
      interrupt: undefined,
    });

    expect(items).toMatchObject([
      {
        kind: "human",
        key: "human:human-1",
        thinkingKey: "thinking:human-1",
        isThinkingActive: false,
      },
      {
        kind: "human",
        key: "human:human-2",
        thinkingKey: "thinking:human-2",
        isThinkingActive: true,
      },
    ]);
  });

  it("includes assistant and tool rows in message order", () => {
    const items = buildChatTimelineItems({
      messages: [
        message("human", "question", "human-1"),
        message("ai", "answer", "ai-1"),
        message("tool", "result", "tool-1"),
      ],
      hideToolCalls: false,
      isLoading: false,
      interrupt: undefined,
    });

    expect(items.map((item) => item.key)).toEqual([
      "human:human-1",
      "ai:ai-1",
      "tool:tool-1",
    ]);
  });

  it("hides tool rows while still treating tool-only responses as answered", () => {
    const items = buildChatTimelineItems({
      messages: [
        message("human", "question", "human-1"),
        message("tool", "hidden result", "tool-1"),
      ],
      hideToolCalls: true,
      isLoading: false,
      interrupt: undefined,
    });

    expect(items).toHaveLength(1);
    expect(items[0]).toMatchObject({
      kind: "human",
      isThinkingActive: false,
    });
  });

  it("appends interrupt, loading, and error rows after message rows", () => {
    const items = buildChatTimelineItems({
      messages: [message("human", "question", "human-1")],
      hideToolCalls: true,
      isLoading: true,
      interrupt: { type: "clarification", question: "Which one?" },
      errorMessage: "boom",
    });

    expect(items.map((item) => item.kind)).toEqual([
      "human",
      "assistant",
      "loading",
      "error",
    ]);
    expect(items.at(-1)).toMatchObject({ key: "chat-error", message: "boom" });
  });

  it("uses deterministic fallback keys for messages without ids", () => {
    const items = buildChatTimelineItems({
      messages: [message("human", "question"), message("ai", "answer")],
      hideToolCalls: false,
      isLoading: false,
      interrupt: undefined,
    });

    expect(items.map((item) => item.key)).toEqual(["human:human-0", "ai:ai-1"]);
  });
});
