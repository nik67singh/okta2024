import type React from "react";
import type { FieldDependency, ValidationRule } from "@/types/dynamic-forms";

export interface WizardData {
  // Step 1
  name: string;
  description: string;
  // Step 4
  ownerEmails: string[];
  // Step 2
  sourceType: string; // wizard tile identifier (e.g. "confluence", "other")
  dbDataSourceType: string; // actual datatypemapping.datasource_type submitted to API
  sourceConfig: Record<string, string>;
  sourceName: string;
  customTags: string[];
  exclusionFilters: string[];
  // Step 3
  classification: string;
  piiPolicy: string;
  selectedCollection: string;
}

export interface SourceField {
  key: string;
  label: string;
  required: boolean;
  placeholder: string;
  type?:
    | "text"
    | "checkbox"
    | "textarea"
    | "select"
    | "multiselect"
    | "display"
    | "bulk-list"
    | "add-list";
  default?: string;
  csvDelimiter?: string;
  itemPlaceholder?: string;
  minItems?: number;
  maxItems?: number;
  validations?: ValidationRule[];
  dependsOn?: FieldDependency;
}

export interface SourceTypeOption {
  value: string; // source_type slug from connector_configs
  label: string; // display label from connector_configs.name
  icon: React.ElementType;
  fields: SourceField[];
  uiConfig?: {
    validation?: { at_least_one?: string[]; message?: string };
    metadata?: Array<{
      key: string;
      label: string;
      value: string;
      description?: string;
    }>;
  };
  connectorId: string; // connector_configs.id — used as data_source.connector_id
}
