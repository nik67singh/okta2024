/**
 * LangSmith environment configuration
 */

// Access client-side environment variables
const getClientEnvVar = (key: string): string | undefined => {
  // In Next.js, NEXT_PUBLIC_ variables are available on the client
  if (typeof window !== "undefined") {
    // Runtime access to environment variables
    return (globalThis as any).process?.env?.[key];
  }
  return undefined;
};

export interface LangSmithConfig {
  apiKey: string;
  host: string;
  tenantId: string;
  projectId: string;
}

export function getLangSmithConfig(): LangSmithConfig | null {
  // Get API key from environment - this should be available as NEXT_PUBLIC_LANGSMITH_API_KEY
  const apiKey = getClientEnvVar("NEXT_PUBLIC_LANGSMITH_API_KEY");

  if (!apiKey) {
    console.warn("⚠️ NEXT_PUBLIC_LANGSMITH_API_KEY not found in environment");
    return null;
  }

  // LangSmith configuration from your tracing URL
  return {
    apiKey,
    host: "internal-ad50e603c504642e088eea02d56516ce-723967597.us-west-2.elb.amazonaws.com",
    tenantId: "936d66dd-2960-4a6f-8ea0-87cc9ad6622f",
    projectId: "32364273-f55f-488d-95a0-89cb1c1098f2",
  };
}

/**
 * Submit feedback to LangSmith API
 */
export async function submitFeedbackToLangSmith(
  runId: string,
  feedback: "positive" | "negative",
  metadata: Record<string, any> = {},
): Promise<void> {
  const config = getLangSmithConfig();

  if (!config) {
    throw new Error("LangSmith configuration not available");
  }

  // Try multiple possible endpoint structures
  const endpoints = [
    `http://${config.host}/api/v1/feedback`,
    `http://${config.host}/feedback`,
    `http://${config.host}/api/feedback`,
    `http://${config.host}/o/${config.tenantId}/api/v1/feedback`,
    `http://${config.host}/api/v1/runs/${runId}/feedback`,
    `https://${config.host}/api/v1/feedback`,
    `https://${config.host}/feedback`,
  ];

  const feedbackPayload = {
    run_id: runId,
    key: "user_feedback",
    score: feedback === "positive" ? 1 : 0,
    value: feedback,
    comment: `User ${feedback} feedback from Open Agent Platform`,
    feedback_source: {
      type: "app",
      metadata: {
        ...metadata,
        timestamp: Date.now(),
      },
    },
  };

  console.log("📤 Feedback Payload:", feedbackPayload);

  let lastError: Error | null = null;
  let lastResponse: Response | null = null;

  for (const endpoint of endpoints) {
    try {
      console.log("🧪 Trying LangSmith endpoint: ", endpoint);

      const headers = {
        "Content-Type": "application/json",
        Authorization: `Bearer ${config.apiKey}`,
        "x-tenant-id": config.tenantId,
        Accept: "application/json",
      };

      console.log("📋 Request Headers:", {
        ...headers,
        Authorization: `Bearer ${config.apiKey.substring(0, 20)}...`,
      });

      const response = await fetch(endpoint, {
        method: "POST",
        headers,
        body: JSON.stringify(feedbackPayload),
      });

      lastResponse = response;

      console.log(
        `📥 Response Status: ${response.status} ${response.statusText}`,
      );
      console.log(
        `📥 Response Headers:`,
        Object.fromEntries(response.headers.entries()),
      );

      if (response.ok) {
        const responseData = await response.json();
        console.log(
          "Feedback successfully submitted to LangSmith via",
          endpoint,
          responseData,
        );
        return;
      } else {
        const errorText = await response.text();
        console.log(
          `❌ Failed with endpoint ${endpoint}: ${response.status} ${response.statusText}`,
        );
        console.log(`❌ Error Response Body:`, errorText);
        lastError = new Error(
          `HTTP ${response.status}: ${response.statusText} - ${errorText}`,
        );
      }
    } catch (error) {
      console.log("Network Error with endpoint", endpoint, error);
      lastError = error as Error;
    }
  }

  // If we get here, all endpoints failed
  console.error("🚨 All LangSmith endpoints failed!");
  console.error("🚨 Last Response:", lastResponse);
  console.error("🚨 Last Error:", lastError);

  throw new Error(
    `All LangSmith endpoints failed. Last error: ${lastError?.message}`,
  );
}
