import { parsePartialJson } from "@langchain/core/output_parsers";
import { useStreamContext } from "@/features/chat/providers/FGAStream";
import { AIMessage, Checkpoint, Message } from "@langchain/langgraph-sdk";
import { getContentString } from "@/features/chat/utils/content-string";
import { BranchSwitcher, CommandBar } from "./shared";
import { MarkdownText } from "@/components/ui/markdown-text";
import { LoadExternalComponent } from "@langchain/langgraph-sdk/react-ui";
import { cn } from "@/lib/utils";
import { ToolCalls, ToolResult } from "./tool-calls";
import { MessageContentComplex } from "@langchain/core/messages";
import { Fragment } from "react/jsx-runtime";
import { useQueryState, parseAsBoolean } from "nuqs";
import { SourceDocuments, type SourceDocument } from "./source-documents";
import { useFeedback } from "@/hooks/use-feedback";
import { getDeployments } from "@/lib/environment/deployments";
import { BotIcon, ChevronDown, BrainCircuit } from "lucide-react";
import React, { useState, useEffect, useRef, useCallback } from "react";
import {
  HitlFormCard,
  normalizeHitlForm,
  legacyHitlToForm,
} from "@okta-one/conversation";
import type { ChatInterruptValue } from "@/features/chat/components/thread/chat-timeline";
import { interruptToHitlApproval } from "./hitl-interrupt";

type StreamContext = ReturnType<typeof useStreamContext>;
type MessageMetadata = ReturnType<StreamContext["getMessagesMetadata"]>;
type ThinkingStep = { node: string; text: string };

function CustomComponent({
  message,
  thread,
  customComponents,
}: {
  message: Message;
  thread: StreamContext;
  customComponents: NonNullable<StreamContext["values"]["ui"]>;
}) {
  if (!customComponents?.length) return null;
  return (
    <Fragment key={message.id}>
      {customComponents.map((customComponent) => (
        <LoadExternalComponent
          key={customComponent.id}
          stream={thread}
          message={customComponent}
          meta={{ ui: customComponent }}
        />
      ))}
    </Fragment>
  );
}

function parseAnthropicStreamedToolCalls(
  content: MessageContentComplex[],
): AIMessage["tool_calls"] {
  const toolCallContents = content.filter((c) => c.type === "tool_use" && c.id);

  return toolCallContents.map((tc) => {
    const toolCall = tc as Record<string, any>;
    let json: Record<string, any> = {};
    if (toolCall?.input) {
      try {
        json = parsePartialJson(toolCall.input) ?? {};
      } catch {
        // Pass
      }
    }
    return {
      name: toolCall.name ?? "",
      id: toolCall.id ?? "",
      args: json,
      type: "tool_call",
    };
  });
}

/** Renders the agent's pending `interrupt()` payload as a HITL form, reusing
 * the same `HitlFormCard` the main chat app already ships (`frontend/`'s
 * `Conversation.tsx`). The resume contract is transport-agnostic — see
 * useThreadActions.ts's `resumeInterrupt` — so this card's `onDecision`/
 * `onSubmitForm` plug straight into the raw LangGraph SDK's `command.resume`. */
function HitlInterruptCard({
  interrupt,
  interruptId,
  content,
  disabled,
  onDecision,
  onSubmitForm,
}: {
  interrupt: NonNullable<ChatInterruptValue>;
  /** Identifies this specific pause — the owning timeline row's own `key`,
   * which is already unique per turn (see chat-timeline.ts). Using this
   * instead of a value derived from the interrupt payload avoids two
   * payload-less-id pauses (e.g. consecutive `clarification` interrupts,
   * which never carry a `tool_call_id`) from colliding on the same
   * `actionId` and leaving the card stuck in its previous submitted state. */
  interruptId: string;
  content: string;
  disabled: boolean;
  onDecision: (decision: string, displayText?: string) => void;
  onSubmitForm: (
    values: Record<string, string>,
    displayText: string,
    actionValue?: string,
  ) => void;
}) {
  const approval = interruptToHitlApproval(interrupt);
  const form = approval.form
    ? normalizeHitlForm(approval.form)
    : legacyHitlToForm(approval, content);
  if (!form) return null;

  return (
    <HitlFormCard
      actionId={interruptId}
      form={form}
      hitlType={approval.type}
      disabled={disabled}
      onDecision={onDecision}
      onSubmitForm={onSubmitForm}
    />
  );
}

