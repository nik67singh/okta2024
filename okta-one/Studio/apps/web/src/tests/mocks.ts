/**
 * Test Mocks - API and Component Mocks
 *
 * Level 3 of fixture hierarchy: Mock implementations for external dependencies.
 * Enables isolated component testing without real API calls.
 *
 * Usage:
 * jest.mock('@/services/api', () => createMockApiService())
 * const mockApi = createMockApiService()
 */

// ============================================================================
// MOCK API SERVICE
// ============================================================================

export function createMockApiService() {
  return {
    // Data Sources
    createDataSource: jest.fn().mockResolvedValue({ id: "ds-001" }),
    getDataSource: jest
      .fn()
      .mockResolvedValue({ id: "ds-001", name: "Test DS" }),
    listDataSources: jest.fn().mockResolvedValue({ items: [], total: 0 }),
    updateDataSource: jest.fn().mockResolvedValue({ id: "ds-001" }),
    deleteDataSource: jest.fn().mockResolvedValue({}),
    archiveDataSource: jest
      .fn()
      .mockResolvedValue({ id: "ds-001", status: "archived" }),

    // Collections
    createCollection: jest.fn().mockResolvedValue({ id: "col-001" }),
    getCollection: jest
      .fn()
      .mockResolvedValue({ id: "col-001", name: "Test Col" }),
    listCollections: jest.fn().mockResolvedValue({ items: [], total: 0 }),
    updateCollection: jest.fn().mockResolvedValue({ id: "col-001" }),
    deleteCollection: jest.fn().mockResolvedValue({}),
    transitionCollection: jest
      .fn()
      .mockResolvedValue({ id: "col-001", status: "active" }),

    // Bindings
    upsertBinding: jest.fn().mockResolvedValue({ id: "bind-001" }),
    deleteBinding: jest.fn().mockResolvedValue({}),
    listBindings: jest.fn().mockResolvedValue({ items: [], total: 0 }),

    // Documents
    listDocuments: jest.fn().mockResolvedValue({ items: [], total: 0 }),
    getDocument: jest.fn().mockResolvedValue({ id: "doc-001" }),
    getDocumentChunks: jest.fn().mockResolvedValue({ items: [], total: 0 }),

    // Chat
    sendMessage: jest
      .fn()
      .mockResolvedValue({ id: "msg-001", content: "Response" }),
    listMessages: jest.fn().mockResolvedValue({ items: [], total: 0 }),
    createChatSession: jest.fn().mockResolvedValue({ id: "chat-001" }),
    getChatSession: jest
      .fn()
      .mockResolvedValue({ id: "chat-001", messages: [] }),
  };
}

// ============================================================================
// MOCK AUTH SERVICE
// ============================================================================

export function createMockAuthService() {
  return {
    login: jest.fn().mockResolvedValue({
      token: "test-token",
      user: { id: "user-1", email: "test@example.com" },
    }),
    logout: jest.fn().mockResolvedValue({}),
    register: jest
      .fn()
      .mockResolvedValue({ token: "test-token", user: { id: "user-1" } }),
    refreshToken: jest.fn().mockResolvedValue({ token: "new-token" }),
    getCurrentUser: jest
      .fn()
      .mockResolvedValue({ id: "user-1", email: "test@example.com" }),
    verifyEmail: jest.fn().mockResolvedValue({}),
    resetPassword: jest.fn().mockResolvedValue({}),
  };
}

// ============================================================================
// MOCK ROUTER
// ============================================================================

export function createMockRouter() {
  return {
    push: jest.fn(),
    replace: jest.fn(),
    prefetch: jest.fn(),
    back: jest.fn(),
    forward: jest.fn(),
    refresh: jest.fn(),
    pathname: "/",
    query: {},
    asPath: "/",
  };
}

// ============================================================================
// MOCK SESSION
// ============================================================================

export function createMockSession(overrides = {}) {
  return {
    user: {
      id: "user-1",
      email: "test@example.com",
      name: "Test User",
      role: "user" as const,
    },
    isAuthenticated: true,
    token: "test-token",
    expiresAt: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
    ...overrides,
  };
}

// ============================================================================
// MOCK NOTIFICATION SERVICE
// ============================================================================

export function createMockNotificationService() {
  return {
    showSuccess: jest.fn(),
    showError: jest.fn(),
    showWarning: jest.fn(),
    showInfo: jest.fn(),
    dismiss: jest.fn(),
    dismissAll: jest.fn(),
  };
}

// ============================================================================
// MOCK LOGGER
// ============================================================================

export function createMockLogger() {
  return {
    debug: jest.fn(),
    info: jest.fn(),
    warn: jest.fn(),
    error: jest.fn(),
    trace: jest.fn(),
  };
}

// ============================================================================
// MOCK STORAGE
// ============================================================================

export function createMockStorage() {
  const store: Record<string, string> = {};

  return {
    getItem: jest.fn((key: string) => store[key] || null),
    setItem: jest.fn((key: string, value: string) => {
      store[key] = value;
    }),
    removeItem: jest.fn((key: string) => {
      delete store[key];
    }),
    clear: jest.fn(() => {
      Object.keys(store).forEach((key) => delete store[key]);
    }),
  };
}

// ============================================================================
// MOCK HTTP CLIENT
// ============================================================================

export function createMockHttpClient() {
  return {
    get: jest.fn().mockResolvedValue({ status: 200, data: {} }),
    post: jest.fn().mockResolvedValue({ status: 201, data: {} }),
    put: jest.fn().mockResolvedValue({ status: 200, data: {} }),
    patch: jest.fn().mockResolvedValue({ status: 200, data: {} }),
    delete: jest.fn().mockResolvedValue({ status: 204 }),
    request: jest.fn().mockResolvedValue({ status: 200, data: {} }),
  };
}

// ============================================================================
// MOCK CONTEXT VALUE
// ============================================================================

export function createMockContextValue<T>(overrides: Partial<T> = {}) {
  return {
    ...overrides,
  } as T;
}
