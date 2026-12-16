import React, { act, useState } from "react";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import {
  OwnershipSection,
  toOwnershipPayload,
  type OwnershipUser,
} from "@/features/skills/components/ownership-section";

const TEST_OWNERS: OwnershipUser[] = [
  {
    id: "adam-hochman",
    name: "Adam Hochman",
    email: "adam.hochman@okta.com",
    isCreator: true,
  },
  {
    id: "justin-bell",
    name: "Justin Bell",
    email: "justin.bell@okta.com",
  },
  {
    id: "emily-chen",
    name: "Emily Chen",
    email: "emily.chen@okta.com",
  },
  {
    id: "michael-rivera",
    name: "Michael Rivera",
    email: "michael.rivera@okta.com",
  },
  {
    id: "sophia-patel",
    name: "Sophia Patel",
    email: "sophia.patel@okta.com",
  },
  {
    id: "david-kim",
    name: "David Kim",
    email: "david.kim@okta.com",
  },
  {
    id: "olivia-martinez",
    name: "Olivia Martinez",
    email: "olivia.martinez@okta.com",
  },
  {
    id: "james-smith",
    name: "James Smith",
    email: "james.smith@okta.com",
  },
  {
    id: "ava-wilson",
    name: "Ava Wilson",
    email: "ava.wilson@okta.com",
  },
];

const TEST_EDIT_OWNERS: OwnershipUser[] = [
  {
    id: "victoria-garcia",
    name: "Victoria Garcia",
    email: "victoria.garcia@okta.com",
    isCreator: true,
  },
  {
    id: "adam-hochman",
    name: "Adam Hochman",
    email: "adam.hochman@okta.com",
  },
  {
    id: "emily-chen",
    name: "Emily Chen",
    email: "emily.chen@okta.com",
  },
];

beforeAll(() => {
  if (!HTMLElement.prototype.hasPointerCapture) {
    HTMLElement.prototype.hasPointerCapture = () => false;
  }
  if (!HTMLElement.prototype.setPointerCapture) {
    HTMLElement.prototype.setPointerCapture = () => {};
  }
  if (!HTMLElement.prototype.releasePointerCapture) {
    HTMLElement.prototype.releasePointerCapture = () => {};
  }
  if (!HTMLElement.prototype.scrollIntoView) {
    HTMLElement.prototype.scrollIntoView = () => {};
  }
});

afterEach(() => {
  vi.useRealTimers();
});

function ControlledOwnershipSection({
  initialOwners = TEST_OWNERS,
  onChange,
}: {
  initialOwners?: OwnershipUser[];
  onChange?: (owners: OwnershipUser[]) => void;
}) {
  const [owners, setOwners] = useState(initialOwners);
  return (
    <OwnershipSection
      owners={owners}
      onOwnersChange={(nextOwners) => {
        setOwners(nextOwners);
        onChange?.(nextOwners);
      }}
    />
  );
}

