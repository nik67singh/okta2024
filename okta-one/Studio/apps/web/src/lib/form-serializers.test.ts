import "@testing-library/jest-dom";
import { describe, it, expect } from "@jest/globals";
import { normalizeUIConfig } from "./form-serializers";
import type { UIConfigRaw } from "@/types/dynamic-forms";

describe("form-serializers", () => {
  describe("normalizeUIConfig", () => {
    it("should normalize minimal valid config", () => {
      const raw: UIConfigRaw = {
        fields: [
          {
            key: "name",
            label: "Name",
            type: "text",
          },
        ],
      };

      const result = normalizeUIConfig(raw);

      expect(result.fields).toHaveLength(1);
      expect(result.fields[0].key).toBe("name");
      expect(result.fields[0].type).toBe("text");
      expect(result.fields[0].required).toBe(true);
    });

    it("should set default values for optional properties", () => {
      const raw: UIConfigRaw = {
        fields: [
          {
            key: "optional",
            label: "Optional",
          },
        ],
      };

      const result = normalizeUIConfig(raw);

      expect(result.fields[0].type).toBe("text");
      expect(result.fields[0].required).toBe(true);
      expect(result.fields[0].placeholder).toBeUndefined();
    });

    it("should preserve icon when provided", () => {
      const raw: UIConfigRaw = {
        icon: "cloud",
        fields: [{ key: "test", label: "Test" }],
      };

      const result = normalizeUIConfig(raw);

      expect(result.icon).toBe("cloud");
    });

    it("should normalize multiselect fields with options", () => {
      const raw: UIConfigRaw = {
        fields: [
          {
            key: "types",
            label: "Types",
            type: "multiselect",
            options: [
              { label: "Type A", value: "a" },
              { label: "Type B", value: "b" },
            ],
          },
        ],
      };

      const result = normalizeUIConfig(raw);

      expect(result.fields[0].type).toBe("multiselect");
      expect(result.fields[0].options).toHaveLength(2);
      expect(result.fields[0].options![0].label).toBe("Type A");
    });

    it("should normalize metadata section", () => {
      const raw: UIConfigRaw = {
        metadata: [
          {
            key: "instance",
            label: "Instance",
            value: "https://example.com",
            description: "Target instance",
          },
        ],
        fields: [{ key: "test", label: "Test" }],
      };

      const result = normalizeUIConfig(raw);

      expect(result.metadata).toHaveLength(1);
      expect(result.metadata![0].key).toBe("instance");
      expect(result.metadata![0].value).toBe("https://example.com");
    });

    it("should normalize identity_fields", () => {
      const raw: UIConfigRaw = {
        fields: [{ key: "test", label: "Test" }],
        identity_fields: ["test"],
      };

      const result = normalizeUIConfig(raw);

      expect(result.identity_fields).toContain("test");
    });

    it("should normalize validation constraints", () => {
      const raw: UIConfigRaw = {
        fields: [{ key: "test", label: "Test" }],
        validation: {
          at_least_one: ["field1", "field2"],
          message: "At least one required",
        },
      };

      const result = normalizeUIConfig(raw);

      expect(result.validation?.at_least_one).toContain("field1");
      expect(result.validation?.message).toBe("At least one required");
    });

    it("should handle missing validation gracefully", () => {
      const raw: UIConfigRaw = {
        fields: [{ key: "test", label: "Test" }],
      };

      const result = normalizeUIConfig(raw);

      expect(result.validation).toBeUndefined();
    });

    it("should normalize bulk-list fields with minItems/maxItems", () => {
      const raw: UIConfigRaw = {
        fields: [
          {
            key: "urls",
            label: "URLs",
            type: "bulk-list",
            minItems: 1,
            maxItems: 100,
          },
        ],
      };

      const result = normalizeUIConfig(raw);

      expect(result.fields[0].minItems).toBe(1);
      expect(result.fields[0].maxItems).toBe(100);
    });

    it("should normalize field validations", () => {
      const raw: UIConfigRaw = {
        fields: [
          {
            key: "email",
            label: "Email",
            type: "text",
            validations: [{ type: "email", message: "Invalid email" }],
          },
        ],
      };

      const result = normalizeUIConfig(raw);

      expect(result.fields[0].validations).toHaveLength(1);
      expect(result.fields[0].validations![0].type).toBe("email");
    });

    it("should preserve unknown properties for forward compatibility", () => {
      const raw: UIConfigRaw = {
        fields: [{ key: "test", label: "Test" }],
        customProperty: "value",
      };

      const result = normalizeUIConfig(raw);

      expect((result as any).customProperty).toBe("value");
    });

    it("should handle multiple fields with different types", () => {
      const raw: UIConfigRaw = {
        fields: [
          { key: "name", label: "Name", type: "text" },
          {
            key: "description",
            label: "Description",
            type: "textarea",
          },
          { key: "enabled", label: "Enabled", type: "checkbox" },
          {
            key: "types",
            label: "Types",
            type: "multiselect",
            options: [{ label: "A", value: "a" }],
          },
        ],
      };

      const result = normalizeUIConfig(raw);

      expect(result.fields).toHaveLength(4);
      expect(result.fields.map((f) => f.type)).toEqual([
        "text",
        "textarea",
        "checkbox",
        "multiselect",
      ]);
    });

    it("should handle scope_type field", () => {
      const raw: UIConfigRaw = {
        fields: [{ key: "spaces", label: "Spaces" }],
        scope_type: "space",
      };

      const result = normalizeUIConfig(raw);

      expect(result.scope_type).toBe("space");
    });
  });
});
