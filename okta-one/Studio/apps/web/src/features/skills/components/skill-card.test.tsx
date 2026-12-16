import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { SkillCard } from "./skill-card";
import { apiClient } from "@/lib/apiClient";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import type { Skill } from "../types";

// The clone action's onSuccess calls useQueryClient() to invalidate the dashboard's
// list query — matching how the real app root wires ReactQueryProvider. A fresh
// client per render so query state never leaks between tests.
function renderCard(skill: Skill) {
  const queryClient = new QueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <SkillCard skill={skill} />
    </QueryClientProvider>,
  );
}

const mockPush = jest.fn();

jest.mock("@/providers/Auth", () => ({
  useAuthContext: jest.fn(),
}));

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: jest.fn(),
}));

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
}));

// skill-card.tsx pulls in the full apiClient module for apiClient.skills.useClone,
// which transitively imports @langchain/langgraph-sdk — that throws in jsdom
// (TransformStream isn't polyfilled) unless mocked, same as
// skills-dashboard-new.test.tsx already does for the same reason.
jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    skills: {
      useClone: jest.fn(),
    },
  },
}));

jest.mock("sonner", () => ({
  toast: { error: jest.fn(), success: jest.fn() },
}));

const mockUseAuthContext = useAuthContext as jest.MockedFunction<
  typeof useAuthContext
>;
const mockUseCapabilityContext = useCapabilityContext as jest.MockedFunction<
  typeof useCapabilityContext
>;
const mockUseClone = apiClient.skills.useClone as jest.Mock;

const skill: Skill = {
  skill_id: "skill-1",
  skill_name: "Password Reset",
  skill_description: "Helps users reset their password.",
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
};

const activeSkill: Skill = {
  ...skill,
  status: "active",
};

const failedSkill: Skill = {
  ...skill,
  status: "failed",
};

const stagingSkill: Skill = {
  ...skill,
  status: "staging",
};

