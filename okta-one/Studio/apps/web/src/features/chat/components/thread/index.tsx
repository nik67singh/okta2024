import React, { ReactNode, useCallback, useLayoutEffect, useMemo } from "react";
import { cn } from "@/lib/utils";
import { useState } from "react";
import { Button } from "@/components/ui/button";

import { TooltipIconButton } from "@/components/ui/tooltip-icon-button";
import { ArrowDown, LoaderCircle, SquarePen, Plus } from "lucide-react";
import { StickToBottom, useStickToBottomContext } from "use-stick-to-bottom";
import { useQueryState } from "nuqs";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { SourceSelector } from "@/components/ui/source-selector";
import { ContentBlocksPreview } from "./messages/ContentBlocksPreview";
import { useThreadState } from "./hooks/useThreadState";
import { useThreadActions } from "./hooks/useThreadActions";
import { useThreadEffects } from "./hooks/useThreadEffects";
import { ChatMessageList } from "./ChatMessageList";

function StickyToBottomContent(props: {
  content: ReactNode;
  footer?: ReactNode;
  className?: string;
  contentClassName?: string;
}) {
  const context = useStickToBottomContext();
  return (
    <div
      ref={context.scrollRef}
      style={{ width: "100%", height: "100%" }}
      className={props.className}
    >
      <div
        ref={context.contentRef}
        className={props.contentClassName}
      >
        {props.content}
      </div>

      {props.footer}
    </div>
  );
}

function ScrollToBottom(props: { className?: string }) {
  const { isAtBottom, scrollToBottom } = useStickToBottomContext();

  if (isAtBottom) return null;
  return (
    <Button
      variant="outline"
      className={props.className}
      onClick={() => scrollToBottom()}
    >
      <ArrowDown className="h-4 w-4" />
      <span>Scroll to bottom</span>
    </Button>
  );
}

function NewThreadButton(props: { hasMessages: boolean }) {
  const [mode] = useQueryState("mode");
  const isMockMode = mode === "single-skill" || mode === "skill-group";

  const [_agentId] = useQueryState("agentId");
  const [_open, _setOpen] = useState(false);

  const [sourceId, setSourceId] = useQueryState("sourceId");
  const [_deploymentId, setDeploymentId] = useQueryState("deploymentId");
  const [_, setThreadId] = useQueryState("threadId");

  const handleNewThread = useCallback(() => {
    setThreadId(null);
  }, [setThreadId]);

  const isMac = useMemo(
    () =>
      typeof window !== "undefined" &&
      /(Mac|iPhone|iPod|iPad)/i.test(navigator.userAgent),
    [],
  );

  useLayoutEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (
        (e.metaKey || e.ctrlKey) &&
        e.shiftKey &&
        e.key.toLocaleLowerCase() === "o"
      ) {
        e.preventDefault();
        handleNewThread();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [handleNewThread]);

  const onSourceChange = useCallback(
    (v: string | undefined) => {
      if (!v) return;

      setSourceId(v);
      setDeploymentId("eks-langgraph"); // Use the actual available deployment ID
      setThreadId(null);
    },
    [setSourceId, setDeploymentId, setThreadId],
  );

  const [skillNameParam] = useQueryState("skillName");

  if (isMockMode) {
    const modeLabel =
      skillNameParam ||
      (mode === "single-skill"
        ? "Single Coworker Skill"
        : "Coworker Skill Group");
    return (
      <div className="inline-flex items-center gap-2 rounded-md border px-3 py-2 text-sm">
        <span className="font-medium text-[var(--ods-neutral-700)]">
          {modeLabel}
        </span>
        <span className="rounded-full bg-[var(--ods-yellow-50)] px-2 py-0.5 text-[10px] font-semibold text-[var(--ods-yellow-600)] uppercase">
          Preview
        </span>
      </div>
    );
  }

  if (!props.hasMessages) {
    return (
      <SourceSelector
        value={sourceId || ""}
        onValueChange={onSourceChange}
        placeholder="Select a source to chat with..."
        className="min-w-auto"
      />
    );
  }

  return (
    <div className="flex rounded-md shadow-xs">
      <SourceSelector
        value={sourceId || ""}
        onValueChange={onSourceChange}
        className="relative min-w-auto shadow-none focus-within:z-10"
      />

      {props.hasMessages && (
        <TooltipIconButton
          size="lg"
          className="relative size-9 p-4 shadow-none focus-within:z-10"
          tooltip={
            isMac ? "New thread (Cmd+Shift+O)" : "New thread (Ctrl+Shift+O)"
          }
          variant="outline"
          onClick={handleNewThread}
        >
          <SquarePen className="size-4" />
        </TooltipIconButton>
      )}
    </div>
  );
}

