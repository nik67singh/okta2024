export type ChatMode =
  "okta-one" | "single-skill" | "skill-group" | "legacy-agent";

export interface ChatModeConfig {
  id: ChatMode;
  label: string;
  description: string;
  badge?: string;
}
