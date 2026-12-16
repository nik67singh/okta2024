'use client';

import { createContext, FC, ReactNode, useContext, useState } from 'react';

export interface PendingMessage {
  threadId: string;
  message: Message;
}

interface ThreadContextValue {
  pendingMessages: PendingMessage[];
  addMessage: (threadId: string, message: Message) => void;
  clearMessages: (threadId?: string) => void;
}

const ThreadContext = createContext<ThreadContextValue | null>(null);

export const ThreadProvider: FC<{ children: ReactNode }> = ({ children }) => {
  const [pendingMessages, setPendingMessages] = useState<PendingMessage[]>([]);

  function addMessage(threadId: string, message: Message) {
    setPendingMessages((prev) => [...prev, { threadId, message }]);
  }

  function clearMessages(threadId?: string) {
    setPendingMessages((prev) =>
      threadId === undefined ? [] : prev.filter((p) => p.threadId !== threadId)
    );
  }

  return (
    <ThreadContext.Provider
      value={{ pendingMessages, addMessage, clearMessages }}
    >
      {children}
    </ThreadContext.Provider>
  );
};

export function useThread() {
  const ctx = useContext(ThreadContext);
  if (!ctx) throw new Error('useThread must be used within a ThreadProvider');
  return ctx;
}