describe("OwnershipSection", () => {
  it("renders owners in a table", () => {
    render(<ControlledOwnershipSection />);

    expect(
      screen.getByRole("heading", { name: "Define ownership" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Owners (9)")).toBeInTheDocument();
    expect(
      screen.getByRole("columnheader", { name: /owner name/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("columnheader", { name: /email address/i }),
    ).toBeInTheDocument();
    expect(screen.getByText("Adam Hochman")).toBeInTheDocument();
    expect(screen.getByText("adam.hochman@okta.com")).toBeInTheDocument();
    expect(screen.getByText("Primary owner")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Remove Adam Hochman" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("checkbox", { name: "Select Adam Hochman" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("checkbox", { name: "Select Adam Hochman" }),
    ).toHaveClass("bg-muted", "border-muted-foreground/30");
    expect(
      screen.getByRole("checkbox", { name: "Select Justin Bell" }),
    ).toBeEnabled();
  });

  it("validates required owner email input", async () => {
    const user = userEvent.setup();
    render(<ControlledOwnershipSection />);

    await user.click(screen.getByRole("button", { name: "Add" }));

    expect(
      screen.getByText("Enter at least one owner email address."),
    ).toBeInTheDocument();
  });

  it("requires an @okta.com email address when adding an owner", async () => {
    const user = userEvent.setup();
    render(<ControlledOwnershipSection />);

    await user.type(
      screen.getByLabelText("Owner email address"),
      "jane@example.com",
    );
    await user.click(screen.getByRole("button", { name: "Add" }));

    expect(
      screen.getByText("Enter valid @okta.com email addresses."),
    ).toBeInTheDocument();
    expect(screen.queryByText("Jane Doe")).not.toBeInTheDocument();
  });

  it("shows an error when adding an owner whose email already exists", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<ControlledOwnershipSection onChange={onChange} />);

    await user.type(
      screen.getByLabelText("Owner email address"),
      "adam.hochman@okta.com",
    );
    await user.click(screen.getByRole("button", { name: "Add" }));

    expect(
      screen.getByText("This owner is already added."),
    ).toBeInTheDocument();
    expect(screen.getByText("Owners (9)")).toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });

  it("adds an owner from the email field", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<ControlledOwnershipSection onChange={onChange} />);

    await user.type(
      screen.getByLabelText("Owner email address"),
      "jane.doe@okta.com",
    );
    await user.click(screen.getByRole("button", { name: "Add" }));

    expect(screen.getByText("Owners (10)")).toBeInTheDocument();
    expect(
      screen.getByText("jane.doe@okta.com has been added."),
    ).toBeInTheDocument();

    const rows = screen.getAllByRole("row");
    expect(within(rows[1]).getByText("Adam Hochman")).toBeInTheDocument();
    expect(within(rows[2]).getByText("Jane Doe")).toBeInTheDocument();
    expect(within(rows[3]).getByText("Justin Bell")).toBeInTheDocument();
    expect(onChange).toHaveBeenLastCalledWith(
      expect.arrayContaining([
        expect.objectContaining({
          name: "Jane Doe",
          email: "jane.doe@okta.com",
        }),
      ]),
    );
  });

  it("adds multiple owners and derives names from email addresses", async () => {
    const user = userEvent.setup();
    render(<ControlledOwnershipSection />);

    await user.type(
      screen.getByLabelText("Owner email address"),
      "james.bond@okta.com, amarjeet@okta.com",
    );
    await user.click(screen.getByRole("button", { name: "Add" }));

    expect(screen.getByText("Owners (11)")).toBeInTheDocument();
    expect(screen.getByText("James Bond")).toBeInTheDocument();
    expect(screen.getByText("james.bond@okta.com")).toBeInTheDocument();
    expect(screen.getByText("Amarjeet")).toBeInTheDocument();
    expect(screen.getByText("amarjeet@okta.com")).toBeInTheDocument();
  });

  it("dismisses the owner added banner", async () => {
    const user = userEvent.setup();
    render(<ControlledOwnershipSection />);

    await user.type(
      screen.getByLabelText("Owner email address"),
      "jane.doe@okta.com",
    );
    await user.click(screen.getByRole("button", { name: "Add" }));
    await user.click(
      screen.getByRole("button", { name: "Dismiss success message" }),
    );

    expect(
      screen.queryByText("jane.doe@okta.com has been added."),
    ).not.toBeInTheDocument();
  });

  it("auto-dismisses success banner after a few seconds", async () => {
    vi.useFakeTimers();
    render(<ControlledOwnershipSection />);

    fireEvent.change(screen.getByLabelText("Owner email address"), {
      target: { value: "jane.doe@okta.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    expect(
      screen.getByText("jane.doe@okta.com has been added."),
    ).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(4000);
    });

    expect(
      screen.queryByText("jane.doe@okta.com has been added."),
    ).not.toBeInTheDocument();
  });

  it("removes selected owners with the bulk remove action", async () => {
    const user = userEvent.setup();
    render(<ControlledOwnershipSection />);

    await user.click(
      screen.getByRole("checkbox", { name: "Select Justin Bell" }),
    );
    await user.click(screen.getByRole("button", { name: "Remove" }));

    expect(screen.getByText("Owners (8)")).toBeInTheDocument();
    expect(screen.queryByText("Justin Bell")).not.toBeInTheDocument();
    expect(
      screen.getByText("justin.bell@okta.com has been removed."),
    ).toBeInTheDocument();
  });

  it("does not select or remove creator owners when selecting all visible rows", async () => {
    const user = userEvent.setup();
    render(<ControlledOwnershipSection />);

    await user.click(
      screen.getByRole("checkbox", { name: "Select visible owners" }),
    );
    await user.click(screen.getByRole("button", { name: "Remove" }));

    expect(screen.getByText("Owners (1)")).toBeInTheDocument();
    expect(screen.getByText("Adam Hochman")).toBeInTheDocument();
    expect(screen.getByText("Primary owner")).toBeInTheDocument();
  });

  it("removes a single owner from the row trash action", async () => {
    const user = userEvent.setup();
    render(<ControlledOwnershipSection />);

    await user.click(screen.getByRole("button", { name: "Remove Emily Chen" }));

    expect(screen.getByText("Owners (8)")).toBeInTheDocument();
    expect(screen.queryByText("Emily Chen")).not.toBeInTheDocument();
    expect(
      screen.getByText("emily.chen@okta.com has been removed."),
    ).toBeInTheDocument();
  });

  it("shows an empty table state when search has no matching owners", async () => {
    const user = userEvent.setup();
    render(<ControlledOwnershipSection />);

    await user.type(
      screen.getByRole("textbox", { name: "Search owners" }),
      "not-a-person",
    );

    expect(screen.getByText("No owners found")).toBeInTheDocument();
    expect(
      screen.getByText("Try a different name or email address."),
    ).toBeInTheDocument();
  });

  it("supports changing rows per page", async () => {
    const user = userEvent.setup();
    render(<ControlledOwnershipSection />);

    const rowsPerPageSelect = screen.getByRole("combobox", {
      name: "Rows per page",
    });
    await user.click(rowsPerPageSelect);
    await user.click(screen.getByRole("option", { name: "5" }));

    expect(screen.getByText("1-5 of 9 rows")).toBeInTheDocument();
    expect(screen.queryByText("David Kim")).not.toBeInTheDocument();
  });

  it("can render edit-mode owners from parent state", () => {
    render(<ControlledOwnershipSection initialOwners={TEST_EDIT_OWNERS} />);

    expect(screen.getByText("Owners (3)")).toBeInTheDocument();
    const victoriaRow = screen.getByText("Victoria Garcia").closest("tr");
    expect(victoriaRow).not.toBeNull();
    expect(within(victoriaRow!).getByText("Primary owner")).toBeInTheDocument();
  });

  it("dedupes duplicate owner emails and keeps the primary owner row", () => {
    render(
      <ControlledOwnershipSection
        initialOwners={[
          ...TEST_EDIT_OWNERS,
          {
            id: "victoria-garcia-copy",
            name: "Victoria Garcia",
            email: "victoria.garcia@okta.com",
          },
        ]}
      />,
    );

    expect(screen.getByText("Owners (3)")).toBeInTheDocument();
    expect(screen.getAllByText("victoria.garcia@okta.com")).toHaveLength(1);

    const victoriaRow = screen.getByText("Victoria Garcia").closest("tr");
    expect(victoriaRow).not.toBeNull();
    expect(within(victoriaRow!).getByText("Primary owner")).toBeInTheDocument();
  });

  it("serializes owners into the API payload shape", () => {
    expect(toOwnershipPayload(TEST_EDIT_OWNERS)).toEqual([
      "victoria.garcia@okta.com",
      "adam.hochman@okta.com",
      "emily.chen@okta.com",
    ]);
  });
});
