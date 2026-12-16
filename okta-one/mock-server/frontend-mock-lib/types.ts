// Type definitions mirrored from frontend/src/global.d.ts
export type TitleStatus = 'ready' | 'pending' | 'failed';

export type Role = 'human' | 'ai' | 'error';

export interface ThinkingStep {
  node: string;
  text: string;
}

export interface Source {
  uri: string;
  title: string;
}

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
  action?: 'approve' | 'reject' | 'cancel' | 'submit' | string;
  value?: string;
  field_id?: string;
  form_values?: Record<string, string>;
  variant?: 'primary' | 'secondary' | 'tertiary' | 'floating';
}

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
  form?: HitlForm | null;
}

export interface MessageFeedback {
  helpful: boolean;
  reasons?: string[] | null;
  comment?: string | null;
}

export interface Message {
  id: string;
  role: Role;
  content: string;
  timestamp: string;
  thinking_steps?: ThinkingStep[] | null;
  source_list?: Source[] | null;
  hitl?: HitlApproval;
  feedback?: MessageFeedback | null;
}

export interface MeResponse {
  authenticated: boolean;
  user: {
    sub: string;
    email: string;
    name?: string;
    country?: string;
    state?: string;
    department?: string;
    direct_report?: boolean;
    location?: string;
    manager?: string;
    worker_type?: string;
  } | null;
  connectors: Record<string, { connected: boolean; error?: string }>;
  token_ref_id: string | null;
  interaction_uris: Record<string, string>;
}
