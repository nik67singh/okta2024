import { fireEvent, render, screen } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import type { WizardData } from "../types";
import { DEFAULT_DATA } from "../constants";
import { StepConfigureDataAccess } from "./configure-data-access";

function renderStep(data: WizardData, updateData: jest.Mock) {
  const context = {
    data,
    updateData,
  } as unknown as WorkflowStepContext<WizardData>;
  return render(
    <OdysseyProvider>
      <StepConfigureDataAccess
        context={context}
        errors={{}}
        onClearError={jest.fn()}
      />
    </OdysseyProvider>,
  );
}

describe("StepConfigureDataAccess", () => {
  it("asks who can access the data and whether it contains PII", () => {
    renderStep(DEFAULT_DATA, jest.fn());

    expect(
      screen.getByRole("radiogroup", {
        name: "Who should have access to your data?",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("radiogroup", { name: "Does your data contain PII?" }),
    ).toBeInTheDocument();
  });

  it("shows the description under each access option", () => {
    renderStep(DEFAULT_DATA, jest.fn());

    expect(
      screen.getByText("Anyone can access data, no login needed"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "All employees and contractors with Okta email address can access",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Limited to internal workers who have access in native system",
      ),
    ).toBeInTheDocument();
  });

  it("saves the backend classification value when an option is chosen", () => {
    const updateData = jest.fn();
    renderStep(DEFAULT_DATA, updateData);

    fireEvent.click(screen.getByRole("radio", { name: "Limited" }));

    expect(updateData).toHaveBeenCalledWith({ classification: "CONFIDENTIAL" });
  });
});
