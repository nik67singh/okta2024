import { fireEvent, render, screen } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import type { WizardData } from "../types";
import { DEFAULT_DATA } from "../constants";
import { StepDefineData } from "./define-data";

function renderStep(data: WizardData, updateData: jest.Mock) {
  const context = {
    data,
    updateData,
  } as unknown as WorkflowStepContext<WizardData>;
  return render(
    <OdysseyProvider>
      <StepDefineData
        context={context}
        errors={{}}
        onClearError={jest.fn()}
      />
    </OdysseyProvider>,
  );
}

describe("StepDefineData", () => {
  it("writes a rename to both the name and the saved source name", () => {
    const updateData = jest.fn();
    renderStep(
      { ...DEFAULT_DATA, name: "Old name", sourceName: "Old name" },
      updateData,
    );

    fireEvent.change(screen.getByLabelText("Data source name"), {
      target: { value: "New name" },
    });

    expect(updateData).toHaveBeenCalledWith({
      name: "New name",
      sourceName: "New name",
    });
  });

  it("marks the description optional and saves edits to it", () => {
    const updateData = jest.fn();
    renderStep(DEFAULT_DATA, updateData);

    // Only the description is optional; the name stays required.
    expect(screen.getAllByText("Optional")).toHaveLength(1);

    fireEvent.change(screen.getByLabelText(/Description/), {
      target: { value: "Policy docs" },
    });
    expect(updateData).toHaveBeenCalledWith({ description: "Policy docs" });
  });
});
