"use client";

import React, { ReactNode, useState, useCallback, useMemo } from "react";
import { type Message } from "@langchain/langgraph-sdk";
import { useQueryState } from "nuqs";
import { ChatMode } from "@/types/chat-mode";
import {
  getMockGreeting,
  getMockResponse,
} from "@/features/chat/constants/mock-responses";
import StreamContext from "./FGAStream";

function createMessage(
  role: "human" | "ai",
  content: string,
  id?: string,
): Message {
  return {
    id: id ?? crypto.randomUUID(),
    type: role === "human" ? "human" : "ai",
    content,
  } as Message;
}

export const MockChatProvider: React.FC<{ children: ReactNode }> = ({
  children,
}) => {
  const [mode] = useQueryState("mode");
  const [skillName] = useQueryState("skillName");
  const [messages, setMessages] = useState<Message[]>(() => {
    const baseGreeting = getMockGreeting(mode as ChatMode);
    const greeting = skillName
      ? `${baseGreeting}\n\nYou selected: **${skillName}**`
      : baseGreeting;
    return [createMessage("ai", greeting)];
  });
  const [isLoading, setIsLoading] = useState(false);

  const submit = useCallback(
    (input: any) => {
      const text =
        typeof input === "string"
          ? input
          : Array.isArray(input)
            ? (input
                .filter(
                  (m: any) =>
                    m.type === "human" ||
                    m.role === "human" ||
                    m.role === "user",
                )
                .map((m: any) =>
                  typeof m.content === "string"
                    ? m.content
                    : JSON.stringify(m.content),
                )
                .pop() ?? "")
            : "";

      if (!text.trim()) return;

      const humanMsg = createMessage("human", text);
      setMessages((prev) => [...prev, humanMsg]);
      setIsLoading(true);

      setTimeout(() => {
        const response = getMockResponse(mode as ChatMode);
        const aiMsg = createMessage("ai", response);
        setMessages((prev) => [...prev, aiMsg]);
        setIsLoading(false);
      }, 800);
    },
    [mode],
  );

  const stop = useCallback(() => {
    setIsLoading(false);
  }, []);

  const mockStream = useMemo(
    () =>
      ({
        messages,
        setMessages,
        submit,
        stop,
        isLoading,
        interrupt: undefined,
        error: undefined,
        next: [] as string[],
        values: { messages } as any,
        getMessagesMetadata: () => ({}),
      }) as any,
    [messages, submit, stop, isLoading],
  );

  return (
    <StreamContext.Provider value={mockStream}>
      {children}
    </StreamContext.Provider>
  );
};
