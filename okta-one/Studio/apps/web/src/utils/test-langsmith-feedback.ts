/**
 * Test utility for LangSmith feedback integration
 *
 * This file provides utilities to test the LangSmith feedback integration
 * You can use these in the browser console or create a test component
 */

import { feedbackService } from "@/services/feedback";
import {
  submitFeedbackToLangSmith,
  getLangSmithConfig,
} from "@/lib/environment/langsmith";

// Test data
const TEST_RUN_ID = "test-run-" + Date.now();
const TEST_MESSAGE_ID = "test-message-" + Date.now();

/**
 * Test 1: Check LangSmith configuration
 */
export async function testLangSmithConfig() {
  console.log("🧪 Testing LangSmith Configuration...");

  const config = getLangSmithConfig();
  if (config) {
    console.log("✅ LangSmith config loaded:", {
      hasApiKey: !!config.apiKey,
      apiKeyPreview: config.apiKey.substring(0, 20) + "...",
      host: config.host,
      tenantId: config.tenantId,
      projectId: config.projectId,
    });
    return true;
  } else {
    console.error("❌ LangSmith config not available");
    return false;
  }
}

/**
 * Test 2: Test direct LangSmith API call
 */
export async function testDirectLangSmithAPI() {
  console.log("🧪 Testing Direct LangSmith API...");

  try {
    await submitFeedbackToLangSmith(TEST_RUN_ID, "positive", {
      test: true,
      message_id: TEST_MESSAGE_ID,
    });
    console.log("✅ Direct LangSmith API test passed");
    return true;
  } catch (error) {
    console.error("❌ Direct LangSmith API test failed:", error);
    return false;
  }
}

/**
 * Test 3: Test feedback service integration
 */
export async function testFeedbackService() {
  console.log("🧪 Testing Feedback Service...");

  try {
    await feedbackService.submitFeedback(
      "positive",
      TEST_MESSAGE_ID,
      TEST_RUN_ID,
      "test-thread-id",
      "test-user-id",
      "test-deployment-id",
    );
    console.log("✅ Feedback service test passed");
    return true;
  } catch (error) {
    console.error("❌ Feedback service test failed:", error);
    return false;
  }
}

/**
 * Test 4: Test feedback service LangSmith test method
 */
export async function testFeedbackServiceLangSmith() {
  console.log("🧪 Testing Feedback Service LangSmith method...");

  try {
    const result = await feedbackService.testLangSmithFeedback(TEST_RUN_ID);
    if (result) {
      console.log("✅ Feedback service LangSmith test passed");
      return true;
    } else {
      console.warn("⚠️ Feedback service LangSmith test returned false");
      return false;
    }
  } catch (error) {
    console.error("❌ Feedback service LangSmith test failed:", error);
    return false;
  }
}

/**
 * Run all tests
 */
export async function runAllFeedbackTests() {
  console.log("🚀 Running all LangSmith feedback integration tests...\n");

  const results = {
    config: await testLangSmithConfig(),
    directAPI: await testDirectLangSmithAPI(),
    feedbackService: await testFeedbackService(),
    feedbackServiceLangSmith: await testFeedbackServiceLangSmith(),
  };

  console.log("\n📊 Test Results Summary:");
  Object.entries(results).forEach(([testName, passed]) => {
    console.log(
      `${passed ? "✅" : "❌"} ${testName}: ${passed ? "PASSED" : "FAILED"}`,
    );
  });

  const allPassed = Object.values(results).every((result) => result);
  console.log(
    `\n${allPassed ? "🎉" : "⚠️"} Overall: ${allPassed ? "ALL TESTS PASSED" : "SOME TESTS FAILED"}`,
  );

  return results;
}

// Browser console helper
if (typeof window !== "undefined") {
  (window as any).langSmithFeedbackTests = {
    testLangSmithConfig,
    testDirectLangSmithAPI,
    testFeedbackService,
    testFeedbackServiceLangSmith,
    runAllFeedbackTests,
  };

  console.log(
    "🔧 LangSmith feedback tests available on window.langSmithFeedbackTests",
  );
}
