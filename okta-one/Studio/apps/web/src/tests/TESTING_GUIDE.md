# UI Testing Quick Start Guide

**Framework**: Jest 29.7.0 + React Testing Library 14.1.2  
**Architecture**: Modular test utilities (constants, factories, assertions)  
**Import**: Named exports from `@/tests`

---

## 🚀 Get Started in 2 Minutes

### 1. Create a Test File

```typescript
// src/components/MyComponent.test.tsx
import { render, screen } from "@testing-library/react";
import { MyComponent } from "./MyComponent";

describe("MyComponent", () => {
  it("should render", () => {
    render(<MyComponent />);
    expect(screen.getByText("Hello")).toBeInTheDocument();
  });
});
```

### 2. Run Tests

```bash
npm test
```

That's it! ✅

---

## 📚 Common Patterns

### Pattern 1: Simple Component

```typescript
import { render, screen } from "@testing-library/react";
import { Button } from "./Button";

describe("Button", () => {
  it("should render button", () => {
    render(<Button>Click me</Button>);
    expect(screen.getByText("Click me")).toBeInTheDocument();
  });
});
```

### Pattern 2: Component with Auth

```typescript
import { render, screen } from "@testing-library/react";
import { createTestSession } from "@/tests";
import { Dashboard } from "./Dashboard";

describe("Dashboard", () => {
  it("should show dashboard for authenticated user", () => {
    const session = createTestSession({
      user: { email: "test@example.com", name: "Test User" },
    });

    render(
      <AuthProvider session={session}>
        <Dashboard />
      </AuthProvider>
    );

    expect(screen.getByText("Dashboard")).toBeInTheDocument();
  });
});
```

### Pattern 3: Component with Mocked API

```typescript
import { render, screen, waitFor } from "@testing-library/react";
import { createTestDataSource } from "@/tests";
import { DataSourceList } from "./DataSourceList";

describe("DataSourceList", () => {
  it("should display data sources", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        items: [createTestDataSource({ name: "Source 1" })],
        total: 1,
      }),
    });

    render(<DataSourceList />);

    await waitFor(() => {
      expect(screen.getByText("Source 1")).toBeInTheDocument();
    });
  });
});
```

### Pattern 4: Form Testing

```typescript
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { LoginForm } from "./LoginForm";

describe("LoginForm", () => {
  it("should submit form with valid input", async () => {
    const user = userEvent.setup();
    const onSubmit = jest.fn();

    render(<LoginForm onSubmit={onSubmit} />);

    await user.type(screen.getByPlaceholderText("Email"), "test@example.com");
    await user.type(screen.getByPlaceholderText("Password"), "password123");
    await user.click(screen.getByText("Sign In"));

    expect(onSubmit).toHaveBeenCalledWith({
      email: "test@example.com",
      password: "password123",
    });
  });
});
```

### Pattern 5: Permission Testing

```typescript
import { render, screen } from "@testing-library/react";
import { TestUsers } from "@/tests";
import { AdminPanel } from "./AdminPanel";

describe("AdminPanel", () => {
  it("should deny access to non-admins", () => {
    const userSession = {
      user: TestUsers.BOB, // Regular user, not admin
    };

    render(
      <AuthProvider session={userSession}>
        <AdminPanel />
      </AuthProvider>
    );

    expect(screen.getByText("Access Denied")).toBeInTheDocument();
  });
});
```

---

## 🔧 Available Test Utilities

### Import Test Utilities

```typescript
// All available named exports from @/tests
import {
  // Constants
  TestUsers,
  TestGroups,
  TestRoles,
  TestPermissions,
  TestDataSources,
  TestCollections,
  TestStates,
  TestMessages,
  TestIds,
  TestTimeouts,

  // Factories
  createTestUser,
  createTestSession,
  createTestDataSource,
  createTestCollection,
  createTestBinding,
  createTestMessage,

  // Assertions
  assertVisible,
  assertHidden,
  assertDisabled,
  assertEnabled,
  assertError,
  assertSuccess,
  assertLoading,
} from "@/tests";
```

### Test Constants

