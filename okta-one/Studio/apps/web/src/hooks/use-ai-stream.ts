"use client";

import { useState, useCallback } from "react";

export type AiStreamState =
  | { phase: "idle" }
  | { phase: "thinking"; thinkingText: string }
  | { phase: "answering"; thinkingText: string; answerText: string }
  | { phase: "done"; thinkingText: string; answerText: string; result: unknown }
  | { phase: "error"; message: string };

export function useAiStream() {
  const [state, setState] = useState<AiStreamState>({ phase: "idle" });

  const run = useCallback(
    async (url: string, body: object, onDone: (result: unknown) => void) => {
      setState({ phase: "thinking", thinkingText: "" });
      try {
        const res = await fetch(url, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });

        if (!res.ok || !res.body) {
          const msg = await res.text().catch(() => "Unknown error");
          setState({ phase: "error", message: msg });
          return;
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let thinkingText = "";
        let answerText = "";
        let buf = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buf += decoder.decode(value, { stream: true });
          const frames = buf.split("\n\n");
          buf = frames.pop() ?? "";
          for (const frame of frames) {
            if (!frame.startsWith("data: ")) continue;
            try {
              const evt = JSON.parse(frame.slice(6));
              if (evt.type === "thinking") {
                thinkingText += evt.text as string;
                setState({ phase: "thinking", thinkingText });
              } else if (evt.type === "text") {
                answerText += evt.text as string;
                setState({ phase: "answering", thinkingText, answerText });
              } else if (evt.type === "done") {
                setState({
                  phase: "done",
                  thinkingText,
                  answerText,
                  result: evt.result,
                });
                onDone(evt.result);
              } else if (evt.type === "error") {
                setState({ phase: "error", message: evt.message as string });
              }
            } catch {
              // skip malformed frame
            }
          }
        }
      } catch (err) {
        setState({
          phase: "error",
          message: err instanceof Error ? err.message : "Stream failed",
        });
      }
    },
    [],
  );

  const reset = useCallback(() => setState({ phase: "idle" }), []);

  return { state, run, reset };
}
