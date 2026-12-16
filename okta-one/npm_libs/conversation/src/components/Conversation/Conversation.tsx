"use client";

import { FC, ReactNode, memo, useEffect, useRef } from "react";
import { Box } from "@okta/odyssey-react-mui";
import { styles } from "./Conversation.styles";
import { Prompt } from "./components/Prompt";
import { Response } from "./components/Response";
import { Thinking } from "./components/Thinking";
import { ThinkingSteps } from "./components/ThinkingSteps";
import { HitlFormCard } from "./components/HitlFormCard";
import { RoutedSkillTag } from "./components/RoutedSkillTag";
import { Notification } from "../Notification";
import { Stream } from "../Stream";
import { FeedbackWidget, type FeedbackAgentOption } from "../FeedbackWidget";
import { Sources } from "../Sources";
import { legacyHitlToForm, normalizeHitlForm } from "../../lib/hitlForm";
import { DEFAULT_THINKING_FALLBACK_TEXT } from "./constants";
import {
  isInputForm,
  isReviewForm,
} from "./components/HitlFormCard/HitlFormCard.utils";
import type { HitlForm, Message, Role, Thread } from "../../types";

const COMPONENT_MAP: { [key in Role]: FC<{ children: ReactNode }> } = {
  human: Prompt,
  ai: Response,
  error: ({ children }) => <Notification type="error">{children}</Notification>,
};

export const MessageItem = memo<Pick<Message, "role" | "content">>(
  ({ role, content }) => {
    const Component = COMPONENT_MAP[role];
    return <Component>{content}</Component>;
  },
);

MessageItem.displayName = "MessageItem";

const findNearestScrollContainer = (
  element: HTMLElement | null,
): HTMLElement | null => {
  let current = element?.parentElement ?? null;

  while (current) {
    const { overflowY, overflow } = window.getComputedStyle(current);
    const canScroll =
      overflowY === "auto" ||
      overflowY === "scroll" ||
      overflow === "auto" ||
      overflow === "scroll";

    if (canScroll && current.scrollHeight > current.clientHeight) {
      return current;
    }

    current = current.parentElement;
  }

  return null;
};

const findPrecedingHumanContent = (
  messages: Message[],
  index: number,
): string | undefined => {
  for (let i = index - 1; i >= 0; i -= 1) {
    if (messages[i].role === "human") return messages[i].content;
  }
  return undefined;
};

const MessageList = memo<{
  messages: Message[];
  threadId: string;
  animatingId?: string;
  isStreaming?: boolean;
  showRoutedSkill?: boolean;
  negativeFeedbackReasons?: string[];
  misroutedFeedbackReason?: string;
  feedbackAgentOptions?: FeedbackAgentOption[];
  feedbackAgentPickerLabel?: string;
  feedbackDisclaimer?: ReactNode;
  sourceDisplay?: "popover" | "inline";
  defaultThinkingOpen?: boolean;
  onHitlDecision?: (decision: string, displayText?: string) => void;
  onHitlFormSubmit?: (
    values: Record<string, string>,
    displayText: string,
    actionValue?: string,
  ) => void;
  onFeedbackSubmit: Conversation.OnFeedbackSubmit;
}>(
  ({
    messages,
    threadId,
    animatingId,
    isStreaming,
    showRoutedSkill,
    negativeFeedbackReasons,
    misroutedFeedbackReason,
    feedbackAgentOptions,
    feedbackAgentPickerLabel,
    feedbackDisclaimer,
    sourceDisplay,
    defaultThinkingOpen,
    onHitlDecision,
    onHitlFormSubmit,
    onFeedbackSubmit,
  }) => (
    <>
      {messages.map((message, index) => {
        const {
          role,
          content,
          id,
          thinking_steps,
          source_list,
          hitl,
          feedback,
          routed_skill,
          routed_skills,
        } = message;
        if (role === "ai" && hitl) {
          const isLive = index === messages.length - 1;
          const hasBackendForm = Boolean(hitl.form);
          const form = hasBackendForm
            ? normalizeHitlForm(hitl.form as HitlForm)
            : legacyHitlToForm(hitl, content);
          const promptText = content.trim();
          if (!form) {
            return (
              <Box key={id}>
                <Response animate={id === animatingId}>{content}</Response>
              </Box>
            );
          }
          if (!isLive) {
            const overviewText =
              promptText || hitl.summary || form.description || "";
            if (!overviewText) return null;
            return (
              <Box key={id}>
                <ThinkingSteps
                  steps={thinking_steps ?? []}
                  fallbackText={
                    hitl.summary ||
                    form.description ||
                    DEFAULT_THINKING_FALLBACK_TEXT
                  }
                />
                <Response animate={id === animatingId}>{overviewText}</Response>
              </Box>
            );
          }
          return (
            <Box key={id}>
              <ThinkingSteps
                steps={thinking_steps ?? []}
                fallbackText={
                  hitl.summary ||
                  form.description ||
                  DEFAULT_THINKING_FALLBACK_TEXT
                }
              />
              {/* If HITL has inputform and review form it should not show the prompt message */}
              {!isInputForm(hitl) && !isReviewForm(hitl) && (
                <>
                  {promptText && (
                    <Response animate={id === animatingId}>
                      {promptText}
                    </Response>
                  )}
                </>
              )}
              <HitlFormCard
                actionId={`${id}-action-popup`}
                form={form}
                hitlType={hitl.type}
                disabled={!isLive || isStreaming}
                onDecision={(decision, displayText) =>
                  onHitlDecision?.(decision, displayText)
                }
                onSubmitForm={(values, displayText, actionValue) =>
                  onHitlFormSubmit?.(values, displayText, actionValue)
                }
              />
            </Box>
          );
        }
        if (role === "ai") {
          return (
            <Box key={id} sx={styles.aiTurn}>
              <ThinkingSteps
                steps={thinking_steps ?? []}
                fallbackText={DEFAULT_THINKING_FALLBACK_TEXT}
                defaultOpen={defaultThinkingOpen}
              />
              <Response animate={id === animatingId}>{content}</Response>
              {source_list && (
                <Sources sources={source_list} display={sourceDisplay} />
              )}
              {showRoutedSkill &&
                ((routed_skills?.length ?? 0) > 0 || routed_skill) && (
                  <Box sx={styles.routedSkillTag}>
                    <RoutedSkillTag
                      skillNames={
                        routed_skills?.length
                          ? routed_skills
                          : routed_skill
                            ? [routed_skill]
                            : []
                      }
                    />
                  </Box>
                )}
              <FeedbackWidget
                initialFeedback={feedback ?? null}
                copyContent={content}
                negativeReasons={negativeFeedbackReasons}
                misroutedReason={misroutedFeedbackReason}
                agentOptions={feedbackAgentOptions}
                actualAgent={feedbackAgentOptions?.find(
                  (option) =>
                    option.name === (routed_skills?.[0] ?? routed_skill),
                )}
                agentPickerLabel={feedbackAgentPickerLabel}
                disclaimer={feedbackDisclaimer}
                onSubmit={(payload) =>
                  onFeedbackSubmit(
                    threadId,
                    id,
                    findPrecedingHumanContent(messages, index) ?? "",
                    content,
                    payload,
                  )
                }
              />
            </Box>
          );
        }
        return <MessageItem key={id} role={role} content={content} />;
      })}
    </>
  ),
);

