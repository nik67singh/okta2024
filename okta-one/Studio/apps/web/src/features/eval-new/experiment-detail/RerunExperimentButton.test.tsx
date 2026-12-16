import { fireEvent, render, screen } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { RerunExperimentButton } from "./RerunExperimentButton";
const mockPush = jest.fn();
const mockAccess = {
  isSuperAdmin: true,
  isLoading: false,
  error: null,
  hasOwnership: () => false,
  owns: () => false,
  canUsePolicy: () => true,
};
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => mockAccess,
}));
jest.mock("next/navigation", () => ({ useRouter: () => ({ push: mockPush }) }));
beforeEach(() => {
  mockPush.mockClear();
  mockAccess.isSuperAdmin = true;
  mockAccess.canUsePolicy = () => true;
  mockAccess.owns = () => false;
});
function setup(
  isRunning = false,
  evalId: string | null = "eval-1",
  sourceSkillIds?: string[] | null,
) {
  return render(
    <OdysseyProvider>
      <RerunExperimentButton
        evalId={evalId}
        datasetId="dataset-1"
        sourceSkillIds={sourceSkillIds}
        isRunning={isRunning}
      />
    </OdysseyProvider>,
  );
}
it("opens normal creation with the dataset and source evaluation", () => {
  setup();
  fireEvent.click(screen.getByRole("button", { name: "Rerun" }));
  expect(mockPush).toHaveBeenCalledWith(
    "/datasets/experiments/new?datasetId=dataset-1&rerunEvalId=eval-1",
  );
});
it.each([true, false])(
  "blocks navigation for running or unauthorized users: %s",
  (running) => {
    mockAccess.canUsePolicy = () => running;
    setup(running);
    fireEvent.click(screen.getByRole("button", { name: "Rerun" }));
    expect(mockPush).not.toHaveBeenCalled();
  },
);
it("does not rerun legacy rows without evaluation IDs", () => {
  setup(false, null);
  fireEvent.click(screen.getByRole("button", { name: "Rerun" }));
  expect(mockPush).not.toHaveBeenCalled();
});
it("blocks a non-owner even when the eval_run:run policy allows it", () => {
  mockAccess.isSuperAdmin = false;
  mockAccess.owns = () => false;
  setup(false, "eval-1", ["skill-1"]);
  fireEvent.click(screen.getByRole("button", { name: "Rerun" }));
  expect(mockPush).not.toHaveBeenCalled();
});
it("allows a non-owner who owns at least one source skill", () => {
  mockAccess.isSuperAdmin = false;
  mockAccess.owns = (_entityType, entityId) => entityId === "skill-2";
  setup(false, "eval-1", ["skill-1", "skill-2"]);
  fireEvent.click(screen.getByRole("button", { name: "Rerun" }));
  expect(mockPush).toHaveBeenCalledWith(
    "/datasets/experiments/new?datasetId=dataset-1&rerunEvalId=eval-1",
  );
});
