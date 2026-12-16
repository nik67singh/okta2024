import type React from "react";
import {
  Briefcase,
  Cloud,
  Database,
  FolderPlus,
  Globe,
  HardDrive,
  Layers,
  MoreHorizontal,
  Server,
} from "lucide-react";
import { dataSourceEditorTranslations } from "./translations";
import type { WizardData } from "./types";

// Icon name (string slug stored in connector_configs.ui_config.icon) →
// React component. Icons can't ship in JSON, so they live here while everything
// else (fields, defaults) comes from the DB.
export const SOURCE_TYPE_ICON_MAP: Record<string, React.ElementType> = {
  layers: Layers,
  server: Server,
  "hard-drive": HardDrive,
  globe: Globe,
  cloud: Cloud,
  briefcase: Briefcase,
  "folder-plus": FolderPlus,
  database: Database,
};

export const FALLBACK_SOURCE_ICON = MoreHorizontal;

// UI options for "Who should have access?" and "Does your data contain PII?".
// Each `value` is the backend contract (classification / pii_handling enums in
// rag/routes.py) and is what gets saved. Only the labels follow the design.
// "Limited" is stored as CONFIDENTIAL and "Mask" as redact, because the API
// rejects values outside its enums.
// Labels are read through getters rather than stored as strings. Module-level
// strings would be frozen at import time, before the locale is applied.
export const CLASSIFICATION_VALUES = [
  "PUBLIC",
  "INTERNAL",
  "CONFIDENTIAL",
  "RESTRICTED",
] as const;

export const PII_POLICY_VALUES = ["allow", "redact", "drop"] as const;

export type ClassificationValue = (typeof CLASSIFICATION_VALUES)[number];
export type PiiPolicyValue = (typeof PII_POLICY_VALUES)[number];

export function getClassificationOptions() {
  return CLASSIFICATION_VALUES.map((value) => ({
    value,
    label: dataSourceEditorTranslations.classification.optionLabel(value),
  }));
}

export function getPiiPolicyOptions() {
  return PII_POLICY_VALUES.map((value) => ({
    value,
    label: dataSourceEditorTranslations.classification.piiPolicyLabel(value),
  }));
}

export const DEFAULT_DATA: WizardData = {
  name: "",
  description: "",
  ownerEmails: [],
  sourceType: "",
  dbDataSourceType: "",
  sourceConfig: {},
  sourceName: "",
  customTags: [],
  exclusionFilters: [],
  classification: "INTERNAL",
  piiPolicy: "allow",
  selectedCollection: "",
};
