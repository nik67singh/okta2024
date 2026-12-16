"use client";

import { useState, useEffect } from "react";
import { ChevronDown, CheckCircle2, AlertCircle } from "lucide-react";
import { cn } from "@/lib/utils";
import type { AiStreamState } from "@/hooks/use-ai-stream";

interface Props {
  state: AiStreamState;
  className?: string;
}

/**
 * Split raw thinking text into displayable steps.
 * Splits on blank lines or numbered list markers (e.g. "1. ", "2. ").
 * Filters out very short fragments that are just artifacts of streaming.
 */
function toSteps(text: string): string[] {
  return text
    .split(/\n{2,}|(?=\n\d+\.\s)/)
    .map((s) => s.replace(/^\d+\.\s*/, "").trim())
    .filter((s) => s.length > 10);
}

export function AiThinkingPanel({ state, className }: Props) {
  const [open, setOpen] = useState(false);

  // Reset when a new run starts or component idles
  useEffect(() => {
    if (state.phase === "idle") {
      setOpen(false);
    }
  }, [state.phase]);

  if (state.phase === "idle") return null;

  if (state.phase === "error") {
    return (
      <div
        className={cn(
          "mt-2 flex items-start gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-800 dark:bg-red-950/30 dark:text-red-400",
          className,
        )}
      >
        <AlertCircle className="mt-0.5 h-3.5 w-3.5 flex-shrink-0" />
        <span>{state.message}</span>
      </div>
    );
  }

  const isThinking = state.phase === "thinking";
  const isDone = state.phase === "done";

  const thinkingText =
    state.phase === "thinking" ||
    state.phase === "answering" ||
    state.phase === "done"
      ? state.thinkingText
      : "";

  const steps = toSteps(thinkingText);

  return (
    <div className={cn("mt-2 self-start", className)}>
      {/* Toggle header — matches the chat ThinkingSteps "Thinking" button */}
      <button
        type="button"
        onClick={() => thinkingText && setOpen((v) => !v)}
        className={cn(
          "m-0 inline-flex cursor-pointer items-center gap-1.5 border-none bg-transparent p-0 font-[inherit]",
          isDone
            ? "text-green-600 dark:text-green-400"
            : "text-muted-foreground",
          !thinkingText && "cursor-default",
        )}
      >
        {isDone ? (
          <CheckCircle2 className="h-4 w-4 flex-shrink-0" />
        ) : (
          /* Three animated dots while streaming */
          <span className="mr-0.5 flex items-center gap-[3px]">
            <span className="h-[5px] w-[5px] animate-bounce rounded-full bg-current [animation-delay:0ms] [animation-duration:900ms]" />
            <span className="h-[5px] w-[5px] animate-bounce rounded-full bg-current [animation-delay:180ms] [animation-duration:900ms]" />
            <span className="h-[5px] w-[5px] animate-bounce rounded-full bg-current [animation-delay:360ms] [animation-duration:900ms]" />
          </span>
        )}

        <span className="text-[0.9375rem] leading-snug font-medium">
          {isDone ? "Thought for a moment" : "Thinking"}
        </span>

        {thinkingText && (
          <ChevronDown
            className={cn(
              "h-4 w-4 flex-shrink-0 transition-transform duration-150",
              open && "rotate-180",
            )}
          />
        )}
      </button>

      {/* Timeline — same open-circle + vertical-line pattern as the chat UI */}
      {open && steps.length > 0 && (
        <div className="relative mt-2 flex flex-col gap-4 pl-1">
          {steps.map((step, i) => (
            <div
              key={i}
              className="relative flex items-start gap-3"
            >
              {/* Vertical connector to next step */}
              {i < steps.length - 1 && (
                <span
                  aria-hidden
                  className="bg-border absolute top-[calc(0.45em+10px)] bottom-[-1rem] left-[4px] w-px"
                />
              )}
              {/* Open-circle marker */}
              <span
                aria-hidden
                className="border-border mt-[0.45em] h-[10px] w-[10px] flex-shrink-0 rounded-full border bg-transparent"
              />
              {/* Step text */}
              <p className="text-foreground m-0 text-sm leading-[1.55] italic">
                {step}
                {/* Blinking cursor on the last step while still thinking */}
                {isThinking && i === steps.length - 1 && (
                  <span className="ml-0.5 inline-block h-[1em] w-[2px] translate-y-[1px] animate-pulse bg-current align-middle" />
                )}
              </p>
            </div>
          ))}
        </div>
      )}

      {/* Fallback: raw text hasn't split into steps yet but we're streaming */}
      {open && steps.length === 0 && thinkingText && (
        <p className="text-muted-foreground mt-2 text-sm italic">
          {thinkingText}
          {isThinking && (
            <span className="ml-0.5 inline-block h-[1em] w-[2px] translate-y-[1px] animate-pulse bg-current align-middle" />
          )}
        </p>
      )}
    </div>
  );
}
