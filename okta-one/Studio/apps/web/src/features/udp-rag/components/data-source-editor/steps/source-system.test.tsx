import { render, screen } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import type { WizardData } from "../types";
import { DEFAULT_DATA } from "../constants";
import { StepSourceSystem } from "./source-system";

function renderStep(sourceTypesPending: boolean) {
  const context = {
    data: DEFAULT_DATA,
    updateData: jest.fn(),
  } as unknown as WorkflowStepContext<WizardData>;
  return render(
    <OdysseyProvider>
      <StepSourceSystem
        context={context}
        errors={{}}
        onClearError={jest.fn()}
        onSchemaChange={jest.fn()}
        sourceTypes={[]}
        sourceTypesPending={sourceTypesPending}
      />
    </OdysseyProvider>,
  );
}

describe("StepSourceSystem connector list", () => {
  it("shows a loading message instead of the empty state until connectors load", () => {
    renderStep(true);

    expect(
      screen.getByRole("status", { name: "Loading source systems..." }),
    ).toBeInTheDocument();
    expect(
      screen.queryByText(
        "No source systems configured. Add a connector first.",
      ),
    ).not.toBeInTheDocument();
  });

  it("shows the empty state once the connectors have loaded with none", () => {
    renderStep(false);

    expect(
      screen.getByText("No source systems configured. Add a connector first."),
    ).toBeInTheDocument();
  });
});
