import React from "react";
import { render } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider, useAuthContext } from "@/providers/Auth";

const initialSession = {
  user: {
    id: "user-1",
    email: "user@example.com",
    name: "Test User",
    image: null,
  },
  accessToken: "access-token",
  idToken: "id-token",
  groups: ["Studio Admin"],
};

const testState = vi.hoisted(() => ({
  session: {
    user: {
      id: "user-1",
      email: "user@example.com",
      name: "Test User",
      image: null,
    },
    accessToken: "access-token",
    idToken: "id-token",
    groups: ["Studio Admin"],
  },
}));

function resetProviderState() {
  testState.session = {
    ...initialSession,
    user: { ...initialSession.user },
    groups: [...initialSession.groups],
  };
}

type AuthValue = ReturnType<typeof useAuthContext>;

const authValues: AuthValue[] = [];

const captureLatestAuthValue = vi.fn((value: AuthValue) => {
  authValues.push(value);
});

vi.mock("next-auth/react", () => ({
  useSession: () => ({
    data: testState.session,
    status: "authenticated",
  }),
  signIn: vi.fn(),
  signOut: vi.fn(),
}));

function AuthConsumer() {
  captureLatestAuthValue(useAuthContext());
  return null;
}

describe("provider memoization", () => {
  beforeEach(() => {
    resetProviderState();
    authValues.length = 0;
    captureLatestAuthValue.mockClear();
  });

  it("keeps AuthProvider context value stable across equivalent rerenders", () => {
    const { rerender } = render(
      <AuthProvider>
        <AuthConsumer />
      </AuthProvider>,
    );

    rerender(
      <AuthProvider>
        <AuthConsumer />
      </AuthProvider>,
    );

    expect(authValues).toHaveLength(2);
    expect(authValues[1]).toBe(authValues[0]);
  });

  it("updates AuthProvider context value when session permissions change", () => {
    const { rerender } = render(
      <AuthProvider>
        <AuthConsumer />
      </AuthProvider>,
    );

    testState.session = {
      ...testState.session,
      groups: ["Studio Admin", "UDP Admin"],
    };

    rerender(
      <AuthProvider>
        <AuthConsumer />
      </AuthProvider>,
    );

    expect(authValues).toHaveLength(2);
    expect(authValues[1]).not.toBe(authValues[0]);
    expect(authValues[1].permissions).toEqual(["Studio Admin", "UDP Admin"]);
  });
});
