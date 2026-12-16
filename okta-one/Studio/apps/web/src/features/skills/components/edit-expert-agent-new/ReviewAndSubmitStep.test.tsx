import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import type { SkillResponse } from "@/lib/apiClient";
import { useAllCollections } from "@/features/collections/useAllCollections";
import {
  CollectionSource,
  type UnifiedCollectionOption,
} from "@/features/collections/unified-collection";
import { formatDate } from "../../format-date";
import type { ExpertAgentDraft } from "../create-expert-agent-new/types";
import { ReviewAndSubmitStep } from "./ReviewAndSubmitStep";

jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    tools: { useList: () => ({ data: [] }) },
    skills: { useListCategories: () => ({ data: [] }) },
  },
}));
jest.mock("@/features/collections/useAllCollections", () => ({
  useAllCollections: jest.fn(() => ({ collections: [] })),
}));

const skill: SkillResponse = {
  skill_id: "agent-1",
  skill_name: "IT support",
  skill_description: "Help employees",
  status: "draft",
  system_prompt_name: null,
  guardrail_config: null,
  escalation_rule: null,
  created_at: "2026-09-16",
  updated_at: "2026-09-16",
  category_id: null,
  category_name: null,
  collection_id: null,
  collection_source: null,
  collection_name: null,
  created_by: null,
  last_updated_by: null,
};

function renderReview(
  collections: readonly UnifiedCollectionOption[] = [],
  localUtteranceMetadata?: ExpertAgentDraft["localUtteranceMetadata"],
) {
  const context: WorkflowStepContext<ExpertAgentDraft> = {
    mode: "edit",
    data: {
      skillName: "Updated IT support",
      description: "Updated draft description",
      systemInstruction: "Help with IT requests",
      categoryId: "",
      selectedToolIds: [],
      selectedCollectionId: "collection-1",
      owners: [],
      utterances: ["Reset my password"],
      localUtteranceMetadata,
    },
    clearStepError: jest.fn(),
    goToStep: jest.fn(),
    markStepComplete: jest.fn(),
    setStepError: jest.fn(),
    setStepLoading: jest.fn(),
    updateData: jest.fn(),
  };
  const view = render(
    <OdysseyProvider>
      <ReviewAndSubmitStep
        collections={collections}
        context={context}
        skill={skill}
        collisionMatches={{}}
        hasCheckedCollisions={false}
      />
    </OdysseyProvider>,
  );
  return { context, rerender: view.rerender };
}

it("places an accessible pencil beside every review heading and navigates without changing the draft", () => {
  const { context } = renderReview();
  const initialDraft = JSON.stringify(context.data);
  const sections = [
    ["Coworker skill details", "Edit coworker skill details", "profile"],
    ["Utterances (1)", "Edit utterances", "utterances"],
    ["MCP tools", "Edit MCP tools", "mcp-tools"],
    ["Data collections", "Edit data collections", "data-collections"],
    ["Ownership", "Edit ownership", "ownership"],
  ];

  for (const [title, label, stepId] of sections) {
    const heading = screen.getByRole("heading", { level: 5, name: title });
    const editButton = screen.getByRole("button", { name: label });
    expect(heading.nextElementSibling).toBe(editButton);
    expect(editButton.querySelector("svg")).toBeInTheDocument();
    expect(editButton).not.toHaveTextContent(label);
    fireEvent.click(editButton);
    expect(context.goToStep).toHaveBeenLastCalledWith(stepId);
  }
  expect(context.goToStep).toHaveBeenCalledTimes(sections.length);
  expect(context.updateData).not.toHaveBeenCalled();
  expect(context.markStepComplete).not.toHaveBeenCalled();
  expect(JSON.stringify(context.data)).toBe(initialDraft);
});

it("shows a descriptive tooltip and supports keyboard activation", async () => {
  const user = userEvent.setup();
  const { context } = renderReview();
  const editButton = screen.getByRole("button", {
    name: "Edit coworker skill details",
  });
  await user.hover(editButton);
  expect(await screen.findByRole("tooltip")).toHaveTextContent(
    "Edit coworker skill details",
  );
  await user.unhover(editButton);
  await user.tab();
  expect(editButton).toHaveFocus();
  await user.keyboard("{Enter}");
  expect(context.goToStep).toHaveBeenCalledWith("profile");
  expect(context.updateData).not.toHaveBeenCalled();
});

it("uses the parent's collections and updates when they finish loading without fetching again", () => {
  jest.mocked(useAllCollections).mockClear();
  const { context, rerender } = renderReview();
  expect(screen.queryByText("Employee handbook")).not.toBeInTheDocument();
  rerender(
    <OdysseyProvider>
      <ReviewAndSubmitStep
        context={context}
        skill={skill}
        collections={[
          {
            id: "collection-1",
            name: "Employee handbook",
            source: CollectionSource.UDP,
          },
        ]}
        collisionMatches={{}}
        hasCheckedCollisions={false}
      />
    </OdysseyProvider>,
  );
  expect(screen.getByText("Employee handbook")).toBeInTheDocument();
  expect(useAllCollections).not.toHaveBeenCalled();
});

it("shows the draft's client-side updated_at for unsaved utterances", () => {
  const updatedAt = "2026-04-10T09:15:00Z";
  renderReview([], {
    "Reset my password": {
      created_by: "me@example.com",
      updated_at: updatedAt,
    },
  });
  expect(screen.getByText(formatDate(updatedAt, ""))).toBeInTheDocument();
});
