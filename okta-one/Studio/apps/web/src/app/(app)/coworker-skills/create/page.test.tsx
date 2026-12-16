import { render, screen } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { useCapabilityContext } from "@/providers/Capability";
import CreateSkillPage from "./page";

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: jest.fn(),
}));
jest.mock("@/features/skills/components/create-expert-agent-new", () => ({
  CreateExpertAgentNew: () => <div>Odyssey create coworker skill flow</div>,
}));

const canUsePolicy = jest.fn();

beforeEach(() => {
  canUsePolicy.mockReturnValue(true);
  jest.mocked(useCapabilityContext).mockReturnValue({
    hasStudioRole: true,
    access: null,
    error: null,
    isLoading: false,
    isSuperAdmin: false,
    owns: jest.fn(),
    hasOwnership: jest.fn(),
    canUsePolicy,
    refresh: jest.fn(),
  });
});

const renderPage = () =>
  render(
    <OdysseyProvider>
      <CreateSkillPage />
    </OdysseyProvider>,
  );

it("renders the Odyssey coworker skill create flow when skill:create is allowed", () => {
  renderPage();

  expect(canUsePolicy).toHaveBeenCalledWith("skill:create");
  expect(
    screen.getByText("Odyssey create coworker skill flow"),
  ).toBeInTheDocument();
});

it("denies the caller when the skill:create policy floor blocks it (BTGAI-3248)", () => {
  canUsePolicy.mockReturnValue(false);
  renderPage();

  expect(screen.getByRole("alert")).toBeInTheDocument();
  expect(
    screen.queryByText("Odyssey create coworker skill flow"),
  ).not.toBeInTheDocument();
});

it("shows a loading state while capabilities are still resolving", () => {
  jest.mocked(useCapabilityContext).mockReturnValue({
    hasStudioRole: true,
    access: null,
    error: null,
    isLoading: true,
    isSuperAdmin: false,
    owns: jest.fn(),
    hasOwnership: jest.fn(),
    canUsePolicy,
    refresh: jest.fn(),
  });
  renderPage();

  expect(
    screen.queryByText("Odyssey create coworker skill flow"),
  ).not.toBeInTheDocument();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});
