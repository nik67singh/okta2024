import { buildChatTimelineItems, safeStringify } from "./chat-timeline";
import type { Message } from "@langchain/langgraph-sdk";

const humanMessage: Message = {
  id: "human-1",
  type: "human",
  content: "What's our travel policy?",
};
const aiMessage: Message = {
  id: "ai-1",
  type: "ai",
  content: "Let me check on that.",
};
const secondHumanMessage: Message = {
  id: "human-2",
  type: "human",
  content: "And what about expense reports?",
};

describe("buildChatTimelineItems — interrupt handling", () => {
  it("attaches a pending interrupt to a synthesized placeholder when no AI/tool message has streamed yet", () => {
    const interrupt = {
      type: "clarification",
      question: "Which policy are you asking about?",
    };

    const items = buildChatTimelineItems({
      messages: [humanMessage],
      hideToolCalls: true,
      isLoading: false,
      interrupt,
    });

    const assistantItems = items.filter((item) => item.kind === "assistant");
    expect(assistantItems).toHaveLength(1);
    expect(assistantItems[0]).toMatchObject({
      message: undefined,
      interrupt,
      isLastMessage: true,
    });
  });

  it("attaches a pending interrupt to the trailing assistant row instead of synthesizing a second one when an AI message already streamed in", () => {
    const interrupt = {
      type: "ask_user",
      question: "Which environment?",
      tool_call_id: "call-1",
    };

    const items = buildChatTimelineItems({
      messages: [humanMessage, aiMessage],
      hideToolCalls: true,
      isLoading: false,
      interrupt,
    });

    const assistantItems = items.filter((item) => item.kind === "assistant");
    expect(assistantItems).toHaveLength(1);
    expect(assistantItems[0]).toMatchObject({
      message: aiMessage,
      interrupt,
      isLastMessage: true,
    });
  });

  it("synthesizes a fresh placeholder for a new turn's interrupt instead of attaching it to an older, already-resolved turn's AI message", () => {
    // Turn 1 already completed with a real AI response. Turn 2 starts with a
    // new human message, and a clarification interrupt fires before any new
    // assistant content streams in. The interrupt must NOT attach to turn
    // 1's old `aiMessage` — that row belongs to a resolved turn and would
    // render with `isLastMessage: false` (or stale content), hanging the
    // card from the user's point of view.
    const interrupt = {
      type: "clarification",
      question: "Which expense policy — travel or general?",
    };

    const items = buildChatTimelineItems({
      messages: [humanMessage, aiMessage, secondHumanMessage],
      hideToolCalls: true,
      isLoading: false,
      interrupt,
    });

    const assistantItems = items.filter((item) => item.kind === "assistant");
    expect(assistantItems).toHaveLength(2);
    // Turn 1's AI message is untouched.
    expect(assistantItems[0]).toMatchObject({
      message: aiMessage,
      interrupt: undefined,
    });
    // A fresh placeholder hosts turn 2's interrupt.
    expect(assistantItems[1]).toMatchObject({
      message: undefined,
      interrupt,
      isLastMessage: true,
    });
  });

  it("gives interrupts on different turns distinct keys, so a new pause never reuses a prior turn's HitlFormCard instance/state", () => {
    const firstTurnItems = buildChatTimelineItems({
      messages: [humanMessage],
      hideToolCalls: true,
      isLoading: false,
      interrupt: { type: "clarification", question: "Which policy?" },
    });
    const secondTurnItems = buildChatTimelineItems({
      messages: [humanMessage, aiMessage, secondHumanMessage],
      hideToolCalls: true,
      isLoading: false,
      interrupt: { type: "clarification", question: "Which policy?" },
    });

    const firstKey = firstTurnItems.find(
      (item) => item.kind === "assistant" && item.interrupt,
    )?.key;
    const secondKey = secondTurnItems.find(
      (item) => item.kind === "assistant" && item.interrupt,
    )?.key;

    expect(firstKey).toBeDefined();
    expect(secondKey).toBeDefined();
    expect(firstKey).not.toBe(secondKey);
  });

  it("does not attach an interrupt payload when there is none pending", () => {
    const items = buildChatTimelineItems({
      messages: [humanMessage, aiMessage],
      hideToolCalls: true,
      isLoading: false,
      interrupt: undefined,
    });

    const assistantItems = items.filter((item) => item.kind === "assistant");
    expect(assistantItems).toHaveLength(1);
    expect(assistantItems[0].interrupt).toBeUndefined();
  });

  it("changes the assistant row's signature when the interrupt value changes, so a memoized row re-renders", () => {
    const build = (question: string) =>
      buildChatTimelineItems({
        messages: [humanMessage, aiMessage],
        hideToolCalls: true,
        isLoading: false,
        interrupt: { type: "ask_user", question },
      });

    const first = build("Which environment?");
    const second = build("Which environment, dev or prod?");

    const firstSignature = first.find(
      (item) => item.kind === "assistant",
    )?.signature;
    const secondSignature = second.find(
      (item) => item.kind === "assistant",
    )?.signature;

    expect(firstSignature).toBeDefined();
    expect(secondSignature).toBeDefined();
    expect(firstSignature).not.toBe(secondSignature);
  });

  it("marks the pending-interrupt row's signature identically for identical interrupt payloads, so an unrelated prop change does not force a re-render", () => {
    const interrupt = { type: "ask_user", question: "Which environment?" };

    const first = buildChatTimelineItems({
      messages: [humanMessage, aiMessage],
      hideToolCalls: true,
      isLoading: false,
      interrupt,
    });
    const second = buildChatTimelineItems({
      messages: [humanMessage, aiMessage],
      hideToolCalls: true,
      isLoading: true,
      interrupt,
    });

    const firstSignature = first.find(
      (item) => item.kind === "assistant",
    )?.signature;
    const secondSignature = second.find(
      (item) => item.kind === "assistant",
    )?.signature;

    expect(firstSignature).toBe(secondSignature);
  });
});

describe("safeStringify", () => {
  it("stringifies plain values", () => {
    expect(safeStringify({ a: 1 })).toBe('{"a":1}');
  });

  it("falls back to String() for values JSON.stringify cannot handle", () => {
    const circular: Record<string, unknown> = {};
    circular.self = circular;
    expect(safeStringify(circular)).toBe(String(circular));
  });
});
