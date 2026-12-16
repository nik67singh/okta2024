import React from "react";
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { TopNav } from "@/components/top-nav";
import { UDP_RAG_ADMIN_GROUP } from "@/lib/rag-groups";

const navState = vi.hoisted(() => ({
  pathname: "/",
  permissions: [] as string[],
  isSuperAdmin: false,
}));

vi.mock("next/navigation", () => ({
  usePathname: () => navState.pathname,
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("@/providers/Auth", () => ({
  useAuthContext: () => ({
    user: {
      displayName: "Test User",
      email: "test@example.com",
      avatarUrl: "",
      companyName: "Okta",
    },
    permissions: navState.permissions,
    signOut: vi.fn(),
    isAuthenticated: true,
  }),
}));

vi.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({
    isSuperAdmin: navState.isSuperAdmin,
  }),
}));

vi.mock("@/components/top-nav/nav-user", () => ({
  NavUser: () => <button type="button">Test User</button>,
}));

describe("TopNav", () => {
  it("shows only the routes exposed in the active Studio top navigation", () => {
    navState.pathname = "/coworker-skills";
    navState.permissions = [];
    navState.isSuperAdmin = false;

    render(<TopNav />);

    const nav = screen.getByRole("navigation");

    expect(
      within(nav).getByRole("link", { name: /dashboard/i }),
    ).toHaveAttribute("href", "/");
    expect(
      within(nav).getByRole("link", { name: /coworker skills/i }),
    ).toHaveAttribute("href", "/coworker-skills");
    expect(within(nav).getByRole("link", { name: /tools/i })).toHaveAttribute(
      "href",
      "/tools",
    );
    expect(within(nav).getByRole("link", { name: /^data$/i })).toHaveAttribute(
      "href",
      "/rag",
    );
    expect(within(nav).getByRole("link", { name: /test/i })).toHaveAttribute(
      "href",
      "/play",
    );

    expect(within(nav).queryByRole("link", { name: /chat/i })).toBeNull();
    expect(
      within(nav).queryByRole("link", { name: /agents \(legacy\)/i }),
    ).toBeNull();
    expect(
      within(nav).getByRole("link", { name: /unstructured data/i }),
    ).toHaveAttribute("href", "/udp-rag");
    expect(
      within(nav).queryByRole("link", { name: /test udp rag/i }),
    ).toBeNull();
  });

  it("shows Unstructured Data for all authenticated users, but TEST UDP RAG only for admin group members", () => {
    navState.pathname = "/udp-rag";
    navState.permissions = [UDP_RAG_ADMIN_GROUP];
    navState.isSuperAdmin = false;

    render(<TopNav />);

    const nav = screen.getByRole("navigation");

    expect(
      within(nav).getByRole("link", { name: /unstructured data/i }),
    ).toHaveAttribute("href", "/udp-rag");
    expect(
      within(nav).getByRole("link", { name: /test udp rag/i }),
    ).toHaveAttribute("href", "/test-rag");
  });

  it("marks nested routes active under their visible parent menu item", () => {
    navState.pathname = "/coworker-skills/create";
    navState.permissions = [];
    navState.isSuperAdmin = false;

    render(<TopNav />);

    expect(screen.getByRole("link", { name: /coworker skills/i })).toHaveClass(
      "bg-accent",
    );
    expect(screen.getByRole("link", { name: /dashboard/i })).not.toHaveClass(
      "bg-accent",
    );
  });
});
