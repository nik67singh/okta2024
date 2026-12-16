import type React from "react";
import { render, screen } from "@testing-library/react";
import Layout from "./layout";

jest.mock("next/font/google", () => ({
  Inter: jest.fn(() => ({ className: "inter" })),
}));

jest.mock("next-auth/react", () => ({
  SessionProvider: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="session-provider">{children}</div>
  ),
}));

jest.mock("next-intl", () => ({
  NextIntlClientProvider: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="next-intl-provider">{children}</div>
  ),
}));

jest.mock("nuqs/adapters/next/app", () => ({
  NuqsAdapter: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="nuqs-provider">{children}</div>
  ),
}));

jest.mock("@/providers/ReactQueryProvider", () => ({
  ReactQueryProvider: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="react-query-provider">{children}</div>
  ),
}));

jest.mock("@/providers/OdysseyAppProvider", () => ({
  __esModule: true,
  default: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="odyssey-provider">{children}</div>
  ),
}));

jest.mock("@/components/DocumentLanguage", () => ({
  DocumentLanguage: () => null,
}));

describe("root layout providers", () => {
  it("renders children inside React Query and Odyssey providers", () => {
    const ui = Layout({ children: <span data-testid="child" /> });
    const html = ui as React.ReactElement<{ children: React.ReactElement }>;
    const body = html.props.children as React.ReactElement<{
      children: React.ReactNode;
    }>;

    render(body.props.children);

    expect(screen.getByTestId("react-query-provider")).toContainElement(
      screen.getByTestId("odyssey-provider"),
    );
    expect(screen.getByTestId("odyssey-provider")).toContainElement(
      screen.getByTestId("child"),
    );
  });
});
