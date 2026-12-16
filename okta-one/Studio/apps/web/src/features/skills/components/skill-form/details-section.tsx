"use client";

import { useEffect, useState } from "react";
import { UseFormReturn } from "react-hook-form";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import {
  Loader2,
  Sparkles,
  Plus,
  PencilLine,
  ShieldAlert,
  Info,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
} from "lucide-react";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { toast } from "@/components/ui/toast";
import type { SkillFormValues } from "./types";
import type { SkillCategory, EscalationRule } from "../../types";
import type { UnifiedCollectionOption } from "@/features/collections/unified-collection";
import { CollectionSourceBadge } from "@/features/collections/CollectionSourceBadge";
import { EscalationRulesEditor } from "./escalation-rules-editor";
import { useAiStream } from "@/hooks/use-ai-stream";
import { AiThinkingPanel } from "@/components/ui/ai-thinking-panel";

interface Props {
  form: UseFormReturn<SkillFormValues>;
  /**
   * The prompt content as originally loaded from LangSmith.
   * Used to show a "modified" badge when the user has edited it.
   * Managed by the parent (SkillForm) — NOT fetched here.
   */
  originalPrompt?: string;
  collections: UnifiedCollectionOption[];
  collectionsLoading: boolean;
  collectionsError: Error | null;
  /** False until form.reset() has fired with real skill data (edit mode only). Always true in create mode. */
  skillReady: boolean;
  /** Skill ID — needed for the "Convert with AI" endpoint call. */
  skillId?: string;
  /** Old data present in DB — shows migration banner when set. */
  legacyMigrationData?: { blockedTopics: string[]; description: string } | null;
  /** Called when user dismisses the migration banner manually. */
  onDismissMigration?: () => void;
  /** Called when AI conversion succeeds — parent should reset escalation_rules with these values. */
  onConvertSuccess?: (rules: EscalationRule[]) => void;
}

/** Collapsible block that shows old description text for migration reference. */
function LegacyDescriptionBlock({ text }: { text: string }) {
  const [expanded, setExpanded] = useState(false);
  const isLong = text.length > 300;
  const displayed = isLong && !expanded ? text.slice(0, 300) + "…" : text;
  return (
    <div className="text-muted-foreground rounded-md bg-amber-50 px-3 py-2 text-xs whitespace-pre-wrap dark:bg-amber-950/30">
      {displayed}
      {isLong && (
        <button
          type="button"
          className="mt-1 flex items-center gap-0.5 text-amber-700 hover:underline dark:text-amber-400"
          onClick={() => setExpanded((v) => !v)}
        >
          {expanded ? (
            <>
              <ChevronUp className="h-3 w-3" /> Show less
            </>
          ) : (
            <>
              <ChevronDown className="h-3 w-3" /> Show more
            </>
          )}
        </button>
      )}
    </div>
  );
}