MessageList.displayName = "MessageList";

namespace Conversation {
  export type OnFeedbackSubmit = (
    threadId: string,
    messageId: string,
    question: string,
    answer: string,
    payload: {
      helpful: boolean;
      reasons?: string[];
      text?: string;
      correctAgentId?: string;
    },
  ) => Promise<void>;

  export interface Props {
    thread: Thread;
    isThinking?: boolean;
    thinkingLabel?: string;
    streamingProps?: Stream.Props;
    animatingId?: string;
    isStreaming?: boolean;
    /** Show which skills produced each AI response, from
     * `Message.routed_skills` (falling back to `routed_skill`). Off by default — opt in for multi-skill/agent
     * routing UIs (e.g. Studio's Test tab); okta-one's single-agent chat has
     * no use for it. */
    showRoutedSkill?: boolean;
    /** Options shown in the thumbs-down "What felt off?" panel. Defaults to
     * `FeedbackWidget`'s own reason set when omitted — pass this to supply
     * an app-specific taxonomy (e.g. Studio's expert-agent reasons). */
    negativeFeedbackReasons?: string[];
    /** Which of `negativeFeedbackReasons` reveals the expert-agent picker —
     * see `FeedbackWidget.Props.misroutedReason`. */
    misroutedFeedbackReason?: string;
    /** Expert agents to choose from when `misroutedFeedbackReason` is
     * selected — see `FeedbackWidget.Props.agentOptions`. */
    feedbackAgentOptions?: FeedbackAgentOption[];
    /** Label for the expert-agent picker field. */
    feedbackAgentPickerLabel?: string;
    /** Disclaimer shown below the reasons list, above the comment box —
     * see `FeedbackWidget.Props.disclaimer`. */
    feedbackDisclaimer?: ReactNode;
    sourceDisplay?: "popover" | "inline";
    defaultThinkingOpen?: boolean;
    onHitlDecision?: (decision: string, displayText?: string) => void;
    onHitlFormSubmit?: (
      values: Record<string, string>,
      displayText: string,
      actionValue?: string,
    ) => void;
    onFeedbackSubmit: OnFeedbackSubmit;
  }
}

export const Conversation: FC<Conversation.Props> = ({
  thread,
  isThinking,
  thinkingLabel,
  streamingProps,
  animatingId,
  isStreaming,
  showRoutedSkill,
  negativeFeedbackReasons,
  misroutedFeedbackReason,
  feedbackAgentOptions,
  feedbackAgentPickerLabel,
  feedbackDisclaimer,
  sourceDisplay,
  defaultThinkingOpen,
  onHitlDecision,
  onHitlFormSubmit,
  onFeedbackSubmit,
}) => {
  const { id: threadId, messages } = thread;
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const scrollContainer = findNearestScrollContainer(bottomRef.current);

    if (!scrollContainer) return;

    scrollContainer.scrollTo({
      top: scrollContainer.scrollHeight,
      behavior: "smooth",
    });
  }, [messages.length, isThinking]);

  return (
    <Box sx={styles.root}>
      <MessageList
        messages={messages}
        threadId={threadId}
        animatingId={animatingId}
        isStreaming={isStreaming}
        showRoutedSkill={showRoutedSkill}
        negativeFeedbackReasons={negativeFeedbackReasons}
        misroutedFeedbackReason={misroutedFeedbackReason}
        feedbackAgentOptions={feedbackAgentOptions}
        feedbackAgentPickerLabel={feedbackAgentPickerLabel}
        feedbackDisclaimer={feedbackDisclaimer}
        sourceDisplay={sourceDisplay}
        defaultThinkingOpen={defaultThinkingOpen}
        onHitlDecision={onHitlDecision}
        onHitlFormSubmit={onHitlFormSubmit}
        onFeedbackSubmit={onFeedbackSubmit}
      />
      {streamingProps &&
        (streamingProps.isStreaming || streamingProps.isDone) && (
          <Stream {...streamingProps} />
        )}
      {isThinking && <Thinking label={thinkingLabel} />}
      <div ref={bottomRef} />
    </Box>
  );
};