interface AssistantMessageProps {
  message: Message | undefined;
  isLoading: boolean;
  handleRegenerate: (
    parentCheckpoint: Checkpoint | null | undefined,
    optimisticValues?: (prev: { messages?: Message[] }) => {
      messages?: Message[] | undefined;
    },
  ) => void;
  thread?: StreamContext;
  meta?: MessageMetadata;
  customComponents?: NonNullable<StreamContext["values"]["ui"]>;
  hideToolCalls?: boolean;
  /** The raw payload the agent passed to `interrupt()`, if this row is
   * paused on one — see backend/agent/agent_core/graph/nodes/human_input.py. */
  interrupt?: ChatInterruptValue;
  /** The owning timeline row's own key — see HitlInterruptCard's
   * `interruptId` doc for why this (not something derived from `interrupt`
   * itself) is the right pause identifier. */
  interruptId?: string;
  isLastMessage?: boolean;
  onHitlDecision?: (decision: string, displayText?: string) => void;
  onHitlFormSubmit?: (
    values: Record<string, string>,
    displayText: string,
    actionValue?: string,
  ) => void;
}

function getCustomComponents(
  thread: StreamContext,
  message: Message | undefined,
) {
  if (!message?.id) return [];
  return (
    thread.values.ui?.filter((ui) => ui.metadata?.message_id === message.id) ??
    []
  );
}

function AssistantMessageWithContext(props: AssistantMessageProps) {
  const thread = useStreamContext();
  const [hideToolCalls] = useQueryState(
    "hideToolCalls",
    parseAsBoolean.withDefault(true), // Default to true to hide tool calls
  );
  const meta = props.message
    ? thread.getMessagesMetadata(props.message)
    : undefined;

  return (
    <AssistantMessageContent
      {...props}
      thread={thread}
      meta={meta}
      customComponents={getCustomComponents(thread, props.message)}
      hideToolCalls={hideToolCalls}
    />
  );
}

export function AssistantMessage(props: AssistantMessageProps) {
  if (!props.thread) {
    return <AssistantMessageWithContext {...props} />;
  }

  return (
    <AssistantMessageContent
      {...props}
      thread={props.thread}
      meta={props.meta}
      customComponents={props.customComponents ?? []}
      hideToolCalls={props.hideToolCalls ?? true}
    />
  );
}

