import { render, screen } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { apiClient, StudioApiError, type SkillResponse } from "@/lib/apiClient";
import { useCapabilityContext } from "@/providers/Capability";
import { editExpertAgentNewTranslations as t } from "@/features/skills/components/edit-expert-agent-new/translations";
import EditCoworkerSkillPage from "./page";

jest.mock("next/navigation", () => ({
  useParams: () => ({ skill_id: "agent-id" }),
}));
jest.mock("@/components/ui/sonner", () => ({ Toaster: () => null }));
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: jest.fn(),
}));
jest.mock("@/lib/apiClient", () => ({
  StudioApiError: jest.requireActual("@/lib/studioApi/studioFetch")
    .StudioApiError,
  apiClient: { skills: { useGet: jest.fn() } },
}));
jest.mock("@/features/skills/components/edit-expert-agent-new", () => ({
  EditExpertAgentNew: ({ skill }: { skill: SkillResponse }) => (
    <h1>{skill.skill_name}</h1>
  ),
}));

const skill: SkillResponse = {
  skill_id: "agent-id",
  skill_name: "IT support",
  skill_description: "Help employees",
  created_at: "2026-09-17",
  updated_at: "2026-09-17",
};
const query = {
  data: skill as SkillResponse | undefined,
  isPending: false,
  error: null as Error | null,
};

// canEditSkillByScope reads straight off the raw `access` payload (ownership map +
// policies["skill:edit"]), not off the context's owns()/canUsePolicy() methods — so
// tests drive behavior through `access`, matching how the real /api/rbac/access
// response is shaped.
function mockAccess(overrides: {
  isSuperAdmin?: boolean;
  ownsSkill?: boolean;
  allowed?: boolean;
  filterByOwner?: boolean;
  skillNames?: string[];
}) {
  const {
    isSuperAdmin = false,
    ownsSkill = true,
    allowed = true,
    filterByOwner = false,
    skillNames = [],
  } = overrides;
  jest.mocked(useCapabilityContext).mockReturnValue({
    hasStudioRole: true,
    access: {
      isSuperAdmin,
      email: "user@example.com",
      ownership: ownsSkill ? { skill: ["agent-id"] } : {},
      policies: {
        "skill:edit": { allowed, filterByOwner, skillNames },
      },
    },
    error: null,
    isLoading: false,
    isSuperAdmin,
    owns: jest.fn(() => ownsSkill),
    hasOwnership: jest.fn(() => ownsSkill),
    canUsePolicy: jest.fn(() => allowed),
    refresh: jest.fn(),
  });
}

beforeEach(() => {
  mockAccess({});
  Object.assign(query, { data: skill, isPending: false, error: null });
  jest
    .mocked(apiClient.skills.useGet)
    .mockImplementation(
      () => query as ReturnType<typeof apiClient.skills.useGet>,
    );
});

const renderPage = () =>
  render(
    <OdysseyProvider>
      <EditCoworkerSkillPage />
    </OdysseyProvider>,
  );

it("loads through the shared generated client and checks ownership", () => {
  renderPage();
  expect(apiClient.skills.useGet).toHaveBeenCalledWith({ skillId: "agent-id" });
  expect(
    screen.getByRole("heading", { name: "IT support" }),
  ).toBeInTheDocument();
});

it("does not render the editor while the agent loads", () => {
  Object.assign(query, { data: undefined, isPending: true });
  renderPage();
  expect(
    screen.queryByRole("heading", { name: "IT support" }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("status", { name: "Loading coworker skill..." }),
  ).toBeInTheDocument();
  expect(
    screen.queryByRole("progressbar", { hidden: true }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("link", { name: "Back to coworker skills" }),
  ).toHaveAttribute("href", "/coworker-skills");
});

it("allows a non-owner when the policy has no per-skill filter", () => {
  mockAccess({ ownsSkill: false, filterByOwner: false });
  renderPage();
  expect(
    screen.getByRole("heading", { name: "IT support" }),
  ).toBeInTheDocument();
});

it("denies non-owners when the policy filters by owner", () => {
  mockAccess({ ownsSkill: false, filterByOwner: true, skillNames: [] });
  renderPage();
  expect(screen.getByRole("alert")).toBeInTheDocument();
  expect(
    screen.queryByRole("heading", { name: "IT support" }),
  ).not.toBeInTheDocument();
});

it("allows a non-owner SME scoped to the skill by name (BTGAI-3248)", () => {
  mockAccess({
    ownsSkill: false,
    filterByOwner: true,
    skillNames: ["IT support"],
  });
  renderPage();
  expect(
    screen.getByRole("heading", { name: "IT support" }),
  ).toBeInTheDocument();
});

it("denies a non-owner SME not scoped to this skill's name", () => {
  mockAccess({
    ownsSkill: false,
    filterByOwner: true,
    skillNames: ["Some Other Skill"],
  });
  renderPage();
  expect(screen.getByRole("alert")).toBeInTheDocument();
  expect(
    screen.queryByRole("heading", { name: "IT support" }),
  ).not.toBeInTheDocument();
});

it("denies an owner when the skill:edit policy floor blocks it (BTGAI-3248)", () => {
  mockAccess({ allowed: false });
  renderPage();
  expect(screen.getByRole("alert")).toBeInTheDocument();
  expect(
    screen.queryByRole("heading", { name: "IT support" }),
  ).not.toBeInTheDocument();
});

it.each(["staging", "pending", "active", "failed"])(
  "does not render the editor for a %s coworker skill",
  (status) => {
    query.data = { ...skill, status } as SkillResponse;
    renderPage();
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Active and approved coworker skills cannot be edited. Clone this coworker skill to make changes in a new draft.",
    );
    expect(
      screen.queryByRole("heading", { name: "IT support" }),
    ).not.toBeInTheDocument();
  },
);

it("explains that a deactivated agent is read-only instead of rendering the editor", () => {
  query.data = { ...skill, status: "deactivated" } as SkillResponse;
  renderPage();
  expect(screen.getByRole("alert")).toHaveTextContent(
    t.errors.deactivatedText(),
  );
  expect(
    screen.queryByRole("heading", { name: "IT support" }),
  ).not.toBeInTheDocument();
});

it("shows permission denial instead of clone guidance when an active agent is outside the caller's scope", () => {
  query.data = { ...skill, status: "active" } as SkillResponse;
  mockAccess({ ownsSkill: false, filterByOwner: true });
  renderPage();
  expect(screen.getByRole("alert")).toHaveTextContent(
    "You do not have permission to edit this coworker skill.",
  );
  expect(screen.getByRole("alert")).not.toHaveTextContent(
    "Clone this coworker skill",
  );
});

it.each([404, 500])("shows a localized error for GET status %i", (status) => {
  Object.assign(query, {
    data: undefined,
    error: new StudioApiError(
      status,
      "API error",
      new Response(null, { status }),
    ),
  });
  renderPage();
  expect(screen.getByRole("alert")).toBeInTheDocument();
  expect(screen.queryByText("API error")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("heading", { name: "IT support" }),
  ).not.toBeInTheDocument();
});

it("does not expose a cached editor after a failed agent refetch", () => {
  query.error = new StudioApiError(
    403,
    "Forbidden",
    new Response(null, { status: 403 }),
  );
  renderPage();
  expect(screen.getByRole("alert")).toBeInTheDocument();
  expect(
    screen.queryByRole("heading", { name: "IT support" }),
  ).not.toBeInTheDocument();
});
