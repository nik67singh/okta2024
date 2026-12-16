/**
 * Dynamic Form System Types
 * Defines the schema for database-driven UI forms with support for various field types.
 * Used for rendering connector configuration UIs based on ui_config from the database.
 */

/**
 * Field type definitions supporting all connector configuration scenarios
 */
export type DynamicFieldType =
  | "display" // Display-only metadata value (connector-level info)
  | "text" // Single-line text input (url, email, text)
  | "textarea" // Multi-line text input
  | "checkbox" // Boolean toggle
  | "select" // Single select dropdown
  | "multiselect" // Multi-select dropdown (for when select has multiple: true)
  | "add-list" // Dynamic array with add/remove buttons (e.g., space keys, folder IDs)
  | "bulk-list"; // Bulk import via textarea/CSV/paste (e.g., URLs, IDs)

/**
 * Validation rule types for field-level validation
 */
export type ValidationRuleType =
  | "required" // Field must not be empty
  | "email" // Must be valid email
  | "url" // Must be valid URL
  | "uuid" // Must be valid UUID
  | "pattern" // Must match regex pattern
  | "min-length" // Minimum string length
  | "max-length" // Maximum string length
  | "custom"; // Custom validation function (defined in validators)

/**
 * Single validation rule
 */
export interface ValidationRule {
  type: ValidationRuleType;
  message: string; // Error message to display
  value?: string | number | RegExp; // Pattern or threshold (for min/max-length, pattern)
}

/**
 * Condition for conditional field visibility
 */
export interface FieldDependency {
  field: string; // Field key this field depends on
  condition: "equals" | "contains" | "empty" | "not-empty";
  value?: string | string[]; // Value to match for "equals"/"contains"
}

/**
 * Option for select/multiselect fields
 */
export interface DynamicFieldOption {
  label: string;
  value: string;
  description?: string; // Optional helper text for the option
}

export interface DynamicFormMetadataItem {
  key: string;
  label: string;
  value?: string;
  description?: string;
}

/**
 * Core field definition - used in ui_config from database
 * This is the contract between backend and frontend
 *
 * DESIGN PATTERN: Connector-Level Instance URLs
 * System instance URLs (Confluence URL, Salesforce instanceUrl, etc.) should be:
 * - Prefer type: "display" in the ui_config
 * - Or fall back to text + readOnly for backwards compatibility
 * - Pre-populated from connector secrets by the backend
 * - Displayed to users but not editable at data source level
 * Rationale: Each connector instance points to exactly one target system instance.
 * If multiple instances exist, create separate connectors with different credentials.
 */
export interface DynamicFormField {
  // Basic properties
  key: string; // Unique identifier for the field
  label: string; // Display label in UI
  type: DynamicFieldType; // Field type determines renderer
  required: boolean; // Whether field is mandatory

  // Display properties
  placeholder?: string; // Input placeholder text
  description?: string; // Help text below field
  helpText?: string; // Tooltip or expanded help
  default?: unknown; // Default value

  // Validation
  validations?: ValidationRule[]; // Field-level validation rules

  // Visibility/Dependencies
  dependsOn?: FieldDependency; // Show/hide based on another field

  // Select/Multiselect specific
  options?: DynamicFieldOption[]; // Options for select fields
  searchable?: boolean; // Enable search in select (Phase 2)
  multiple?: boolean; // Allow multiple selections
  allowCustom?: boolean; // Allow users to add custom options not in the list

  // List field specific (add-list, bulk-list)
  minItems?: number; // Minimum array items
  maxItems?: number; // Maximum array items
  itemPlaceholder?: string; // Placeholder for individual list items

  // CSV parsing (bulk-list specific)
  allowCsv?: boolean; // Allow CSV upload/paste
  csvDelimiter?: string; // CSV delimiter (default: comma or newline)
  onePerLine?: boolean; // Each item on new line instead of comma-separated
  exportConfig?: {
    enabled: boolean;
    label?: string; // Button label e.g. "Export CSV"
    filename?: string; // Download filename
  };

  // Advanced (Phase 2)
  optionsEndpoint?: string; // API endpoint to fetch dynamic options
  dependentFieldKey?: string; // Parent field key for cascading dropdowns
  disabled?: boolean; // Disable field (computed or static)
  readOnly?: boolean; // Read-only field
  customValidator?: string; // Reference to custom validator function key
}

/**
 * Complete form schema - collection of fields
 */
export interface DynamicFormSchema {
  icon?: string; // Icon name for UI display (e.g., "cloud", "globe")
  metadata?: DynamicFormMetadataItem[]; // Display-only connector metadata shown above fields
  fields: DynamicFormField[]; // All fields in the form
  identity_fields?: string[]; // Fields that form unique identifier for the config
  scope_type?: string; // Backend scope_type value for this connector
  validation?: {
    at_least_one?: string[]; // At least one of these field keys must be non-empty
    message?: string; // Optional UI message (Phase 2 display)
  };
  sections?: FormSection[]; // Optional: group fields into sections (Phase 2)
}

/**
 * Grouped section of fields (Phase 2)
 */
export interface FormSection {
  key: string;
  label: string;
  collapsible?: boolean;
  collapsed?: boolean;
  fields: DynamicFormField[];
}

/**
 * Form submission data - values collected from form
 */
export interface DynamicFormData {
  [key: string]: unknown; // Field key -> value
}

/**
 * Field validation error
 */
export interface FieldError {
  field: string;
  message: string;
  type: ValidationRuleType;
}

/**
 * Form validation result
 */
export interface FormValidationResult {
  valid: boolean;
  errors: FieldError[];
}

/**
 * UI config from database - transformed into DynamicFormSchema
 * This is the raw JSON structure stored in connector_configs.ui_config
 */
export interface UIConfigRaw {
  icon?: string;
  metadata?: Array<{
    key: string;
    label: string;
    value?: string;
    description?: string;
    [key: string]: unknown;
  }>;
  fields: Array<{
    key: string;
    label: string;
    type?: string; // May be undefined - defaults to "text"
    required?: boolean; // May be undefined - defaults to true
    placeholder?: string;
    default?: unknown;
    options?: Array<{ label: string; value: string }>;
    [key: string]: unknown; // Allow unknown properties for forward compatibility
  }>;
  identity_fields?: string[];
  validation?: {
    at_least_one?: string[];
    message?: string;
  };
  [key: string]: unknown;
}

/**
 * Props for DynamicField renderer component
 */
export interface DynamicFieldProps {
  field: DynamicFormField;
  value: unknown;
  onChange: (value: unknown) => void;
  onBlur?: () => void;
  error?: string;
  disabled?: boolean;
  formData?: DynamicFormData; // Full form state (for dependent fields)
}
