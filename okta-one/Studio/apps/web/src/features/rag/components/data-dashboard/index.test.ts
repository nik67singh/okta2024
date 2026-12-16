import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DataDashboard } from "./index";

let mockIsSuperAdmin = false;

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({
    isSuperAdmin: mockIsSuperAdmin,
  }),
}));

jest.mock("next/dynamic", () => {
  return () => {
    return function MockDynamicComponent() {
      return null;
    };
  };
});

jest.mock("sonner", () => ({
  toast: {
    success: jest.fn(),
    error: jest.fn(),
  },
}));

describe("RAG DataDashboard RBAC edit controls", () => {
  const mockFetch = jest.fn();
  global.fetch = mockFetch;

  const collectionsResponse = [
    {
      id: "col-1",
      name: "HR Collection",
      description: "HR docs",
      status: "ready",
      details: [
        {
          id: "ds-1",
          datasource_type: "confluence",
          datasource_name: "HR Space",
          status: "ready",
        },
      ],
    },
  ];

  beforeEach(() => {
    jest.clearAllMocks();
    mockFetch.mockResolvedValue({
      ok: true,
      status: 200,
      json: jest.fn().mockResolvedValue(collectionsResponse),
    });
  });

  it("hides data source edit button for non-super-admin", async () => {
    mockIsSuperAdmin = false;

    render(React.createElement(DataDashboard));

    await waitFor(() => {
      expect(screen.getByText("HR Collection")).toBeInTheDocument();
    });

    expect(
      screen.queryByRole("button", { name: "Edit parent collection" }),
    ).not.toBeInTheDocument();
  });

  it("shows data source edit button for super-admin", async () => {
    mockIsSuperAdmin = true;

    render(React.createElement(DataDashboard));

    await waitFor(() => {
      expect(screen.getByText("HR Collection")).toBeInTheDocument();
    });

    expect(
      screen.getByRole("button", { name: "Edit parent collection" }),
    ).toBeInTheDocument();
  });

  it("hides collection edit button for non-super-admin", async () => {
    mockIsSuperAdmin = false;

    render(React.createElement(DataDashboard));

    await waitFor(() => {
      expect(screen.getByText("Collections")).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: "Collections" }));

    await waitFor(() => {
      expect(screen.getByText("HR Collection")).toBeInTheDocument();
    });

    expect(
      screen.queryByRole("button", { name: "Edit collection" }),
    ).not.toBeInTheDocument();
  });

  it("shows collection edit button for super-admin", async () => {
    mockIsSuperAdmin = true;

    render(React.createElement(DataDashboard));

    await waitFor(() => {
      expect(screen.getByText("Collections")).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: "Collections" }));

    await waitFor(() => {
      expect(screen.getByText("HR Collection")).toBeInTheDocument();
    });

    expect(
      screen.getByRole("button", { name: "Edit collection" }),
    ).toBeInTheDocument();
  });
});
