"use client";

import { Toaster } from "@/components/ui/sonner";

import { ReviewerChatContent } from "./PlayWithAgents";

export function ReviewerChatApp() {
  return (
    <>
      <Toaster />
      <ReviewerChatContent />
    </>
  );
}
