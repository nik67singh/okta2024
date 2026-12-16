import { Message } from "@langchain/langgraph-sdk";
import { DO_NOT_RENDER_ID_PREFIX } from "@/constants";

/** The raw payload the agent passed to `interrupt()` — see
 * backend/agent/agent_core/graph/nodes/human_input.py. Untyped here since the
 * LangGraph SDK types this as `unknown`; the HITL renderer narrows it. */
export type ChatInterruptValue = Record<string, unknown> | undefined;

export type ChatTimelineItem =
  | {
      kind: "human";
      key: string;
      message: Message;
      messageKey: string;
      signature: string;
      thinkingKey: string;
      isThinkingActive: boolean;
    }
  | {
      kind: "assistant";
      key: string;
      message: Message | undefined;
      messageKey: string;
      signature: string;
      isLastMessage: boolean;
      interrupt: ChatInterruptValue;
    }
  | {
      kind: "loading";
      key: string;
      signature: string;
    }
  | {
      kind: "error";
      key: string;
      message: string;
      signature: string;
    };

export interface BuildChatTimelineItemsInput {
  messages: Message[];
  hideToolCalls: boolean;
  isLoading: boolean;
  interrupt: ChatInterruptValue;
  errorMessage?: string;
}

function messageKey(message: Message, index: number): string {
  return message.id || `${message.type}-${index}`;
}

export function safeStringify(value: unknown): string {
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

function contentSignature(content: Message["content"]): string {
  if (typeof content === "string") {
    return content;
  }

  return safeStringify(content);
}

function messageSignature(message: Message): string {
  const toolCallSignature =
    "tool_calls" in message && Array.isArray(message.tool_calls)
      ? safeStringify(message.tool_calls)
      : "";
  return [
    message.id || "",
    message.type,
    contentSignature(message.content),
    toolCallSignature,
  ].join("|");
}

export function buildChatTimelineItems({
  messages,
  hideToolCalls,
  isLoading,
  interrupt,
  errorMessage,
}: BuildChatTimelineItemsInput): ChatTimelineItem[] {
  const renderableMessages = messages.filter(
    (message) => !message.id?.startsWith(DO_NOT_RENDER_ID_PREFIX),
  );
  const latestRenderableMessage =
    renderableMessages[renderableMessages.length - 1];
  const items: ChatTimelineItem[] = [];
  // Tracks whether an AI/tool message has streamed in since the most recent
  // human turn — scoped to the CURRENT turn, not "ever in this thread".
  // A pending interrupt always belongs to the current turn (you cannot send
  // a new human message while paused on one), so this is what decides
  // whether to attach it to a trailing assistant row from an older,
  // already-resolved turn (wrong) vs. synthesize a fresh placeholder.
  let hasAssistantMessageThisTurn = false;
  let lastAssistantItem:
    Extract<ChatTimelineItem, { kind: "assistant" }> | undefined;

  renderableMessages.forEach((message, index) => {
    if (hideToolCalls && message.type === "tool") {
      return;
    }

    const key = messageKey(message, index);
    const signature = messageSignature(message);

    if (message.type === "human") {
      const isThinkingActive = latestRenderableMessage === message;
      hasAssistantMessageThisTurn = false;
      items.push({
        kind: "human",
        key: `human:${key}`,
        message,
        messageKey: key,
        signature,
        thinkingKey: `thinking:${key}`,
        isThinkingActive,
      });
      return;
    }

    hasAssistantMessageThisTurn = true;
    const assistantItem: ChatTimelineItem = {
      kind: "assistant",
      key: `${message.type}:${key}`,
      message,
      messageKey: key,
      signature,
      isLastMessage: latestRenderableMessage === message,
      interrupt: undefined,
    };
    items.push(assistantItem);
    lastAssistantItem = assistantItem;
  });

  if (interrupt) {
    if (hasAssistantMessageThisTurn && lastAssistantItem) {
      // A tool-call-triggered interrupt (ask_user/tool_approval) fired after
      // an assistant turn already streamed in during THIS turn — attach it
      // to that trailing row instead of synthesizing a second one.
      lastAssistantItem.interrupt = interrupt;
      lastAssistantItem.isLastMessage = true;
      lastAssistantItem.signature = `${lastAssistantItem.signature}|interrupt:${safeStringify(interrupt)}`;
    } else {
      // No assistant turn has streamed in yet for the current turn (e.g. a
      // clarification interrupt fired before any assistant content) —
      // synthesize a placeholder row so the form has somewhere to render.
      // Keyed/signed by how many renderable messages precede it, so a new
      // interrupt on a later turn gets a distinct row instead of reusing a
      // prior turn's placeholder/card state.
      items.push({
        kind: "assistant",
        key: `interrupt-msg:${renderableMessages.length}`,
        message: undefined,
        messageKey: "interrupt-msg",
        signature: `interrupt:${renderableMessages.length}:${safeStringify(interrupt)}`,
        isLastMessage: true,
        interrupt,
      });
    }
  }

  if (isLoading) {
    items.push({
      kind: "loading",
      key: "assistant-loading",
      signature: "loading",
    });
  }

  if (errorMessage) {
    items.push({
      kind: "error",
      key: "chat-error",
      message: errorMessage,
      signature: errorMessage,
    });
  }

  return items;
}
