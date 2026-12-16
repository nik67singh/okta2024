/**
 * LangGraph API Constants
 * Centralized configuration for consistent metadata across all LangGraph API calls
 */

export const LANGGRAPH_CONSTANTS = {
  // Hardcoded values (same across all API calls)
  GRAPH_ID: "react_agent",
  ASSISTANT_ID: "a5133e30-a744-59af-bf19-44e060d347ad",

  // Dynamic values (will be populated at runtime)
  // user_id: from Auth0 session (e.g., "auth0|68b1db303802521fee3ee485")
  // source_id: from URL params (e.g., "592d2ea8-254b-4532-a955-d4d16d76f65b")
} as const;

/**
 * Extracts a clean thread title from the first user message
 * @param message - The first message content (string or array format)
 * @param maxLength - Maximum length for the title (default: 60)
 * @returns Clean thread title string
 */
export function extractThreadTitle(
  message: any,
  maxLength: number = 60,
): string {
  try {
    let content = "";

    if (typeof message === "string") {
      content = message;
    } else if (Array.isArray(message)) {
      // Handle LangChain message format with array content
      const textContent = message
        .filter((item: any) => item && item.type === "text" && item.text)
        .map((item: any) => item.text)
        .join(" ");
      content = textContent;
    } else if (message && typeof message === "object" && message.text) {
      content = message.text;
    }

    if (!content || !content.trim()) {
      return "New conversation";
    }

    // Clean and truncate the content
    const cleaned = content.trim().replace(/\s+/g, " ");
    if (cleaned.length <= maxLength) {
      return cleaned;
    }

    // Truncate at word boundary
    const truncated = cleaned.substring(0, maxLength);
    const lastSpace = truncated.lastIndexOf(" ");
    const final =
      lastSpace > maxLength * 0.7
        ? truncated.substring(0, lastSpace)
        : truncated;

    return final + "...";
  } catch (error) {
    console.warn("Error extracting thread title:", error);
    return "New conversation";
  }
}

/**
 * Creates standardized metadata object for LangGraph API calls
 * @param userId - Dynamic Auth0 user ID
 * @param sourceId - Dynamic source UUID for multi-tenancy
 * @param additionalMetadata - Any additional metadata fields
 * @returns Standardized metadata object
 */
export function createLangGraphMetadata(
  userId: string,
  sourceId: string,
  additionalMetadata: Record<string, any> = {},
) {
  return {
    user_id: userId,
    // graph_id: LANGGRAPH_CONSTANTS.GRAPH_ID,
    source_id: sourceId,
    assistant_id: LANGGRAPH_CONSTANTS.ASSISTANT_ID,
    ...additionalMetadata,
  };
}
