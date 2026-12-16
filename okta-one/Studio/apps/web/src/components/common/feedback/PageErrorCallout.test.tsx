import { render, screen } from "@testing-library/react";
import { PageErrorCallout } from "./molecules/PageErrorCallout";

jest.mock("@okta/odyssey-react-mui", () => ({
  Box: ({ children, ...props }: any) => <div {...props}>{children}</div>,
  Callout: ({ role, severity, text, title }: any) => (
    <div
      data-severity={severity}
      role={role}
    >
      {title ? <strong>{title}</strong> : null}
      {text}
    </div>
  ),
}));

describe("PageErrorCallout", () => {
  it("announces an error alert with its title and text", () => {
    render(
      <PageErrorCallout
        text="Failed to load"
        title="Unable to load"
      />,
    );

    const alert = screen.getByRole("alert");
    expect(alert).toHaveAttribute("data-severity", "error");
    expect(alert).toHaveTextContent("Unable to load");
    expect(alert).toHaveTextContent("Failed to load");
  });

  it("renders without a title", () => {
    render(<PageErrorCallout text="Failed to load" />);

    expect(screen.getByRole("alert")).toHaveTextContent("Failed to load");
  });

  it("puts the test id on the wrapper around the alert", () => {
    render(
      <PageErrorCallout
        testId="page-error"
        text="Failed to load"
      />,
    );

    expect(screen.getByTestId("page-error")).toContainElement(
      screen.getByRole("alert"),
    );
  });
});
