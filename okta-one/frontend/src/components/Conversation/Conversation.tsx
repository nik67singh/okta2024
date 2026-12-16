'use client';

import { FC, ReactNode, memo, useEffect, useRef } from 'react';
import { Box } from '@okta/odyssey-react-mui';
import { styles } from './Conversation.styles';
import { Prompt } from './components/Prompt';
import { Response } from './components/Response';
import { Thinking } from './components/Thinking';
import { ThinkingSteps } from './components/ThinkingSteps';
import { HitlFormCard } from './components/HitlFormCard';
import { Notification } from '../Notification';
import { Stream } from '../Stream';
import { FeedbackWidget } from '../FeedbackWidget';
import { Sources } from '../Sources';
import { DexLogo } from '../DexLogo';
import { Spacing4 } from '@okta/odyssey-design-tokens';
import { legacyHitlToForm, normalizeHitlForm } from '@/lib/hitlForm';
import { DEFAULT_THINKING_FALLBACK_TEXT } from './constants';
import {
  isInputForm,
  isReviewForm,
} from './components/HitlFormCard/HitlFormCard.utils';

const COMPONENT_MAP: { [key in Role]: FC<{ children: ReactNode }> } = {
  human: Prompt,
  ai: Response,
  error: ({ children }) => <Notification type="error">{children}</Notification>,
};

export const MessageItem = memo<Pick<Message, 'role' | 'content'>>(
  ({ role, content }) => {
    const Component = COMPONENT_MAP[role];
    return <Component>{content}</Component>;
  }
);

MessageItem.displayName = 'MessageItem';

const findNearestScrollContainer = (
  element: HTMLElement | null
): HTMLElement | null => {
  let current = element?.parentElement ?? null;

  while (current) {
    const { overflowY, overflow } = window.getComputedStyle(current);
    const canScroll =
      overflowY === 'auto' ||
      overflowY === 'scroll' ||
      overflow === 'auto' ||
      overflow === 'scroll';

    if (canScroll && current.scrollHeight > current.clientHeight) {
      return current;
    }

    current = current.parentElement;
  }

  return null;
};

const findPrecedingHumanContent = (
  messages: Message[],
  index: number
): string | undefined => {
  for (let i = index - 1; i >= 0; i -= 1) {
    if (messages[i].role === 'human') return messages[i].content;
  }
  return undefined;
};

const MessageList = memo<{
  messages: Message[];
  threadId: string;
  animatingId?: string;
  isStreaming?: boolean;
  onHitlDecision?: (decision: string, displayText?: string) => void;
  onHitlFormSubmit?: (
    values: Record<string, string>,
    displayText: string,
    actionValue?: string
  ) => void;
  onFeedbackSubmit: Conversation.OnFeedbackSubmit;
}>(
  ({
    messages,
    threadId,
    animatingId,
    isStreaming,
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
          hitl_kind,
        } = message;
        if (role === 'ai' && hitl) {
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
              promptText || hitl.summary || form.description || '';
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
        if (role === 'ai') {
          const isLastMessage = index === messages.length - 1;
          // A resolved HITL control prompt (approval ask / ask_user question /
          // clarifying question) is persisted as a plain AI message so the model
          // remembers it on later turns. It is not an answer, so it gets no
          // feedback or copy controls — rating "I need your approval:" is
          // meaningless and pollutes feedback data.
          if (hitl_kind) {
            return (
              <Box key={id}>
                <ThinkingSteps
                  steps={thinking_steps ?? []}
                  fallbackText={DEFAULT_THINKING_FALLBACK_TEXT}
                />
                <Response animate={id === animatingId}>{content}</Response>
              </Box>
            );
          }
          return (
            <Box key={id}>
              <ThinkingSteps
                steps={thinking_steps ?? []}
                fallbackText={DEFAULT_THINKING_FALLBACK_TEXT}
              />
              <Response animate={id === animatingId}>{content}</Response>
              {source_list && <Sources sources={source_list} />}
              <FeedbackWidget
                initialFeedback={feedback ?? null}
                copyContent={content}
                onSubmit={(payload) =>
                  onFeedbackSubmit(
                    threadId,
                    id,
                    findPrecedingHumanContent(messages, index) ?? '',
                    content,
                    payload
                  )
                }
              />
              {isLastMessage && (
                <Box sx={{ my: Spacing4 }}>
                  <DexLogo size={33} isAnimated={false} />
                </Box>
              )}
            </Box>
          );
        }
        return <MessageItem key={id} role={role} content={content} />;
      })}
    </>
  )
);

MessageList.displayName = 'MessageList';

export namespace Conversation {
  export type OnFeedbackSubmit = (
    threadId: string,
    messageId: string,
    question: string,
    answer: string,
    payload: { helpful: boolean; reasons?: string[]; text?: string }
  ) => Promise<void>;

  export interface Props {
    thread: Thread;
    isThinking?: boolean;
    thinkingLabel?: string;
    streamingProps?: Stream.Props;
    animatingId?: string;
    isStreaming?: boolean;
    onHitlDecision?: (decision: string, displayText?: string) => void;
    onHitlFormSubmit?: (
      values: Record<string, string>,
      displayText: string,
      actionValue?: string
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
      behavior: 'smooth',
    });
  }, [messages.length, isThinking]);

  return (
    <Box sx={styles.root}>
      <MessageList
        messages={messages}
        threadId={threadId}
        animatingId={animatingId}
        isStreaming={isStreaming}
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
