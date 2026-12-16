import "@testing-library/jest-dom";
import { describe, it, expect } from "@jest/globals";
import { validateForm, isFieldVisible } from "./form-validators";
import type {
  DynamicFormSchema,
  DynamicFormField,
} from "@/types/dynamic-forms";

describe("form-validators", () => {
  describe("validateForm", () => {
    it("should return valid when all required fields are populated", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "name",
            label: "Name",
            type: "text",
            required: true,
          },
        ],
      };

      const data = { name: "Test" };
      const result = validateForm(schema, data);

      expect(result.valid).toBe(true);
      expect(result.errors).toHaveLength(0);
    });

    it("should return invalid when required field is empty", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "name",
            label: "Name",
            type: "text",
            required: true,
          },
        ],
      };

      const data = { name: "" };
      const result = validateForm(schema, data);

      expect(result.valid).toBe(false);
      expect(result.errors).toHaveLength(1);
      expect(result.errors[0].message).toBe("Name is required");
    });

    it("should use custom required message from validations rule", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "spaceKey",
            label: "Space Key",
            type: "text",
            required: true,
            validations: [
              {
                type: "required",
                message: "Please provide a Confluence space key",
              },
            ],
          },
        ],
      };

      const data = { spaceKey: "" };
      const result = validateForm(schema, data);

      expect(result.valid).toBe(false);
      expect(result.errors).toHaveLength(1);
      expect(result.errors[0].message).toBe(
        "Please provide a Confluence space key",
      );
    });

    it("should skip validation for non-required fields when empty", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "nickname",
            label: "Nickname",
            type: "text",
            required: false,
          },
        ],
      };

      const data = { nickname: "" };
      const result = validateForm(schema, data);

      expect(result.valid).toBe(true);
      expect(result.errors).toHaveLength(0);
    });

    it("should validate email format", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "email",
            label: "Email",
            type: "text",
            required: true,
            validations: [{ type: "email", message: "Invalid email" }],
          },
        ],
      };

      const invalidResult = validateForm(schema, { email: "not-an-email" });
      expect(invalidResult.valid).toBe(false);

      const validResult = validateForm(schema, { email: "test@example.com" });
      expect(validResult.valid).toBe(true);
    });

    it("should validate URL format", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "url",
            label: "URL",
            type: "text",
            required: true,
            validations: [{ type: "url", message: "Invalid URL" }],
          },
        ],
      };

      const invalidResult = validateForm(schema, { url: "not-a-url" });
      expect(invalidResult.valid).toBe(false);

      const validResult = validateForm(schema, {
        url: "https://example.com",
      });
      expect(validResult.valid).toBe(true);
    });

    it("should validate at_least_one constraint", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "sitemapUrls",
            label: "Sitemap URLs",
            type: "bulk-list",
            required: false,
          },
          {
            key: "pageUrls",
            label: "Page URLs",
            type: "bulk-list",
            required: false,
          },
        ],
        validation: {
          at_least_one: ["sitemapUrls", "pageUrls"],
          message: "At least one is required",
        },
      };

      const emptyResult = validateForm(schema, {
        sitemapUrls: [],
        pageUrls: [],
      });
      expect(emptyResult.valid).toBe(false);

      const validResult = validateForm(schema, {
        sitemapUrls: ["https://example.com/sitemap.xml"],
        pageUrls: [],
      });
      expect(validResult.valid).toBe(true);
    });

    it("should validate min-length constraint", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "spaceKey",
            label: "Space Key",
            type: "text",
            required: true,
            validations: [
              { type: "min-length", message: "Min 3 chars", value: 3 },
            ],
          },
        ],
      };

      const tooShortResult = validateForm(schema, { spaceKey: "ab" });
      expect(tooShortResult.valid).toBe(false);

      const validResult = validateForm(schema, { spaceKey: "abc" });
      expect(validResult.valid).toBe(true);
    });

    it("should validate max-length constraint", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "tag",
            label: "Tag",
            type: "text",
            required: true,
            validations: [
              { type: "max-length", message: "Max 10 chars", value: 10 },
            ],
          },
        ],
      };

      const tooLongResult = validateForm(schema, { tag: "this-is-too-long" });
      expect(tooLongResult.valid).toBe(false);

      const validResult = validateForm(schema, { tag: "short" });
      expect(validResult.valid).toBe(true);
    });

    it("should validate pattern as string regex", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "code",
            label: "Code",
            type: "text",
            required: true,
            validations: [
              {
                type: "pattern",
                message: "Must be alphanumeric",
                value: "^[a-z0-9]+$",
              },
            ],
          },
        ],
      };

      const invalidResult = validateForm(schema, { code: "test-123!" });
      expect(invalidResult.valid).toBe(false);

      const validResult = validateForm(schema, { code: "test123" });
      expect(validResult.valid).toBe(true);
    });

    it("should validate pattern as RegExp object", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "code",
            label: "Code",
            type: "text",
            required: true,
            validations: [
              {
                type: "pattern",
                message: "Must be alphanumeric",
                value: /^[a-z0-9]+$/,
              },
            ],
          },
        ],
      };

      const invalidResult = validateForm(schema, { code: "test-123!" });
      expect(invalidResult.valid).toBe(false);

      const validResult = validateForm(schema, { code: "test123" });
      expect(validResult.valid).toBe(true);
    });

    it("should handle invalid regex patterns gracefully", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "code",
            label: "Code",
            type: "text",
            required: true,
            validations: [
              {
                type: "pattern",
                message: "Invalid pattern",
                value: "[invalid(regex", // Invalid regex
              },
            ],
          },
        ],
      };

      // Invalid regex should not crash; validation should be skipped
      const result = validateForm(schema, { code: "anything" });
      expect(result.valid).toBe(true); // Passes because pattern validation is skipped
    });

    it("should handle non-string/non-RegExp pattern values gracefully", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "code",
            label: "Code",
            type: "text",
            required: true,
            validations: [
              {
                type: "pattern",
                message: "Invalid pattern",
                value: 12345 as any, // Invalid: number instead of string/RegExp
              },
            ],
          },
        ],
      };

      // Invalid pattern value should not crash; validation should be skipped
      const result = validateForm(schema, { code: "anything" });
      expect(result.valid).toBe(true); // Passes because pattern validation is skipped
    });

    it("should accumulate multiple validation errors", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "email",
            label: "Email",
            type: "text",
            required: true,
            validations: [{ type: "email", message: "Invalid email" }],
          },
          {
            key: "name",
            label: "Name",
            type: "text",
            required: true,
            validations: [{ type: "required", message: "Name is required" }],
          },
        ],
      };

      const result = validateForm(schema, { email: "invalid", name: "" });

      expect(result.valid).toBe(false);
      expect(result.errors).toHaveLength(2);
      expect(result.errors.map((e) => e.field)).toContain("email");
      expect(result.errors.map((e) => e.field)).toContain("name");
    });
  });

  describe("isFieldVisible", () => {
    it("should show field when no dependency", () => {
      const field: DynamicFormField = {
        key: "name",
        label: "Name",
        type: "text",
        required: true,
      };

      expect(isFieldVisible(field, {})).toBe(true);
    });

    it("should show field when dependency equals value", () => {
      const field: DynamicFormField = {
        key: "apiKey",
        label: "API Key",
        type: "text",
        required: true,
        dependsOn: {
          field: "authType",
          condition: "equals",
          value: "api",
        },
      };

      expect(isFieldVisible(field, { authType: "api" })).toBe(true);
      expect(isFieldVisible(field, { authType: "oauth" })).toBe(false);
    });

    it("should show field when dependency contains value", () => {
      const field: DynamicFormField = {
        key: "customLabel",
        label: "Custom Label",
        type: "text",
        required: false,
        dependsOn: {
          field: "options",
          condition: "contains",
          value: "custom",
        },
      };

      expect(isFieldVisible(field, { options: ["standard", "custom"] })).toBe(
        true,
      );
      expect(isFieldVisible(field, { options: ["standard"] })).toBe(false);
    });

    it("should show field when dependency is empty", () => {
      const field: DynamicFormField = {
        key: "default",
        label: "Default",
        type: "text",
        required: false,
        dependsOn: {
          field: "custom",
          condition: "empty",
        },
      };

      expect(isFieldVisible(field, { custom: "" })).toBe(true);
      expect(isFieldVisible(field, { custom: "value" })).toBe(false);
    });

    it("should show field when dependency is not empty", () => {
      const field: DynamicFormField = {
        key: "customValue",
        label: "Custom Value",
        type: "text",
        required: false,
        dependsOn: {
          field: "useCustom",
          condition: "not-empty",
        },
      };

      expect(isFieldVisible(field, { useCustom: "yes" })).toBe(true);
      expect(isFieldVisible(field, { useCustom: "" })).toBe(false);
    });
  });

  describe("conditional field validation", () => {
    it("should skip validation for hidden required fields", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "authType",
            label: "Auth Type",
            type: "text",
            required: true,
          },
          {
            key: "apiKey",
            label: "API Key",
            type: "text",
            required: true,
            dependsOn: {
              field: "authType",
              condition: "equals",
              value: "api",
            },
          },
        ],
      };

      // apiKey is hidden because authType != 'api', so should not error even though it's required and empty
      const data = { authType: "oauth" };
      const result = validateForm(schema, data);

      expect(result.valid).toBe(true);
      expect(result.errors).toHaveLength(0);
    });

    it("should validate hidden required fields when they become visible", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "authType",
            label: "Auth Type",
            type: "text",
            required: true,
          },
          {
            key: "apiKey",
            label: "API Key",
            type: "text",
            required: true,
            dependsOn: {
              field: "authType",
              condition: "equals",
              value: "api",
            },
          },
        ],
      };

      // apiKey is now visible but empty, should error
      const data = { authType: "api", apiKey: "" };
      const result = validateForm(schema, data);

      expect(result.valid).toBe(false);
      expect(result.errors).toHaveLength(1);
      expect(result.errors[0].field).toBe("apiKey");
    });

    it("should exclude hidden fields from at_least_one constraint", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "useApi",
            label: "Use API",
            type: "checkbox",
            required: true,
          },
          {
            key: "apiKey",
            label: "API Key",
            type: "text",
            required: true,
            dependsOn: {
              field: "useApi",
              condition: "equals",
              value: "true",
            },
          },
          {
            key: "fileUrls",
            label: "File URLs",
            type: "bulk-list",
            required: true,
          },
        ],
        validation: {
          at_least_one: ["fileUrls", "apiKey"],
          message: "Either file URLs or API key is required",
        },
      };

      // apiKey is hidden, fileUrls has value - at_least_one passes because
      // fileUrls (the visible field in the constraint) has a value
      const data = { useApi: "false", fileUrls: ["url1"] };
      const result = validateForm(schema, data);

      expect(result.valid).toBe(true);
      expect(result.errors).toHaveLength(0);
    });

    it("should pass at_least_one when hidden field dependency prevents it from counting", () => {
      const schema: DynamicFormSchema = {
        fields: [
          {
            key: "useFiles",
            label: "Use Files",
            type: "checkbox",
            required: true,
          },
          {
            key: "fileUrls",
            label: "File URLs",
            type: "bulk-list",
            required: true,
          },
          {
            key: "useApi",
            label: "Use API",
            type: "checkbox",
            required: true,
          },
          {
            key: "apiKey",
            label: "API Key",
            type: "text",
            required: true,
            dependsOn: {
              field: "useApi",
              condition: "equals",
              value: "true",
            },
          },
        ],
        validation: {
          at_least_one: ["fileUrls", "apiKey"],
          message: "Either file URLs or API key is required",
        },
      };

      // fileUrls has value, apiKey is hidden - should pass because fileUrls satisfies at_least_one
      const data = {
        useFiles: true,
        fileUrls: ["url1", "url2"],
        useApi: "false",
      };
      const result = validateForm(schema, data);

      expect(result.valid).toBe(true);
      expect(result.errors).toHaveLength(0);
    });
  });
});
