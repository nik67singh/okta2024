import { useState } from "react";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { Spacing0, Spacing1, Spacing4 } from "@okta/odyssey-design-tokens";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import { apiClient } from "@/lib/apiClient";
import type { ExpertAgentDraft } from "../types";
import { createExpertAgentNewTranslations as t } from "../translations";
import { AddExpertAgentProfileStep } from "./AddExpertAgentProfileStep";
import { addExpertAgentProfileStepStyles as styles } from "./AddExpertAgentProfileStep.styles";

jest.mock("@/lib/apiClient", () => ({
  apiClient: { skills: { nameExists: jest.fn() } },
}));

function Profile({
  skillId,
  isReadOnly = false,
}: {
  skillId?: string;
  isReadOnly?: boolean;
}) {
  const [data, updateData] = useState<ExpertAgentDraft>({
    skillName: "",
    description: "",
    categoryId: "",
    owners: [],
    selectedCollectionId: "",
    selectedToolIds: [],
    systemInstruction: "",
    utterances: [],
  });
  const context: WorkflowStepContext<ExpertAgentDraft> = {
    data,
    mode: skillId ? "edit" : "create",
    updateData: (update) =>
      updateData((previous) =>
        typeof update === "function"
          ? update(previous)
          : { ...previous, ...update },
      ),
    clearStepError: jest.fn(),
    goToStep: jest.fn(),
    markStepComplete: jest.fn(),
    setStepError: jest.fn(),
    setStepLoading: jest.fn(),
  };
  return (
    <OdysseyProvider>
      <AddExpertAgentProfileStep
        isNameAndDescriptionReadOnly={isReadOnly}
        categories={[]}
        context={context}
        errors={{}}
        onClearError={jest.fn()}
        skillId={skillId}
      />
    </OdysseyProvider>
  );
}

beforeEach(() => {
  jest.useFakeTimers();
  jest.mocked(apiClient.skills.nameExists).mockReset();
});

it("locks only name and description during checking and restores them afterwards", () => {
  const { rerender } = render(
    <Profile
      skillId="agent"
      isReadOnly
    />,
  );
  const name = screen.getByRole("textbox", {
    name: t.fields.expertAgentName(),
  });
  const description = screen.getByRole("textbox", {
    name: t.fields.description(),
  });
  for (const field of [name, description]) {
    expect(field).toHaveAttribute("readonly");
    fireEvent.change(field, { target: { value: "Should not change" } });
    expect(field).toHaveValue("");
  }
  expect(
    screen.getByRole("textbox", { name: t.fields.systemInstruction() }),
  ).not.toHaveAttribute("readonly");
  rerender(<Profile skillId="agent" />);
  expect(name).not.toHaveAttribute("readonly");
  expect(description).not.toHaveAttribute("readonly");
});
afterEach(() => {
  jest.clearAllTimers();
  jest.useRealTimers();
});

it.each([undefined, "agent-1"])(
  "shows an accessible inline duplicate error for profile %s",
  async (skillId) => {
    jest.mocked(apiClient.skills.nameExists).mockResolvedValue(true);
    render(<Profile skillId={skillId} />);
    const field = screen.getByRole("textbox", {
      name: t.fields.expertAgentName(),
    });
    fireEvent.change(field, { target: { value: "Support" } });
    await act(async () => {
      jest.advanceTimersByTime(2_000);
    });
    expect(apiClient.skills.nameExists).toHaveBeenCalledWith(
      { skill_name: "Support", exclude_skill_id: skillId },
      expect.any(AbortSignal),
    );
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription(
      `Error: ${t.validation.expertAgentNameExists()}`,
    );
    fireEvent.change(field, { target: { value: "New name" } });
    expect(
      screen.queryByText(t.validation.expertAgentNameExists()),
    ).not.toBeInTheDocument();
  },
);

it.each([undefined, "agent-1"])(
  "shows a compact accessible spinner and displays failure inline for profile %s",
  async (skillId) => {
    let reject!: (error: Error) => void;
    jest.mocked(apiClient.skills.nameExists).mockReturnValue(
      new Promise((_, fail) => {
        reject = fail;
      }),
    );
    render(<Profile skillId={skillId} />);
    const field = screen.getByRole("textbox", {
      name: t.fields.expertAgentName(),
    });
    fireEvent.change(field, { target: { value: "Support" } });
    await act(async () => {
      jest.advanceTimersByTime(2_000);
    });
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent(t.profile.checkingName());
    expect(status).toHaveStyle({
      display: "flex",
      alignItems: "center",
      margin: Spacing0,
    });
    expect(status.parentElement).toHaveStyle({ gap: Spacing1 });
    expect(styles.nameField).toMatchObject({
      "& > .MuiFormControl-root": { marginBlockEnd: Spacing0 },
    });
    const spinner = within(status).getByRole("progressbar", { hidden: true });
    expect(spinner).toHaveStyle({
      maxInlineSize: Spacing4,
      maxBlockSize: Spacing4,
    });
    expect(spinner.closest('[aria-hidden="true"]')).not.toBeNull();
    expect(field).toHaveAccessibleDescription(t.profile.checkingName());
    await act(async () => {
      reject(new Error("Offline"));
    });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(field).toHaveAccessibleDescription(
      `Error: ${t.validation.expertAgentNameCheckFailed()}`,
    );
  },
);

it("removes the spinner and status when the name is available", async () => {
  let resolve!: (exists: boolean) => void;
  jest.mocked(apiClient.skills.nameExists).mockReturnValue(
    new Promise((done) => {
      resolve = done;
    }),
  );
  render(<Profile />);
  const field = screen.getByRole("textbox", {
    name: t.fields.expertAgentName(),
  });
  fireEvent.change(field, { target: { value: "New agent" } });
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  await act(async () => {
    jest.advanceTimersByTime(2_000);
  });
  expect(screen.getByRole("status")).toBeInTheDocument();
  await act(async () => resolve(false));
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("progressbar", { hidden: true }),
  ).not.toBeInTheDocument();
  expect(field).not.toHaveAttribute("aria-describedby");
});

it("shows both the good and too vague description examples in full", () => {
  render(<Profile />);
  expect(
    screen.getByRole("img", {
      name: 'Good vs. Too Vague example: Good - "How many vacation days do I have left this year?" Too Vague - "Help me with time off"',
    }),
  ).toBeInTheDocument();
});
