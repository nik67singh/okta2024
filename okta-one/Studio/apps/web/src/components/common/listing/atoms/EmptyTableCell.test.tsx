import { render, screen } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { EmptyTableCell } from "./EmptyTableCell";

it("centers a missing table value", () => {
  render(
    <OdysseyProvider>
      <EmptyTableCell placeholder="-" />
    </OdysseyProvider>,
  );

  expect(screen.getByText("-")).toHaveStyle({
    textAlign: "center",
    width: "100%",
  });
});
