import { CollectionSource } from "@/features/collections/unified-collection";
import { EscalationRule } from "@/features/skills/types";

export interface SkillFormValues {
  skill_name: string;
  skill_description: string;
  category_id: string;
  collection_id: string;
  collection_source: CollectionSource | "";
  system_prompt_content: string;
  escalation_rules: EscalationRule[];
}

export interface AvailableTool {
  id: string;
  name: string;
  mcpServerName?: string;
  toolNames?: string[];
  mcpUrl?: string;
}

const matchesAll = (tool: AvailableTool, keywords: string[]): boolean => {
  const hay = [tool.name, tool.mcpServerName ?? "", ...(tool.toolNames ?? [])]
    .join(" ")
    .toLowerCase();
  return keywords.every((k) => hay.includes(k));
};

/**
 * RAG tool kinds — extending support for a new collection backend means
 * adding one entry here. Each kind binds a CollectionSource (the storage
 * key written to the skill row) to the predicate that identifies its
 * MCP tool and the label rendered on the tool card.
 */
export interface RagToolKind {
  source: CollectionSource;
  label: string;
  match: (t: AvailableTool) => boolean;
}

export const RAG_TOOL_KINDS: RagToolKind[] = [
  {
    source: CollectionSource.Kendra,
    label: "Kendra RAG",
    match: (t) => matchesAll(t, ["kendra"]),
  },
  {
    source: CollectionSource.UDP,
    label: "UDP RAG",
    match: (t) => matchesAll(t, ["udp", "rag", "mcp"]),
  },
];

export const ragKindForTool = (t: AvailableTool): RagToolKind | undefined =>
  RAG_TOOL_KINDS.find((k) => k.match(t));

export const isUdpRagTool = (t: AvailableTool): boolean =>
  ragKindForTool(t)?.source === CollectionSource.UDP;
