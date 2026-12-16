/**
 * AuthGuard Component Tests
 *
 * Tests for authentication guard component.
 * Validates protected content access based on auth state.
 */

import React from "react";

// Mock useAuthContext
jest.mock("@/providers/Auth", () => ({
  useAuthContext: jest.fn(),
}));

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: jest.fn(),
}));

// Mock Next.js router
jest.mock("next/navigation", () => ({
  useRouter: jest.fn(),
  usePathname: jest.fn(() => "/protected-page"),
  useSearchParams: jest.fn(() => new URLSearchParams()),
}));

import { render, screen, waitFor } from "@testing-library/react";
import { AuthGuard } from "./AuthGuard";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import { useRouter } from "next/navigation";

jest.mock("@/providers/OdysseyAppProvider", () => ({
  OdysseyAppLoadingScreen: () => <div role="status">Loading Studio</div>,
}));

const mockUseAuthContext = useAuthContext as jest.MockedFunction<
  typeof useAuthContext
>;
const mockUseCapabilityContext = useCapabilityContext as jest.MockedFunction<
  typeof useCapabilityContext
>;
const mockUseRouter = useRouter as jest.MockedFunction<typeof useRouter>;

describe("AuthGuard", () => {
  const mockRouter = {
    push: jest.fn(),
    replace: jest.fn(),
    prefetch: jest.fn(),
    back: jest.fn(),
  };

  beforeEach(() => {
    jest.clearAllMocks();
    mockUseRouter.mockReturnValue(mockRouter as any);
    mockUseCapabilityContext.mockReturnValue({
      access: { email: "test@example.com" },
      error: null,
    } as any);
  });

  describe("when auth is loading", () => {
    it("keeps the branded loading screen visible without a spinner", () => {
      mockUseAuthContext.mockReturnValue({
        isLoading: true,
        isAuthenticated: false,
        session: null,
        user: null,
        permissions: [],
        signIn: jest.fn(),
        signOut: jest.fn(),
      } as any);

      const { container } = render(
        <AuthGuard>
          <div>Protected Content</div>
        </AuthGuard>,
      );

      expect(screen.getByRole("status")).toHaveTextContent("Loading Studio");
      expect(container.querySelector(".animate-spin")).not.toBeInTheDocument();
      expect(screen.queryByText("Protected Content")).not.toBeInTheDocument();
    });
  });

  describe("when user is authenticated", () => {
    it("keeps the same loader visible until initial access resolves", () => {
      mockUseAuthContext.mockReturnValue({
        isLoading: false,
        isAuthenticated: true,
        session: null,
        user: { id: "123", email: "test@example.com" },
        permissions: [],
        signIn: jest.fn(),
        signOut: jest.fn(),
      } as any);
      mockUseCapabilityContext.mockReturnValue({
        access: null,
        error: null,
      } as any);

      render(
        <AuthGuard>
          <div>Protected Content</div>
        </AuthGuard>,
      );

      expect(screen.getByRole("status")).toHaveTextContent("Loading Studio");
      expect(screen.queryByText("Protected Content")).not.toBeInTheDocument();
    });

    it("should render protected children", () => {
      mockUseAuthContext.mockReturnValue({
        isLoading: false,
        isAuthenticated: true,
        session: {
          user: { id: "123", email: "test@example.com" },
          access_token: "token",
          permissions: [],
        },
        user: { id: "123", email: "test@example.com" },
        permissions: [],
        signIn: jest.fn(),
        signOut: jest.fn(),
      } as any);

      render(
        <AuthGuard>
          <div>Protected Content</div>
        </AuthGuard>,
      );

      expect(screen.getByText("Protected Content")).toBeInTheDocument();
    });
  });

  describe("when user is not authenticated", () => {
    it("should show redirecting UI", () => {
      mockUseAuthContext.mockReturnValue({
        isLoading: false,
        isAuthenticated: false,
        session: null,
        user: null,
        permissions: [],
        signIn: jest.fn(),
        signOut: jest.fn(),
      } as any);

      render(
        <AuthGuard>
          <div>Protected Content</div>
        </AuthGuard>,
      );

      expect(screen.getByText("Redirecting to login...")).toBeInTheDocument();
      expect(screen.queryByText("Protected Content")).not.toBeInTheDocument();
    });

    it("should redirect to signin with returnTo param", async () => {
      mockUseAuthContext.mockReturnValue({
        isLoading: false,
        isAuthenticated: false,
        session: null,
        user: null,
        permissions: [],
        signIn: jest.fn(),
        signOut: jest.fn(),
      } as any);

      render(
        <AuthGuard>
          <div>Protected Content</div>
        </AuthGuard>,
      );

      await waitFor(() => {
        expect(mockRouter.push).toHaveBeenCalledWith(
          expect.stringContaining("/signin?returnTo="),
        );
      });
    });
  });
});
