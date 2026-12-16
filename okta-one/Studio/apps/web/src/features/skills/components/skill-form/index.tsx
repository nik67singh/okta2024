"use client";

import { useState, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { Link } from "@okta/odyssey-react-mui";
import { Loader2, ArrowLeft, AlertTriangle } from "lucide-react";
import { toast } from "@/components/ui/toast";
import { API_ENDPOINTS } from "@/lib/api-config";
import { DetailsSection } from "./details-section";
import { UtterancesSection, type UtteranceItem } from "./utterances-section";
import { ToolsSection } from "./tools-section";
import {
  OwnershipSection,
  toOwnershipPayload,
  type OwnershipUser,
} from "../ownership-section";
import { type AvailableTool, type SkillFormValues } from "./types";
import { useUdpToolGate } from "./udp-tool-gate";
import { useUtteranceCollisionGate } from "./utterance-collision-gate";
import { ownersFromSkill } from "./ownership-prefill";
import type { Skill, GeneratedSkill, EscalationRule } from "../../types";
import { parseCollectionSource } from "@/features/collections/unified-collection";
import { useAllCollections } from "@/features/collections/useAllCollections";

interface Props {
  skill?: Skill | null;
  /** Pre-fill from AI-generated skill (wizard flow). */
  prefill?: GeneratedSkill | null;
}

export function SkillForm({ skill, prefill }: Props) {
  const router = useRouter();
  const isEdit = !!skill;
  const tabOrder = isEdit
    ? ["details", "utterances", "tools", "ownership", "review"]
    : ["details", "utterances", "tools", "ownership"];
  const [skillReady, setSkillReady] = useState(!skill); // true immediately in create mode
  const [saving, setSaving] = useState(false);

  // Legacy migration banner state
  const [legacyMigrationData, setLegacyMigrationData] = useState<{
    blockedTopics: string[];
    description: string;
  } | null>(null);
  const [clearLegacyOnSave, setClearLegacyOnSave] = useState(false);
  const [activeTab, setActiveTab] = useState("details");

  const [utterances, setUtterances] = useState<UtteranceItem[]>([]);
  const [selectedToolIds, setSelectedToolIds] = useState<Set<string>>(
    new Set(),
  );
  const [owners, setOwners] = useState<OwnershipUser[]>([]);

  const [availableTools, setAvailableTools] = useState<AvailableTool[]>([]);
  const [loadingTools, setLoadingTools] = useState(true);

  const { check: checkUdpToolGate, dialog: udpToolDialog } =
    useUdpToolGate(availableTools);
  const {
    check: checkUtteranceCollisions,
    checking: checkingCollisions,
    dialog: collisionDialog,
  } = useUtteranceCollisionGate();

  const {
    collections: allCollections,
    loading: loadingCollections,
    error: collectionsError,
  } = useAllCollections();

  useEffect(() => {
    fetch("/api/fastapi/tools")
      .then((r) => (r.ok ? r.json() : []))
      .then((data) => setAvailableTools(Array.isArray(data) ? data : []))
      .catch(() => setAvailableTools([]))
      .finally(() => setLoadingTools(false));
  }, []);

  const originalPromptRef = useRef<string>("");

  // Track whether we've already applied the prefill (run only once)
  const prefillApplied = useRef(false);

  const form = useForm<SkillFormValues>({
    defaultValues: {
      category_id: "",
      collection_id: "",
      collection_source: "",
      system_prompt_content: "",
      skill_name: "",
      skill_description: "",
      escalation_rules: [],
    },
  });

  /**
   * When editing, fetch the LangSmith prompt FIRST, then call form.reset() once
   * with the real content so nothing overwrites it.
   *
   * Why here and not in DetailsSection:
   * React runs child useEffects BEFORE parent useEffects (bottom-up commit order).
   * If the child fetched + setValue'd, then the parent's form.reset() would run
   * afterward and wipe it out with "".
   */
  useEffect(() => {
    if (!skill) return;

    const guardrail = (skill.guardrail_config ?? {}) as Record<string, unknown>;
    const escalation = (skill.escalation_rule ?? {}) as Record<string, unknown>;

    const hasLegacyBlockedTopics =
      Array.isArray(guardrail.blocked_topics) &&
      (guardrail.blocked_topics as string[]).length > 0;
    const hasLegacyDescription =
      typeof escalation.description === "string" &&
      (escalation.description as string).trim().length > 0;
    const hasNewRules = Array.isArray(
      (escalation as Record<string, unknown>).rules,
    );

    const nonPromptValues = {
      skill_name: skill.skill_name,
      skill_description: skill.skill_description,
      category_id: skill.category_id ?? "",
      collection_id: skill.collection_id ?? "",
      collection_source: parseCollectionSource(skill.collection_source),
      escalation_rules: hasNewRules
        ? ((escalation as Record<string, unknown>).rules as EscalationRule[])
        : [],
    };

    if (hasLegacyBlockedTopics || hasLegacyDescription) {
      setLegacyMigrationData({
        blockedTopics: hasLegacyBlockedTopics
          ? (guardrail.blocked_topics as string[])
          : [],
        description: hasLegacyDescription
          ? (escalation.description as string)
          : "",
      });
    } else {
      setLegacyMigrationData(null);
    }
    setClearLegacyOnSave(false);

    setUtterances(
      (skill.utterances ?? []).map((u) => ({
        text: u.utterance_text,
        synthetic: u.is_synthetic,
      })),
    );
    setSelectedToolIds(new Set((skill.tools ?? []).map((t) => t.tool_id)));
    setOwners(ownersFromSkill(skill));

    // Reset all non-prompt fields immediately so the form is populated
    // before the async prompt fetch completes.
    originalPromptRef.current = "";
    form.reset({ ...nonPromptValues, system_prompt_content: "" });
    setSkillReady(true);

    if (skill.system_prompt_name) {
      const controller = new AbortController();
      // Fetch prompt from LangSmith then patch only the prompt field.
      // Only apply if the field hasn't been edited while the fetch was in-flight.
      fetch(`/api/fastapi/expert-agents/${skill.skill_id}/prompt`, {
        signal: controller.signal,
      })
        .then((r) => (r.ok ? r.json() : null))
        .then((data) => {
          const content = data?.prompt ?? "";
          originalPromptRef.current = content;
          // Only set if the user hasn't already typed something
          if (!form.getFieldState("system_prompt_content").isDirty) {
            form.setValue("system_prompt_content", content, {
              shouldDirty: false,
            });
          }
        })
        .catch(() => {
          // Ignore AbortError from cleanup; reset ref on other errors
          originalPromptRef.current = "";
        });
      return () => controller.abort();
    }
  }, [skill]); // eslint-disable-line react-hooks/exhaustive-deps

  /**
   * Prefill from AI-generated skill (wizard → create flow).
   * Populates form fields, utterances, and triggers system prompt generation.
   */
  useEffect(() => {
    if (!prefill || prefillApplied.current) return;
    prefillApplied.current = true;

    // Convert prefill escalation data to new format if available
    const prefillRules: EscalationRule[] = prefill.escalation_rules?.length
      ? prefill.escalation_rules
      : (prefill.escalation_triggers ?? []).length > 0
        ? [
            {
              name: "escalation",
              type: "escalation_message",
              topics: prefill.escalation_triggers ?? [],
              message: "",
            },
          ]
        : [];

    form.reset({
      skill_name: prefill.skill_name,
      skill_description: prefill.skill_description,
      category_id: "",
      collection_id: "",
      collection_source: "",
      system_prompt_content: "",
      escalation_rules: prefillRules,
    });

    // Seed utterances from AI suggestions
    if (prefill.sample_utterances?.length) {
      setUtterances(
        prefill.sample_utterances.map((u) => ({ text: u, synthetic: true })),
      );
    }

    // Auto-generate system prompt in the background
    if (prefill.skill_name && prefill.skill_description) {
      fetch("/api/fastapi/expert-agents/generate-prompt", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          skill_name: prefill.skill_name,
          skill_description: prefill.skill_description,
        }),
      })
        .then((r) => (r.ok ? r.json() : null))
        .then((data) => {
          if (data?.prompt) {
            form.setValue("system_prompt_content", data.prompt);
          }
        })
        .catch(() => {});
    }
  }, [prefill]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleSave = async (data: SkillFormValues) => {
    const proceedAfterCollisionCheck = async (edited: {
      skillDescription: string;
      utterances: UtteranceItem[];
    }) => {
      const nextData = {
        ...data,
        skill_description: edited.skillDescription,
      };
      form.setValue("skill_description", edited.skillDescription);
      setUtterances(edited.utterances);

      const proceed = async (extraToolId?: string) => {
        const nextToolIds = extraToolId
          ? new Set([...selectedToolIds, extraToolId])
          : selectedToolIds;
        if (extraToolId) setSelectedToolIds(nextToolIds);
        await proceedWithSave(nextData, nextToolIds, edited.utterances);
      };
      if (
        !checkUdpToolGate(nextData.collection_source, selectedToolIds, proceed)
      ) {
        return;
      }
      await proceed();
    };

    const collisionValues = {
      skillDescription: data.skill_description,
      utterances,
    };
    if (
      !(await checkUtteranceCollisions(
        {
          skillId: skill?.skill_id,
          skillName: data.skill_name,
          ...collisionValues,
        },
        proceedAfterCollisionCheck,
      ))
    ) {
      return;
    }
    await proceedAfterCollisionCheck(collisionValues);
  };

  const proceedWithSave = async (
    data: SkillFormValues,
    toolIds: Set<string>,
    nextUtterances: UtteranceItem[],
  ) => {
    setSaving(true);
    try {
      const url = isEdit
        ? `/api/fastapi/expert-agents/${skill!.skill_id}`
        : API_ENDPOINTS.skills;
      const method = isEdit ? "PUT" : "POST";

      // Only send the prompt to the backend if it changed (backend also diffs,
      // but skipping it here avoids the needless LangSmith roundtrip).
      const promptChanged =
        data.system_prompt_content.trim() !== originalPromptRef.current.trim();

      // Build guardrail_config. The server replaces the whole column when this key
      // is present, so it is sent ONLY when this form has something to say about
      // it: carrying legacy blocked_topics forward, or explicitly clearing them.
      // Otherwise the key is omitted entirely — `{}` would wipe stored keys this
      // form does not own (requires_hitl, pii_policy, hitl_rules).
      const keepsLegacyTopics = Boolean(
        !clearLegacyOnSave && legacyMigrationData?.blockedTopics.length,
      );
      const clearsLegacyTopics = Boolean(
        clearLegacyOnSave && legacyMigrationData?.blockedTopics.length,
      );
      // Both branches spread the stored config first so sibling keys this form
      // does not own survive the replacement.
      const storedGuardrails = (skill?.guardrail_config ?? {}) as Record<
        string,
        unknown
      >;
      const guardrailConfig: Record<string, unknown> | undefined =
        keepsLegacyTopics
          ? {
              ...storedGuardrails,
              blocked_topics: legacyMigrationData!.blockedTopics,
            }
          : clearsLegacyTopics
            ? { ...storedGuardrails, blocked_topics: [] }
            : undefined;

      // Send explicit null so backend can distinguish "clear" from "unchanged".
      let escalationRule:
        { rules: EscalationRule[] } | { description: string } | null =
        data.escalation_rules.length > 0
          ? { rules: data.escalation_rules }
          : null;

      // Preserve legacy escalation description in DB if user hasn't dismissed the migration banner
      if (
        !escalationRule &&
        !clearLegacyOnSave &&
        legacyMigrationData?.description
      ) {
        escalationRule = { description: legacyMigrationData.description };
      }

      const payload = {
        ...data,
        // Send explicit null so backend can distinguish "clear" from "unchanged".
        category_id: data.category_id || null,
        collection_id: data.collection_id || null,
        collection_source: data.collection_source || null,
        system_prompt_content:
          data.system_prompt_content && promptChanged
            ? data.system_prompt_content
            : undefined,
        utterances: nextUtterances
          .filter((u) => !u.synthetic)
          .map((u) => u.text),
        guardrail_config: guardrailConfig,
        escalation_rule: escalationRule,
        owners: toOwnershipPayload(owners),
        // Remove raw form fields that aren't part of the API
        escalation_rules: undefined,
      };

      const res = await fetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error("Failed to save coworker skill");
      const saved: Skill = await res.json();

      // Sync tools
      const existingToolIds = new Set(
        (skill?.tools ?? []).map((t) => t.tool_id),
      );
      const toAdd = [...toolIds].filter((id) => !existingToolIds.has(id));
      const toRemove = [...existingToolIds].filter((id) => !toolIds.has(id));

      const toolResults = await Promise.all([
        ...toAdd.map(async (toolId) => {
          const r = await fetch(
            `/api/fastapi/expert-agents/${saved.skill_id}/tools`,
            {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ tool_id: toolId }),
            },
          );
          return { ok: r.ok, status: r.status, op: "add", toolId };
        }),
        ...toRemove.map(async (toolId) => {
          const r = await fetch(
            `/api/fastapi/expert-agents/${saved.skill_id}/tools/${toolId}`,
            { method: "DELETE" },
          );
          return { ok: r.ok, status: r.status, op: "remove", toolId };
        }),
      ]);

      const failed = toolResults.filter((r) => !r.ok);
      if (failed.length > 0) {
        const summary = failed
          .map((f) => `${f.op} ${f.toolId.slice(0, 8)} (${f.status})`)
          .join(", ");
        toast.error("Coworker skill saved, but some tool changes failed.", {
          description: summary,
          richColors: true,
        });
      } else {
        toast.success(
          isEdit ? "Coworker Skill updated." : "Coworker Skill created.",
          {
            richColors: true,
          },
        );
      }
      router.push("/coworker-skills");
    } catch (e) {
      toast.error("Failed to save coworker skill.", {
        description: e instanceof Error ? e.message : "Unknown error",
        richColors: true,
      });
    } finally {
      setSaving(false);
    }
  };

  const watchedSkillName = form.watch("skill_name");
  const watchedSkillDescription = form.watch("skill_description");
  const watchedCategoryId = form.watch("category_id");
  const watchedSystemPrompt = form.watch("system_prompt_content");
  const watchedEscalationRules = form.watch("escalation_rules");

  const selectedCollection = allCollections.find(
    (c) => c.id === form.getValues("collection_id"),
  );

  const selectedTools = availableTools.filter((tool) =>
    selectedToolIds.has(tool.id),
  );

  const reviewValue = (value?: string | null) => {
    const trimmed = value?.trim();
    return trimmed && trimmed.length > 0 ? trimmed : "-";
  };

  const categorySummary = watchedCategoryId
    ? watchedCategoryId === skill?.category_id
      ? reviewValue(skill?.category_name ?? watchedCategoryId)
      : reviewValue(watchedCategoryId)
    : "-";

  const blockedTopicsSummary =
    legacyMigrationData?.blockedTopics.length && !clearLegacyOnSave
      ? legacyMigrationData.blockedTopics.join(", ")
      : "-";

  const escalationRuleSummary =
    watchedEscalationRules.length > 0
      ? `${watchedEscalationRules.length} rule${watchedEscalationRules.length === 1 ? "" : "s"} configured`
      : !clearLegacyOnSave && legacyMigrationData?.description
        ? "Legacy escalation description configured"
        : "-";

  return (
    <form
      onSubmit={form.handleSubmit(handleSave)}
      className="space-y-0"
    >
      {/* Provenance only, not gated on any tab — visible however the user arrives at
          this form. skill.source_skill_id may outlive the source (e.g. the source was
          later deleted); source_skill_name still renders in that case, it just isn't
          a live link's worth of anything special — clicking through 404s the same way
          following a stale bookmark would, which is an acceptable edge for a link
          whose only job is provenance, not navigation guarantees. */}
      {skill?.source_skill_id && skill.source_skill_name && (
        <p className="text-muted-foreground mb-4 text-sm">
          Cloned from{" "}
          <Link href={`/coworker-skills/${skill.source_skill_id}/edit`}>
            {skill.source_skill_name}
          </Link>
        </p>
      )}
      <Tabs
        value={activeTab}
        onValueChange={setActiveTab}
      >
        <TabsList
          className={`mb-6 grid w-full ${isEdit ? "grid-cols-5" : "grid-cols-4"}`}
        >
          <TabsTrigger value="details">1 · Coworker Skill Details</TabsTrigger>
          <TabsTrigger value="utterances">
            2 · Utterances
            {utterances.length > 0 && (
              <span className="bg-primary/15 text-primary ml-1.5 rounded-full px-1.5 py-0.5 text-xs font-medium">
                {utterances.length}
              </span>
            )}
          </TabsTrigger>
          <TabsTrigger value="tools">
            3 · Tools
            {selectedToolIds.size > 0 && (
              <span className="bg-primary/15 text-primary ml-1.5 rounded-full px-1.5 py-0.5 text-xs font-medium">
                {selectedToolIds.size}
              </span>
            )}
          </TabsTrigger>
          <TabsTrigger value="ownership">4 · Define ownership</TabsTrigger>
          {isEdit && (
            <TabsTrigger value="review">5 · Review & Submit</TabsTrigger>
          )}
        </TabsList>

        <TabsContent
          value="details"
          className="mt-0"
        >
          <DetailsSection
            form={form}
            originalPrompt={originalPromptRef.current}
            collections={allCollections}
            collectionsLoading={loadingCollections}
            collectionsError={collectionsError}
            skillReady={skillReady}
            skillId={skill?.skill_id}
            legacyMigrationData={legacyMigrationData}
            onDismissMigration={() => {
              setLegacyMigrationData(null);
              setClearLegacyOnSave(true);
            }}
            onConvertSuccess={(rules) => {
              form.setValue("escalation_rules", rules, { shouldDirty: true });
              setLegacyMigrationData(null);
              setClearLegacyOnSave(true);
            }}
          />
        </TabsContent>

        <TabsContent
          value="utterances"
          className="mt-0"
        >
          <UtterancesSection
            form={form}
            utterances={utterances}
            onChange={setUtterances}
          />
        </TabsContent>

        <TabsContent
          value="tools"
          className="mt-0"
        >
          <ToolsSection
            form={form}
            selectedToolIds={selectedToolIds}
            onToolsChange={setSelectedToolIds}
            tools={availableTools}
            loadingTools={loadingTools}
            collections={allCollections}
            collectionsLoading={loadingCollections}
            sourceSkillName={skill?.source_skill_name}
          />
        </TabsContent>

        <TabsContent
          value="ownership"
          className="mt-0"
        >
          <OwnershipSection
            owners={owners}
            onOwnersChange={setOwners}
          />
        </TabsContent>

        {isEdit && (
          <TabsContent
            value="review"
            className="mt-0"
          >
            <div className="space-y-6">
              <div>
                <h2 className="text-xl font-semibold">Review and submit</h2>
              </div>

              <div className="flex items-start gap-4 rounded-lg border border-yellow-400 bg-yellow-50 px-6 py-5 text-yellow-950">
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-yellow-700" />
                <div className="space-y-2">
                  <h3 className="text-base font-semibold">
                    Collision check on submit
                  </h3>
                  <p className="text-sm">
                    Your description and utterances will be checked for routing
                    collisions before changes are saved.
                  </p>
                </div>
              </div>

              <section className="space-y-4">
                <h3 className="text-base font-medium">
                  Coworker skill profile
                </h3>
                <dl className="grid gap-y-3 text-sm sm:grid-cols-[180px_1fr]">
                  <dt className="text-muted-foreground">Coworker skill name</dt>
                  <dd>{reviewValue(watchedSkillName)}</dd>
                  <dt className="text-muted-foreground">Description</dt>
                  <dd>{reviewValue(watchedSkillDescription)}</dd>
                  <dt className="text-muted-foreground">Category</dt>
                  <dd>{categorySummary}</dd>
                  <dt className="text-muted-foreground">System instruction</dt>
                  <dd className="whitespace-pre-wrap">
                    {reviewValue(watchedSystemPrompt)}
                  </dd>
                  <dt className="text-muted-foreground">Blocked topics</dt>
                  <dd>{blockedTopicsSummary}</dd>
                  <dt className="text-muted-foreground">Escalation rule</dt>
                  <dd>{escalationRuleSummary}</dd>
                </dl>
              </section>

              <div className="border-t" />

              <section className="space-y-4">
                <h3 className="text-base font-medium">Utterances</h3>
                {utterances.length > 0 ? (
                  <ul className="space-y-2 text-sm text-slate-600">
                    {utterances.map((utterance, index) => (
                      <li
                        key={`${utterance.text}-${index}`}
                        className="flex gap-3"
                      >
                        <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-slate-300" />
                        <span>{utterance.text}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-muted-foreground text-sm">
                    No utterances added.
                  </p>
                )}
              </section>

              <div className="border-t" />

              <section className="space-y-4">
                <h3 className="text-base font-medium">MCP tools</h3>
                {selectedTools.length > 0 ? (
                  <div className="space-y-4">
                    {selectedTools.map((tool) => (
                      <dl
                        key={tool.id}
                        className="grid gap-y-2 text-sm sm:grid-cols-[180px_1fr]"
                      >
                        <dt className="text-muted-foreground">Tool server</dt>
                        <dd>{tool.name}</dd>
                        <dt className="text-muted-foreground">Action</dt>
                        <dd>
                          {tool.toolNames && tool.toolNames.length > 0
                            ? tool.toolNames.join(", ")
                            : "-"}
                        </dd>
                      </dl>
                    ))}
                  </div>
                ) : (
                  <p className="text-muted-foreground text-sm">
                    No tools selected.
                  </p>
                )}
              </section>

              <div className="border-t" />

              <section className="space-y-4">
                <h3 className="text-base font-medium">Data collections</h3>
                <dl className="grid gap-y-2 text-sm sm:grid-cols-[180px_1fr]">
                  <dt className="text-muted-foreground">Name of collection</dt>
                  <dd>{reviewValue(selectedCollection?.name)}</dd>
                </dl>
              </section>

              <div className="border-t" />

              <section className="space-y-4">
                <h3 className="text-base font-medium">Ownership</h3>
                <dl className="grid gap-y-2 text-sm sm:grid-cols-[180px_1fr]">
                  <dt className="text-muted-foreground">Owners</dt>
                  <dd className="space-y-1">
                    {owners.length > 0
                      ? owners.map((owner) => (
                          <div key={owner.id}>
                            {owner.email}
                            {owner.isCreator === true ? " (Primary owner)" : ""}
                          </div>
                        ))
                      : "-"}
                  </dd>
                </dl>
              </section>
            </div>
          </TabsContent>
        )}
      </Tabs>

      <div className="mt-4 flex items-center justify-between border-t pt-5">
        <Button
          type="button"
          variant="ghost"
          onClick={() => router.push("/coworker-skills")}
          disabled={saving}
        >
          <ArrowLeft className="mr-1.5 h-4 w-4" />
          Back to Coworker Skills
        </Button>
        <div className="flex gap-2">
          {activeTab !== "details" && (
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                const currentIndex = tabOrder.indexOf(activeTab);
                setActiveTab(tabOrder[Math.max(0, currentIndex - 1)]);
              }}
              disabled={saving}
            >
              ← Previous
            </Button>
          )}
          {activeTab !== tabOrder[tabOrder.length - 1] && (
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                const currentIndex = tabOrder.indexOf(activeTab);
                setActiveTab(
                  tabOrder[Math.min(tabOrder.length - 1, currentIndex + 1)],
                );
              }}
            >
              Next →
            </Button>
          )}
          {(!isEdit || activeTab === "review") && (
            <Button
              type="submit"
              disabled={saving || checkingCollisions}
            >
              {saving || checkingCollisions ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  {checkingCollisions
                    ? "Checking..."
                    : isEdit
                      ? "Saving..."
                      : "Creating..."}
                </>
              ) : isEdit ? (
                "Save Changes"
              ) : (
                "Create Coworker Skill"
              )}
            </Button>
          )}
        </div>
      </div>

      {udpToolDialog}
      {collisionDialog}
    </form>
  );
}
