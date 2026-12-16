import { createClient } from "@/lib/client";
import { submitFeedbackToLangSmith } from "@/lib/environment/langsmith";

export type FeedbackType = "positive" | "negative";

export interface FeedbackData {
  messageId: string;
  runId?: string;
  threadId?: string;
  feedback: FeedbackType;
  timestamp: number;
  userId?: string;
}

/**
 * Service for handling message feedback
 */
export class FeedbackService {
  private static instance: FeedbackService;
  private feedbackStore: Map<string, FeedbackData> = new Map();

  private constructor() {}

  static getInstance(): FeedbackService {
    if (!FeedbackService.instance) {
      FeedbackService.instance = new FeedbackService();
    }
    return FeedbackService.instance;
  }

  /**
   * Submit feedback for a message
   * @param feedback The feedback type (positive/negative)
   * @param messageId The message ID
   * @param runId Optional run ID from LangGraph
   * @param threadId Optional thread ID
   * @param userId Optional user ID
   */
  async submitFeedback(
    feedback: FeedbackType,
    messageId: string,
    runId?: string,
    threadId?: string,
    userId?: string,
    deploymentId?: string,
  ): Promise<void> {
    const feedbackData: FeedbackData = {
      messageId,
      runId,
      threadId,
      feedback,
      timestamp: Date.now(),
      userId,
    };

    // Store feedback locally first
    this.feedbackStore.set(messageId, feedbackData);

    console.log("📝 Feedback submitted locally:", feedbackData);

    // If we have a runId and deploymentId, try to submit to LangGraph/LangSmith
    if (runId && deploymentId) {
      console.log("🔄 Attempting to submit to LangSmith...", {
        runId,
        deploymentId,
      });
      try {
        await this.submitToLangGraph(feedbackData, deploymentId);
        console.log("✅ LangSmith submission completed successfully");
      } catch (error) {
        console.warn("⚠️ Failed to submit feedback to LangGraph:", error);
        // Continue with local storage even if remote submission fails
      }
    } else {
      console.log(
        "⚠️ Skipping LangSmith submission - missing runId or deploymentId",
        { runId, deploymentId },
      );
    }

    // Store in localStorage for persistence
    this.persistToLocalStorage();
  }

  /**
   * Submit feedback to LangSmith via API
   */
  private async submitToLangGraph(
    feedbackData: FeedbackData,
    deploymentId: string,
  ): Promise<void> {
    if (!feedbackData.runId) {
      console.warn("⚠️ Missing run ID, skipping LangSmith feedback submission");
      return;
    }

    try {
      await submitFeedbackToLangSmith(
        feedbackData.runId,
        feedbackData.feedback,
        {
          user_id: feedbackData.userId,
          message_id: feedbackData.messageId,
          thread_id: feedbackData.threadId,
          deployment_id: deploymentId,
        },
      );

      console.log("✅ Feedback submitted to LangSmith successfully");
    } catch (error) {
      console.error("❌ Failed to submit feedback to LangSmith:", error);
      throw error;
    }
  }

  /**
   * Get feedback for a message
   */
  getFeedback(messageId: string): FeedbackData | undefined {
    return this.feedbackStore.get(messageId);
  }

  /**
   * Get all feedback
   */
  getAllFeedback(): FeedbackData[] {
    return Array.from(this.feedbackStore.values());
  }

  /**
   * Persist feedback to localStorage
   */
  private persistToLocalStorage(): void {
    try {
      const feedbackArray = Array.from(this.feedbackStore.entries());
      localStorage.setItem("langgraph_feedback", JSON.stringify(feedbackArray));
    } catch (error) {
      console.warn("⚠️ Failed to persist feedback to localStorage:", error);
    }
  }

  /**
   * Load feedback from localStorage
   */
  loadFromLocalStorage(): void {
    try {
      const stored = localStorage.getItem("langgraph_feedback");
      if (stored) {
        const feedbackArray: [string, FeedbackData][] = JSON.parse(stored);
        this.feedbackStore = new Map(feedbackArray);
      }
    } catch (error) {
      console.warn("⚠️ Failed to load feedback from localStorage:", error);
    }
  }

  /**
   * Test the LangSmith feedback API with a sample submission
   */
  async testLangSmithFeedback(runId: string): Promise<boolean> {
    try {
      console.log("🧪 Testing LangSmith feedback API...");

      const testFeedbackData: FeedbackData = {
        messageId: "test-message-id",
        runId: runId,
        threadId: "test-thread-id",
        feedback: "positive",
        timestamp: Date.now(),
        userId: "test-user",
      };

      await this.submitToLangGraph(testFeedbackData, "test-deployment");

      console.log("✅ LangSmith feedback API test successful");
      return true;
    } catch (error) {
      console.error("❌ LangSmith feedback API test failed:", error);
      return false;
    }
  }

  /**
   * Test the LangGraph API to see if feedback endpoints exist
   */
  async testFeedbackAPI(deploymentId: string, runId: string): Promise<boolean> {
    try {
      const _client = createClient(deploymentId);
      console.log("🧪 Testing LangGraph feedback API...");

      // Test different potential endpoints
      const testEndpoints = [
        `/runs/${runId}/feedback`,
        `/threads/*/runs/${runId}/feedback`,
        `/feedback`,
      ];

      for (const endpoint of testEndpoints) {
        console.log("Testing endpoint: ", endpoint);
        // This would be actual testing logic
      }

      return false; // For now, assume no feedback API
    } catch (error) {
      console.error("❌ Error testing feedback API:", error);
      return false;
    }
  }
}

// Export singleton instance
export const feedbackService = FeedbackService.getInstance();
