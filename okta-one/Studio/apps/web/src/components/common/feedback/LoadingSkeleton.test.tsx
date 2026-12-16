import { render, screen } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { LoadingSkeleton, TableSkeleton, SkeletonShimmer } from "./index";

it("provides one named loading status and hides decorative placeholders", () => {
  const { container } = render(
    <OdysseyProvider>
      <LoadingSkeleton
        label="Loading results"
        rows={5}
      />
    </OdysseyProvider>,
  );
  expect(
    screen.getByRole("status", { name: "Loading results" }),
  ).toBeInTheDocument();
  expect(
    container.querySelectorAll(".MuiSkeleton-root[aria-hidden=true]"),
  ).toHaveLength(5);
  expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
});
it("allows a parent section to own loading announcements", () => {
  render(
    <OdysseyProvider>
      <LoadingSkeleton
        label="Loading metric"
        announce={false}
      />
    </OdysseyProvider>,
  );
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
});

it("composes a table layout with one announcement and no fake table semantics", () => {
  const { container } = render(
    <OdysseyProvider>
      <TableSkeleton
        label="Loading table"
        rows={3}
        columns={4}
      />
    </OdysseyProvider>,
  );
  expect(screen.getAllByRole("status")).toHaveLength(1);
  expect(
    screen.getByRole("status", { name: "Loading table" }),
  ).toBeInTheDocument();
  expect(container.querySelectorAll(".MuiSkeleton-root")).toHaveLength(17);
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
});

it("accepts composed layouts and keeps the primitive decorative", () => {
  const { container } = render(
    <OdysseyProvider>
      <LoadingSkeleton label="Loading profile">
        <SkeletonShimmer width="40%" />
        <SkeletonShimmer height={48} />
      </LoadingSkeleton>
    </OdysseyProvider>,
  );
  expect(container.querySelectorAll(".MuiSkeleton-root")).toHaveLength(2);
  expect(screen.getAllByRole("status")).toHaveLength(1);
});
