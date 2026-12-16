import { useState } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import type { CollectionDraft, SetupErrors } from "../types";
import { collectionTranslations as t } from "../translations";
import { SetupSection } from "./SetupSection";

function Setup({
  errors = {},
  isReadOnly = false,
}: {
  errors?: SetupErrors;
  isReadOnly?: boolean;
}) {
  const [data, setData] = useState<
    Pick<CollectionDraft, "description" | "name">
  >({
    description: "",
    name: "",
  });
  return (
    <OdysseyProvider>
      <SetupSection
        data={data}
        errors={errors}
        isReadOnly={isReadOnly}
        onChange={(update) =>
          setData((previous) => ({ ...previous, ...update }))
        }
        onClearError={jest.fn()}
      />
    </OdysseyProvider>
  );
}

it("updates the draft when the name and description fields change", () => {
  render(<Setup />);
  const name = screen.getByRole("textbox", { name: t.fields.name() });
  const description = screen.getByRole("textbox", {
    name: t.fields.description(),
  });
  fireEvent.change(name, { target: { value: "nexus-knowledge-base" } });
  fireEvent.change(description, {
    target: { value: "What data does this source contain?" },
  });
  expect(name).toHaveValue("nexus-knowledge-base");
  expect(description).toHaveValue("What data does this source contain?");
});

it("shows inline errors passed in from validation", () => {
  render(
    <Setup
      errors={{
        description: "Description is required.",
        name: "Collection name is required.",
      }}
    />,
  );
  expect(
    screen.getByRole("textbox", { name: t.fields.name() }),
  ).toHaveAccessibleDescription("Error: Collection name is required.");
  expect(
    screen.getByRole("textbox", { name: t.fields.description() }),
  ).toHaveAccessibleDescription("Error: Description is required.");
});

it("does not update the draft when read-only", () => {
  render(<Setup isReadOnly />);
  const name = screen.getByRole("textbox", { name: t.fields.name() });
  expect(name).toHaveAttribute("readonly");
  fireEvent.change(name, { target: { value: "Should not change" } });
  expect(name).toHaveValue("");
});
