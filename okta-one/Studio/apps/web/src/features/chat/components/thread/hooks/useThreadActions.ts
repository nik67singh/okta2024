import { FormEvent, useCallback } from "react";
import { v4 as uuidv4 } from "uuid";
import { Message, Checkpoint } from "@langchain/langgraph-sdk";
import { ensureToolCallsHaveResponses } from "@/features/chat/utils/tool-responses";
import { useConfigStore } from "../../../hooks/use-config-store";
import { createClient } from "@/lib/client";
import { ContentBlock } from "@/hooks/use-file-upload";

/**
 * Custom hook that manages all actions and business logic for the Thread component
 *
 * This includes:
 * - Form submission logic (handleSubmit)
 * - Message regeneration (handleRegenerate)
 * - Helper functions (getMessageTextContent, updateThreadTitle)
 */
export interface UseThreadActionsParams {
  // State dependencies
  sourceId: string | null;
  deploymentId: string | null;
  threadId: string | null;
  contentBlocks: ContentBlock[];
  setContentBlocks: (blocks: ContentBlock[]) => void;
  setHasInput: (hasInput: boolean) => void;
  isLoading: boolean;
  session: any;

  // Stream context
  stream: any;
}

export interface UseThreadActionsReturn {
  handleSubmit: (e: FormEvent) => void;
  handleRegenerate: (
    parentCheckpoint: Checkpoint | null | undefined,
    optimisticValues?: (prev: { messages?: Message[] }) => {
      messages?: Message[] | undefined;
    },
  ) => void;
  getMessageTextContent: (content: Message["content"]) => string;
  updateThreadTitle: (
    threadId: string,
    title: string,
    deploymentId: string,
    sourceId: string,
    accessToken?: string,
  ) => Promise<void>;
  /** Resumes a paused HITL interrupt with a plain decision (e.g. "approve",
   * "reject", or an ask_user cancel) — rides the same `command.resume`
   * channel the agent's `interrupt()` already understands transport-
   * agnostically (see backend/agent/agent_core/services/human_interaction.py
   * normalize_resume). `displayText` is only used by the caller for the
   * optimistic chat bubble. */
  handleHitlDecision: (decision: string, displayText?: string) => void;
  /** Resumes a paused HITL interrupt with structured form answers. */
  handleHitlFormSubmit: (
    values: Record<string, string>,
    displayText: string,
    actionValue?: string,
  ) => void;
}

