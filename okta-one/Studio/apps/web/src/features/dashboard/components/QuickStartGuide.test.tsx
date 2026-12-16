import { fireEvent, render, screen } from "@testing-library/react";

import { QuickStartGuide } from "./QuickStartGuide";

describe("QuickStartGuide", () => {
  const open = jest.spyOn(window, "open").mockImplementation(() => null);

  beforeEach(() => open.mockClear());

  it("shows the guide and opens the external guide in a new tab", () => {
    render(<QuickStartGuide />);

    expect(
      screen.getByRole("region", { name: "Quick Start Guide" }),
    ).toBeInTheDocument();
    expect(document.querySelector("img")).toHaveAttribute(
      "src",
      "/images/figma/coworker-icon.svg",
    );

    fireEvent.click(screen.getByRole("button", { name: "Check it out" }));

    expect(open).toHaveBeenCalledWith(
      "https://oktainc.atlassian.net/wiki/spaces/tdieng/pages/1068663947/Okta+One+Studio+Quick+Start+Guide",
      "_blank",
      "noopener,noreferrer",
    );
  });
});
