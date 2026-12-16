import { fireEvent, render, screen } from "@testing-library/react";
import { DismissibleCallout } from "./atoms/DismissibleCallout";

jest.mock("@okta/odyssey-react-mui", () => ({
  Box: ({ children, component: Component = "div", testId, ...props }: any) => (
    <Component
      data-testid={testId}
      {...props}
    >
      {children}
    </Component>
  ),
  Callout: ({
    children,
    linkText,
    onLinkClick,
    role,
    severity,
    text,
    title,
  }: any) => (
    <div
      data-severity={severity}
      role={role}
    >
      {title ? <strong>{title}</strong> : null}
      {text ?? children}
      {linkText ? (
        <button
          onClick={onLinkClick}
          type="button"
        >
          {linkText}
        </button>
      ) : null}
    </div>
  ),
}));

jest.mock("@okta/odyssey-react-mui/icons", () => ({
  CloseIcon: (props: any) => <span {...props}>x</span>,
}));

describe("DismissibleCallout", () => {
  it("renders a dismissible callout with a top-right icon button", () => {
    const onClose = jest.fn();

    render(
      <DismissibleCallout
        closeLabel="Dismiss message"
        onClose={onClose}
        severity="success"
        text="Saved."
      />,
    );

    expect(screen.getByRole("status")).toHaveAttribute(
      "data-severity",
      "success",
    );
    expect(screen.getByText("Saved.")).toBeInTheDocument();

    const closeButton = screen.getByRole("button", { name: "Dismiss message" });
    expect(closeButton).toHaveStyle({
      backgroundColor: "transparent",
      border: "0",
      position: "absolute",
    });
    fireEvent.click(closeButton);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("passes a stable test id to the wrapper", () => {
    render(
      <DismissibleCallout
        severity="info"
        testId="draft-saved-callout"
        text="Saved."
      />,
    );

    expect(screen.getByTestId("draft-saved-callout")).toBeInTheDocument();
  });

  it("passes through callout link actions", () => {
    const onClose = jest.fn();
    const onLinkClick = jest.fn();

    render(
      <DismissibleCallout
        closeLabel="Dismiss message"
        linkText="Retry"
        onClose={onClose}
        onLinkClick={onLinkClick}
        role="alert"
        severity="error"
        text="Try again."
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(onLinkClick).toHaveBeenCalledTimes(1);
  });

  it("can render a static callout without a close button", () => {
    render(
      <DismissibleCallout
        severity="info"
        text="Collision checks must be performed."
      />,
    );

    expect(screen.getByRole("status")).toHaveTextContent(
      "Collision checks must be performed.",
    );
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});