export function Thread() {
  const [mode] = useQueryState("mode");
  const isMockMode = mode === "single-skill" || mode === "skill-group";

  // Use the custom hook to manage all thread-related state
  const {
    sourceId,
    deploymentId,
    threadId,
    hideToolCalls,
    setHideToolCalls,
    contentBlocks,
    setContentBlocks,
    removeBlock,
    handleFileUpload,
    handlePaste,
    dragOver,
    dropRef,
    hasInput,
    setHasInput,
    errorMessage,
    setErrorMessage,
    isLoading,
    session,
    stream,
    messages,
  } = useThreadState();

  // Use the custom hook to manage all thread-related actions
  const {
    handleSubmit,
    handleRegenerate,
    handleHitlDecision,
    handleHitlFormSubmit,
  } = useThreadActions({
    sourceId,
    deploymentId,
    threadId,
    contentBlocks,
    setContentBlocks,
    setHasInput,
    isLoading,
    session,
    stream,
  });

  // Use the custom hook to manage all thread-related side effects
  useThreadEffects({
    stream,
    messages,
    setErrorMessage,
  });

  const hasMessages = messages.length > 0;

  return (
    <div className="flex h-full w-full overflow-hidden">
      <StickToBottom className="relative flex-1 overflow-hidden">
        <StickyToBottomContent
          className={cn(
            "absolute inset-0 overflow-y-scroll px-4 [&::-webkit-scrollbar]:w-1.5 [&::-webkit-scrollbar-thumb]:rounded-full [&::-webkit-scrollbar-thumb]:bg-gray-300 [&::-webkit-scrollbar-track]:bg-transparent",
            !hasMessages &&
              !threadId &&
              "mt-[25vh] flex flex-col items-stretch",
            (hasMessages || threadId) && "grid grid-rows-[1fr_auto]",
          )}
          contentClassName="pt-8 pb-16 max-w-3xl mx-auto flex flex-col gap-4 w-full"
          content={
            <>
              {!hasMessages && threadId ? (
                isLoading ? (
                  <div className="flex items-center justify-center py-16">
                    <div className="text-muted-foreground flex items-center gap-2">
                      <LoaderCircle className="h-4 w-4 animate-spin" />
                      <span>Loading thread...</span>
                    </div>
                  </div>
                ) : null
              ) : (
                <ChatMessageList
                  messages={messages}
                  stream={stream}
                  isLoading={isLoading}
                  hideToolCalls={hideToolCalls ?? true}
                  errorMessage={errorMessage}
                  handleRegenerate={handleRegenerate}
                  onHitlDecision={handleHitlDecision}
                  onHitlFormSubmit={handleHitlFormSubmit}
                />
              )}
            </>
          }
          footer={
            <div className="sticky bottom-0 flex flex-col items-center gap-8 bg-white">
              {!hasMessages && !threadId && (
                <div className="flex flex-col items-center gap-2">
                  <div className="flex items-center gap-3">
                    <div className="rounded-main flex h-10 w-10 flex-shrink-0 items-center justify-center bg-[var(--ods-blue-500)] text-sm font-extrabold text-white">
                      O1
                    </div>
                    <h1 className="text-2xl font-semibold tracking-tight text-[var(--ods-neutral-900)]">
                      Okta One Studio
                    </h1>
                  </div>
                  {isMockMode && (
                    <span className="rounded-full bg-[var(--ods-yellow-50)] px-3 py-1 text-xs font-semibold text-[var(--ods-yellow-600)]">
                      Preview —{" "}
                      {mode === "single-skill"
                        ? "Single Coworker Skill"
                        : "Coworker Skill Group"}{" "}
                      Mode
                    </span>
                  )}
                </div>
              )}

              <ScrollToBottom className="animate-in fade-in-0 zoom-in-95 absolute bottom-full left-1/2 mb-4 -translate-x-1/2" />

              <div
                ref={dropRef}
                className={cn(
                  "bg-muted relative z-10 mx-auto mb-8 w-full max-w-3xl rounded-2xl shadow-xs transition-all",
                  dragOver
                    ? "border-primary border-2 border-dotted"
                    : "border border-solid",
                )}
              >
                <form
                  onSubmit={handleSubmit}
                  className="mx-auto grid max-w-3xl grid-rows-[1fr_auto] gap-2"
                >
                  <ContentBlocksPreview
                    blocks={contentBlocks}
                    onRemove={removeBlock}
                  />
                  <textarea
                    name="input"
                    aria-label="Message input"
                    onChange={(e) => setHasInput(!!e.target.value.trim())}
                    onPaste={handlePaste}
                    onKeyDown={(e) => {
                      if (
                        e.key === "Enter" &&
                        !e.shiftKey &&
                        !e.nativeEvent.isComposing
                      ) {
                        e.preventDefault();
                        const el = e.target as HTMLElement | undefined;
                        const form = el?.closest("form");
                        form?.requestSubmit();
                      }
                    }}
                    placeholder="Type your message..."
                    className="field-sizing-content resize-none border-none bg-transparent p-3.5 pb-0 shadow-none ring-0 outline-none focus:ring-0 focus:outline-none"
                  />

                  <div className="flex items-center gap-6 p-2 pt-4">
                    <div className="flex items-center gap-6">
                      <div className="flex items-center gap-2 space-x-2">
                        <NewThreadButton hasMessages={hasMessages} />
                        {/* Hide Tool Calls toggle - temporarily hidden */}
                        {/* eslint-disable-next-line no-constant-binary-expression */}
                        {false && (
                          <>
                            <Switch
                              id="render-tool-calls"
                              checked={hideToolCalls ?? false}
                              onCheckedChange={setHideToolCalls}
                            />
                            <Label
                              htmlFor="render-tool-calls"
                              className="text-sm text-gray-600"
                            >
                              Hide Tool Calls
                            </Label>
                          </>
                        )}
                      </div>
                    </div>
                    <Label
                      htmlFor="file-input"
                      className="flex cursor-pointer"
                    >
                      <Plus className="size-5 text-gray-600" />
                      <span className="text-sm text-gray-600">
                        Upload PDF or Image
                      </span>
                    </Label>
                    <input
                      id="file-input"
                      type="file"
                      onChange={handleFileUpload}
                      multiple
                      accept="image/jpeg,image/png,image/gif,image/webp,application/pdf"
                      className="hidden"
                    />
                    {stream.isLoading ? (
                      <Button
                        key="stop"
                        onClick={() => stream.stop()}
                        className="ml-auto"
                      >
                        <LoaderCircle className="h-4 w-4 animate-spin" />
                        Cancel
                      </Button>
                    ) : (
                      <div className="ml-auto">
                        <Button
                          type="submit"
                          className="shadow-md transition-all"
                          disabled={
                            isLoading ||
                            (!hasInput && contentBlocks.length === 0)
                          }
                        >
                          Send
                        </Button>
                      </div>
                    )}
                  </div>
                </form>
              </div>
            </div>
          }
        />
      </StickToBottom>
    </div>
  );
}