function AssistantMessageContent({
  message,
  isLoading,
  handleRegenerate,
  thread,
  meta,
  customComponents = [],
  hideToolCalls = true,
  interrupt,
  interruptId,
  isLastMessage = false,
  onHitlDecision,
  onHitlFormSubmit,
}: AssistantMessageProps & {
  thread: StreamContext;
  customComponents: NonNullable<StreamContext["values"]["ui"]>;
}) {
  const content = message?.content ?? [];
  const contentString = getContentString(content);
  const { submitFeedback } = useFeedback();
  const runId = (meta as any)?.runId;
  const threadId = (thread as any).threadId;

  // Get deployment information for feedback
  const deployments = getDeployments();
  const defaultDeployment = deployments.find((d) => d.isDefault);

  // Handle feedback submission
  const handleFeedback = async (
    feedback: "positive" | "negative",
    messageId: string,
    runId?: string,
  ) => {
    try {
      await submitFeedback(
        feedback,
        messageId,
        runId,
        threadId,
        defaultDeployment?.id,
      );
    } catch (error) {
      console.error("❌ Failed to submit feedback:", error);
      // You could show a toast notification here for user feedback
    }
  };

  // Citation sources persisted by the agent's postprocess node on the final
  // AI message's response_metadata.sources ({uri, title}[], deduped, capped
  // at 10 — see backend/agent/agent_core/graph/nodes/postprocess.py). This is
  // message-specific: only the current message's own response_metadata is
  // read, so sources never leak onto other turns.
  const rawSources =
    message && typeof message === "object"
      ? (message as any).response_metadata?.sources
      : undefined;
  const sourceDocs: SourceDocument[] = Array.isArray(rawSources)
    ? rawSources
        .filter(
          (s: unknown): s is { uri: string; title?: unknown } =>
            typeof s === "object" &&
            s !== null &&
            typeof (s as { uri?: unknown }).uri === "string",
        )
        .map((s) => ({
          uri: s.uri,
          title: typeof s.title === "string" && s.title ? s.title : s.uri,
        }))
    : [];

  const uniqueSourceDocs = sourceDocs.filter(
    (doc, index, self) => index === self.findIndex((d) => d.uri === doc.uri),
  );

  const parentCheckpoint = meta?.firstSeenState?.parent_checkpoint;
  const anthropicStreamedToolCalls = Array.isArray(content)
    ? parseAnthropicStreamedToolCalls(content)
    : undefined;

  const hasToolCalls =
    message &&
    "tool_calls" in message &&
    message.tool_calls &&
    message.tool_calls.length > 0;
  const toolCallsHaveContents =
    hasToolCalls &&
    message.tool_calls?.some(
      (tc) => tc.args && Object.keys(tc.args).length > 0,
    );
  const hasAnthropicToolCalls = !!anthropicStreamedToolCalls?.length;
  const isToolResult = message?.type === "tool";

  if (isToolResult && hideToolCalls) {
    return null;
  }

  return (
    <div className="group mr-auto flex max-w-[85%] items-start gap-3">
      {isToolResult ? (
        <ToolResult message={message} />
      ) : (
        <>
          <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-violet-500 to-indigo-600 text-white shadow-sm">
            <BotIcon className="h-3.5 w-3.5" />
          </div>
          <div className="flex min-w-0 flex-col gap-2">
            {contentString.length > 0 && (
              <div className="py-0.5">
                <MarkdownText className="chat-message-content">
                  {contentString}
                </MarkdownText>
              </div>
            )}

            {!hideToolCalls && (
              <>
                {(hasToolCalls && toolCallsHaveContents && (
                  <ToolCalls toolCalls={message.tool_calls} />
                )) ||
                  (hasAnthropicToolCalls && (
                    <ToolCalls toolCalls={anthropicStreamedToolCalls} />
                  )) ||
                  (hasToolCalls && (
                    <ToolCalls toolCalls={message.tool_calls} />
                  ))}
              </>
            )}

            {message && (
              <CustomComponent
                message={message}
                thread={thread}
                customComponents={customComponents}
              />
            )}

            {/* Display source documents if available */}
            <SourceDocuments sourceDocs={uniqueSourceDocs} />

            {interrupt &&
              interruptId &&
              isLastMessage &&
              onHitlDecision &&
              onHitlFormSubmit && (
                <HitlInterruptCard
                  interrupt={interrupt}
                  interruptId={interruptId}
                  content={contentString}
                  disabled={isLoading}
                  onDecision={onHitlDecision}
                  onSubmitForm={onHitlFormSubmit}
                />
              )}
            <div
              className={cn(
                "mr-auto flex items-center gap-2 transition-opacity",
                "opacity-0 group-focus-within:opacity-100 group-hover:opacity-100",
              )}
            >
              <BranchSwitcher
                branch={meta?.branch}
                branchOptions={meta?.branchOptions}
                onSelect={(branch) => thread.setBranch(branch)}
                isLoading={isLoading}
              />
              <CommandBar
                content={contentString}
                isLoading={isLoading}
                isAiMessage={true}
                handleRegenerate={() =>
                  handleRegenerate(parentCheckpoint, (prev) => {
                    const values = meta?.firstSeenState?.values;
                    if (!values) return prev;
                    return {
                      ...values,
                      messages: values.messages.slice(0, -1),
                    };
                  })
                }
                messageId={message?.id}
                runId={runId}
                onFeedback={handleFeedback}
              />
            </div>
          </div>
        </>
      )}
    </div>
  );
}

interface ThinkingStepsProps {
  isLoading: boolean;
  isActive: boolean;
  liveSteps?: ThinkingStep[];
  persistedSteps?: ThinkingStep[];
  onPersistSteps?: (steps: ThinkingStep[]) => void;
}

function getLiveThinkingSteps(thread: StreamContext): ThinkingStep[] {
  const thinkingUi = thread.values.ui?.find(
    (ui) => ui.id === "agent-thinking-steps" && ui.name === "thinking",
  );
  return (thinkingUi as any)?.props?.steps ?? [];
}

function ThinkingStepsWithContext(props: ThinkingStepsProps) {
  const thread = useStreamContext();
  return (
    <ThinkingStepsContent
      {...props}
      liveSteps={props.isActive ? getLiveThinkingSteps(thread) : []}
    />
  );
}

export function ThinkingSteps(props: ThinkingStepsProps) {
  if (!props.liveSteps && !props.persistedSteps && !props.onPersistSteps) {
    return <ThinkingStepsWithContext {...props} />;
  }

  return <ThinkingStepsContent {...props} />;
}

