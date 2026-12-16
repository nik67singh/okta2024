import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { ChipListInput } from "./ChipListInput";

function renderList(onChange: jest.Mock, items: string[] = []) {
  return render(
    <OdysseyProvider>
      <ChipListInput
        addLabel="Add"
        items={items}
        label="Folder IDs"
        onChange={onChange}
        uploadLabel="Upload"
      />
    </OdysseyProvider>,
  );
}

function typeValue(value: string) {
  fireEvent.change(screen.getByLabelText("Folder IDs"), {
    target: { value },
  });
}

describe("ChipListInput", () => {
  it("adds one typed value per Add", () => {
    const onChange = jest.fn();
    renderList(onChange);

    typeValue("folder-1");
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    expect(onChange).toHaveBeenCalledWith(["folder-1"]);
  });

  it("trims the value and ignores a blank Add", () => {
    const onChange = jest.fn();
    renderList(onChange);

    typeValue("   ");
    expect(screen.getByRole("button", { name: "Add" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );

    typeValue("  folder-2  ");
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    expect(onChange).toHaveBeenCalledWith(["folder-2"]);
  });

  it("does not add a value that is already in the list", () => {
    const onChange = jest.fn();
    renderList(onChange, ["folder-1"]);

    typeValue("folder-1");
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    expect(onChange).toHaveBeenCalledWith(["folder-1"]);
  });

  it("adds every comma-separated value in an uploaded CSV", async () => {
    const onChange = jest.fn();
    const { container } = renderList(onChange);
    const file = new File(["id1, id2 ,id3"], "ids.csv", { type: "text/csv" });

    fireEvent.change(container.querySelector('input[type="file"]')!, {
      target: { files: [file] },
    });

    await waitFor(() =>
      expect(onChange).toHaveBeenCalledWith(["id1", "id2", "id3"]),
    );
  });

  it("adds one value per line in an LF-separated CSV", async () => {
    const onChange = jest.fn();
    const { container } = renderList(onChange);
    const file = new File(["id1\nid2\nid3"], "ids.csv", { type: "text/csv" });

    fireEvent.change(container.querySelector('input[type="file"]')!, {
      target: { files: [file] },
    });

    await waitFor(() =>
      expect(onChange).toHaveBeenCalledWith(["id1", "id2", "id3"]),
    );
  });

  it("adds one value per line in a CRLF-separated CSV", async () => {
    const onChange = jest.fn();
    const { container } = renderList(onChange);
    const file = new File(["HR\r\nIT\r\nFinance"], "ids.csv", {
      type: "text/csv",
    });

    fireEvent.change(container.querySelector('input[type="file"]')!, {
      target: { files: [file] },
    });

    await waitFor(() =>
      expect(onChange).toHaveBeenCalledWith(["HR", "IT", "Finance"]),
    );
  });

  it("ignores a file that is not a CSV", async () => {
    const onChange = jest.fn();
    const { container } = renderList(onChange);
    const file = new File(["id1,id2"], "ids.txt", { type: "text/plain" });

    fireEvent.change(container.querySelector('input[type="file"]')!, {
      target: { files: [file] },
    });

    // Let the FileReader settle; nothing should have been added.
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(onChange).not.toHaveBeenCalled();
  });

  it("keeps the label row full width, outside the input and button row", () => {
    render(
      <OdysseyProvider>
        <ChipListInput
          addLabel="Add"
          hint="Patterns to skip."
          isOptional
          items={[]}
          label="Exclusion filters"
          onChange={jest.fn()}
          uploadLabel="Upload"
        />
      </OdysseyProvider>,
    );

    const input = screen.getByLabelText(/Exclusion filters/);
    const addButton = screen.getByRole("button", { name: "Add" });
    const optional = screen.getByText("Optional");
    const label = optional.closest("label");

    // The Optional marker belongs to the field label, which is not inside the
    // row shared by the input and buttons, so it aligns with other fields.
    expect(label).not.toBeNull();
    expect(label!.contains(addButton)).toBe(false);
    expect(addButton.parentElement?.parentElement).toContainElement(input);
    expect(input).toHaveAccessibleDescription("Patterns to skip.");
  });
});
