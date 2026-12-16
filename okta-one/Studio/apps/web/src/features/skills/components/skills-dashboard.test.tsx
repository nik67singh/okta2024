import React from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SkillsDashboard } from "./skills-dashboard";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import { apiClient } from "@/lib/apiClient";
import type { Skill } from "../types";

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: jest.fn() }),
}));

jest.mock("@/providers/Auth", () => ({
  useAuthContext: jest.fn(),
}));

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: jest.fn(),
}));

jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    skills: {
      useList: jest.fn(),
    },
  },
}));

jest.mock("@/components/ui/loading-spinner", () => ({
  LoadingSpinner: ({ label }: { label: string }) => <div>{label}</div>,
}));

jest.mock("@/components/ui/select", () => {
  const React = jest.requireActual<typeof import("react")>("react");

  return {
    Select: ({ children, value, onValueChange }: any) =>
      React.createElement(
        "select",
        {
          value,
          onChange: (event: React.ChangeEvent<HTMLSelectElement>) =>
            onValueChange(event.target.value),
        },
        children,
      ),
    SelectTrigger: () => null,
    SelectValue: () => null,
    SelectContent: ({ children }: any) =>
      React.createElement(React.Fragment, null, children),
    SelectItem: ({ children, value }: any) =>
      React.createElement("option", { value }, children),
  };
});

jest.mock("./skill-card", () => ({
  SkillCard: ({ skill }: { skill: Skill }) => (
    <div data-testid={`skill-card-${skill.skill_id}`}>{skill.skill_name}</div>
  ),
}));

const mockUseAuthContext = useAuthContext as jest.MockedFunction<
  typeof useAuthContext
>;
const mockUseCapabilityContext = useCapabilityContext as jest.MockedFunction<
  typeof useCapabilityContext
>;
const mockUseList = apiClient.skills.useList as jest.Mock;

const createSkill = (skillId: string, skillName: string): Skill => ({
  skill_id: skillId,
  skill_name: skillName,
  skill_description: `${skillName} description`,
  is_enabled: true,
  status: "draft",
  priority: 1,
  system_prompt_name: null,
  guardrail_config: null,
  escalation_rule: null,
  is_deleted: false,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
  category_id: null,
  category_name: null,
  collection_id: null,
  collection_source: null,
  collection_name: null,
  created_by: "creator@example.com",
  last_updated_by: "creator@example.com",
});

const skills = [
  createSkill("skill-1", "Owned Skill"),
  createSkill("skill-2", "Unowned Skill"),
];

describe("SkillsDashboard RBAC visibility", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockUseAuthContext.mockReturnValue({
      isLoading: false,
      isAuthenticated: true,
      session: null,
      user: null,
      permissions: [],
      signIn: jest.fn(),
      signOut: jest.fn(),
    } as any);
    mockUseList.mockReturnValue({
      data: skills,
      isLoading: false,
      refetch: jest.fn(),
    });
  });

  it("shows all expert agents by default for non-super-admin users", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: null,
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: (_entityType, entityId) => entityId === "skill-1",
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });

    render(<SkillsDashboard />);

    expect(screen.getByTestId("skill-card-skill-1")).toBeInTheDocument();
    expect(screen.getByTestId("skill-card-skill-2")).toBeInTheDocument();
  });

  it("shows all expert agents to super admins when Mine is selected", async () => {
    const user = userEvent.setup();
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: null,
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: true,
      owns: jest.fn(() => false),
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });

    render(<SkillsDashboard />);
    await user.selectOptions(screen.getAllByRole("combobox")[1], "mine");

    expect(screen.getByTestId("skill-card-skill-1")).toBeInTheDocument();
    expect(screen.getByTestId("skill-card-skill-2")).toBeInTheDocument();
  });
});
