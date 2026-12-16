/**
 * Test Infrastructure for UDP RAG UI
 *
 * Centralized test utilities, constants, factories, and helpers.
 * Similar to Python's conftest.py for API tests.
 *
 * Modules:
 * - constants.ts: TestUsers, TestData, TestGroups
 * - factories.ts: createTestUser, createTestDataSource, etc.
 * - mocks.ts: createMockApi, createMockRouter, etc.
 * - assertions.ts: assertVisible, assertError, etc.
 *
 * Usage:
 * import { TestUsers, createTestUser, assertVisible } from '@/tests'
 */

export * from "./constants";
export * from "./factories";
export * from "./mocks";
export * from "./assertions";
