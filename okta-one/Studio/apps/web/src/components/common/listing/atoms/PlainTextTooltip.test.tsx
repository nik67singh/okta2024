import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { PlainTextTooltip } from "./PlainTextTooltip";

const mockMuiTooltip = jest.fn();

jest.mock("@mui/material/Tooltip", () => ({
  __esModule: true,
  default: function MockMuiTooltip(props: any) {
    const React = jest.requireActual("react");
    const { children, title } = props;
    const [isOpen, setIsOpen] = React.useState(false);
    const child = React.Children.only(children);
    mockMuiTooltip(props);

    return React.cloneElement(child, {
      onMouseEnter: (event: React.MouseEvent) => {
        child.props.onMouseEnter?.(event);
        setIsOpen(true);
      },
      onMouseLeave: (event: React.MouseEvent) => {
        child.props.onMouseLeave?.(event);
        setIsOpen(false);
      },
      children: (
        <>
          {child.props.children}
          {isOpen ? <span role="tooltip">{title}</span> : null}
        </>
      ),
    });
  },
}));

describe("PlainTextTooltip", () => {
  beforeEach(() => {
    mockMuiTooltip.mockClear();
  });

  it("uses bottom placement by default", () => {
    render(
      <PlainTextTooltip text="Full cell content">
        Cell preview
      </PlainTextTooltip>,
    );

    expect(mockMuiTooltip).toHaveBeenCalledWith(
      expect.objectContaining({ placement: "bottom" }),
    );
  });

  it("shows tooltip content when hovering plain text", async () => {
    const user = userEvent.setup();

    render(
      <PlainTextTooltip text="Full cell content">
        Cell preview
      </PlainTextTooltip>,
    );

    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();

    await user.hover(screen.getByText("Cell preview"));

    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      "Full cell content",
    );
  });
});