```typescript
import { TestUsers, TestGroups, TestIds, TestMessages } from "@/tests";

// Test users with consistent data
TestUsers.ALICE; // { email: "alice@okta-one.example.com", name: "Alice Owner", ... }
TestUsers.BOB; // { email: "bob@okta-one.example.com", name: "Bob Manager", ... }
TestUsers.ADMIN; // { email: "admin@okta-one.example.com", role: "admin", ... }

// Test groups
TestGroups.RAG_USERS; // "okta-one-rag-users"
TestGroups.RAG_ADMINS; // "okta-one-rag-admins"

// Test IDs
TestIds.EMAIL_INPUT; // Predefined test ID constants

// Test messages
TestMessages.SAVED_SUCCESS; // "Saved successfully"
```

### Test Factories

```typescript
import {
  createTestUser,
  createTestSession,
  createTestDataSource,
  createTestCollection,
} from "@/tests";

// Create with defaults
const user = createTestUser();

// Create with overrides
const customUser = createTestUser({
  email: "custom@example.com",
  name: "Custom User",
});

const session = createTestSession({
  user: TestUsers.ALICE,
});

const dataSource = createTestDataSource({
  name: "My Data Source",
  status: "active",
});

const collection = createTestCollection({
  name: "My Collection",
});
```

### Assertion Helpers

```typescript
import {
  assertVisible,
  assertHidden,
  assertDisabled,
  assertEnabled,
  assertError,
  assertSuccess,
  assertLoading,
} from "@/tests";

// Use semantic assertions
assertVisible("Welcome"); // Check if text/element is visible
assertHidden("Admin Panel"); // Check if hidden
assertDisabled("Save Button"); // Check if disabled
assertEnabled("Delete Button"); // Check if enabled
assertError("Invalid email"); // Check for error message
assertSuccess("Saved!"); // Check for success message
assertLoading(); // Check for loading indicator
```

### React Testing Library (Direct Import)

```typescript
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// Render component
const { debug, rerender } = render(<MyComponent />);

// Query elements (recommended approaches in order)
screen.getByRole("button", { name: "Submit" }); // Most accessible
screen.getByLabelText("Email"); // For form inputs
screen.getByPlaceholderText("Enter email"); // For inputs without labels
screen.getByTestId("component-id"); // Last resort
screen.getByText("Hello World"); // For text content

// Query variants
screen.queryByText("Optional"); // Returns null if not found
await screen.findByText("Async"); // Auto-waits for element

// User interactions
const user = userEvent.setup();
await user.type(inputElement, "text");
await user.click(buttonElement);
await user.hover(element);

// Async utilities
await waitFor(() => {
  expect(screen.getByText("Loaded")).toBeInTheDocument();
});

// Debug
debug(); // Print DOM tree
```

---

## ⚡ Async/Await Testing Patterns

### Pattern: Wait for Async State Updates

```typescript
it("should load data on mount", async () => {
  global.fetch = jest.fn().mockResolvedValue({
    ok: true,
    json: async () => ({
      items: [{ id: "1", name: "Item" }],
    }),
  });

  render(<DataList />);

  // Wait for async loading to complete
  await waitFor(() => {
    expect(screen.getByText("Item")).toBeInTheDocument();
  });
});
```

### Pattern: Handle Pending States

```typescript
it("should show loading state while fetching", async () => {
  let resolveData: Function;
  global.fetch = jest.fn(
    () =>
      new Promise((resolve) => {
        resolveData = resolve;
      })
  );

  render(<DataList />);

  // Assert loading state
  expect(screen.getByText("Loading...")).toBeInTheDocument();

  // Resolve async operation
  resolveData({
    ok: true,
    json: async () => ({ items: [] }),
  });

  // Assert loaded state
  await waitFor(() => {
    expect(screen.queryByText("Loading...")).not.toBeInTheDocument();
  });
});
```

### Pattern: Cleanup After Tests

```typescript
afterEach(() => {
  jest.clearAllMocks();
});
```

---

## 🚀 Performance Testing Patterns

### Pattern: Test Render Performance

```typescript
it("should render large lists efficiently", () => {
  const items = Array.from({ length: 100 }, (_, i) => ({
    id: `item-${i}`,
    name: `Item ${i}`,
  }));

  const start = performance.now();
  render(<ItemList items={items} />);
  const duration = performance.now() - start;

  // Assert renders within acceptable time
  expect(duration).toBeLessThan(500);
  expect(screen.getByText("Item 0")).toBeInTheDocument();
});
```

