'use client';

import { ChatView } from './ChatView';
import { FC, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { getThread } from '@/app/actions';
import { AgentStreamError, runAgent } from '@/lib/agentStream';
import { useThread } from '../_context/ThreadContext';

export const Chat: FC<{ threadId: string }> = ({ threadId }) => {
  const { pendingMessages, addMessage, clearMessages } = useThread();

  const messagesForThread = useMemo(
    () =>
      pendingMessages
        .filter((p) => p.threadId === threadId)
        .map((p) => p.message),
    [pendingMessages, threadId]
  );

  const [initialPendingHumanMessage] = useState<Message | null>(
    () => messagesForThread.findLast(({ role }) => role === 'human') ?? null
  );
  const initialPrompt = initialPendingHumanMessage?.content ?? '';

  const [thread, setThread] = useState<Thread | null>(null);
  const [isLoadingThread, setIsLoadingThread] = useState(true);
  const [isThinking, setIsThinking] = useState(false);
  const [thinkingLabel, setThinkingLabel] = useState('Thinking...');
  const [animatingId, setAnimatingId] = useState<string | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);

  // Holds the controller for any in-flight stream — aborted on unmount,
  // navigation, or when a new stream starts (e.g. follow-up message).
  const streamControllerRef = useRef<AbortController | null>(null);
  // Set to true by the useEffect cleanup so streamResponse can distinguish
  // "aborted because the component unmounted" (user navigated away or
  // refreshed mid-stream) from "aborted because a new stream replaced it"
  // (follow-up submit, Strict Mode re-mount). Only the unmount case should
  // clear the optimistic pending message — otherwise returning to the thread
  // would re-trigger streamResponse with the stale prompt.
  const cancelledRef = useRef(false);
  // Holds the animation timeout so it can be cleared on unmount.
  const animatingTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(
    null
  );

  // Keep derived message views stable so Conversation doesn't see brand-new
  // object identities on every render when the underlying data is unchanged.
  const serverMessageIds = useMemo(
    () => new Set((thread?.messages ?? []).map((m) => m.id)),
    [thread?.messages]
  );

  // Optimistic messages added during this thread's session — drop any whose id
  // is already represented in the server-fetched thread to avoid duplicates
  // when the server response replaces the optimistic copy.
  const pendingForThread = useMemo(
    () => messagesForThread.filter((m) => !serverMessageIds.has(m.id)),
    [messagesForThread, serverMessageIds]
  );

  const optimisticThread = useMemo(
    () =>
      pendingForThread.length > 0
        ? { id: threadId, title: '', messages: pendingForThread }
        : null,
    [threadId, pendingForThread]
  );

  const displayThread = useMemo(
    () =>
      thread
        ? { ...thread, messages: [...thread.messages, ...pendingForThread] }
        : optimisticThread,
    [thread, pendingForThread, optimisticThread]
  );
  const hasErrorLoadingThread = !isLoadingThread && !displayThread;
  const isBootstrappingPendingMessage =
    isLoadingThread && pendingForThread.length > 0 && Boolean(initialPrompt);

  const lastMessage =
    displayThread?.messages[displayThread.messages.length - 1];
  const isAwaitingHitlDecision =
    lastMessage?.role === 'ai' && Boolean(lastMessage.hitl);

  const streamResponse = useCallback(
    async (
      message: string,
      formValues?: Record<string, string>,
      optimisticMessage?: Message,
      optimisticMessagePlacement: 'before' | 'after' = 'before'
    ) => {
      // Reset before each stream so an abort is only treated as "unmount" when
      // the cleanup explicitly sets it to true after this point.
      cancelledRef.current = false;
      // Abort any in-flight stream before starting a new one.
      streamControllerRef.current?.abort();
      const controller = new AbortController();
      streamControllerRef.current = controller;
      const { signal } = controller;

      setIsStreaming(true);
      setIsThinking(true);
      setThinkingLabel('Thinking...');

      // Consume the stream for live thinking-step labels. The answer itself is
      // fetched via getThread once the stream closes (a postprocess node
      // personalizes it after the stream's final_answer is emitted).
      try {
        for await (const label of runAgent(
          threadId,
          message,
          signal,
          formValues
        )) {
          setThinkingLabel(label);
        }
      } catch (err) {
        if ((err as Error)?.name === 'AbortError') {
          // Navigation-driven abort: keep the pending message in context so that
          // if the user returns to this thread we can re-send it if the backend
          // never received it (the check happens in init() on remount).
          return;
        }
        setIsStreaming(false);
        setIsThinking(false);
        addMessage(threadId, {
          id: crypto.randomUUID(),
          role: 'error',
          content:
            err instanceof AgentStreamError
              ? err.message
              : 'Something went wrong. Please try again.',
          timestamp: new Date().toISOString(),
        });
        return;
      }

      if (signal.aborted) {
        return;
      }

      // Keep isThinking=true through the getThread fetch so the spinner holds
      // space under the prompt — clearing it early leaves a blank gap between the
      // spinner disappearing and the response fading in.
      setIsStreaming(false);

      try {
        const fresh = await getThread(threadId);
        const freshMessages = fresh.messages ?? [];
        const hasOptimisticMessage =
          optimisticMessage &&
          freshMessages.some(
            (m) =>
              m.role === optimisticMessage.role &&
              m.content === optimisticMessage.content
          );
        let nextThread = fresh;
        if (optimisticMessage && !hasOptimisticMessage) {
          const messages =
            optimisticMessagePlacement === 'before'
              ? [optimisticMessage, ...freshMessages]
              : [...freshMessages, optimisticMessage];
          nextThread = { ...fresh, messages };
        }
        // All in one batch: clear spinner + optimistic messages + set real
        // thread + start animation → no intermediate blank frame.
        setIsThinking(false);
        clearMessages(threadId);
        setThread(nextThread as Thread);
        const lastAi = [...(nextThread.messages ?? [])]
          .reverse()
          .find((m) => m.role === 'ai');
        if (lastAi) {
          const blocks = lastAi.content.split('\n\n').filter(Boolean);
          const duration = blocks.length * 70 + 500;
          setAnimatingId(lastAi.id);
          if (animatingTimeoutRef.current)
            clearTimeout(animatingTimeoutRef.current);
          animatingTimeoutRef.current = setTimeout(
            () => setAnimatingId(null),
            duration
          );
        }
      } catch {
        setIsThinking(false);
        // keep displaying what we have if reload fails
      }
    },
    [threadId, addMessage, clearMessages]
  );

  const handleHitlDecision = useCallback(
    (decision: string, displayText?: string) => {
      const optimisticText = displayText?.trim() || decision;
      addMessage(threadId, {
        id: crypto.randomUUID(),
        role: 'human',
        content: optimisticText,
        timestamp: new Date().toISOString(),
      });
      streamResponse(decision);
    },
    [threadId, addMessage, streamResponse]
  );

  const handleHitlFormSubmit = useCallback(
    (
      values: Record<string, string>,
      displayText: string,
      actionValue?: string
    ) => {
      addMessage(threadId, {
        id: crypto.randomUUID(),
        role: 'human',
        content: displayText,
        timestamp: new Date().toISOString(),
      });
      streamResponse(actionValue ?? '', values);
    },
    [threadId, addMessage, streamResponse]
  );

  const handleFeedbackSubmit = useCallback(
    async (
      tid: string,
      messageId: string,
      question: string,
      answer: string,
      payload: { helpful: boolean; reasons?: string[]; text?: string }
    ) => {
      await fetch(
        `/api/langgraph/threads/${encodeURIComponent(tid)}/feedback`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            message_id: messageId,
            question,
            answer,
            ...payload,
          }),
        }
      );
    },
    []
  );

  useEffect(() => {
    let cancelled = false;

    async function init() {
      try {
        if (initialPrompt) {
          // There is a pending human message for this thread. Fetch the current
          // thread state first so we can tell whether the backend already
          // processed it (possible when a previous stream was aborted after the
          // HTTP request reached the server). Re-streaming a message the backend
          // already has would create a duplicate turn.
          const existingData = await getThread(threadId);
          if (cancelled) return;
          const backendHasMessage = (existingData.messages ?? []).some(
            (m) => m.role === 'human' && m.content === initialPrompt
          );
          if (backendHasMessage) {
            // Backend already processed it - show the real data and stop.
            clearMessages(threadId);
            setThread(existingData as Thread);
            setIsLoadingThread(false);
          } else {
            // Backend doesn't have it yet - show whatever is already there
            // (empty for a brand-new thread; prior turns for an existing one)
            // and stream the pending message.
            setThread(existingData as Thread);
            setIsLoadingThread(false);
            await streamResponse(
              initialPrompt,
              undefined,
              initialPendingHumanMessage ?? undefined
            );
          }
        } else {
          const data = await getThread(threadId);
          if (cancelled) return;
          setThread(data as Thread);
          setIsLoadingThread(false);
        }
      } catch {
        if (!cancelled) {
          setThread(null);
          setIsLoadingThread(false);
        }
      }
    }

    init();
    return () => {
      cancelled = true;
      cancelledRef.current = true;
      streamControllerRef.current?.abort();
      if (animatingTimeoutRef.current)
        clearTimeout(animatingTimeoutRef.current);
    };
    // Intentionally scoped to thread changes; including callbacks here causes
    // duplicate init/re-stream behavior when callback identities update.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialPendingHumanMessage, initialPrompt, threadId]);

  return (
    <ChatView
      headingText={thread?.title || 'Conversation'}
      isLoadingThread={isLoadingThread}
      displayThread={displayThread}
      hasErrorLoadingThread={hasErrorLoadingThread}
      isThinking={isThinking || isBootstrappingPendingMessage}
      thinkingLabel={thinkingLabel}
      animatingId={animatingId ?? undefined}
      isStreaming={isStreaming}
      isInputDisabled={
        isLoadingThread ||
        isStreaming ||
        isAwaitingHitlDecision ||
        isBootstrappingPendingMessage ||
        hasErrorLoadingThread
      }
      onHitlDecision={handleHitlDecision}
      onHitlFormSubmit={handleHitlFormSubmit}
      onFeedbackSubmit={handleFeedbackSubmit}
      onSubmitPrompt={(prompt, form) => {
        const optimisticMessage: Message = {
          id: crypto.randomUUID(),
          role: 'human',
          content: prompt,
          timestamp: new Date().toISOString(),
        };
        addMessage(threadId, optimisticMessage);
        streamResponse(prompt, undefined, optimisticMessage);
        form.reset();
      }}
    />
  );
};
