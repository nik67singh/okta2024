import { useState, RefObject } from "react";
import { useQueryState, parseAsBoolean } from "nuqs";
import { useFileUpload } from "@/hooks/use-file-upload";
import { useStreamContext } from "@/features/chat/providers/FGAStream";
import { useAuthContext } from "@/providers/Auth";
import { ContentBlock } from "@/hooks/use-file-upload";
import { ChangeEvent, ClipboardEvent } from "react";

/**
 * Custom hook that manages all state for the Thread component
 *
 * This includes:
 * - Query state (sourceId, deploymentId, threadId, hideToolCalls)
 * - File upload state (content blocks, drag/drop)
 * - Input state (hasInput)
 * - Error state (errorMessage)
 * - Loading state (from stream context)
 * - Authentication state
 */
export interface UseThreadStateReturn {
  // Query state
  sourceId: string | null;
  deploymentId: string | null;
  threadId: string | null;
  hideToolCalls: boolean | null;
  setHideToolCalls: (value: boolean | null) => void;

  // File upload state
  contentBlocks: ContentBlock[];
  setContentBlocks: (blocks: ContentBlock[]) => void;
  removeBlock: (index: number) => void;
  handleFileUpload: (event: ChangeEvent<HTMLInputElement>) => void;
  handlePaste: (event: ClipboardEvent<HTMLTextAreaElement>) => void;
  dragOver: boolean;
  dropRef: RefObject<HTMLDivElement>;

  // Input state
  hasInput: boolean;
  setHasInput: (hasInput: boolean) => void;

  // Error state
  errorMessage: string;
  setErrorMessage: (message: string) => void;

  // Loading state (from stream context)
  isLoading: boolean;

  // Auth state
  session: any;

  // Stream context
  stream: any;
  messages: any[];
}

export function useThreadState(): UseThreadStateReturn {
  // Query state management
  const [sourceId] = useQueryState("sourceId");
  const [deploymentId] = useQueryState("deploymentId");
  const [threadId] = useQueryState("threadId");
  const [hideToolCalls, setHideToolCalls] = useQueryState(
    "hideToolCalls",
    parseAsBoolean.withDefault(true), // Default to true to hide tool calls
  );

  // File upload state
  const {
    contentBlocks,
    setContentBlocks,
    handleFileUpload,
    dropRef,
    removeBlock,
    dragOver,
    handlePaste,
  } = useFileUpload();

  // Input state
  const [hasInput, setHasInput] = useState(false);

  // Error state
  const [errorMessage, setErrorMessage] = useState("");

  // Stream context (provides messages and loading state)
  const stream = useStreamContext();
  const messages = stream.messages;
  const isLoading = stream.isLoading;

  // Authentication context
  const { session } = useAuthContext();

  return {
    // Query state
    sourceId,
    deploymentId,
    threadId,
    hideToolCalls,
    setHideToolCalls,

    // File upload state
    contentBlocks,
    setContentBlocks,
    removeBlock,
    handleFileUpload,
    handlePaste,
    dragOver,
    dropRef,

    // Input state
    hasInput,
    setHasInput,

    // Error state
    errorMessage,
    setErrorMessage,

    // Loading state
    isLoading,

    // Auth state
    session,

    // Stream context
    stream,
    messages,
  };
}
