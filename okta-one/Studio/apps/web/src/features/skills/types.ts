import type { KnownSkillStatus } from "@/types/studio-status";
export interface EscalationRule {
  name: string;
  type: "escalation_message" | "escalation_tool";
  topics: string[];
  message?: string;
  tool_id?: string;
  injected_params?: Record<string, string>;
}

export interface EscalationRuleConfig {
  rules: EscalationRule[];
}

// A single utterance (sample user message) for a skill
export interface Utterance {
  utterance_id: string;
  utterance_text: string;
  is_synthetic: boolean; // true = AI-generated, false = human-provided
}

export interface SkillOwner {
  user_id: string;
  email: string;
  display_name?: string | null;
  status?: string;
}

export interface SkillCategory {
  category_id: string;
  category_name: string;
  display_name: string;
  category_description?: string | null;
}

export type SkillStatus = KnownSkillStatus;

// Mirrors the `skill` table in the database
export interface Skill {
  skill_id: string;
  skill_name: string;
  skill_description: string;
  is_enabled: boolean;
  status: SkillStatus;
  priority: number;
  system_prompt_name: string | null;
  guardrail_config: object | null;
  escalation_rule: EscalationRuleConfig | { description: string } | null;
  is_deleted: boolean;
  created_at: string;
  updated_at: string;
  category_id: string | null;
  category_name: string | null;
  category_display_name?: string | null;
  collection_id: string | null;
  collection_source: string | null;
  collection_name: string | null;
  created_by: string | null;
  last_updated_by: string | null;
  tools?: SkillTool[];
  utterances?: Utterance[];
  owners?: SkillOwner[];
  // Set when this skill was created via POST /api/skills/{id}/clone. source_skill_name
  // is denormalized by the API alongside the id so this view never needs a second
  // fetch just to render "Cloned from X".
  source_skill_id?: string | null;
  source_skill_name?: string | null;
}

// A tool attached to a skill (from skill_tool_config)
export interface SkillTool {
  tool_id: string;
  tool_name: string;
  injected_params: Record<string, unknown>;
}

// A skill suggested by the AI — not yet saved to DB
export interface GeneratedSkill {
  skill_name: string;
  skill_description: string;
  category_name: string;
  sample_utterances: string[];
  tools_needed: string[]; // names of tools this skill needs
  guardrails: string[]; // topics to block (legacy — still used by AI generation)
  escalation_triggers: string[]; // scenarios requiring human handoff (legacy)
  escalation_rules?: EscalationRule[];
  status: "new" | "exists"; // set by frontend: does it already exist in DB?
}

// A tool suggested by the AI
export interface GeneratedTool {
  tool_name: string;
  description: string;
  operations: string[];
  requires_confirmation: boolean;
  status: "available" | "missing"; // set by frontend: is it in DB?
  existing_tool_id?: string;
}

// Full response from the /api/skills/generate endpoint
export interface GenerateSkillsResponse {
  skills: GeneratedSkill[];
  tools: GeneratedTool[];
  cross_cutting_concerns: string[];
  implementation_notes: string[];
}
