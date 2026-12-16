import { fireEvent, render, screen } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import type { DynamicFormField } from "@/types/dynamic-forms";
import { ConnectorFields } from "./connector-fields";

// Captures the props each Select receives, so the test checks the routing
// decision (multi-choice vs single-choice) rather than Odyssey's markup.
const selectProps: Array<Record<string, unknown>> = [];
jest.mock("@okta/odyssey-react-mui", () => {
  const actual = jest.requireActual("@okta/odyssey-react-mui");
  return {
    ...actual,
    Select: (props: Record<string, unknown>) => {
      selectProps.push(props);
      return null;
    },
  };
});

function renderFields(
  fields: DynamicFormField[],
  formData: Record<string, string>,
  atLeastOneKeys: string[] = [],
) {
  selectProps.length = 0;
  const onChange = jest.fn();
  render(
    <OdysseyProvider>
      <ConnectorFields
        atLeastOneKeys={atLeastOneKeys}
        fields={fields}
        formData={formData}
        onChange={onChange}
      />
    </OdysseyProvider>,
  );
  return { onChange };
}

const regionOptions = [
  { label: "US", value: "us" },
  { label: "EU", value: "eu" },
  { label: "APAC", value: "apac" },
];

describe("ConnectorFields select with multiple", () => {
  it("renders a select with multiple: true as a multi-choice control", () => {
    renderFields(
      [
        {
          key: "regions",
          label: "Regions",
          type: "select",
          multiple: true,
          options: regionOptions,
          required: false,
        } as DynamicFormField,
      ],
      { regions: "us,eu" },
    );

    // Multi-choice selects share the searchable checkbox list, not Select.
    expect(selectProps).toHaveLength(0);
    expect(
      screen.getByRole("combobox", { name: /Regions/ }),
    ).toBeInTheDocument();
    expect(screen.getByText("US")).toBeInTheDocument();
    expect(screen.getByText("EU")).toBeInTheDocument();
  });

  it("keeps a single-choice select single-choice", () => {
    renderFields(
      [
        {
          key: "region",
          label: "Region",
          type: "select",
          options: regionOptions,
          required: false,
        } as DynamicFormField,
      ],
      { region: "eu" },
    );

    expect(selectProps[0]).toMatchObject({ value: "eu" });
    expect(selectProps[0].hasMultipleChoices).toBeFalsy();
  });
});

describe("ConnectorFields at-least-one group", () => {
  it("does not mark an at-least-one field as optional", () => {
    renderFields(
      [
        {
          key: "siteIds",
          label: "Site IDs",
          type: "bulk-list",
          required: false,
        } as DynamicFormField,
        {
          key: "notes",
          label: "Notes",
          type: "text",
          required: false,
        } as DynamicFormField,
      ],
      {},
      ["siteIds"],
    );

    expect(screen.queryByText("Site IDs")).toBeInTheDocument();
    expect(screen.getByText("Notes")).toBeInTheDocument();
    expect(screen.getAllByText("Optional")).toHaveLength(1);
  });

  it("names the choice once for a group of fields", () => {
    renderFields(
      [
        {
          key: "siteIds",
          label: "Site ID",
          type: "text",
          required: false,
        } as DynamicFormField,
        {
          key: "pageUrls",
          label: "Page URL",
          type: "text",
          required: false,
        } as DynamicFormField,
      ],
      {},
      ["siteIds", "pageUrls"],
    );

    expect(
      screen.getByText("Enter at least one: Site ID or Page URL."),
    ).toBeInTheDocument();
    // Each field alone may be left empty, so both read as optional.
    expect(screen.getAllByText("Optional")).toHaveLength(2);
  });

  it("uses the connector's own message for the group when it has one", () => {
    render(
      <OdysseyProvider>
        <ConnectorFields
          atLeastOneKeys={["siteIds", "pageUrls"]}
          atLeastOneMessage="Provide a Site ID or a Page URL."
          fields={[
            {
              key: "siteIds",
              label: "Site ID",
              type: "text",
              required: false,
            } as DynamicFormField,
            {
              key: "pageUrls",
              label: "Page URL",
              type: "text",
              required: false,
            } as DynamicFormField,
          ]}
          formData={{}}
          onChange={jest.fn()}
        />
      </OdysseyProvider>,
    );

    expect(
      screen.getByText("Provide a Site ID or a Page URL."),
    ).toBeInTheDocument();
  });
});

describe("ConnectorFields multi-choice option hints", () => {
  it("shows each option's URL under its label", async () => {
    renderFields(
      [
        {
          key: "sitemapUrls",
          label: "Sitemap URLs",
          type: "multiselect",
          options: [
            {
              label: "Rewards — United States",
              value: "https://rewards.example.com/us/sitemap.xml",
            },
          ],
          required: true,
        } as DynamicFormField,
      ],
      {},
    );

    fireEvent.mouseDown(screen.getByRole("combobox", { name: /Sitemap URLs/ }));
    const option = await screen.findByRole("option", {
      name: /Rewards — United States/,
    });
    expect(option).toHaveTextContent(
      "https://rewards.example.com/us/sitemap.xml",
    );
  });

  it("does not repeat a value that matches its label", async () => {
    renderFields(
      [
        {
          key: "tags",
          label: "Tags",
          type: "multiselect",
          options: [{ label: "faq", value: "faq" }],
          required: true,
        } as DynamicFormField,
      ],
      {},
    );

    fireEvent.mouseDown(screen.getByRole("combobox", { name: /Tags/ }));
    const option = await screen.findByRole("option", { name: /faq/ });
    expect(option.textContent).toBe("faq");
  });
});

describe("ConnectorFields multi-choice", () => {
  it("renders a multiselect as a searchable checkbox list", () => {
    renderFields(
      [
        {
          key: "objectTypes",
          label: "Object Types",
          type: "multiselect",
          options: regionOptions,
          required: true,
        } as DynamicFormField,
      ],
      { objectTypes: "us" },
    );

    expect(selectProps).toHaveLength(0);
    expect(
      screen.getByRole("combobox", { name: /Object Types/ }),
    ).toBeInTheDocument();
    expect(screen.getByText("US")).toBeInTheDocument();
  });
});
