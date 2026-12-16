import React, { useEffect, useState } from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import { DefineOwnershipStep } from "@/components/common/ownership/DefineOwnershipStep";
import { createExpertAgentNewTranslations } from "@/features/skills/components/create-expert-agent-new/translations";
import type { ExpertAgentDraft } from "@/features/skills/components/create-expert-agent-new/types";

vi.mock("@/providers/Auth", () => ({
  useAuthContext: () => ({ user: { email: "primary@okta.com" } }),
}));

vi.mock("@okta/odyssey-react-mui", () => ({
  Box: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  Button: ({ label }: { label: string }) => <button>{label}</button>,
  Heading4: ({ children }: { children: React.ReactNode }) => (
    <h4>{children}</h4>
  ),
  MenuButton: () => null,
  MenuItem: () => null,
  Status: ({ label }: { label: string }) => <span>{label}</span>,
}));

vi.mock("@okta/odyssey-react-mui/labs", () => ({
  DataView: ({
    getData,
    isRowSelectionDisabled,
  }: {
    getData: (options: {
      page: number;
      resultsPerPage: number;
    }) => Promise<{ id: string; name: string; isPrimary: boolean }[]>;
    isRowSelectionDisabled: (row: { isPrimary: boolean }) => boolean;
  }) => {
    const [rows, setRows] = useState<
      { id: string; name: string; isPrimary: boolean }[]
    >([]);
    useEffect(() => {
      void getData({ page: 1, resultsPerPage: 10 }).then(setRows);
    }, [getData]);
    return rows.map((row) => (
      <label key={row.id}>
        <input
          type="checkbox"
          disabled={isRowSelectionDisabled(row)}
        />
        {row.name}
      </label>
    ));
  },
}));

vi.mock("@/components/common/feedback", () => ({
  DismissibleCallout: () => null,
}));

vi.mock(
  "@/features/skills/components/create-expert-agent-new/steps/AddOwnersDialog",
  () => ({
    AddOwnersDialog: () => null,
  }),
);

vi.mock(
  "@/features/skills/components/create-expert-agent-new/translations",
  () => ({
    createExpertAgentNewTranslations: {
      ownership: {
        add: () => "Add",
        columns: { email: () => "Email", name: () => "Name" },
        description: () => "Owners",
        ownersDescription: () => "Owners",
        ownersTitle: () => "Owners",
        primary: () => "Primary owner",
        remove: () => "Remove",
        search: () => "Search",
        title: () => "Define ownership",
      },
    },
  }),
);

describe("DefineOwnershipStep", () => {
  it.each(["create", "edit"] as const)(
    "disables primary owner selection in %s mode",
    async (mode) => {
      const context = {
        data: {
          owners: [
            {
              id: "primary",
              name: "Primary",
              email: "primary@okta.com",
              isCreator: true,
            },
            {
              id: "secondary",
              name: "Secondary",
              email: "secondary@okta.com",
            },
          ],
        },
        mode,
        updateData: vi.fn(),
      } as unknown as WorkflowStepContext<ExpertAgentDraft>;

      render(
        <DefineOwnershipStep
          copy={createExpertAgentNewTranslations.ownership}
          onOwnersChange={context.updateData as never}
          owners={context.data.owners}
        />,
      );

      expect(
        await screen.findByRole("checkbox", { name: "Primary" }),
      ).toBeDisabled();
      expect(screen.getByRole("checkbox", { name: "Secondary" })).toBeEnabled();
    },
  );
});
