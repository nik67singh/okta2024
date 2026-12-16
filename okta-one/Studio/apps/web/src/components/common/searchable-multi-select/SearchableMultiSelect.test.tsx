import { useState } from "react";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { SearchableMultiSelect } from "./SearchableMultiSelect";

const options = [
  { label: "Knowledge Articles", value: "Knowledge__kav" },
  {
    description: "Customer support tickets.",
    label: "Support Cases",
    value: "Case",
  },
];

function renderSelect({
  initialValue = [],
  isCustomValueAllowed = false,
}: { initialValue?: string[]; isCustomValueAllowed?: boolean } = {}) {
  const onChange = jest.fn();
  function Harness() {
    const [value, setValue] = useState(initialValue);
    return (
      <SearchableMultiSelect
        hint="Pick objects."
        isCustomValueAllowed={isCustomValueAllowed}
        label="Object types"
        onChange={(next) => {
          setValue(next);
          onChange(next);
        }}
        options={options}
        value={value}
      />
    );
  }
  render(
    <OdysseyProvider>
      <Harness />
    </OdysseyProvider>,
  );
  return {
    input: screen.getByRole("combobox", { name: /Object types/ }),
    onChange,
  };
}

describe("SearchableMultiSelect", () => {
  it("filters the options by the search text", async () => {
    const { input } = renderSelect();
    await userEvent.type(input, "supp");
    const listbox = await screen.findByRole("listbox");
    expect(within(listbox).getByText("Support Cases")).toBeInTheDocument();
    expect(within(listbox).queryByText("Knowledge Articles")).toBeNull();
    expect(
      within(listbox).getByText("Customer support tickets."),
    ).toBeInTheDocument();
  });

  it("keeps selected options in the list and checks them", async () => {
    const { input, onChange } = renderSelect();
    await userEvent.click(input);
    await userEvent.click(
      await screen.findByRole("option", { name: /Support Cases/ }),
    );
    expect(onChange).toHaveBeenLastCalledWith(["Case"]);
    const option = screen.getByRole("option", { name: /Support Cases/ });
    expect(option).toHaveAttribute("aria-selected", "true");
    expect(
      within(option).getByRole("checkbox", { hidden: true }),
    ).toBeChecked();
  });

  it("does not offer free text unless custom values are allowed", async () => {
    const { input, onChange } = renderSelect();
    await userEvent.type(input, "Custom__c{Enter}");
    expect(screen.queryByText('Add "Custom__c"')).toBeNull();
    expect(onChange).not.toHaveBeenCalled();
  });

  it("adds a typed custom value when allowed", async () => {
    const { input, onChange } = renderSelect({ isCustomValueAllowed: true });
    await userEvent.type(input, "Custom__c");
    expect(await screen.findByText('Add "Custom__c"')).toBeInTheDocument();
    await userEvent.keyboard("{Enter}");
    expect(onChange).toHaveBeenLastCalledWith(["Custom__c"]);
  });

  it("shows saved custom values as checked rows", async () => {
    const { input } = renderSelect({
      initialValue: ["Custom__c"],
      isCustomValueAllowed: true,
    });
    await userEvent.click(input);
    expect(
      await screen.findByRole("option", { name: /Custom__c/ }),
    ).toHaveAttribute("aria-selected", "true");
  });
});
