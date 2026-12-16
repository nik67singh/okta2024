import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";

import type { SkillResponse } from "@/lib/apiClient";
import { translate } from "@/locales/translator";
import { SelectAgentsDrawer } from "./SelectAgentsDrawer";

const skill = (id: string, name: string, status = "active"): SkillResponse => ({
  created_at: "2026-09-25",
  skill_description: "Support",
  skill_id: id,
  skill_name: name,
  status,
  updated_at: "2026-09-25",
});

const mockQuery: { data?: SkillResponse[]; isPending: boolean } = {
  data: [],
  isPending: false,
};

jest.mock("@/lib/apiClient", () => ({
  apiClient: { skills: { useList: () => mockQuery } },
}));
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({ owns: () => false }),
}));
// The table needs Next navigation and is covered by its own tests. Here it exposes the rows it
// is given and the selection it is told to show, which is what the drawer is responsible for.
jest.mock("@/components/common/listing/organisms/ListingTableSection", () => ({
  ListingTableSection: ({ config }: any) => {
    const rows = config.source.selectRows(config.source.useList().data ?? []);
    return (
      <ul>
        {rows.map((row: any) => (
          <li
            data-selected={String(
              Boolean(config.selection.selectedRowIds[row.skill_id]),
            )}
            key={row.skill_id}
          >
            {row.skill_name}
          </li>
        ))}
      </ul>
    );
  },
}));

function setup(selectedSkillIds: string[]) {
  const onApply = jest.fn();
  render(
    <OdysseyProvider>
      <SelectAgentsDrawer
        isOpen
        onApply={onApply}
        onClose={jest.fn()}
        selectedSkillIds={new Set(selectedSkillIds)}
      />
    </OdysseyProvider>,
  );
  return { onApply, user: userEvent.setup() };
}

const applyLabel = () =>
  translate("studio.evalNew.playSelectAgentsDrawer.apply");

describe("SelectAgentsDrawer", () => {
  beforeEach(() => {
    // jsdom has no ResizeObserver, which the selected-tags list uses to detect overflow.
    global.ResizeObserver = class {
      observe() {}
      unobserve() {}
      disconnect() {}
    };
    mockQuery.data = [
      skill("a", "Active agent"),
      skill("old", "Retired agent", "deactivated"),
    ];
  });

  it("does not apply a restored agent that has since been deactivated", async () => {
    const { onApply, user } = setup(["a", "old"]);

    await user.click(await screen.findByRole("button", { name: applyLabel() }));

    expect(onApply).toHaveBeenCalledTimes(1);
    expect([...onApply.mock.calls[0][0]]).toEqual(["a"]);
  });

  it("shows no row or tag for the deactivated agent", async () => {
    setup(["old"]);

    await screen.findByText("Active agent", { selector: "li" });
    expect(screen.queryByText("Retired agent")).not.toBeInTheDocument();
  });

  it("keeps restored ids the list does not mention", async () => {
    const { onApply, user } = setup(["a", "not-in-list"]);

    await user.click(await screen.findByRole("button", { name: applyLabel() }));

    expect([...onApply.mock.calls[0][0]].sort()).toEqual(["a", "not-in-list"]);
  });

  it("does not discard a restored selection while the list is unavailable", async () => {
    mockQuery.data = undefined;
    const { onApply, user } = setup(["old", "a"]);

    await user.click(await screen.findByRole("button", { name: applyLabel() }));

    await waitFor(() => expect(onApply).toHaveBeenCalled());
    expect([...onApply.mock.calls[0][0]].sort()).toEqual(["a", "old"]);
  });

  it("applies more than 20 coworker skills", async () => {
    const selectedIds = Array.from(
      { length: 21 },
      (_, index) => `skill-${index}`,
    );
    const { onApply, user } = setup(selectedIds);

    await user.click(await screen.findByRole("button", { name: applyLabel() }));

    expect(onApply).toHaveBeenCalledTimes(1);
    expect([...onApply.mock.calls[0][0]]).toEqual(selectedIds);
  });
});
