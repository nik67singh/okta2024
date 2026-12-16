"use client";

import { useState, useCallback } from "react";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import {
  Loader2,
  CheckCircle2,
  AlertTriangle,
  Sparkles,
  Wrench,
  FileText,
  MessageSquare,
  Download,
  Copy,
  Check,
  Server,
} from "lucide-react";
import { toast } from "@/components/ui/toast";
import { API_ENDPOINTS } from "@/lib/api-config";
import type { SkillCategoryResponse } from "@/lib/apiClient";
import type { GeneratedSkill, GeneratedTool } from "../../types";

function MissingToolCard({ tool }: { tool: GeneratedTool }) {
  const [copied, setCopied] = useState(false);

  const spec = {
    name: tool.tool_name,
    description: tool.description,
    version: "0.1.0",
    tools: tool.operations.map((op) => ({
      name: op.replace(/\s+/g, "_").toLowerCase(),
      description: op,
      inputSchema: { type: "object", properties: {} },
    })),
    requires_confirmation: tool.requires_confirmation,
  };
  const specJson = JSON.stringify(spec, null, 2);

  const handleCopy = useCallback(() => {
    navigator.clipboard.writeText(specJson);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }, [specJson]);

  const handleDownload = useCallback(() => {
    const blob = new Blob([specJson], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${tool.tool_name.replace(/\s+/g, "-").toLowerCase()}-mcp-spec.json`;
    a.click();
    URL.revokeObjectURL(url);
  }, [specJson, tool.tool_name]);

  return (
    <Card className="border-orange-200 bg-orange-50/30">
      <CardHeader className="pb-2">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-2">
            <Server className="h-4 w-4 text-orange-600" />
            <CardTitle className="text-sm font-semibold">
              {tool.tool_name}
            </CardTitle>
          </div>
          <Badge
            variant="outline"
            className="shrink-0 border-orange-200 bg-orange-100 text-xs text-orange-700"
          >
            Missing
          </Badge>
        </div>
        <p className="text-muted-foreground mt-1 text-xs">{tool.description}</p>
      </CardHeader>
      <CardContent className="space-y-2 pt-0">
        {tool.operations?.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {tool.operations.map((op, i) => (
              <Badge
                key={i}
                variant="outline"
                className="bg-white text-xs font-normal"
              >
                {op}
              </Badge>
            ))}
          </div>
        )}
        <div className="flex gap-1">
          <Button
            size="sm"
            variant="outline"
            className="h-6 px-2 text-xs"
            onClick={handleCopy}
          >
            {copied ? (
              <Check className="mr-1 h-3 w-3 text-green-600" />
            ) : (
              <Copy className="mr-1 h-3 w-3" />
            )}
            {copied ? "Copied" : "Copy Spec"}
          </Button>
          <Button
            size="sm"
            variant="outline"
            className="h-6 px-2 text-xs"
            onClick={handleDownload}
          >
            <Download className="mr-1 h-3 w-3" />
            Download
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

interface Props {
  skills: GeneratedSkill[];
  tools: GeneratedTool[];
  categories: SkillCategoryResponse[];
  onSubmit: () => void;
  onBack: () => void;
}

type SavePhase = "idle" | "prompts" | "saving" | "done";

interface SkillProgress {
  name: string;
  promptDone: boolean;
  savedDone: boolean;
  error?: string;
}

export function Step4Summary({
  skills,
  tools,
  categories,
  onSubmit,
  onBack,
}: Props) {
  const [phase, setPhase] = useState<SavePhase>("idle");
  const [skillProgress, setSkillProgress] = useState<SkillProgress[]>([]);
  const [stats, setStats] = useState({ saved: 0, failed: 0 });

  const missingTools = tools.filter((t) => t.status === "missing");
  const coworkerName = (categoryName?: string | null) => {
    const value = categoryName?.trim();
    if (!value) return "";
    const category = categories.find(
      (item) =>
        item.category_name.toLowerCase() === value.toLowerCase() ||
        item.display_name.toLowerCase() === value.toLowerCase(),
    );
    return category?.display_name?.trim() || value;
  };
  const availableTools = tools.filter((t) => t.status === "available");

  const submitting = phase !== "idle" && phase !== "done";
  const totalSteps = skills.length * 2; // prompt + save for each
  const completedSteps =
    skillProgress.filter((s) => s.promptDone).length +
    skillProgress.filter((s) => s.savedDone).length;

  const handleSubmit = async () => {
    // Initialize progress tracking
    const initialProgress: SkillProgress[] = skills.map((s) => ({
      name: s.skill_name,
      promptDone: false,
      savedDone: false,
    }));
    setSkillProgress(initialProgress);
    setStats({ saved: 0, failed: 0 });

    // Phase 1: Generate system prompts for all skills
    setPhase("prompts");
    const promptResults: (string | null)[] = [];

    for (let i = 0; i < skills.length; i++) {
      const skill = skills[i];
      try {
        const res = await fetch("/api/fastapi/expert-agents/generate-prompt", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            skill_name: skill.skill_name,
            skill_description: skill.skill_description,
          }),
        });
        if (!res.ok) throw new Error("Prompt generation failed");
        const data = await res.json();
        promptResults.push(data.prompt ?? null);
      } catch {
        promptResults.push(null);
      }
      setSkillProgress((prev) =>
        prev.map((p, idx) => (idx === i ? { ...p, promptDone: true } : p)),
      );
    }

    // Phase 2: Save skills with full data + auto-link available tools by ID
    setPhase("saving");
    let saved = 0;
    let failed = 0;

    // Build a lookup: tool_name (lowercase) → existing_tool_id for available tools
    const toolIdByName = new Map<string, string>();
    for (const t of tools) {
      if (t.status === "available" && t.existing_tool_id) {
        toolIdByName.set(t.tool_name.toLowerCase(), t.existing_tool_id);
      }
    }

    for (let i = 0; i < skills.length; i++) {
      const skill = skills[i];
      try {
        // Resolve tool IDs for this skill's tools_needed
        const skillToolIds = (skill.tools_needed ?? [])
          .map((name) => toolIdByName.get(name.toLowerCase()))
          .filter((id): id is string => !!id);

        const res = await fetch(API_ENDPOINTS.skills, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            skill_name: skill.skill_name,
            skill_description: skill.skill_description,
            is_enabled: false,
            status: "draft",
            // Auto-link available tools by ID
            tool_ids: skillToolIds,
            // Utterances — backend will save these + auto-generate more to reach 12
            utterances: skill.sample_utterances ?? [],
            // System prompt — backend will push to LangSmith
            system_prompt_content: promptResults[i] ?? undefined,
            // Escalation — use structured rules if available; fall back to converting legacy fields
            escalation_rule: (() => {
              if (skill.escalation_rules?.length) {
                return { rules: skill.escalation_rules };
              }
              const topics = [
                ...(skill.guardrails ?? []),
                ...(skill.escalation_triggers ?? []),
              ];
              if (!topics.length) return undefined;
              return {
                rules: [
                  {
                    name: "escalation",
                    type: "escalation_message" as const,
                    topics,
                    message: "",
                  },
                ],
              };
            })(),
          }),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || "Save failed");
        }
        saved++;
        setSkillProgress((prev) =>
          prev.map((p, idx) => (idx === i ? { ...p, savedDone: true } : p)),
        );
      } catch (e) {
        failed++;
        setSkillProgress((prev) =>
          prev.map((p, idx) =>
            idx === i
              ? {
                  ...p,
                  savedDone: true,
                  error: e instanceof Error ? e.message : "Failed",
                }
              : p,
          ),
        );
      }
      setStats({ saved, failed });
    }

    setPhase("done");

    if (failed > 0) {
      toast.error(
        `${failed} skill(s) failed to save. ${saved} saved successfully.`,
      );
    } else {
      toast.success(
        `All ${saved} skills created with prompts, utterances, and guardrails.`,
        { richColors: true },
      );
    }
  };

  return (
    <div className="max-w-4xl space-y-6">
      {/* ── Summary Header ── */}
      <div className="bg-muted/30 space-y-4 rounded-lg border p-5">
        <h2 className="text-lg font-semibold">Summary</h2>
        <p className="text-muted-foreground text-sm">
          Each skill will be created with a <strong>system prompt</strong>{" "}
          (auto-generated via AI and pushed to LangSmith),{" "}
          <strong>utterances</strong> (your samples + AI-generated to reach 12),
          guardrails, and escalation rules.
        </p>
        <div className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
          <div className="space-y-1">
            <div className="text-muted-foreground flex items-center gap-1.5">
              <Sparkles className="h-4 w-4" /> Skills
            </div>
            <p className="text-2xl font-bold">{skills.length}</p>
          </div>
          <div className="space-y-1">
            <div className="text-muted-foreground flex items-center gap-1.5">
              <Wrench className="h-4 w-4" /> Tools
            </div>
            <p className="text-2xl font-bold">{tools.length}</p>
          </div>
          <div className="space-y-1">
            <div className="flex items-center gap-1.5 text-green-700">
              <CheckCircle2 className="h-4 w-4" /> Available
            </div>
            <p className="text-2xl font-bold">{availableTools.length}</p>
          </div>
          {missingTools.length > 0 && (
            <div className="space-y-1">
              <div className="flex items-center gap-1.5 text-orange-600">
                <AlertTriangle className="h-4 w-4" /> Missing
              </div>
              <p className="text-2xl font-bold">{missingTools.length}</p>
            </div>
          )}
        </div>
      </div>

      {/* ── What will be created ── */}
      <div className="space-y-1 rounded-md border bg-blue-50 p-4 text-sm text-blue-800">
        <p className="font-medium">
          For each skill, the platform will automatically:
        </p>
        <ul className="list-inside list-disc space-y-0.5 text-xs">
          <li>Generate a tailored system prompt and push it to LangSmith</li>
          <li>
            Save your{" "}
            {skills.reduce(
              (sum, s) => sum + (s.sample_utterances?.length ?? 0),
              0,
            )}{" "}
            sample utterances + auto-generate more to reach 12 per coworker
            skill
          </li>
          <li>
            Create routing embeddings for intelligent coworker skill selection
          </li>
          <li>Save guardrail configurations and escalation rules</li>
        </ul>
      </div>

      <Separator />

      {/* ── Skills List ── */}
      <div className="space-y-3">
        <h3 className="text-muted-foreground text-sm font-medium tracking-wide uppercase">
          Skills to Create
        </h3>
        <div className="grid gap-3 md:grid-cols-2">
          {skills.map((skill, i) => {
            const sp = skillProgress[i];
            return (
              <Card
                key={i}
                className={`border ${sp?.error ? "border-red-200 bg-red-50/30" : sp?.savedDone ? "border-green-200 bg-green-50/30" : ""}`}
              >
                <CardHeader className="pb-2">
                  <div className="flex items-start justify-between gap-2">
                    <CardTitle className="text-sm font-semibold">
                      {skill.skill_name}
                    </CardTitle>
                    <div className="flex gap-1">
                      {skill.category_name && (
                        <Badge
                          variant="outline"
                          className="text-xs"
                        >
                          {coworkerName(skill.category_name)}
                        </Badge>
                      )}
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="space-y-2 pt-0">
                  <p className="text-muted-foreground line-clamp-2 text-xs">
                    {skill.skill_description}
                  </p>
                  {skill.guardrails?.length > 0 && (
                    <div className="text-xs">
                      <span className="font-medium text-red-600">
                        Guardrails:
                      </span>{" "}
                      <span className="text-muted-foreground">
                        {skill.guardrails.join(", ")}
                      </span>
                    </div>
                  )}
                  {skill.escalation_triggers?.length > 0 && (
                    <div className="text-xs">
                      <span className="font-medium text-amber-600">
                        Escalation:
                      </span>{" "}
                      <span className="text-muted-foreground">
                        {skill.escalation_triggers.join(", ")}
                      </span>
                    </div>
                  )}
                  <div className="text-muted-foreground flex gap-3 text-xs">
                    <span className="flex items-center gap-1">
                      <MessageSquare className="h-3 w-3" />
                      {skill.sample_utterances?.length ?? 0} utterances
                    </span>
                    {skill.tools_needed?.length > 0 && (
                      <span className="flex items-center gap-1">
                        <Wrench className="h-3 w-3" />
                        {skill.tools_needed.length} tool
                        {skill.tools_needed.length > 1 ? "s" : ""}
                      </span>
                    )}
                    <span className="flex items-center gap-1">
                      <FileText className="h-3 w-3" /> Prompt
                    </span>
                  </div>

                  {/* Per-skill progress during save */}
                  {sp && phase !== "idle" && (
                    <div className="flex items-center gap-2 pt-1 text-xs">
                      {sp.error ? (
                        <span className="text-red-600">✗ {sp.error}</span>
                      ) : sp.savedDone ? (
                        <span className="flex items-center gap-1 text-green-600">
                          <CheckCircle2 className="h-3 w-3" /> Created
                        </span>
                      ) : sp.promptDone ? (
                        <span className="text-muted-foreground flex items-center gap-1">
                          <Loader2 className="h-3 w-3 animate-spin" /> Saving...
                        </span>
                      ) : (
                        <span className="text-muted-foreground flex items-center gap-1">
                          <Loader2 className="h-3 w-3 animate-spin" />{" "}
                          Generating prompt...
                        </span>
                      )}
                    </div>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      </div>

      {/* ── Tools Overview ── */}
      {tools.length > 0 && (
        <>
          <Separator />
          <div className="space-y-3">
            <h3 className="text-muted-foreground text-sm font-medium tracking-wide uppercase">
              Tools Referenced
            </h3>

            {/* Available tools — compact badges */}
            {availableTools.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {availableTools.map((tool, i) => (
                  <Badge
                    key={i}
                    variant="outline"
                    className="border-green-200 bg-green-50 text-xs text-green-700"
                  >
                    ✓ {tool.tool_name}
                  </Badge>
                ))}
              </div>
            )}

            {/* Missing tools — expanded spec cards */}
            {missingTools.length > 0 && (
              <div className="space-y-2">
                <p className="text-xs font-medium text-orange-700">
                  {missingTools.length} missing tool
                  {missingTools.length > 1 ? "s" : ""} — download the spec to
                  build each MCP server
                </p>
                <div className="grid gap-3 md:grid-cols-2">
                  {missingTools.map((tool, i) => (
                    <MissingToolCard
                      key={i}
                      tool={tool}
                    />
                  ))}
                </div>
              </div>
            )}
          </div>
        </>
      )}

      {/* ── Progress bar during submission ── */}
      {submitting && (
        <div className="space-y-2">
          <div className="text-muted-foreground flex items-center gap-2 text-sm">
            <Loader2 className="h-4 w-4 animate-spin" />
            {phase === "prompts"
              ? `Generating system prompts... ${skillProgress.filter((s) => s.promptDone).length}/${skills.length}`
              : `Saving skills... ${skillProgress.filter((s) => s.savedDone).length}/${skills.length}`}
          </div>
          <div className="bg-muted h-2 overflow-hidden rounded-full">
            <div
              className="bg-primary h-full transition-all duration-300"
              style={{
                width: `${totalSteps > 0 ? (completedSteps / totalSteps) * 100 : 0}%`,
              }}
            />
          </div>
          <p className="text-muted-foreground text-xs">
            {phase === "prompts"
              ? "AI is generating tailored system prompts for each skill..."
              : "Saving skills with prompts, utterances, embeddings, and guardrails..."}
          </p>
        </div>
      )}

      {/* ── Done summary ── */}
      {phase === "done" && (
        <div
          className={`rounded-md border p-3 text-sm ${
            stats.failed > 0
              ? "border-orange-200 bg-orange-50 text-orange-800"
              : "border-green-200 bg-green-50 text-green-800"
          }`}
        >
          <CheckCircle2 className="mr-1.5 inline h-4 w-4" />
          <strong>{stats.saved}</strong> skill{stats.saved !== 1 ? "s" : ""}{" "}
          created with system prompts, utterances, and guardrails.
          {stats.failed > 0 && (
            <>
              {" "}
              <strong className="text-red-600">{stats.failed}</strong> failed.
            </>
          )}
        </div>
      )}

      {/* ── Navigation ── */}
      <div className="flex justify-between border-t pt-4">
        <Button
          variant="outline"
          onClick={onBack}
          disabled={submitting}
        >
          ← Back to Tools
        </Button>
        {phase === "done" ? (
          <Button
            onClick={onSubmit}
            size="lg"
          >
            Go to Skills Dashboard →
          </Button>
        ) : (
          <Button
            onClick={handleSubmit}
            disabled={submitting}
            size="lg"
          >
            {submitting ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                Creating Skills...
              </>
            ) : (
              `Create ${skills.length} Skills`
            )}
          </Button>
        )}
      </div>
    </div>
  );
}
