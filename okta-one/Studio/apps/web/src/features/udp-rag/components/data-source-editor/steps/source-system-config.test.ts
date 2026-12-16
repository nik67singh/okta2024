import { describe, it, expect } from "@jest/globals";
import {
  toConnectorConfigValue,
  getConnectorConfigValue,
  buildConnectorDefaultConfig,
  isMultiChoiceField,
  mergeMissingConnectorDefaults,
  splitListValue,
} from "./source-system-config";
import type { ConnectorConfigField } from "./source-system-config";

describe("source-system-config", () => {
  describe("isMultiChoiceField", () => {
    it("treats multiselect as multi-choice", () => {
      expect(isMultiChoiceField({ key: "k", type: "multiselect" })).toBe(true);
    });

    it("treats select with multiple: true as multi-choice", () => {
      expect(
        isMultiChoiceField({ key: "k", type: "select", multiple: true }),
      ).toBe(true);
    });

    it("keeps a single-choice select as single-choice", () => {
      expect(isMultiChoiceField({ key: "k", type: "select" })).toBe(false);
      expect(
        isMultiChoiceField({ key: "k", type: "select", multiple: false }),
      ).toBe(false);
    });
  });

  describe("select with multiple: true values", () => {
    const field = { key: "regions", type: "select", multiple: true };

    it("reads every stored selection as an array", () => {
      expect(getConnectorConfigValue(field, { regions: "us,eu,apac" })).toEqual(
        ["us", "eu", "apac"],
      );
    });

    it("reads an empty selection as an empty array", () => {
      expect(getConnectorConfigValue(field, {})).toEqual([]);
    });

    it("saves every selection comma-joined", () => {
      expect(toConnectorConfigValue(field, ["us", "eu", "apac"])).toBe(
        "us,eu,apac",
      );
    });
  });

  describe("toConnectorConfigValue", () => {
    it("should convert string value", () => {
      const field = { key: "name", type: "text" };
      const result = toConnectorConfigValue(field, "test-value");
      expect(result).toBe("test-value");
    });

    it("should convert boolean to string", () => {
      const field = { key: "enabled", type: "checkbox" };
      expect(toConnectorConfigValue(field, true)).toBe("true");
      expect(toConnectorConfigValue(field, false)).toBe("false");
    });

    it("should join array with default comma delimiter", () => {
      const field = { key: "tags", type: "multiselect" };
      const result = toConnectorConfigValue(field, ["a", "b", "c"]);
      expect(result).toBe("a,b,c");
    });

    it("should join bulk-list array with custom delimiter", () => {
      const field = {
        key: "urls",
        type: "bulk-list",
        csvDelimiter: "\n",
      };
      const result = toConnectorConfigValue(field, ["url1", "url2"]);
      expect(result).toBe("url1\nurl2");
    });

    it("should handle null and undefined values", () => {
      const field = { key: "optional", type: "text" };
      expect(toConnectorConfigValue(field, null)).toBe("");
      expect(toConnectorConfigValue(field, undefined)).toBe("");
    });

    it("should convert number to string", () => {
      const field = { key: "count", type: "text" };
      const result = toConnectorConfigValue(field, 42);
      expect(result).toBe("42");
    });
  });

  describe("getConnectorConfigValue", () => {
    it("should return string for text field", () => {
      const field = { key: "name", type: "text" };
      const config = { name: "test-name" };
      const result = getConnectorConfigValue(field, config);
      expect(result).toBe("test-name");
    });

    it("should convert checkbox string to boolean", () => {
      const field = { key: "enabled", type: "checkbox" };
      expect(getConnectorConfigValue(field, { enabled: "true" })).toBe(true);
      expect(getConnectorConfigValue(field, { enabled: "false" })).toBe(false);
    });

    it("should split add-list field by comma", () => {
      const field = { key: "tags", type: "add-list" };
      const config = { tags: "a, b, c" };
      const result = getConnectorConfigValue(field, config);
      expect(result).toEqual(["a", "b", "c"]);
    });

    describe("splitListValue", () => {
      it("splits on commas, LF, and CRLF, trimming and dropping empty items", () => {
        expect(splitListValue("HR, IT\nFinance\r\nLegal,,")).toEqual([
          "HR",
          "IT",
          "Finance",
          "Legal",
        ]);
      });

      it("returns no items for blank input", () => {
        expect(splitListValue("")).toEqual([]);
        expect(splitListValue(" \r\n ")).toEqual([]);
      });
    });

    it("should split add-list field on LF line breaks into separate items", () => {
      const field = { key: "spaceKeys", type: "add-list" };
      const config = { spaceKeys: "HR\nIT" };
      expect(getConnectorConfigValue(field, config)).toEqual(["HR", "IT"]);
    });

    it("should split add-list field on CRLF line breaks into separate items", () => {
      const field = { key: "spaceKeys", type: "add-list" };
      const config = { spaceKeys: "HR\r\nIT" };
      expect(getConnectorConfigValue(field, config)).toEqual(["HR", "IT"]);
    });

    it("should split multiselect field on line breaks as well as commas", () => {
      const field = { key: "types", type: "multiselect" };
      const config = { types: "type1\r\ntype2,type3" };
      expect(getConnectorConfigValue(field, config)).toEqual([
        "type1",
        "type2",
        "type3",
      ]);
    });

    it("should split multiselect field by comma", () => {
      const field = { key: "types", type: "multiselect" };
      const config = { types: "type1,type2,type3" };
      const result = getConnectorConfigValue(field, config);
      expect(result).toEqual(["type1", "type2", "type3"]);
    });

    it("should split bulk-list field by custom delimiter", () => {
      const field = { key: "urls", type: "bulk-list", csvDelimiter: "\n" };
      const config = { urls: "url1\nurl2\nurl3" };
      const result = getConnectorConfigValue(field, config);
      expect(result).toEqual(["url1", "url2", "url3"]);
    });

    it("should return default value when config field is missing", () => {
      const field = { key: "name", type: "text", default: "default-name" };
      const result = getConnectorConfigValue(field, {});
      expect(result).toBe("default-name");
    });

    it("should handle empty list fields", () => {
      const field = { key: "tags", type: "multiselect" };
      expect(getConnectorConfigValue(field, { tags: "" })).toEqual([]);
      expect(getConnectorConfigValue(field, {})).toEqual([]);
    });

    it("should trim whitespace from list items", () => {
      const field = { key: "tags", type: "add-list" };
      const config = { tags: " a , b , c " };
      const result = getConnectorConfigValue(field, config);
      expect(result).toEqual(["a", "b", "c"]);
    });
  });

  describe("buildConnectorDefaultConfig", () => {
    it("should build config with default values", () => {
      const fields: ConnectorConfigField[] = [
        { key: "name", type: "text", default: "default-name" },
        { key: "enabled", type: "checkbox", default: true },
      ];

      const result = buildConnectorDefaultConfig(fields);

      expect(result).toEqual({
        name: "default-name",
        enabled: "true",
      });
    });

    it("should use empty string for fields without defaults", () => {
      const fields: ConnectorConfigField[] = [
        { key: "name", type: "text" },
        { key: "description", type: "textarea" },
      ];

      const result = buildConnectorDefaultConfig(fields);

      expect(result).toEqual({
        name: "",
        description: "",
      });
    });

    it("should convert array defaults to delimited strings", () => {
      const fields: ConnectorConfigField[] = [
        {
          key: "tags",
          type: "multiselect",
          default: ["a", "b"],
        },
      ];

      const result = buildConnectorDefaultConfig(fields);

      expect(result).toEqual({
        tags: "a,b",
      });
    });

    it("should handle null and undefined defaults", () => {
      const fields: ConnectorConfigField[] = [
        { key: "optional1", type: "text", default: null },
        { key: "optional2", type: "text", default: undefined },
      ];

      const result = buildConnectorDefaultConfig(fields);

      expect(result).toEqual({
        optional1: "",
        optional2: "",
      });
    });
  });

  describe("mergeMissingConnectorDefaults", () => {
    it("should add missing default values", () => {
      const fields: ConnectorConfigField[] = [
        { key: "name", type: "text", default: "default-name" },
      ];
      const config = {};

      const result = mergeMissingConnectorDefaults(fields, config);

      expect(result).toEqual({ name: "default-name" });
    });

    it("should preserve existing values", () => {
      const fields: ConnectorConfigField[] = [
        { key: "name", type: "text", default: "default-name" },
      ];
      const config = { name: "existing-name" };

      const result = mergeMissingConnectorDefaults(fields, config);

      expect(result).toBeNull();
    });

    it("should not add defaults for fields without defaults", () => {
      const fields: ConnectorConfigField[] = [{ key: "name", type: "text" }];
      const config = {};

      const result = mergeMissingConnectorDefaults(fields, config);

      expect(result).toBeNull();
    });

    it("should only add missing fields, not modify existing ones", () => {
      const fields: ConnectorConfigField[] = [
        { key: "name", type: "text", default: "default-name" },
        { key: "enabled", type: "checkbox", default: true },
      ];
      const config = { name: "existing-name" };

      const result = mergeMissingConnectorDefaults(fields, config);

      expect(result).toEqual({
        name: "existing-name",
        enabled: "true",
      });
    });

    it("should return null when no changes needed", () => {
      const fields: ConnectorConfigField[] = [
        { key: "name", type: "text", default: "default-name" },
      ];
      const config = { name: "some-name", other: "value" };

      const result = mergeMissingConnectorDefaults(fields, config);

      expect(result).toBeNull();
    });

    it("should handle fields with null/undefined defaults", () => {
      const fields: ConnectorConfigField[] = [
        { key: "optional1", type: "text", default: null },
        { key: "optional2", type: "text", default: undefined },
      ];
      const config = {};

      const result = mergeMissingConnectorDefaults(fields, config);

      expect(result).toBeNull();
    });

    it("should convert array defaults properly", () => {
      const fields: ConnectorConfigField[] = [
        { key: "tags", type: "multiselect", default: ["a", "b"] },
      ];
      const config = {};

      const result = mergeMissingConnectorDefaults(fields, config);

      expect(result).toEqual({ tags: "a,b" });
    });
  });
});