export function useThreadActions(
  params: UseThreadActionsParams,
): UseThreadActionsReturn {
  const {
    sourceId,
    deploymentId,
    _threadId,
    contentBlocks,
    setContentBlocks,
    setHasInput,
    isLoading,
    session,
    stream,
  } = params;

  // Helper function to extract text content from message and create a good title
  const getMessageTextContent = useCallback((content: Message["content"]) => {
    let text = "";
    if (typeof content === "string") {
      text = content;
    } else if (Array.isArray(content)) {
      const textBlocks = content.filter((block) => block.type === "text");
      text = textBlocks.map((block) => block.text).join(" ");
    }

    if (text && text.trim()) {
      // Extract first 6-8 words as title
      const words = text.trim().split(/\s+/);
      const title = words.slice(0, Math.min(8, words.length)).join(" ");
      return title.length > 60 ? title.substring(0, 57) + "..." : title;
    }

    return "";
  }, []);

  // Function to update thread metadata with title and source info
  const updateThreadTitle = useCallback(
    async (
      threadId: string,
      title: string,
      deploymentId: string,
      sourceId: string,
      accessToken?: string,
    ) => {
      try {
        const client = createClient(deploymentId, accessToken);
        await client.threads.updateMetadata(threadId, {
          title: title.substring(0, 100), // Limit title length
          source_id: sourceId, // Add source information for filtering
          user_id: session?.user?.id || session?.user?.email, // Add user info for filtering
        });
      } catch (error) {
        console.error("Failed to update thread title:", error);
      }
    },
    [session?.user?.id, session?.user?.email],
  );

  // Handle form submission
  const handleSubmit = useCallback(
    (e: FormEvent) => {
      e.preventDefault();

      const form = e.currentTarget as HTMLFormElement;
      const formData = new FormData(form);
      const content =
        (formData.get("input") as string | undefined)?.trim() ?? "";

      setHasInput(false);
      if (!sourceId) return;
      if (
        (content.trim().length === 0 && contentBlocks.length === 0) ||
        isLoading
      )
        return;

      const newHumanMessage: Message = {
        id: uuidv4(),
        type: "human",
        content: [
          ...(content.trim().length > 0
            ? [{ type: "text", text: content }]
            : []),
          ...contentBlocks,
        ] as Message["content"],
      };

      const toolMessages = ensureToolCallsHaveResponses(stream.messages);
      const { _getAgentConfig } = useConfigStore.getState();

      // Check if this is the first human message to set the thread title
      const isFirstHumanMessage =
        stream.messages.filter((m) => m.type === "human").length === 0;
      if (isFirstHumanMessage && stream.threadId && deploymentId) {
        const messageText = getMessageTextContent(newHumanMessage.content);
        if (messageText.trim()) {
          // Update thread title asynchronously
          updateThreadTitle(
            stream.threadId,
            messageText,
            deploymentId,
            sourceId,
            session?.accessToken,
          );
        }
      }

      stream.submit(
        { messages: [...toolMessages, newHumanMessage] },
        {
          streamMode: ["values"],
          optimisticValues: (prev) => ({
            ...prev,
            messages: [
              ...(prev.messages ?? []),
              ...toolMessages,
              newHumanMessage,
            ],
          }),
          // Access token is NOT duplicated into configurable/metadata here
          // (BTGAI-3847) — the stream's client already carries it as a real
          // Authorization header, and a non-"__"-prefixed configurable/
          // metadata key gets copied into LangSmith trace/run metadata.
          config: {
            configurable: {
              agent_id: sourceId,
            },
          },
          streamSubgraphs: true,
          streamResumable: true,
        },
      );

      form.reset();
      setContentBlocks([]);
    },
    [
      sourceId,
      contentBlocks,
      isLoading,
      setHasInput,
      setContentBlocks,
      stream,
      deploymentId,
      getMessageTextContent,
      updateThreadTitle,
      session?.accessToken,
    ],
  );

  // Handle message regeneration
  const handleRegenerate = useCallback(
    (
      parentCheckpoint: Checkpoint | null | undefined,
      optimisticValues?: (prev: { messages?: Message[] }) => {
        messages?: Message[] | undefined;
      },
    ) => {
      if (!sourceId) return;

      // Access token is NOT duplicated into configurable/metadata here
      // (BTGAI-3847) — see handleSubmit above.
      stream.submit(undefined, {
        checkpoint: parentCheckpoint,
        streamMode: ["values"],
        config: {
          configurable: {
            agent_id: sourceId,
          },
        },
        optimisticValues,
        streamSubgraphs: true,
        streamResumable: true,
      });
    },
    [sourceId, stream],
  );

  // Resumes a paused run via the raw LangGraph SDK's `command.resume`. The
  // BFF's `form_values`/`message` request fields collapse to this exact same
  // `{command: {resume: X}}` wire shape before forwarding to the LangGraph
  // deployment, so this is a transport-equivalent resume, not a workaround —
  // the agent's interrupt() parsing (human_input.py / human_interaction.py's
  // normalize_resume) doesn't distinguish how the resume value arrived.
  const resumeInterrupt = useCallback(
    (resumeValue: Record<string, unknown>) => {
      if (!sourceId) return;
      const toolCallId = stream.interrupt?.value?.tool_call_id;

      // Access token is NOT duplicated into configurable/metadata here
      // (BTGAI-3847) — see handleSubmit above.
      stream.submit(undefined, {
        command: {
          resume: toolCallId
            ? { ...resumeValue, tool_call_id: toolCallId }
            : resumeValue,
        },
        streamMode: ["values"],
        config: {
          configurable: {
            agent_id: sourceId,
          },
        },
        streamSubgraphs: true,
        streamResumable: true,
      });
    },
    [sourceId, stream],
  );

  const handleHitlDecision = useCallback(
    (decision: string) => {
      resumeInterrupt({ message: decision });
    },
    [resumeInterrupt],
  );

  const handleHitlFormSubmit = useCallback(
    (
      values: Record<string, string>,
      _displayText: string,
      actionValue?: string,
    ) => {
      resumeInterrupt(
        actionValue
          ? { form_values: values, action: actionValue }
          : { form_values: values },
      );
    },
    [resumeInterrupt],
  );

  return {
    handleSubmit,
    handleRegenerate,
    getMessageTextContent,
    updateThreadTitle,
    handleHitlDecision,
    handleHitlFormSubmit,
  };
}
