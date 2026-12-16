import React from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it, vi } from "vitest";

import { DEFAULT_DATA } from "@/features/udp-rag/components/data-source-editor/constants";
import type { WizardData } from "@/features/udp-rag/components/data-source-editor/types";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import { StepDataOwnership } from "@/features/udp-rag/components/data-source-editor/steps/data-ownership";
import { apiClient } from "@/lib/apiClient";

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

function renderStep(
  data: WizardData = {
    ...DEFAULT_DATA,
    ownerEmails: ["uthaiah.bb@okta.com", "jane.doe@okta.com"],
  },
) {
  const updateData = vi.fn();
  const context = {
    data,
    updateData,
  } as unknown as WorkflowStepContext<WizardData>;
  render(
    <StepDataOwnership
      context={context}
      errors={{}}
    />,
  );
  return { updateData };
}

describe("StepDataOwnership", () => {
  it("renders the shared ownership table for data source owners", async () => {
    renderStep();

    expect(
      screen.queryByRole("heading", { name: "Data Ownership" }),
    ).not.toBeInTheDocument();
    // The table fills in after its data view mounts, so wait for the rows.
    expect(await screen.findByText("uthaiah.bb@okta.com")).toBeInTheDocument();
    expect(screen.getByText("jane.doe@okta.com")).toBeInTheDocument();
    expect(screen.getByText("Owners (2)")).toBeInTheDocument();
    expect(screen.getByText("Primary owner")).toBeInTheDocument();
  });

  it("adds a new owner from the directory and appends it after the existing owners", async () => {
    const user = userEvent.setup();
    const { updateData } = renderStep();

    // The dialog opens from the step's Add control, and its lookup queries the
    // directory, so the search is stubbed with one matching user.
    vi.spyOn(apiClient.users, "useSearch").mockReturnValue({
      data: {
        users: [
          {
            email: "new.owner@okta.com",
            fullName: "New Owner",
          },
        ],
      },
      isFetching: false,
      isError: false,
    } as unknown as ReturnType<typeof apiClient.users.useSearch>);

    await user.click(screen.getByRole("button", { name: "Add" }));
    await user.type(screen.getByLabelText("Owner email address"), "new.owner");
    await user.click(await screen.findByRole("option", { name: /New Owner/ }));
    await user.click(screen.getByRole("button", { name: "Add owners" }));

    expect(updateData).toHaveBeenLastCalledWith({
      ownerEmails: [
        "uthaiah.bb@okta.com",
        "jane.doe@okta.com",
        "new.owner@okta.com",
      ],
    });
  });
});