describe("SkillCard RBAC edit state", () => {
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
    // Matches useNamedMutation's shape: the action lives under its own name
    // ("clone"), not "mutate" — see lib/studioApi/client.ts.
    mockUseClone.mockReturnValue({
      clone: jest.fn().mockResolvedValue({
        skill_id: "skill-clone-1",
        skill_name: "Password Reset-clone",
      }),
      isPending: false,
    });
  });

  it("keeps edit enabled for an owned draft skill", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "owner@example.com",
        ownership: { skill: ["skill-1"] },
        policies: {
          "skill:edit": { allowed: true, filterByOwner: false, skillNames: [] },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: (_entityType, entityId) => entityId === "skill-1",
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });

    renderCard(skill);

    expect(
      screen.getByRole("button", { name: "Edit coworker skill" }),
    ).toBeEnabled();
  });

  it("keeps edit enabled for an unowned draft skill when the policy has no per-skill filter", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "viewer@example.com",
        ownership: {},
        policies: {
          "skill:edit": { allowed: true, filterByOwner: false, skillNames: [] },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(() => false),
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });

    renderCard(skill);

    expect(
      screen.getByRole("button", { name: "Edit coworker skill" }),
    ).toBeEnabled();
  });

  it("disables edit for an unowned draft skill when the policy filters by owner", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "viewer@example.com",
        ownership: {},
        policies: {
          "skill:edit": { allowed: true, filterByOwner: true, skillNames: [] },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(() => false),
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });

    renderCard(skill);

    expect(
      screen.getByRole("button", { name: "Edit coworker skill" }),
    ).toBeDisabled();
  });

  it("disables edit for a super admin without any skill ownership", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: true,
        email: "uthaiah.bb@okta.com",
        ownership: {
          udp_data_collection: ["collection-1"],
          udp_data_source: ["data-source-1"],
        },
        policies: {},
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: true,
      owns: jest.fn(() => false),
      hasOwnership: (entityType) => entityType !== "skill",
      canUsePolicy: jest.fn(() => true),
    });

    renderCard(skill);

    expect(
      screen.getByRole("button", { name: "Edit coworker skill" }),
    ).toBeDisabled();
  });

  it("keeps edit enabled for an unowned draft skill when a super admin owns any skill", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: true,
        email: "admin@example.com",
        ownership: { skill: ["different-skill"] },
        policies: {},
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: true,
      owns: jest.fn(() => false),
      hasOwnership: (entityType) => entityType === "skill",
      canUsePolicy: jest.fn(() => true),
    });

    renderCard(skill);

    expect(
      screen.getByRole("button", { name: "Edit coworker skill" }),
    ).toBeEnabled();
  });

  it("disables edit for an owned staging skill", () => {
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

    renderCard(stagingSkill);

    expect(
      screen.getByRole("button", { name: "Edit coworker skill" }),
    ).toBeDisabled();
  });

  it("disables edit for a staging skill when the user is a super admin", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: true,
        email: "admin@example.com",
        ownership: { skill: ["different-skill"] },
        policies: {},
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: true,
      owns: jest.fn(() => false),
      hasOwnership: (entityType) => entityType === "skill",
      canUsePolicy: jest.fn(() => true),
    });

    renderCard(stagingSkill);

    expect(
      screen.getByRole("button", { name: "Edit coworker skill" }),
    ).toBeDisabled();
  });

  it("disables edit for an owned failed skill", () => {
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

    renderCard(failedSkill);

    expect(
      screen.getByRole("button", { name: "Edit coworker skill" }),
    ).toBeDisabled();
  });

  it("disables edit for an owned active skill shown as ready", () => {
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

    renderCard(activeSkill);

    expect(
      screen.getByRole("button", { name: "Edit coworker skill" }),
    ).toBeDisabled();
  });

  it("disables edit for an owned active skill when the user is a super admin", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: true,
        email: "admin@example.com",
        ownership: { skill: ["skill-1"] },
        policies: {},
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: true,
      owns: (_entityType, entityId) => entityId === "skill-1",
      hasOwnership: (entityType) => entityType === "skill",
      canUsePolicy: jest.fn(() => true),
    });

    renderCard(activeSkill);

    expect(
      screen.getByRole("button", { name: "Edit coworker skill" }),
    ).toBeDisabled();
  });

  it("enables edit for a non-owner SME scoped to the skill by name (BTGAI-3248)", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "sme@example.com",
        ownership: {},
        policies: {
          "skill:edit": {
            allowed: true,
            filterByOwner: true,
            skillNames: ["Password Reset"],
          },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(() => false),
      hasOwnership: jest.fn(() => false),
      canUsePolicy: jest.fn(() => true),
    });

    renderCard(skill);

    expect(
      screen.getByRole("button", { name: "Edit coworker skill" }),
    ).toBeEnabled();
  });

  it("disables edit for a non-owner SME not scoped to this skill's name", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "sme@example.com",
        ownership: {},
        policies: {
          "skill:edit": {
            allowed: true,
            filterByOwner: true,
            skillNames: ["Some Other Skill"],
          },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(() => false),
      hasOwnership: jest.fn(() => false),
      canUsePolicy: jest.fn(() => true),
    });

    renderCard(skill);

    expect(
      screen.getByRole("button", { name: "Edit coworker skill" }),
    ).toBeDisabled();
  });
});

