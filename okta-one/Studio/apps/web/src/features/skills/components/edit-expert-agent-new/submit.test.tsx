import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import type {
  WorkflowStepperTemplateProps,
  WorkflowStepContext,
} from "@/components/common/workflow-stepper";
import { apiClient } from "@/lib/apiClient";
import type { SkillResponse } from "@/lib/apiClient";
import type { ExpertAgentDraft } from "../create-expert-agent-new/types";
import { EditExpertAgentNew } from "./index";
import { draftFromSkill } from "./draft-adapter";

const mockPush = jest.fn();
jest.mock("next-navigation-guard", () => ({
  useNavigationGuard: () => ({
    active: false,
    accept: jest.fn(),
    reject: jest.fn(),
  }),
}));
const mockQueryClient = {
  invalidateQueries: jest.fn().mockResolvedValue(undefined),
};
const mockCheckCollisions = jest.fn();
const mockCheckTools = jest.fn();
const mockWorkflowStepper = jest.fn();
const mockUpdateData = jest.fn();
let mockDraftChanges: Partial<ExpertAgentDraft> = {};
let mockActiveStep = "review";

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
  useSearchParams: () => new URLSearchParams(`step=${mockActiveStep}`),
}));
jest.mock("@tanstack/react-query", () => ({
  useQueryClient: () => mockQueryClient,
}));
jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    skills: {
      useListCategories: () => ({ data: [] }),
      getPrompt: jest.fn(),
      update: jest.fn(),
      checkCollisions: jest.fn(),
      addTool: jest.fn(),
      removeTool: jest.fn(),
    },
    tools: { useList: () => ({ data: [] }) },
  },
}));
jest.mock("@/features/collections/useAllCollections", () => ({
  useAllCollections: () => ({ collections: [] }),
}));
jest.mock("../skill-form/udp-tool-gate", () => ({
  useUdpToolGate: () => ({ check: mockCheckTools, dialog: null }),
}));
jest.mock("../skill-form/utterance-collision-gate", () => ({
  useUtteranceCollisionGate: () => ({
    check: mockCheckCollisions,
    checking: false,
    dialog: null,
  }),
}));
jest.mock("../create-expert-agent-new/steps", () => ({
  AddExpertAgentProfileStep: () => null,
  ChooseDataCollectionsStep: () => null,
  ChooseMcpToolsStep: () => null,
  DefineOwnershipStep: () => null,
}));
jest.mock("./EditUtterancesStep", () => ({
  EditUtterancesStep: ({
    persistedUtterances,
  }: {
    persistedUtterances: unknown;
  }) => (
    <output aria-label="Persisted utterances">
      {JSON.stringify(persistedUtterances)}
    </output>
  ),
}));
jest.mock("./ReviewAndSubmitStep", () => ({
  ReviewAndSubmitStep: () => <div>Review values</div>,
}));
jest.mock("@/components/common/workflow-stepper", () => ({
  WorkflowStepperSkeleton: () => <div role="status">Loading agent</div>,
  workflowStepperTranslations: {
    actions: {
      next: () => "Next",
      previous: () => "Previous",
      retry: () => "Retry",
    },
    errors: { title: () => "Error" },
  },
  WorkflowStepperSkeleton: () => <div>Loading…</div>,
  WorkflowStepperTemplate: ({
    header,
    initialData,
    finalStepAction,
    isCompleteDisabled,
    onComplete,
    steps,
    labels,
    mode,
    navigation,
    activeStepId,
  }: WorkflowStepperTemplateProps<ExpertAgentDraft>) => {
    mockWorkflowStepper({ mode, navigation, finalStepAction });
    const data = { ...initialData, ...mockDraftChanges };
    const context: WorkflowStepContext<ExpertAgentDraft> = {
      data,
      mode: "edit",
      clearStepError: jest.fn(),
      goToStep: jest.fn(),
      markStepComplete: jest.fn(),
      setStepError: jest.fn(),
      setStepLoading: jest.fn(),
      updateData: mockUpdateData,
    };
    return (
      <>
        <p>
          {typeof header?.subtitle === "function"
            ? header.subtitle()
            : header?.subtitle}
        </p>
        <p>{header?.description}</p>
        {steps.find((step) => step.id === activeStepId)?.render(context)}
        <button
          disabled={
            typeof finalStepAction?.isDisabled === "function"
              ? finalStepAction.isDisabled(data)
              : finalStepAction?.isDisabled
          }
          onClick={() => void finalStepAction?.onClick(data, context)}
        >
          {finalStepAction?.label}
        </button>
        <button
          disabled={
            isCompleteDisabled ||
            steps
              .find((step) => step.id === activeStepId)
              ?.isNextDisabled?.(context)
          }
          onClick={async () => {
            await steps
              .find((step) => step.id === activeStepId)
              ?.validate?.(context);
            await onComplete?.(data);
          }}
        >
          {labels.complete}
        </button>
      </>
    );
  },
}));

