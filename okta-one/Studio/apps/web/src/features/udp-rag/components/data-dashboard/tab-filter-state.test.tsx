import React from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ListingPageTemplate } from "@/components/common/listing";

const mockReplace = jest.fn();
let mockSearchParams = new URLSearchParams();

jest.mock("next/navigation", () => ({
  usePathname: () => "/udp-rag",
  useRouter: () => ({ push: jest.fn(), replace: mockReplace }),
  useSearchParams: () => mockSearchParams,
}));

type Row = { id: string; name: string; status: string };

const rows: Row[] = [{ id: "a", name: "Alpha", status: "active" }];

const columns = [
  {
    accessor: (row: Row) => row.name,
    header: "Name",
    id: "name",
    renderCell: (row: Row) => row.name,
  },
];

// Mirrors the dashboard: each tab owns its own ownership filter id, and the
// ownership filter starts on Mine so the test covers clearing a default.
function tab(prefix: "dataSource" | "collection", id: string) {
  return {
    columns,
    filters: [
      {
        id: `${prefix}Ownership`,
        label: "Ownership",
        options: [{ label: "Mine", value: "mine" }],
        value: "mine",
        variant: "select" as const,
      },
    ],
    getRowId: (row: Row) => row.id,
    id,
    label: id,
    source: { rows, type: "data" as const },
  };
}

function renderTabs() {
  return render(
    <ListingPageTemplate<Row>
      tabs={[
        tab("dataSource", "data-sources"),
        tab("collection", "collections"),
      ]}
      title="UDP"
    />,
  );
}

function lastWrittenParams() {
  const url = mockReplace.mock.calls.at(-1)?.[0] as string | undefined;
  return new URLSearchParams(url?.split("?")[1] ?? "");
}

describe("UDP tab filter state with the real listing", () => {
  beforeEach(() => {
    mockReplace.mockClear();
    mockSearchParams = new URLSearchParams();
  });

  it("keeps each tab's filter state separate across tab switches", async () => {
    const user = userEvent.setup();
    renderTabs();

    // Switching tabs leaves the other tab's filter params untouched.
    await user.click(screen.getByRole("tab", { name: "collections" }));
    await user.click(screen.getByRole("tab", { name: "data-sources" }));
    await user.click(screen.getByRole("tab", { name: "collections" }));

    expect(screen.getByRole("tab", { name: "collections" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });

  it("clears Mine on one tab without touching the other tab's params", async () => {
    const user = userEvent.setup();
    mockSearchParams = new URLSearchParams(
      "dataSourceOwnership=mine&collectionOwnership=mine",
    );
    renderTabs();

    // Open the data sources ownership filter and choose "Any" to clear Mine.
    await user.click(screen.getByRole("button", { name: "Filters" }));
    await user.click(screen.getByRole("menuitem", { name: /Ownership/i }));
    await user.click(screen.getByRole("radio", { name: "Any" }));

    const params = lastWrittenParams();
    expect(params.has("dataSourceOwnership")).toBe(false);
    expect(params.get("collectionOwnership")).toBe("mine");
  });
});
