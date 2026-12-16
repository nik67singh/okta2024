import React from "react";
import { render, screen } from "@testing-library/react";

import OdysseyAppProvider, {
  OdysseyAppLoadingScreen,
} from "./OdysseyAppProvider";

type DynamicOptions = {
  loading: () => React.ReactElement;
  ssr: boolean;
};

jest.mock("next/dynamic", () => {
  const React = jest.requireActual<typeof import("react")>("react");

  return {
    __esModule: true,
    default: jest.fn((_loader: unknown, options: DynamicOptions) => {
      globalThis.__odysseyDynamicOptions = options;

      return function MockDynamicOdysseyProvider({
        children,
        ...props
      }: {
        children: React.ReactNode;
      }) {
        globalThis.__odysseyProviderProps = props;

        return React.createElement(
          "div",
          { "data-testid": "odyssey-provider" },
          children,
        );
      };
    }),
  };
});

declare global {
  var __odysseyDynamicOptions: DynamicOptions | undefined;
  var __odysseyProviderProps: Record<string, unknown> | undefined;
}

describe("OdysseyAppProvider", () => {
  beforeEach(() => {
    globalThis.__odysseyProviderProps = undefined;
  });

  it("renders children inside the Odyssey provider with English translations", () => {
    render(
      <OdysseyAppProvider>
        <span data-testid="child">Ready</span>
      </OdysseyAppProvider>,
    );

    expect(screen.getByTestId("odyssey-provider")).toContainElement(
      screen.getByTestId("child"),
    );
    expect(globalThis.__odysseyProviderProps).toEqual(
      expect.objectContaining({
        hasCssBaseline: true,
        hasScopedCssBaseline: false,
        languageCode: "en",
        translationOverrides: expect.objectContaining({
          en: expect.any(Object),
        }),
      }),
    );
  });

  it("shows the branded loader while the Odyssey provider loads", () => {
    expect(globalThis.__odysseyDynamicOptions).toEqual(
      expect.objectContaining({ ssr: false }),
    );

    render(globalThis.__odysseyDynamicOptions?.loading());

    expect(
      screen.getByRole("status", { name: "Loading Okta One Studio" }),
    ).toHaveTextContent("Loading...");
  });
});

describe("OdysseyAppLoadingScreen", () => {
  it("renders an accessible loading state", () => {
    render(<OdysseyAppLoadingScreen />);

    expect(
      screen.getByRole("status", { name: "Loading Okta One Studio" }),
    ).toHaveTextContent("Loading...");
  });
});