const skill: SkillResponse = {
  skill_id: "skill-1",
  skill_name: "Original",
  skill_description: "Original description",
  category_id: "category-1",
  category_name: "IT",
  collection_id: null,
  collection_name: null,
  collection_source: null,
  created_at: "2026-09-16",
  updated_at: "2026-09-16",
  created_by: "owner@okta.com",
  last_updated_by: "owner@okta.com",
  status: "draft",
  system_prompt_name: null,
  guardrail_config: null,
  escalation_rule: null,
  owners: [],
  tools: [{ tool_id: "old-tool", tool_name: "Old tool", injected_params: {} }],
  utterances: [
    {
      utterance_id: "utterance-1",
      utterance_text: "Original question",
    },
  ],
};

async function renderFlow(agent = skill) {
  render(
    <OdysseyProvider>
      <EditExpertAgentNew skill={agent} />
    </OdysseyProvider>,
  );
  return screen.findByRole("button", {
    name: /Save as draft|Save coworker skill/,
  });
}

it.each([
  "profile",
  "set-utterances",
  "mcp-tools",
  "data-collections",
  "ownership",
  "review",
])("shows the linked clone origin on the %s step", async (step) => {
  mockActiveStep = step;
  await renderFlow({
    ...skill,
    source_skill_id: "parent-id",
    source_skill_name: "Parent agent",
  });
  expect(screen.getByText(/The coworker skill is cloned from/)).toBeVisible();
  const parentLink = screen.getByRole("link", { name: /Parent agent/ });
  expect(parentLink).toHaveAttribute("target", "_blank");
  expect(parentLink).toHaveAttribute("rel", "noopener noreferrer");
  expect(parentLink).toHaveAttribute("href", "/coworker-skills/parent-id");
});

beforeEach(() => {
  jest.clearAllMocks();
  mockActiveStep = "review";
  mockDraftChanges = {
    skillName: "Finance & IT",
    description: "Updated description",
    systemInstruction: "Updated instruction",
    utterances: Array.from(
      { length: 10 },
      (_, index) => `Updated question ${index + 1}`,
    ),
    selectedToolIds: ["new-tool"],
  };
  mockCheckCollisions.mockResolvedValue(true);
  mockCheckTools.mockReturnValue(true);
  jest.mocked(apiClient.skills.update).mockResolvedValue({
    skill_id: skill.skill_id,
    skill_name: "Finance & IT",
    skill_description: "Updated description",
    created_at: skill.created_at,
    updated_at: skill.updated_at,
    status: "draft",
  });
  jest
    .mocked(apiClient.skills.checkCollisions)
    .mockResolvedValue({ utterance_collisions: [] } as never);
  jest.mocked(apiClient.skills.addTool).mockResolvedValue({});
  jest.mocked(apiClient.skills.removeTool).mockResolvedValue({});
});

