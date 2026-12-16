"use client";

import React, { memo, useCallback, useEffect, useMemo, useState } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import { AlertCircle } from "lucide-react";
import type { Message } from "@langchain/langgraph-sdk";
import { useStickToBottomContext } from "use-stick-to-bottom";
import {
  AssistantMessage,
  AssistantMessageLoading,
  ThinkingSteps,
} from "@/features/chat/components/thread/messages/ai";
import { HumanMessage } from "@/features/chat/components/thread/messages/human";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import {
  buildChatTimelineItems,
  ChatTimelineItem,
  safeStringify,
} from "./chat-timeline";

type StreamLike = any;
type ThinkingStep = { node: string; text: string };

export interface ChatMessageListProps {
  messages: Message[];
  stream: StreamLike;
  isLoading: boolean;
  hideToolCalls: boolean;
  errorMessage?: string;
  handleRegenerate: (
    parentCheckpoint: any,
    optimisticValues?: (prev: { messages?: Message[] }) => {
      messages?: Message[] | undefined;
    },
  ) => void;
  onHitlDecision?: (decision: string, displayText?: string) => void;
  onHitlFormSubmit?: (
    values: Record<string, string>,
    displayText: string,
    actionValue?: string,
  ) => void;
}

function getLiveThinkingSteps(stream: StreamLike): ThinkingStep[] {
  const thinkingUi = stream.values?.ui?.find(
    (ui: any) => ui.id === "agent-thinking-steps" && ui.name === "thinking",
  );
  return (thinkingUi as any)?.props?.steps ?? [];
}

function getCustomComponents(stream: StreamLike, message?: Message) {
  if (!message?.id) {
    return [];
  }
  return (
    stream.values?.ui?.filter(
      (ui: any) => ui.metadata?.message_id === message.id,
    ) ?? []
  );
}

function customComponentsSignature(customComponents: any[]): string {
  return customComponents
    .map(
      (component) =>
        `${component.id}:${component.name}:${component.props ? safeStringify(component.props) : ""}`,
    )
    .join("|");
}

function metadataSignature(meta: any): string {
  if (!meta) {
    return "";
  }
  return [
    meta.branch ?? "",
    Array.isArray(meta.branchOptions) ? meta.branchOptions.join(",") : "",
    meta.runId ?? "",
    safeStringify(meta.firstSeenState?.values?.source_docs ?? []),
  ].join("|");
}

function ChatMessageRow({
  item,
  stream,
  isLoading,
  hideToolCalls,
  handleRegenerate,
  persistedThinkingSteps,
  liveThinkingSteps,
  onPersistThinkingSteps,
  metadataKey: _metadataKey,
  customComponentsKey: _customComponentsKey,
  meta,
  customComponents,
  onHitlDecision,
  onHitlFormSubmit,
}: {
  item: ChatTimelineItem;
  stream: StreamLike;
  isLoading: boolean;
  hideToolCalls: boolean;
  handleRegenerate: ChatMessageListProps["handleRegenerate"];
  persistedThinkingSteps: ThinkingStep[];
  liveThinkingSteps: ThinkingStep[];
  onPersistThinkingSteps: (key: string, steps: ThinkingStep[]) => void;
  metadataKey: string;
  customComponentsKey: string;
  meta: any;
  customComponents: any[];
  onHitlDecision: ChatMessageListProps["onHitlDecision"];
  onHitlFormSubmit: ChatMessageListProps["onHitlFormSubmit"];
}) {
  if (item.kind === "human") {
    return (
      <>
        <HumanMessage
          message={item.message}
          isLoading={isLoading}
          thread={stream}
          meta={meta}
        />
        <ThinkingSteps
          isLoading={isLoading}
          isActive={item.isThinkingActive}
          liveSteps={liveThinkingSteps}
          persistedSteps={persistedThinkingSteps}
          onPersistSteps={(steps) =>
            onPersistThinkingSteps(item.thinkingKey, steps)
          }
        />
      </>
    );
  }

  if (item.kind === "assistant") {
    return (
      <AssistantMessage
        message={item.message}
        isLoading={isLoading}
        handleRegenerate={handleRegenerate}
        thread={stream}
        meta={meta}
        customComponents={customComponents}
        hideToolCalls={hideToolCalls}
        interrupt={item.interrupt}
        interruptId={item.key}
        isLastMessage={item.isLastMessage}
        onHitlDecision={onHitlDecision}
        onHitlFormSubmit={onHitlFormSubmit}
      />
    );
  }

  if (item.kind === "loading") {
    return <AssistantMessageLoading />;
  }

  return (
    <Alert variant="destructive">
      <AlertCircle className="size-4" />
      <AlertTitle>An error occurred:</AlertTitle>
      <AlertDescription>{item.message}</AlertDescription>
    </Alert>
  );
}

