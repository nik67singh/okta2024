import React from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import AddDataSourceHarnessPage from "@/app/e2e/add-data-source/page";

const mockCapabilityProvider = vi.fn(
  ({ children }: { children: React.ReactNode }) => <>{children}</>,
);

vi.mock("@/providers/Auth", () => ({
  AuthProvider: ({ children }: { children: React.ReactNode }) => (
    <>{children}</>
  ),
  useAuthContext: () => ({
    isAuthenticated: true,
    user: { email: "tester@okta.com", id: "u-1", name: "Tester" },
  }),
}));

vi.mock("@/components/ui/sonner", () => ({
  Toaster: () => null,
}));

vi.mock("@/providers/Capability", () => ({
  CapabilityProvider: (props: { children: React.ReactNode }) =>
    mockCapabilityProvider(props),
}));

vi.mock("@/features/udp-rag/components/data-source-editor", () => ({
  DataSourceEditor: () => <div>Data source editor ready</div>,
}));

describe("e2e harness provider wiring", () => {
  it("wraps add-data-source harness with required providers", () => {
    render(<AddDataSourceHarnessPage />);
    expect(screen.getByText("Data source editor ready")).toBeInTheDocument();
    expect(mockCapabilityProvider).toHaveBeenCalledTimes(1);
  });
});