it("shows draft-save confirmation after saving a clone from Review", async () => {
  const save = await renderFlow({
    ...skill,
    source_skill_id: "parent-id",
    source_skill_name: "Parent agent",
  });
  expect(save).toHaveTextContent("Save coworker skill");
  fireEvent.click(save);
  expect(
    await screen.findByRole("dialog", {
      name: "Great! Your coworker skill draft has been saved",
    }),
  ).toBeVisible();
  expect(mockPush).not.toHaveBeenCalled();
  expect(screen.getByRole("link", { name: "Eval testing" })).toHaveAttribute(
    "href",
    "/datasets",
  );
});

it("covers the page while saving all values and tool changes, then navigates with banner parameters", async () => {
  let finishToolSave!: () => void;
  jest.mocked(apiClient.skills.addTool).mockReturnValueOnce(
    new Promise((resolve) => {
      finishToolSave = () => resolve({});
    }),
  );
  const submit = await renderFlow();
  fireEvent.click(submit);
  const loader = await screen.findByRole("status", {
    name: "Saving coworker skill...",
  });
  expect(loader.closest(".MuiModal-root")).toBeInTheDocument();
  expect(submit.closest("[inert]")).not.toBeNull();
  expect(mockPush).not.toHaveBeenCalled();
  expect(apiClient.skills.update).toHaveBeenCalledWith({
    skillId: "skill-1",
    body: expect.objectContaining({
      skill_name: "Finance & IT",
      skill_description: "Updated description",
      system_prompt_content: "Updated instruction",
      utterances: mockDraftChanges.utterances,
      owners: expect.any(Array),
      category_id: "category-1",
      collection_id: null,
    }),
  });
  // The server only writes skill.guardrail_config when the key is present in the
  // request body, so the key must be ABSENT (not null, not {}) for a save to leave
  // the stored JSONB — blocked_topics, requires_hitl, pii_policy — untouched.
  // objectContaining above would happily pass with an extra key, hence this check.
  const [{ body: savedBody }] = jest.mocked(apiClient.skills.update).mock
    .calls[0];
  expect(savedBody).not.toHaveProperty("guardrail_config");
  fireEvent.click(submit);
  expect(apiClient.skills.update).toHaveBeenCalledTimes(1);
  await act(async () => finishToolSave());
  await waitFor(() =>
    expect(mockPush).toHaveBeenCalledWith(
      "/coworker-skills?agent-name=Finance+%26+IT&id=skill-1",
    ),
  );
  expect(apiClient.skills.removeTool).toHaveBeenCalledWith({
    skillId: "skill-1",
    toolId: "old-tool",
  });
  expect(mockQueryClient.invalidateQueries).toHaveBeenCalledWith({
    queryKey: ["studio", "skills"],
  });
  expect(
    screen.getByRole("status", { name: "Saving coworker skill..." }),
  ).toBeInTheDocument();
});

it("sends only newly added utterances to PUT, not persisted ones left unchanged", async () => {
  // Mirrors what EditUtterancesStep actually produces: the draft's utterances
  // list is persisted rows (unchanged text) plus whatever the user typed/
  // generated in this session — PUT is add-only, so re-sending "Original
  // question" would be a harmless no-op server-side, but the point of this
  // fix is to never send it in the first place. Nine filler rows keep the
  // draft above the ten-utterance minimum without being what the test is
  // actually about.
  const filler = Array.from({ length: 9 }, (_, i) => `Filler question ${i}`);
  mockDraftChanges = {
    ...mockDraftChanges,
    utterances: ["Original question", "Brand new question", ...filler],
  };
  fireEvent.click(await renderFlow());
  await waitFor(() => expect(apiClient.skills.update).toHaveBeenCalled());
  expect(apiClient.skills.update).toHaveBeenCalledWith({
    skillId: "skill-1",
    body: expect.objectContaining({
      utterances: ["Brand new question", ...filler],
    }),
  });
});

it("matches persisted utterances case-insensitively and after trimming, same as the server's dedup", async () => {
  const filler = Array.from({ length: 9 }, (_, i) => `Filler question ${i}`);
  mockDraftChanges = {
    ...mockDraftChanges,
    utterances: ["  ORIGINAL QUESTION  ", "Truly new one", ...filler],
  };
  fireEvent.click(await renderFlow());
  await waitFor(() => expect(apiClient.skills.update).toHaveBeenCalled());
  expect(apiClient.skills.update).toHaveBeenCalledWith({
    skillId: "skill-1",
    body: expect.objectContaining({
      utterances: ["Truly new one", ...filler],
    }),
  });
});

