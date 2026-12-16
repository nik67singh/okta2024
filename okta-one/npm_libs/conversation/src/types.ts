import "react";

declare module "react" {
  interface HTMLAttributes<T> {
    popover?: "auto" | "manual" | "hint" | "" | undefined;
  }
}

/**
 * Data classification: Okta Restricted — Okta Data Classification and Handling
 * Standard. A thread's messages carry conversation content that can include
 * personal information, so Thread/Message are Restricted.
 */
export interface Thread {
  id: string;
  title: string;
  messages: Message[];
}

export type Role = "human" | "ai" | "error";

export interface ThinkingStep {
  node: string;
  text: string;
}

export interface Source {
  uri: string;
  title: string;
}

/**
 * A generic, extensible HITL form field. `component_type` is intentionally a
 * bare `string` (not a union) — the renderer falls back to `input_text` for
 * any value it doesn't recognize, so the backend can add new component types
 * without a client release. See HitlFormField.KNOWN_COMPONENT_TYPES for the
 * set with a dedicated renderer today.
 */
export interface HitlFormFieldOption {
  label: string;
  value: string;
}

export interface HitlFormField {
  id: string;
  component_type: string;
  label: string;
  value?: string | string[] | boolean | null;
  required?: boolean;
  readonly?: boolean;
  options?: HitlFormFieldOption[];
  placeholder?: string | null;
}

export interface HitlFormAction {
  id?: string;
  label: string;
  action?: "approve" | "reject" | "cancel" | "submit" | string;
  value?: string;
  field_id?: string;
  form_values?: Record<string, string>;
  variant?: "primary" | "secondary" | "tertiary" | "floating";
}

/**
 * The structured HITL form contract. The renderer treats `fields` and
 * `actions` as the source of truth for editability and available buttons.
 */
export interface HitlForm {
  title: string;
  caption?: string | null;
  description?: string | null;
  readonly?: boolean;
  fields: HitlFormField[];
  actions?: HitlFormAction[];
  form_actions?: HitlFormAction[];
}

export interface HitlApproval {
  type: string;
  title: string;
  summary: string;
  decisions: string[];
  /** Source of truth for rendering HITL form UI. */
  form?: HitlForm | null;
}

/**
 * Data classification: Okta Restricted — Okta Data Classification and Handling
 * Standard. Feedback comments are free text tied to conversation content, so
 * they are classified consistently with the conversation itself (Restricted).
 */
export interface MessageFeedback {
  helpful: boolean;
  reasons?: string[] | null;
  comment?: string | null;
}

/**
 * Data classification: Okta Restricted — Okta Data Classification and Handling
 * Standard. Message content is conversation text that can include personal
 * information.
 */
export interface Message {
  id: string;
  role: Role;
  content: string;
  timestamp: string;
  thinking_steps?: ThinkingStep[] | null;
  source_list?: Source[] | null;
  hitl?: HitlApproval;
  feedback?: MessageFeedback | null;
  /** Which skill/agent produced this response. Only rendered when the
   * consumer opts in via `Conversation.Props.showRoutedSkill`. */
  routed_skill?: string | null;
  /** Every skill routed for this response, with the primary skill first. */
  routed_skills?: string[] | null;
}
