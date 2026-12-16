/**
 * Test Constants - Central Source of Truth
 *
 * Level 1 of fixture hierarchy: All hardcoded test values.
 * Prevents typos, improves maintainability, enables easy bulk changes.
 *
 * Usage:
 * import { TestUsers, TestGroups, TestRoles, TestPermissions } from '@/tests'
 * const user = TestUsers.ALICE
 */

// ============================================================================
// TEST USERS
// ============================================================================

export class TestUsers {
  /** Primary test user - Data source owner */
  static readonly ALICE = {
    id: "user-alice-001",
    email: "alice@okta-one.example.com",
    name: "Alice Owner",
    role: "admin" as const,
  };

  /** Secondary test user - Collection manager */
  static readonly BOB = {
    id: "user-bob-002",
    email: "bob@okta-one.example.com",
    name: "Bob Manager",
    role: "user" as const,
  };

  /** Tertiary test user - Limited access */
  static readonly CHARLIE = {
    id: "user-charlie-003",
    email: "charlie@okta-one.example.com",
    name: "Charlie Viewer",
    role: "user" as const,
  };

  /** Admin user - Full system access */
  static readonly ADMIN = {
    id: "user-admin-000",
    email: "admin@okta-one.example.com",
    name: "Admin User",
    role: "admin" as const,
  };

  /** Guest user - No permissions */
  static readonly GUEST = {
    id: "user-guest-999",
    email: "guest@okta-one.example.com",
    name: "Guest User",
    role: "user" as const,
  };
}

// ============================================================================
// TEST GROUPS
// ============================================================================

export class TestGroups {
  static readonly RAG_USERS = "okta-one-rag-users";
  static readonly RAG_ADMINS = "okta-one-rag-admins";
  static readonly DATA_SCIENTISTS = "data-scientists";
  static readonly ENGINEERS = "engineers";
  static readonly ANALYSTS = "business-analysts";
}

// ============================================================================
// TEST ROLES
// ============================================================================

export class TestRoles {
  static readonly OWNER = "owner";
  static readonly EDITOR = "editor";
  static readonly VIEWER = "viewer";
  static readonly ADMIN = "admin";
}

// ============================================================================
// TEST PERMISSIONS
// ============================================================================

export class TestPermissions {
  static readonly READ = "read";
  static readonly WRITE = "write";
  static readonly DELETE = "delete";
  static readonly ADMIN = "admin";
}

// ============================================================================
// TEST DATA SOURCES
// ============================================================================

export class TestDataSources {
  static readonly CUSTOMER_DATA = {
    id: "ds-customer-001",
    name: "Customer Database",
    description: "Production customer data source",
    type: "database" as const,
    owner: TestUsers.ALICE.email,
  };

  static readonly PRODUCT_DATA = {
    id: "ds-product-002",
    name: "Product Catalog",
    description: "Product information and specifications",
    type: "database" as const,
    owner: TestUsers.BOB.email,
  };

  static readonly DOCUMENT_STORE = {
    id: "ds-docs-003",
    name: "Internal Documentation",
    description: "Company documentation and knowledge base",
    type: "document" as const,
    owner: TestUsers.ADMIN.email,
  };
}

// ============================================================================
// TEST COLLECTIONS
// ============================================================================

export class TestCollections {
  static readonly PRIMARY = {
    id: "col-primary-001",
    name: "Primary Collection",
    description: "Main RAG collection",
    owner: TestUsers.ALICE.email,
  };

  static readonly SECONDARY = {
    id: "col-secondary-002",
    name: "Secondary Collection",
    description: "Backup collection",
    owner: TestUsers.BOB.email,
  };

  static readonly PUBLIC = {
    id: "col-public-003",
    name: "Public Collection",
    description: "Publicly accessible collection",
    owner: TestUsers.ADMIN.email,
  };
}

// ============================================================================
// TEST STATES
// ============================================================================

export class TestStates {
  static readonly DRAFT = "draft";
  static readonly ACTIVE = "active";
  static readonly ARCHIVED = "archived";
  static readonly PENDING = "pending";
  static readonly ERROR = "error";
}

// ============================================================================
// TEST API RESPONSES
// ============================================================================

export class TestApiResponses {
  static readonly SUCCESS = { status: 200, message: "Success" };
  static readonly CREATED = { status: 201, message: "Created" };
  static readonly BAD_REQUEST = { status: 400, error: "Bad Request" };
  static readonly UNAUTHORIZED = { status: 401, error: "Unauthorized" };
  static readonly FORBIDDEN = { status: 403, error: "Forbidden" };
  static readonly NOT_FOUND = { status: 404, error: "Not Found" };
  static readonly CONFLICT = { status: 409, error: "Conflict" };
  static readonly SERVER_ERROR = {
    status: 500,
    error: "Internal Server Error",
  };
}

// ============================================================================
// TEST MESSAGES
// ============================================================================

export class TestMessages {
  static readonly PERMISSION_DENIED =
    "You do not have permission to access this resource";
  static readonly NOT_FOUND = "Resource not found";
  static readonly INVALID_INPUT = "Please check your input and try again";
  static readonly SAVED_SUCCESS = "Changes saved successfully";
  static readonly DELETED_SUCCESS = "Item deleted successfully";
  static readonly ERROR_OCCURRED = "An error occurred. Please try again.";
}

// ============================================================================
// TEST IDS
// ============================================================================

export class TestIds {
  static readonly AUTH_GUARD = "auth-guard";
  static readonly SIGN_IN_FORM = "signin-form";
  static readonly EMAIL_INPUT = "email-input";
  static readonly PASSWORD_INPUT = "password-input";
  static readonly SUBMIT_BUTTON = "submit-button";
  static readonly LOADING_SPINNER = "loading-spinner";
  static readonly ERROR_MESSAGE = "error-message";
  static readonly SUCCESS_MESSAGE = "success-message";
  static readonly TOAST_CONTAINER = "toast-container";
  static readonly DATA_SOURCE_LIST = "data-source-list";
  static readonly COLLECTION_LIST = "collection-list";
  static readonly CHAT_WINDOW = "chat-window";
  static readonly CHAT_INPUT = "chat-input";
  static readonly MESSAGE_ITEM = "message-item";
}

// ============================================================================
// TEST TIMEOUTS
// ============================================================================

export class TestTimeouts {
  static readonly SHORT = 100;
  static readonly MEDIUM = 500;
  static readonly LONG = 1000;
  static readonly VERY_LONG = 3000;
}