export function DetailsSection({
  form,
  originalPrompt = "",
  collections: collectionOptions,
  collectionsLoading,
  collectionsError,
  skillReady,
  skillId,
  legacyMigrationData,
  onDismissMigration,
  onConvertSuccess,
}: Props) {
  const {
    register,
    setValue,
    watch,
    control,
    formState: { errors },
  } = form;
  const skillName = watch("skill_name") ?? "";
  const skillDescription = watch("skill_description") ?? "";
  const currentPromptContent = watch("system_prompt_content") ?? "";

  // AI stream for migration banner "Convert with AI"
  const { state: convertState, run: runConvert } = useAiStream();
  const converting =
    convertState.phase === "thinking" || convertState.phase === "answering";

  const handleConvertWithAI = () => {
    if (!skillId) return;
    runConvert(
      `/api/fastapi/expert-agents/${skillId}/convert-escalation-rules/stream`,
      {
        blocked_topics: legacyMigrationData?.blockedTopics ?? [],
        description: legacyMigrationData?.description ?? "",
      },
      (result) => {
        const data = result as { rules: EscalationRule[] };
        if (data.rules?.length) {
          onConvertSuccess?.(data.rules);
          toast.success(
            `Converted to ${data.rules.length} escalation rule(s). Review and save.`,
          );
        } else {
          toast.warning("AI returned no rules. Try editing manually.");
        }
      },
    );
  };

  // AI stream for "Generate with AI" system prompt
  const { state: promptState, run: runPrompt } = useAiStream();
  const generatingPrompt =
    promptState.phase === "thinking" || promptState.phase === "answering";

  // True when the user has modified the prompt from what was loaded from LangSmith
  const promptModified =
    originalPrompt !== "" &&
    currentPromptContent.trim() !== originalPrompt.trim();

  const [categories, setCategories] = useState<SkillCategory[]>([]);

  // Inline "create category" state
  const [showCreateCategory, setShowCreateCategory] = useState(false);
  const [newCatName, setNewCatName] = useState("");
  const [newCatDesc, setNewCatDesc] = useState("");
  const [creatingCat, setCreatingCat] = useState(false);

  const loadCategories = () =>
    fetch("/api/fastapi/expert-agents/categories")
      .then((r) => r.json())
      .then((data) => setCategories(Array.isArray(data) ? data : []))
      .catch(() => {});

  useEffect(() => {
    loadCategories();
  }, []);

  const handleGeneratePrompt = () => {
    if (!skillName || !skillDescription) {
      toast.error("Fill in Coworker Skill Name and Description first.");
      return;
    }
    runPrompt(
      "/api/fastapi/expert-agents/generate-prompt/stream",
      { skill_name: skillName, skill_description: skillDescription },
      (result) => {
        const data = result as { prompt: string };
        if (data.prompt) {
          setValue("system_prompt_content", data.prompt);
          toast.success("System prompt generated.");
        }
      },
    );
  };

  const handleCreateCategory = async () => {
    if (!newCatName.trim()) return;
    setCreatingCat(true);
    try {
      const res = await fetch("/api/fastapi/expert-agents/categories", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          category_name: newCatName.trim(),
          category_description: newCatDesc.trim() || undefined,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to create category");
      }
      const created: SkillCategory = await res.json();
      await loadCategories();
      setValue("category_id", created.category_id);
      setShowCreateCategory(false);
      setNewCatName("");
      setNewCatDesc("");
      toast.success(`Category "${created.category_name}" created.`);
    } catch (e) {
      toast.error(
        e instanceof Error ? e.message : "Failed to create category.",
      );
    } finally {
      setCreatingCat(false);
    }
  };

  return (
    <div className="space-y-6 py-4">
      {/* Name */}
      <div className="space-y-1.5">
        <Label htmlFor="skill_name">
          Coworker Skill Name <span className="text-destructive">*</span>
        </Label>
        <Input
          id="skill_name"
          placeholder="e.g., leave-policy"
          {...register("skill_name", {
            required: "Coworker skill name is required",
          })}
        />
        {errors.skill_name && (
          <p className="text-destructive text-xs">
            {errors.skill_name.message}
          </p>
        )}
      </div>

      {/* Description */}
      <div className="space-y-1.5">
        <Label htmlFor="skill_description">
          Description <span className="text-destructive">*</span>
        </Label>
        <p className="text-muted-foreground text-xs">
          1-2 sentences. Used by the routing engine to decide when to send
          messages here.
        </p>
        <Textarea
          id="skill_description"
          rows={2}
          placeholder="Handles employee questions about leave balances, PTO accrual, FMLA, and time-off requests via Workday."
          {...register("skill_description", {
            required: "Description is required",
          })}
        />
        {errors.skill_description && (
          <p className="text-destructive text-xs">
            {errors.skill_description.message}
          </p>
        )}
      </div>

      {/* Category */}
      <div className="grid grid-cols-1 gap-6">
        <div className="space-y-1.5">
          <Label>Category</Label>
          {categories.length === 0 && !showCreateCategory ? (
            <div className="text-muted-foreground flex items-center justify-between rounded-md border border-dashed p-3 text-sm">
              <span>No categories in DB yet.</span>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => setShowCreateCategory(true)}
              >
                <Plus className="mr-1 h-3.5 w-3.5" />
                Create one
              </Button>
            </div>
          ) : (
            <div className="flex gap-2">
              <Select
                value={watch("category_id") ?? ""}
                onValueChange={(v) => setValue("category_id", v)}
              >
                <SelectTrigger className="flex-1">
                  <SelectValue placeholder="Select a category..." />
                </SelectTrigger>
                <SelectContent>
                  {categories.map((cat) => (
                    <SelectItem
                      key={cat.category_id}
                      value={cat.category_id}
                    >
                      {cat.category_name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Button
                type="button"
                size="icon"
                variant="outline"
                title="Create new category"
                onClick={() => setShowCreateCategory((v) => !v)}
              >
                <Plus className="h-4 w-4" />
              </Button>
            </div>
          )}

          {/* Inline create category form */}
          {showCreateCategory && (
            <div className="bg-muted/30 mt-1 space-y-2 rounded-md border p-3">
              <p className="text-xs font-medium">New Category</p>
              <Input
                placeholder="Category name (e.g. IT Support)"
                value={newCatName}
                onChange={(e) => setNewCatName(e.target.value)}
                className="text-sm"
              />
              <Input
                placeholder="Description (optional)"
                value={newCatDesc}
                onChange={(e) => setNewCatDesc(e.target.value)}
                className="text-sm"
              />
              <div className="flex justify-end gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => setShowCreateCategory(false)}
                >
                  Cancel
                </Button>
                <Button
                  type="button"
                  size="sm"
                  onClick={handleCreateCategory}
                  disabled={creatingCat || !newCatName.trim()}
                >
                  {creatingCat ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    "Create"
                  )}
                </Button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Knowledge Base / Data Collection ---------------------------------
       * Lets the user bind (or change) a RAG collection on an existing
       * expert agent. `collection_id` is already part of the form schema
       * and PUT payload; this UI was previously missing in edit mode so
       * agents created without a collection had no way to add one later.
       * -----------------------------------------------------------------*/}
      <div className="space-y-1.5">
        <Label>Data Collection (optional)</Label>
        {collectionsLoading ? (
          <div className="text-muted-foreground flex h-9 items-center gap-2 rounded-md border px-3 text-sm">
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
            Loading collections...
          </div>
        ) : (
          <Select
            key={watch("collection_id") || "__none__"}
            value={watch("collection_id") || "__none__"}
            onValueChange={(v) => {
              if (v === "__none__") {
                setValue("collection_id", "");
                setValue("collection_source", "");
                return;
              }
              const picked = collectionOptions.find((c) => c.id === v);
              setValue("collection_id", v);
              setValue("collection_source", picked?.source ?? "");
            }}
          >
            <SelectTrigger>
              <SelectValue placeholder="No collection (general purpose agent)" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="__none__">
                No collection (general purpose agent)
              </SelectItem>
              {collectionOptions.map((c) => (
                <SelectItem
                  key={c.id}
                  value={c.id}
                >
                  <span className="flex items-center gap-2">
                    <span>{c.name}</span>
                    <CollectionSourceBadge source={c.source} />
                  </span>
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        <p className="text-muted-foreground text-xs">
          Select the knowledge base this coworker skill should retrieve from.
          Manage collections on the Data tab.
        </p>
        {collectionsError && (
          <p className="text-xs text-red-600">
            Failed to load collections. Try refreshing.
          </p>
        )}
      </div>

      <Separator />

      {/* ── Guardrails & Escalation ── */}
      <div className="space-y-4">
        <div className="flex items-center gap-2">
          <ShieldAlert className="h-4 w-4 text-amber-600" />
          <Label className="text-base font-medium">
            Guardrails &amp; Escalation
          </Label>
          <Tooltip>
            <TooltipTrigger asChild>
              <Info className="text-muted-foreground h-3.5 w-3.5 cursor-pointer" />
            </TooltipTrigger>
            <TooltipContent
              side="right"
              className="max-w-xs bg-gray-900 text-xs text-white"
            >
              <p className="font-medium">Escalation Rules</p>
              <p className="mt-1">
                Define structured rules that specify when and how to escalate.
                Each rule has trigger topics and an action (send a message or
                call a tool).
              </p>
            </TooltipContent>
          </Tooltip>
        </div>

        {/* Migration banner — shown when skill has legacy blocked_topics or description */}
        {legacyMigrationData && (
          <div className="space-y-3 rounded-md border border-amber-300 bg-amber-50 p-4 dark:border-amber-700 dark:bg-amber-950/30">
            <div className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0 text-amber-600 dark:text-amber-400" />
              <div className="flex-1 space-y-1">
                <p className="text-sm font-medium text-amber-800 dark:text-amber-300">
                  This coworker skill has data in the old guardrails format
                </p>
                <p className="text-xs text-amber-700 dark:text-amber-400">
                  Review the old data below and recreate it as structured
                  escalation rules, then save. You can use &ldquo;Convert with
                  AI&rdquo; to auto-generate a starting point.
                </p>
              </div>
            </div>

            {/* Old blocked topics */}
            {legacyMigrationData.blockedTopics.length > 0 && (
              <div className="space-y-1">
                <p className="text-xs font-medium text-amber-800 dark:text-amber-300">
                  Old blocked topics:
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {legacyMigrationData.blockedTopics.map((t) => (
                    <Badge
                      key={t}
                      variant="outline"
                      className="border-amber-300 bg-amber-100 text-xs font-normal text-amber-800 dark:border-amber-600 dark:bg-amber-900/40 dark:text-amber-300"
                    >
                      {t}
                    </Badge>
                  ))}
                </div>
              </div>
            )}

            {/* Old escalation description */}
            {legacyMigrationData.description && (
              <div className="space-y-1">
                <p className="text-xs font-medium text-amber-800 dark:text-amber-300">
                  Old escalation description:
                </p>
                <LegacyDescriptionBlock
                  text={legacyMigrationData.description}
                />
              </div>
            )}

            <div className="flex gap-2 pt-1">
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="border-amber-400 bg-amber-100 text-amber-800 hover:bg-amber-200 dark:border-amber-600 dark:bg-amber-900/40 dark:text-amber-300 dark:hover:bg-amber-900/60"
                onClick={handleConvertWithAI}
                disabled={converting || !skillId}
              >
                {converting ? (
                  <>
                    <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
                    Converting…
                  </>
                ) : (
                  <>
                    <Sparkles className="mr-1.5 h-3.5 w-3.5" />
                    Convert with AI
                  </>
                )}
              </Button>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                className="text-amber-700 hover:bg-amber-100 dark:text-amber-400 dark:hover:bg-amber-900/40"
                onClick={onDismissMigration}
              >
                Dismiss &amp; Recreate it manually
              </Button>
            </div>
            <AiThinkingPanel state={convertState} />
          </div>
        )}

        {/* Escalation Rules editor */}
        <EscalationRulesEditor control={control} />
      </div>

      <Separator />

      {/* System Prompt */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Label>System Prompt</Label>
            {promptModified && (
              <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-medium text-amber-700">
                <PencilLine className="h-2.5 w-2.5" />
                Modified — will push new version to LangSmith
              </span>
            )}
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleGeneratePrompt}
            disabled={generatingPrompt || !skillName || !skillDescription}
            className="gap-1.5"
          >
            {generatingPrompt ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Generating...
              </>
            ) : (
              <>
                <Sparkles className="h-3.5 w-3.5" />
                Generate with AI
              </>
            )}
          </Button>
        </div>
        <AiThinkingPanel state={promptState} />
        <Textarea
          id="system_prompt_content"
          rows={7}
          placeholder="Describe the coworker skill's role, guardrails, tone, and escalation rules..."
          {...register("system_prompt_content")}
        />
      </div>
    </div>
  );
}