describe("SkillCard clone action", () => {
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
  });

  it("enables cloning an active agent for its owner, unlike editing it as a super admin", () => {
    // The bug this guards against: canEdit bars `active` skills for a super admin
    // (so live behavior can't be edited in place), and reusing it for Clone would
    // disable cloning on exactly the agents this feature exists to clone.
    mockUseClone.mockReturnValue({ clone: jest.fn(), isPending: false });
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: null,
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: true,
      owns: jest.fn(() => false),
      hasOwnership: jest.fn(() => true),
      canUsePolicy: jest.fn(() => true),
    });

    renderCard(activeSkill);

    expect(
      screen.getByRole("button", { name: "Edit coworker skill" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Clone coworker skill" }),
    ).toBeEnabled();
  });

  it("enables cloning for a non-owner SME scoped to the skill by name (BTGAI-3248)", () => {
    // The clone API is guarded by the same target-scoped skill:edit policy as edit —
    // a scoped SME who can edit this card must also be able to clone it, or the UI
    // hides an action the server would actually permit.
    mockUseClone.mockReturnValue({ clone: jest.fn(), isPending: false });
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "sme@example.com",
        ownership: {},
        policies: {
          "skill:edit": {
            allowed: true,
            filterByOwner: true,
            skillNames: ["Password Reset"],
          },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(() => false),
      hasOwnership: jest.fn(() => false),
      canUsePolicy: jest.fn(() => true),
    });

    renderCard(skill);

    expect(
      screen.getByRole("button", { name: "Clone coworker skill" }),
    ).toBeEnabled();
  });

  it("disables cloning for a non-owner SME not scoped to this skill's name", () => {
    mockUseClone.mockReturnValue({ clone: jest.fn(), isPending: false });
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "sme@example.com",
        ownership: {},
        policies: {
          "skill:edit": {
            allowed: true,
            filterByOwner: true,
            skillNames: ["Some Other Skill"],
          },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(() => false),
      hasOwnership: jest.fn(() => false),
      canUsePolicy: jest.fn(() => true),
    });

    renderCard(skill);

    expect(
      screen.getByRole("button", { name: "Clone coworker skill" }),
    ).toBeDisabled();
  });

  it("clones, invalidates the list query, refreshes capabilities, and toasts success", async () => {
    const clone = jest.fn().mockResolvedValue({
      skill_id: "skill-clone-1",
      skill_name: "Password Reset-clone",
    });
    const refresh = jest.fn().mockResolvedValue(undefined);
    mockUseClone.mockImplementation((options) => ({
      clone: (...args: unknown[]) =>
        clone(...args).then((result: unknown) => {
          options?.onSuccess?.(result);
          return result;
        }),
      isPending: false,
    }));
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "owner@example.com",
        ownership: { skill: ["skill-1"] },
        policies: {
          "skill:edit": { allowed: true, filterByOwner: false, skillNames: [] },
        },
      },
      isLoading: false,
      error: null,
      refresh,
      isSuperAdmin: false,
      owns: jest.fn(() => true),
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });

    const queryClient = new QueryClient();
    const invalidateSpy = jest.spyOn(queryClient, "invalidateQueries");
    render(
      <QueryClientProvider client={queryClient}>
        <SkillCard skill={skill} />
      </QueryClientProvider>,
    );

    fireEvent.click(
      screen.getByRole("button", { name: "Clone coworker skill" }),
    );

    expect(clone).toHaveBeenCalledWith({ skillId: "skill-1" });

    // Exactly the list query (["studio","skills","list"]), not the shorter
    // ["studio","skills"] prefix — that would also match this same skill's own
    // "get"/"prompt" queries and force needless refetches.
    await waitFor(() =>
      expect(invalidateSpy).toHaveBeenCalledWith({
        queryKey: ["studio", "skills", "list"],
      }),
    );

    // refresh() must resolve before navigating — the freshly cloned skill_id is not
    // yet in the client's cached RBAC ownership, so navigating first would land on
    // "You do not have permission to edit this coworker skill" for a skill the caller
    // does in fact just own.
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const { toast } = jest.requireMock("sonner") as {
      toast: { success: jest.Mock };
    };
    await waitFor(() =>
      expect(toast.success).toHaveBeenCalledWith(
        "Cloned as “Password Reset-clone”",
        { duration: 5_000 },
      ),
    );
    expect(mockPush).toHaveBeenCalledWith(
      "/coworker-skills/skill-clone-1/edit",
    );
  });

  it("surfaces the clone endpoint's error via a toast instead of navigating", async () => {
    const clone = jest.fn().mockRejectedValue(new Error("not an owner"));
    mockUseClone.mockImplementation((options) => ({
      clone: (...args: unknown[]) =>
        clone(...args).catch((error: Error) => {
          options?.onError?.(error);
          throw error;
        }),
      isPending: false,
    }));
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "owner@example.com",
        ownership: { skill: ["skill-1"] },
        policies: {
          "skill:edit": { allowed: true, filterByOwner: false, skillNames: [] },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(() => true),
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });

    renderCard(skill);

    fireEvent.click(
      screen.getByRole("button", { name: "Clone coworker skill" }),
    );

    const { toast } = jest.requireMock("sonner") as {
      toast: { error: jest.Mock };
    };
    await waitFor(() =>
      expect(toast.error).toHaveBeenCalledWith("not an owner", {
        closeButton: true,
        duration: Infinity,
      }),
    );
    expect(mockPush).not.toHaveBeenCalled();
  });

  it("shows a pending state and disables the clone action while the request is in flight", () => {
    mockUseClone.mockReturnValue({ clone: jest.fn(), isPending: true });
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "owner@example.com",
        ownership: { skill: ["skill-1"] },
        policies: {
          "skill:edit": { allowed: true, filterByOwner: false, skillNames: [] },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(() => true),
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });

    renderCard(skill);

    expect(screen.getByRole("button", { name: "Cloning…" })).toBeDisabled();
  });
});
