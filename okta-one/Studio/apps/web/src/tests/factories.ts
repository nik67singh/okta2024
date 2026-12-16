/**
 * Test Factories - Parametrizable Test Data
 *
 * Level 2 of fixture hierarchy: Factory functions for creating test objects.
 * Enables flexible test data generation with sensible defaults.
 *
 * Usage:
 * const user = createTestUser({ email: 'custom@test.com' })
 * const ds = createTestDataSource({ owner: TestUsers.BOB.email })
 */

import {
  TestUsers,
  TestDataSources,
  TestCollections,
  TestStates,
} from "./constants";

// ============================================================================
// USER FACTORY
// ============================================================================

export interface TestUserOptions {
  id?: string;
  email?: string;
  name?: string;
  role?: "admin" | "user" | "viewer";
}

export function createTestUser(overrides: TestUserOptions = {}) {
  const defaults = TestUsers.ALICE;
  return {
    id: overrides.id ?? defaults.id,
    email: overrides.email ?? defaults.email,
    name: overrides.name ?? defaults.name,
    role: overrides.role ?? defaults.role,
  };
}

// ============================================================================
// SESSION / AUTH FACTORY
// ============================================================================

export interface TestSessionOptions {
  user?: TestUserOptions;
  isAuthenticated?: boolean;
  token?: string;
}

export function createTestSession(overrides: TestSessionOptions = {}) {
  const user = createTestUser(overrides.user);
  return {
    user,
    isAuthenticated: overrides.isAuthenticated ?? true,
    token: overrides.token ?? `token-${user.id}`,
    expiresAt: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
  };
}

// ============================================================================
// DATA SOURCE FACTORY
// ============================================================================

export interface TestDataSourceOptions {
  id?: string;
  name?: string;
  description?: string;
  type?: string;
  owner?: string;
  status?: string;
  createdAt?: string;
  updatedAt?: string;
  metadata?: Record<string, any>;
}

export function createTestDataSource(overrides: TestDataSourceOptions = {}) {
  const defaults = TestDataSources.CUSTOMER_DATA;
  const now = new Date().toISOString();
  return {
    id: overrides.id ?? defaults.id,
    name: overrides.name ?? defaults.name,
    description: overrides.description ?? defaults.description,
    type: overrides.type ?? defaults.type,
    owner: overrides.owner ?? defaults.owner,
    status: overrides.status ?? TestStates.ACTIVE,
    createdAt: overrides.createdAt ?? now,
    updatedAt: overrides.updatedAt ?? now,
    metadata: overrides.metadata ?? {},
  };
}

// ============================================================================
// COLLECTION FACTORY
// ============================================================================

export interface TestCollectionOptions {
  id?: string;
  name?: string;
  description?: string;
  owner?: string;
  status?: string;
  dataSourceIds?: string[];
  createdAt?: string;
  updatedAt?: string;
  metadata?: Record<string, any>;
}

export function createTestCollection(overrides: TestCollectionOptions = {}) {
  const defaults = TestCollections.PRIMARY;
  const now = new Date().toISOString();
  return {
    id: overrides.id ?? defaults.id,
    name: overrides.name ?? defaults.name,
    description: overrides.description ?? defaults.description,
    owner: overrides.owner ?? defaults.owner,
    status: overrides.status ?? TestStates.ACTIVE,
    dataSourceIds: overrides.dataSourceIds ?? [],
    createdAt: overrides.createdAt ?? now,
    updatedAt: overrides.updatedAt ?? now,
    metadata: overrides.metadata ?? {},
  };
}

// ============================================================================
// BINDING FACTORY
// ============================================================================

export interface TestBindingOptions {
  id?: string;
  collectionId?: string;
  consumerId?: string;
  role?: string;
  createdAt?: string;
  updatedAt?: string;
}

export function createTestBinding(overrides: TestBindingOptions = {}) {
  const now = new Date().toISOString();
  return {
    id: overrides.id ?? `binding-${Date.now()}`,
    collectionId: overrides.collectionId ?? TestCollections.PRIMARY.id,
    consumerId: overrides.consumerId ?? TestUsers.BOB.id,
    role: overrides.role ?? "editor",
    createdAt: overrides.createdAt ?? now,
    updatedAt: overrides.updatedAt ?? now,
  };
}

// ============================================================================
// MESSAGE FACTORY
// ============================================================================

export interface TestMessageOptions {
  id?: string;
  content?: string;
  role?: "user" | "assistant";
  timestamp?: string;
  metadata?: Record<string, any>;
}

export function createTestMessage(overrides: TestMessageOptions = {}) {
  const now = new Date().toISOString();
  return {
    id: overrides.id ?? `msg-${Date.now()}`,
    content: overrides.content ?? "Test message",
    role: overrides.role ?? "user",
    timestamp: overrides.timestamp ?? now,
    metadata: overrides.metadata ?? {},
  };
}

// ============================================================================
// CHAT SESSION FACTORY
// ============================================================================

export interface TestChatSessionOptions {
  id?: string;
  title?: string;
  messages?: ReturnType<typeof createTestMessage>[];
  userId?: string;
  createdAt?: string;
  updatedAt?: string;
}

export function createTestChatSession(overrides: TestChatSessionOptions = {}) {
  const now = new Date().toISOString();
  return {
    id: overrides.id ?? `chat-${Date.now()}`,
    title: overrides.title ?? "Test Chat Session",
    messages: overrides.messages ?? [],
    userId: overrides.userId ?? TestUsers.ALICE.id,
    createdAt: overrides.createdAt ?? now,
    updatedAt: overrides.updatedAt ?? now,
  };
}

// ============================================================================
// NOTIFICATION / TOAST FACTORY
// ============================================================================

export interface TestNotificationOptions {
  id?: string;
  message?: string;
  type?: "success" | "error" | "warning" | "info";
  duration?: number;
  action?: string;
}

export function createTestNotification(
  overrides: TestNotificationOptions = {},
) {
  return {
    id: overrides.id ?? `notif-${Date.now()}`,
    message: overrides.message ?? "Test notification",
    type: overrides.type ?? "info",
    duration: overrides.duration ?? 3000,
    action: overrides.action,
  };
}

// ============================================================================
// FORM DATA FACTORY
// ============================================================================

export interface TestFormDataOptions {
  email?: string;
  password?: string;
  name?: string;
  description?: string;
}

export function createTestFormData(overrides: TestFormDataOptions = {}) {
  return {
    email: overrides.email ?? TestUsers.ALICE.email,
    password: overrides.password ?? "TestPassword123!",
    name: overrides.name ?? "Test Item",
    description: overrides.description ?? "Test description",
  };
}
