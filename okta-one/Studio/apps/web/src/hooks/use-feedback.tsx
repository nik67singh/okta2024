import { useCallback, useEffect, useState } from "react";
import {
  feedbackService,
  FeedbackType,
  FeedbackData,
} from "@/services/feedback";
import { useAuthContext } from "@/providers/Auth";

export function useFeedback() {
  const { user } = useAuthContext();
  const [feedbackData, setFeedbackData] = useState<Map<string, FeedbackData>>(
    new Map(),
  );

  // Load feedback from localStorage on mount
  useEffect(() => {
    feedbackService.loadFromLocalStorage();
    // Update local state with loaded feedback
    const allFeedback = feedbackService.getAllFeedback();
    const feedbackMap = new Map(allFeedback.map((f) => [f.messageId, f]));
    setFeedbackData(feedbackMap);
  }, []);

  const submitFeedback = useCallback(
    async (
      feedback: FeedbackType,
      messageId: string,
      runId?: string,
      threadId?: string,
      deploymentId?: string,
    ) => {
      try {
        await feedbackService.submitFeedback(
          feedback,
          messageId,
          runId,
          threadId,
          user?.id || "anonymous",
          deploymentId,
        );

        // Update local state
        const newFeedbackData = feedbackService.getFeedback(messageId);
        if (newFeedbackData) {
          setFeedbackData((prev) =>
            new Map(prev).set(messageId, newFeedbackData),
          );
        }

        console.log(
          `✅ Feedback ${feedback} submitted for message ${messageId}`,
        );
      } catch (error) {
        console.error("❌ Failed to submit feedback:", error);
        throw error;
      }
    },
    [user?.id],
  );

  const getFeedback = useCallback(
    (messageId: string): FeedbackData | undefined => {
      return feedbackData.get(messageId);
    },
    [feedbackData],
  );

  const testLangSmithFeedback = useCallback(
    async (runId: string): Promise<boolean> => {
      return await feedbackService.testLangSmithFeedback(runId);
    },
    [],
  );

  const testFeedbackAPI = useCallback(
    async (deploymentId: string, runId: string): Promise<boolean> => {
      return await feedbackService.testFeedbackAPI(deploymentId, runId);
    },
    [],
  );

  return {
    submitFeedback,
    getFeedback,
    testFeedbackAPI,
    testLangSmithFeedback,
    getAllFeedback: () => Array.from(feedbackData.values()),
  };
}