it("shows a focused error banner, keeps values, and allows retry after an update fails", async () => {
  jest
    .mocked(apiClient.skills.update)
    .mockRejectedValueOnce(new Error("Save request failed"));
  fireEvent.click(await renderFlow());
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Save request failed",
  );
  await waitFor(() =>
    expect(screen.getByRole("alert").closest('[tabindex="-1"]')).toHaveFocus(),
  );
  expect(
    screen.queryByRole("status", { name: "Saving coworker skill..." }),
  ).not.toBeInTheDocument();
  expect(mockPush).not.toHaveBeenCalled();
  expect(apiClient.skills.addTool).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Save as draft" }));
  await waitFor(() => expect(mockPush).toHaveBeenCalledTimes(1));
  expect(apiClient.skills.update).toHaveBeenCalledTimes(2);
  expect(
    jest.mocked(apiClient.skills.update).mock.calls[1][0].body
      .skill_description,
  ).toBe("Updated description");
});

it("stays on review after a partial tool failure and does not repeat successful tool additions on retry", async () => {
  jest
    .mocked(apiClient.skills.removeTool)
    .mockRejectedValueOnce(new Error("Tool removal failed"));
  fireEvent.click(await renderFlow());
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "some tool changes could not be saved",
  );
  expect(mockPush).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Save as draft" }));
  await waitFor(() => expect(mockPush).toHaveBeenCalledTimes(1));
  expect(apiClient.skills.addTool).toHaveBeenCalledTimes(1);
  expect(apiClient.skills.removeTool).toHaveBeenCalledTimes(2);
});

it("saves for later without checking collisions or opening a collision confirmation", async () => {
  mockCheckCollisions.mockResolvedValue(false);
  fireEvent.click(await renderFlow());
  await waitFor(() =>
    expect(mockPush).toHaveBeenCalledWith(
      "/coworker-skills?agent-name=Finance+%26+IT&id=skill-1",
    ),
  );
  expect(mockCheckCollisions).not.toHaveBeenCalled();
  expect(apiClient.skills.update).toHaveBeenCalledTimes(1);
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("status", { name: "Checking collisions..." }),
  ).not.toBeInTheDocument();
});

it("submits for staging when Save as draft is enabled", async () => {
  mockActiveStep = "review";
  const save = await renderFlow();
  const submit = screen.getByRole("button", { name: "Submit for staging" });
  expect(save).toBeEnabled();
  expect(submit).toBeEnabled();
  fireEvent.click(submit);
  await waitFor(() =>
    expect(apiClient.skills.update).toHaveBeenLastCalledWith({
      skillId: "skill-1",
      body: { status: "staging" },
    }),
  );
  expect(apiClient.skills.checkCollisions).toHaveBeenCalled();
  expect(mockPush).toHaveBeenCalled();
});

it("disables Submit for staging when Save as draft is disabled", async () => {
  mockActiveStep = "review";
  mockDraftChanges = { skillName: "" };
  const save = await renderFlow();
  expect(save).toBeDisabled();
  expect(
    screen.getByRole("button", { name: "Submit for staging" }),
  ).toBeDisabled();
});

it("allows unrestricted step navigation in the edit flow", async () => {
  await renderFlow();
  expect(mockWorkflowStepper).toHaveBeenLastCalledWith({
    mode: "edit",
    navigation: { mode: "any" },
    finalStepAction: expect.objectContaining({ showOnAllSteps: true }),
  });
});

