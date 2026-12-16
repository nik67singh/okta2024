import {
  validateConfigureDataAccessStep,
  validateDefineStep,
  validateSourceSystemStep,
} from "./validation";
import { DEFAULT_DATA } from "./constants";
import type { SourceTypeOption, WizardData } from "./types";

const messages = {
  sourceTypeRequired: "Select a source system.",
  connectorUnavailable: "This source system is unavailable.",
};

const api: SourceTypeOption = {
  value: "api",
  label: "API",
  icon: () => null,
  fields: [],
  connectorId: "connector-1",
};

function dataWith(overrides: Partial<WizardData>): WizardData {
  return {
    ...DEFAULT_DATA,
    sourceType: "api",
    dbDataSourceType: "api",
    ...overrides,
  };
}

describe("validateDefineStep", () => {
  const defineMessages = { nameRequired: "Enter a data source name." };

  it("requires a name", () => {
    expect(validateDefineStep(dataWith({ name: " " }), defineMessages)).toEqual(
      { name: "Enter a data source name." },
    );
  });

  // Existing production data sources have no description, so it stays optional
  // until they are backfilled.
  it("passes without a description", () => {
    expect(
      validateDefineStep(
        dataWith({ name: "HR policies", description: "" }),
        defineMessages,
      ),
    ).toEqual({});
  });
});

describe("validateSourceSystemStep", () => {
  it("rejects a selected type when the connector list has not loaded", () => {
    const errors = validateSourceSystemStep(dataWith({}), [], messages);

    expect(errors).toEqual({ sourceType: messages.connectorUnavailable });
  });

  it("rejects a selected type that is missing from the loaded list", () => {
    const errors = validateSourceSystemStep(
      dataWith({ sourceType: "gone", dbDataSourceType: "gone" }),
      [api],
      messages,
    );

    expect(errors).toEqual({ sourceType: messages.connectorUnavailable });
  });

  it("accepts a selected type that is in the loaded list", () => {
    expect(validateSourceSystemStep(dataWith({}), [api], messages)).toEqual({});
  });

  it("still requires a source type to be chosen", () => {
    const errors = validateSourceSystemStep(
      dataWith({ sourceType: "", dbDataSourceType: "" }),
      [api],
      messages,
    );

    expect(errors).toEqual({ sourceType: messages.sourceTypeRequired });
  });

  describe("schema-level at_least_one rule", () => {
    const sitemapAndPages: SourceTypeOption = {
      value: "web",
      label: "Web",
      icon: () => null,
      fields: [
        {
          key: "sitemapUrls",
          label: "Sitemap URLs",
          type: "add-list",
          placeholder: "",
          required: false,
        },
        {
          key: "pageUrls",
          label: "Page URLs",
          type: "add-list",
          placeholder: "",
          required: false,
        },
      ],
      uiConfig: {
        validation: {
          at_least_one: ["sitemapUrls", "pageUrls"],
          message: "Add a sitemap or a page URL.",
        },
      },
      connectorId: "connector-web",
    };

    it("rejects an empty source when no connector schema has loaded", () => {
      const data = dataWith({
        sourceType: "web",
        dbDataSourceType: "web",
        sourceConfig: {},
      });

      const errors = validateConfigureDataAccessStep(
        data,
        [sitemapAndPages],
        undefined,
      );

      expect(errors.sourceConfig).toEqual({
        sitemapUrls: "Add a sitemap or a page URL.",
      });
    });

    it("accepts a page URL that satisfies the rule", () => {
      const data = dataWith({
        sourceType: "web",
        dbDataSourceType: "web",
        sourceConfig: { pageUrls: "https://example.com/page" },
      });

      expect(
        validateConfigureDataAccessStep(data, [sitemapAndPages], undefined),
      ).toEqual({});
    });
  });
});
