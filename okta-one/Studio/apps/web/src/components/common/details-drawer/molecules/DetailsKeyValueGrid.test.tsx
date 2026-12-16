import { render, screen, within } from "@testing-library/react";
import { Spacing2, Spacing4 } from "@okta/odyssey-design-tokens";

import { DetailsKeyValueItem } from "../atoms/DetailsKeyValueItem";
import { detailsKeyValueStyles } from "../details-key-value.styles";
import { DetailsKeyValueGrid } from "./DetailsKeyValueGrid";

jest.mock("@okta/odyssey-react-mui", () => ({
  Box: ({ children, component: Component = "div", sx: _sx, ...props }: any) => (
    <Component {...props}>{children}</Component>
  ),
}));

describe("DetailsKeyValueGrid", () => {
  it("renders semantic label-value pairs", () => {
    render(
      <DetailsKeyValueGrid>
        <DetailsKeyValueItem
          label="Description"
          value="Handles compliance questions."
        />
        <DetailsKeyValueItem
          label="Status"
          value={<span>Draft</span>}
        />
      </DetailsKeyValueGrid>,
    );

    const descriptionLabel = screen.getByText("Description");
    const statusLabel = screen.getByText("Status");
    const list = descriptionLabel.closest("dl");

    expect(list).toBeInTheDocument();
    expect(descriptionLabel.closest("dt")).toBeInTheDocument();
    expect(statusLabel.closest("dt")).toBeInTheDocument();
    expect(
      within(list as HTMLElement).getByText("Handles compliance questions."),
    ).toBeInTheDocument();
    expect(within(list as HTMLElement).getByText("Draft")).toBeInTheDocument();
  });

  it("supports a full-width label-value item", () => {
    render(
      <DetailsKeyValueGrid>
        <DetailsKeyValueItem
          label="Owners"
          span="full"
          value="Sandeep Deolkar, owner name 1, owner name 2"
        />
      </DetailsKeyValueGrid>,
    );

    expect(screen.getByText("Owners").closest("dt")).toBeInTheDocument();
    expect(
      screen.getByText("Sandeep Deolkar, owner name 1, owner name 2"),
    ).toBeInTheDocument();
  });

  it("keeps readable spacing between label-value pairs", () => {
    expect(detailsKeyValueStyles.grid).toEqual(
      expect.objectContaining({
        columnGap: Spacing4,
        rowGap: Spacing4,
      }),
    );
    expect(detailsKeyValueStyles.item).toEqual(
      expect.objectContaining({ gap: Spacing2 }),
    );
  });
});