### Pattern: Avoid Unnecessary Re-renders

```typescript
it("should not re-render on parent update", () => {
  const renderSpy = jest.fn();
  const Component = () => {
    renderSpy();
    return <div>Test</div>;
  };

  const { rerender } = render(<Component />);
  expect(renderSpy).toHaveBeenCalledTimes(1);

  rerender(<Component />);
  expect(renderSpy).toHaveBeenCalledTimes(1); // Should not increment
});
```

---

## 📊 Test Type Boundaries

### Unit Tests

**What**: Single component/hook in isolation  
**Setup**: Minimal mocks, no providers  
**Example**: Button component renders with correct label

```typescript
render(<Button>Click</Button>);
expect(screen.getByText("Click")).toBeInTheDocument();
```

### Integration Tests

**What**: Component with auth/API providers  
**Setup**: Mock API, Auth context, Router  
**Example**: DataSourceList loads and displays data

```typescript
render(<DataSourceList />);
await waitFor(() => {
  expect(screen.getByText("Source 1")).toBeInTheDocument();
});
```

### E2E-style Tests

**What**: Full user workflows with multiple components  
**Setup**: Mock external APIs only, use real internal routing  
**Example**: User logs in, navigates, creates item

| Type            | Speed       | Coverage | Use For                |
| --------------- | ----------- | -------- | ---------------------- |
| **Unit**        | ⚡ Fast     | Low      | Individual components  |
| **Integration** | ⚡⚡ Medium | Medium   | Features with services |
| **E2E**         | ⚡⚡⚡ Slow | High     | Critical user flows    |

---

## 🐛 Debugging Tips

### See what's rendered

```typescript
const { debug } = render(<MyComponent />);
debug(); // Prints DOM tree to console
```

### Find elements

```typescript
// By role (most accessible)
screen.getByRole("button", { name: "Submit" });

// By label (for inputs)
screen.getByLabelText("Email");

// By placeholder (for inputs)
screen.getByPlaceholderText("Enter email");

// By test ID (last resort)
screen.getByTestId("component-id");

// Query variants
screen.queryByText("Optional"); // Returns null if not found
await screen.findByText("Async"); // Auto-waits for element
```

### Async Debugging

```typescript
// Wait for element
await waitFor(() => {
  expect(screen.getByText("Loaded")).toBeInTheDocument();
});

// Find element (auto-waits)
const element = await screen.findByText("Delayed content");
```

---

## ✅ Best Practices Checklist

- [ ] Use `TestUsers` constants instead of hardcoded emails
- [ ] Use factory functions for test data
- [ ] Use semantic RTL queries: `getByRole`, `getByLabelText`
- [ ] Use `await waitFor()` for async assertions
- [ ] Use `userEvent` not `fireEvent`
- [ ] Test accessibility (use `getByRole`)
- [ ] Add descriptive test names: "should X when Y"
- [ ] Group related tests in `describe` blocks
- [ ] Use AAA pattern: Arrange, Act, Assert
- [ ] Clean up after tests (`jest.clearAllMocks()`)

---

## 🤔 FAQ

**Q: What imports do I need?**  
A: `import { render, screen, waitFor } from "@testing-library/react"` and named imports from `@/tests`

**Q: How do I use test data?**  
A: Use factories: `createTestUser()`, `createTestDataSource()`, etc.

**Q: How do I mock the API?**  
A: Mock `global.fetch` with `jest.fn().mockResolvedValue(...)`

**Q: How do I test async code?**  
A: Use `await waitFor()` to poll for conditions

**Q: How do I test forms?**  
A: Use `userEvent.setup()` then `await user.type()`, `await user.click()`

**Q: What's the difference between `waitFor` and `findBy`?**  
A: `waitFor` polls any condition, `findBy` polls for specific elements. Use `findBy` for DOM elements.

---

## 📚 Resources

- [Jest Docs](https://jestjs.io/)
- [React Testing Library](https://testing-library.com/react)
- [Testing Best Practices](https://github.com/goldbergyoni/javascript-testing-best-practices)

---

**Status**: ✅ Ready to write tests!