const MemoChatMessageRow = memo(ChatMessageRow, (prev, next) => {
  if (prev.item.key !== next.item.key) return false;
  if (prev.item.kind !== next.item.kind) return false;
  if (prev.item.signature !== next.item.signature) return false;
  if (prev.isLoading !== next.isLoading) return false;
  if (prev.hideToolCalls !== next.hideToolCalls) return false;
  if (prev.metadataKey !== next.metadataKey) return false;
  if (prev.customComponentsKey !== next.customComponentsKey) return false;

  if (prev.item.kind === "human" && next.item.kind === "human") {
    if (prev.item.isThinkingActive !== next.item.isThinkingActive) return false;
    if (next.item.isThinkingActive) {
      return false;
    }
  }

  return true;
});

export function ChatMessageList({
  messages,
  stream,
  isLoading,
  hideToolCalls,
  errorMessage,
  handleRegenerate,
  onHitlDecision,
  onHitlFormSubmit,
}: ChatMessageListProps) {
  const stickToBottom = useStickToBottomContext();
  const [persistedThinkingSteps, setPersistedThinkingSteps] = useState<
    Record<string, ThinkingStep[]>
  >({});

  const items = useMemo(
    () =>
      buildChatTimelineItems({
        messages,
        hideToolCalls,
        isLoading,
        interrupt: stream.interrupt?.value,
        errorMessage,
      }),
    [messages, hideToolCalls, isLoading, stream.interrupt, errorMessage],
  );

  const liveThinkingSteps = getLiveThinkingSteps(stream);

  useEffect(() => {
    setPersistedThinkingSteps({});
  }, [stream.threadId]);

  const virtualizer = useVirtualizer({
    count: items.length,
    getScrollElement: () => stickToBottom.scrollRef.current,
    estimateSize: () => 120,
    overscan: 8,
    getItemKey: (index) => items[index]?.key ?? index,
  });

  useEffect(() => {
    virtualizer.measure();
  }, [stream.threadId, virtualizer]);

  const persistThinkingSteps = useCallback(
    (key: string, steps: ThinkingStep[]) => {
      setPersistedThinkingSteps((current) => {
        const existing = current[key];
        if (
          existing?.length === steps.length &&
          existing.every(
            (step, index) =>
              step.node === steps[index]?.node &&
              step.text === steps[index]?.text,
          )
        ) {
          return current;
        }
        return { ...current, [key]: steps };
      });
    },
    [],
  );

  return (
    <div
      data-testid="chat-message-list"
      role="log"
      aria-label="Chat messages"
      aria-live="polite"
      aria-atomic="false"
      aria-relevant="additions text"
      style={{
        height: `${virtualizer.getTotalSize()}px`,
        position: "relative",
        width: "100%",
      }}
    >
      {virtualizer.getVirtualItems().map((virtualItem) => {
        const item = items[virtualItem.index];
        if (!item) {
          return null;
        }

        const message =
          item.kind === "human" || item.kind === "assistant"
            ? item.message
            : undefined;
        const meta = message ? stream.getMessagesMetadata(message) : undefined;
        const customComponents = getCustomComponents(stream, message);

        return (
          <div
            key={virtualItem.key}
            data-index={virtualItem.index}
            data-testid="chat-message-virtual-row"
            ref={virtualizer.measureElement}
            className="absolute top-0 left-0 w-full pb-4"
            style={{
              transform: `translateY(${virtualItem.start}px)`,
            }}
          >
            <MemoChatMessageRow
              item={item}
              stream={stream}
              isLoading={isLoading}
              hideToolCalls={hideToolCalls}
              handleRegenerate={handleRegenerate}
              persistedThinkingSteps={
                item.kind === "human"
                  ? (persistedThinkingSteps[item.thinkingKey] ?? [])
                  : []
              }
              liveThinkingSteps={
                item.kind === "human" && item.isThinkingActive
                  ? liveThinkingSteps
                  : []
              }
              onPersistThinkingSteps={persistThinkingSteps}
              metadataKey={metadataSignature(meta)}
              customComponentsKey={customComponentsSignature(customComponents)}
              meta={meta}
              customComponents={customComponents}
              onHitlDecision={onHitlDecision}
              onHitlFormSubmit={onHitlFormSubmit}
            />
          </div>
        );
      })}
    </div>
  );
}
