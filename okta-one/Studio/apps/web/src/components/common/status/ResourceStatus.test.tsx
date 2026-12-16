import { render, screen } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { ResourceStatus } from "./ResourceStatus";

describe("ResourceStatus", () => {
  it.each([
    ["Pending", "warning"],
    ["Draft", "default"],
    ["Active", "success"],
    ["Failed", "error"],
    ["Staging", "info"],
    ["Deactivated", "warning"],
  ])("renders the %s lifecycle status", (label, severity) => {
    render(
      <OdysseyProvider>
        <ResourceStatus
          label={label}
          status={label}
        />
      </OdysseyProvider>,
    );

    const status = screen.getByText(label.toUpperCase()).closest("div");
    expect(status).toBeVisible();
    expect(status).toHaveClass(
      `MuiChip-color${severity[0].toUpperCase()}${severity.slice(1)}`,
    );
  });

  it("uses the safe default severity for an unknown status", () => {
    render(
      <OdysseyProvider>
        <ResourceStatus
          label="Future status"
          status="future_status"
          testId="future-status"
        />
      </OdysseyProvider>,
    );

    expect(screen.getByText("FUTURE STATUS")).toBeVisible();
    expect(document.querySelector('[data-se="future-status"]')).toHaveClass(
      "MuiChip-colorDefault",
    );
  });

  it.each([
    ["-", "-"],
    ["", ""],
    ["-", null],
  ])("renders an empty %s status without a pill", (label, status) => {
    const { container } = render(
      <OdysseyProvider>
        <ResourceStatus
          label={label}
          status={status}
        />
      </OdysseyProvider>,
    );

    expect(container).toHaveTextContent("-");
    expect(container.querySelector(".MuiChip-root")).not.toBeInTheDocument();
  });
});
