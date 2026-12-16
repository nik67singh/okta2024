"use client";

import ChatInterface from "@/features/chat";
import ErrorBoundary from "@/components/ErrorBoundary";

/**
 * The /chat page.
 * Contains the chat interface for conversing with agents.
 * Wrapped in ErrorBoundary for production error handling.
 */
export default function ChatPage() {
  return (
    <ErrorBoundary>
      <ChatInterface />
    </ErrorBoundary>
  );
}