it.each([
  "profile",
  "utterances",
  "mcp-tools",
  "data-collections",
  "ownership",
])("saves on %s without leaving and allows another save", async (step) => {
  mockActiveStep = step;
  fireEvent.click(await renderFlow());
  expect(
    await screen.findByText('Draft saved for "Finance & IT".'),
  ).toBeInTheDocument();
  expect(mockPush).not.toHaveBeenCalled();
  expect(
    screen.queryByRole("status", { name: "Saving coworker skill..." }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Save as draft" }).closest("[inert]"),
  ).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Save as draft" }));
  await waitFor(() => expect(apiClient.skills.update).toHaveBeenCalledTimes(2));
  await screen.findByText('Draft saved for "Finance & IT".');
  expect(apiClient.skills.addTool).toHaveBeenCalledTimes(1);
  expect(apiClient.skills.removeTool).toHaveBeenCalledTimes(1);
  expect(
    jest.mocked(apiClient.skills.update).mock.calls[1][0].body
      .system_prompt_content,
  ).toBeUndefined();
});

it("shows a retryable error toast without leaving an earlier step", async () => {
  mockActiveStep = "profile";
  jest
    .mocked(apiClient.skills.update)
    .mockRejectedValueOnce(new Error("Save request failed"));
  fireEvent.click(await renderFlow());
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Could not save the draft. Save request failed",
  );
  expect(mockPush).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Save as draft" }));
  await screen.findByText('Draft saved for "Finance & IT".');
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(apiClient.skills.update).toHaveBeenCalledTimes(2);
});

it("refreshes saved utterance IDs and metadata even when tool changes fail", async () => {
  mockActiveStep = "utterances";
  const utterances = [
    {
      utterance_id: "new-persisted-id",
      utterance_text: "Updated question",
      created_by: "creator@okta.com",
    },
  ];
  jest
    .mocked(apiClient.skills.update)
    .mockResolvedValueOnce({ ...skill, utterances });
  jest
    .mocked(apiClient.skills.removeTool)
    .mockRejectedValueOnce(new Error("Tool removal failed"));
  fireEvent.click(await renderFlow());
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "some tool changes could not be saved",
  );
  expect(screen.getByLabelText("Persisted utterances")).toHaveTextContent(
    "new-persisted-id",
  );
  expect(mockUpdateData).toHaveBeenCalledWith({ localUtteranceMetadata: {} });
  expect(mockPush).not.toHaveBeenCalled();
});

it("keeps automatically required tool selections in the draft after saving", async () => {
  mockActiveStep = "data-collections";
  mockCheckTools.mockImplementationOnce((_source, _ids, proceed) => {
    void proceed("udp-tool");
    return false;
  });
  fireEvent.click(await renderFlow());
  await screen.findByText('Draft saved for "Finance & IT".');
  expect(mockUpdateData).toHaveBeenCalledWith({
    selectedToolIds: ["new-tool", "udp-tool"],
  });
});

it.each([
  "profile",
  "utterances",
  "mcp-tools",
  "data-collections",
  "ownership",
  "review",
])("blocks draft saves on %s with fewer than ten utterances", async (step) => {
  mockActiveStep = step;
  mockDraftChanges.utterances = Array.from(
    { length: 9 },
    (_, index) => `Question ${index}`,
  );
  const save = await renderFlow();
  expect(save).toBeDisabled();
  fireEvent.click(save);
  expect(apiClient.skills.update).not.toHaveBeenCalled();
});

it.each([
  "skillName",
  "description",
  "categoryId",
  "systemInstruction",
] as const)("blocks draft saves when %s is blank", async (field) => {
  mockDraftChanges[field] = "  ";
  expect(await renderFlow()).toBeDisabled();
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Complete the highlighted steps",
  );
});

it("guards programmatic saves of invalid drafts", async () => {
  mockDraftChanges.utterances = [];
  await renderFlow();
  const { finalStepAction } = mockWorkflowStepper.mock.calls.at(-1)![0];
  await act(async () =>
    finalStepAction.onClick(
      { ...draftFromSkill(skill, "Instruction"), ...mockDraftChanges },
      {},
    ),
  );
  expect(apiClient.skills.update).not.toHaveBeenCalled();
  expect(mockPush).not.toHaveBeenCalled();
});