function ThinkingStepsContent({
  isLoading,
  isActive,
  liveSteps = [],
  persistedSteps: controlledPersistedSteps,
  onPersistSteps,
}: ThinkingStepsProps) {
  const [expanded, setExpanded] = useState(true);
  const [elapsed, setElapsed] = useState(0);
  const [localPersistedSteps, setLocalPersistedSteps] = useState<
    ThinkingStep[]
  >([]);
  const [finalElapsed, setFinalElapsed] = useState(0);
  const startTimeRef = useRef<number>(Date.now());
  const elapsedRef = useRef(0);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const wasActiveRef = useRef(false);

  const clearTimer = useCallback(() => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
  }, []);

  // Track when this instance was the active one
  useEffect(() => {
    if (isActive && isLoading) {
      wasActiveRef.current = true;
    }
  }, [isActive, isLoading]);

  // Timer: run while this is the active question being answered
  useEffect(() => {
    if (isActive && isLoading) {
      if (!intervalRef.current) {
        startTimeRef.current = Date.now();
        elapsedRef.current = 0;
        setElapsed(0);
        intervalRef.current = setInterval(() => {
          const nextElapsed = Math.floor(
            (Date.now() - startTimeRef.current) / 1000,
          );
          elapsedRef.current = nextElapsed;
          setElapsed(nextElapsed);
        }, 1000);
      }
    } else {
      clearTimer();
      // Freeze the elapsed time when done
      if (wasActiveRef.current && elapsedRef.current > 0) {
        setFinalElapsed(elapsedRef.current);
      }
    }
    return clearTimer;
  }, [clearTimer, isActive, isLoading]);

  // Persist steps when this is the active question
  useEffect(() => {
    if (isActive && liveSteps.length > 0) {
      const nextSteps = [...liveSteps];
      if (onPersistSteps) {
        onPersistSteps(nextSteps);
      } else {
        setLocalPersistedSteps(nextSteps);
      }
    }
  }, [isActive, liveSteps, onPersistSteps]);

  const persistedSteps = controlledPersistedSteps ?? localPersistedSteps;
  const steps = isActive && liveSteps.length > 0 ? liveSteps : persistedSteps;
  const isActivelyThinking = isActive && isLoading;
  const displayElapsed = isActivelyThinking ? elapsed : finalElapsed;

  // Don't render anything if we never captured steps
  if (steps.length === 0 && !isActivelyThinking) return null;

  const formatTime = (secs: number) => {
    if (secs < 60) return `${secs}s`;
    return `${Math.floor(secs / 60)}m ${secs % 60}s`;
  };

  return (
    <div className="mr-auto flex max-w-[85%] items-start gap-3">
      <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-amber-400 to-orange-500 text-white shadow-sm">
        <BrainCircuit className="h-3.5 w-3.5" />
      </div>
      <div className="flex min-w-0 flex-col">
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          className="text-muted-foreground hover:text-foreground flex items-center gap-2 text-sm transition-colors"
        >
          <ChevronDown
            className={cn(
              "h-3.5 w-3.5 transition-transform",
              !expanded && "-rotate-90",
            )}
          />
          <span className="font-medium">
            {isActivelyThinking ? "Thinking" : "Thought"}
          </span>
          <span className="text-xs tabular-nums">
            {isActivelyThinking
              ? `${formatTime(displayElapsed)}...`
              : formatTime(displayElapsed)}
          </span>
          {isActivelyThinking && (
            <span className="flex gap-0.5">
              <span className="h-1 w-1 animate-[pulse_1.5s_ease-in-out_infinite] rounded-full bg-current" />
              <span className="h-1 w-1 animate-[pulse_1.5s_ease-in-out_0.5s_infinite] rounded-full bg-current" />
              <span className="h-1 w-1 animate-[pulse_1.5s_ease-in-out_1s_infinite] rounded-full bg-current" />
            </span>
          )}
        </button>
        {expanded && steps.length > 0 && (
          <div className="border-border/60 mt-1.5 ml-1 flex flex-col gap-1 border-l-2 pl-3">
            {steps.map((step, i) => (
              <div
                key={`${step.node}-${i}`}
                className="text-muted-foreground text-xs leading-snug"
              >
                {step.text}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function AssistantMessageLoading() {
  return (
    <div className="mr-auto flex items-start gap-3">
      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-violet-500 to-indigo-600 text-white shadow-sm">
        <BotIcon className="h-3.5 w-3.5" />
      </div>
      <div className="flex items-center gap-1.5 px-1 py-2">
        <div className="bg-foreground/40 h-1.5 w-1.5 animate-[pulse_1.5s_ease-in-out_infinite] rounded-full"></div>
        <div className="bg-foreground/40 h-1.5 w-1.5 animate-[pulse_1.5s_ease-in-out_0.5s_infinite] rounded-full"></div>
        <div className="bg-foreground/40 h-1.5 w-1.5 animate-[pulse_1.5s_ease-in-out_1s_infinite] rounded-full"></div>
      </div>
    </div>
  );
}
