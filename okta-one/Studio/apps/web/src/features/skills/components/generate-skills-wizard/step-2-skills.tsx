"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import {
  Pencil,
  Trash2,
  Plus,
  Check,
  X,
  ChevronDown,
  ChevronRight,
  ShieldAlert,
  MessageSquare,
  Wrench,
  AlertTriangle,
  Loader2,
} from "lucide-react";
import type { SkillCategoryResponse } from "@/lib/apiClient";
import type { GeneratedSkill, Skill } from "../../types";

interface CompareResult {
  skill_name: string;
  status: "new" | "exists";
  overlap_with: string | null;
  reason: string | null;
}

interface Props {
  skills: GeneratedSkill[];
  existingSkills: Skill[];
  categories: SkillCategoryResponse[];
  onSkillsChange: (skills: GeneratedSkill[]) => void;
  onNext: () => void;
  onBack: () => void;
}

export function Step2ReviewSkills({
  skills,
  existingSkills,
  categories,
  onSkillsChange,
  onNext,
  onBack,
}: Props) {
  const router = useRouter();
  const [expandedIndex, setExpandedIndex] = useState<number | null>(null);
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [editDraft, setEditDraft] = useState<Partial<GeneratedSkill>>({});
  const [comparing, setComparing] = useState(false);
  const [compareResults, setCompareResults] = useState<CompareResult[]>([]);
  const [compareDone, setCompareDone] = useState(false);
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

  // Run LLM-based semantic comparison on mount
  useEffect(() => {
    if (compareDone || skills.length === 0 || existingSkills.length === 0) {
      setCompareDone(true);
      return;
    }

    setComparing(true);
    fetch("/api/fastapi/expert-agents/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        generated_skills: skills.map((s) => ({
          skill_name: s.skill_name,
          skill_description: s.skill_description,
        })),
        existing_skills: existingSkills.map((s) => ({
          skill_name: s.skill_name,
          skill_description: s.skill_description,
        })),
      }),
    })
      .then((r) => (r.ok ? r.json() : { results: [] }))
      .then((data) => {
        setCompareResults(data.results ?? []);
        // Update skills status based on comparison
        const resultMap = new Map<string, CompareResult>();
        for (const r of data.results ?? []) {
          resultMap.set(r.skill_name.toLowerCase(), r);
        }
        const updated = skills.map((s) => {
          const cr = resultMap.get(s.skill_name.toLowerCase());
          return { ...s, status: (cr?.status ?? "new") as "new" | "exists" };
        });
        onSkillsChange(updated);
      })
      .catch(() => {})
      .finally(() => {
        setComparing(false);
        setCompareDone(true);
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /** Navigate to /coworker-skills/create with the skill data pre-filled via sessionStorage */
  const openInCreatePage = (skill: GeneratedSkill) => {
    sessionStorage.setItem("oap:skill-prefill", JSON.stringify(skill));
    router.push("/coworker-skills/create");
  };

  // Build display list with compare results for overlap info
  const skillsWithStatus = skills.map((skill) => {
    const cr = compareResults.find(
      (r) => r.skill_name.toLowerCase() === skill.skill_name.toLowerCase(),
    );
    return {
      ...skill,
      status: skill.status ?? ("new" as const),
      overlap_with: cr?.overlap_with ?? null,
      overlap_reason: cr?.reason ?? null,
    };
  });

  const startEdit = (index: number) => {
    setEditingIndex(index);
    setEditDraft({ ...skills[index] });
    setExpandedIndex(index);
  };

  const saveEdit = (index: number) => {
    const updated = [...skills];
    updated[index] = { ...updated[index], ...editDraft } as GeneratedSkill;
    onSkillsChange(updated);
    setEditingIndex(null);
    setEditDraft({});
  };

  const cancelEdit = () => {
    setEditingIndex(null);
    setEditDraft({});
  };

  const deleteSkill = (index: number) => {
    onSkillsChange(skills.filter((_, i) => i !== index));
    if (expandedIndex === index) setExpandedIndex(null);
  };

  const addBlankSkill = () => {
    const blank: GeneratedSkill = {
      skill_name: "new-skill",
      skill_description: "Describe this skill",
      category_name: "",
      sample_utterances: [],
      tools_needed: [],
      guardrails: [],
      escalation_triggers: [],
      status: "new",
    };
    onSkillsChange([...skills, blank]);
    const newIndex = skills.length;
    setExpandedIndex(newIndex);
    setEditingIndex(newIndex);
    setEditDraft({ ...blank });
  };

  const toggleExpand = (index: number) => {
    setExpandedIndex((prev) => (prev === index ? null : index));
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="space-y-1">
          <p className="text-muted-foreground text-sm">
            AI suggested{" "}
            <strong>
              {skills.length} skill{skills.length !== 1 ? "s" : ""}
            </strong>
            . Click a card to expand and review all details — guardrails,
            escalation triggers, tools, and utterances.
          </p>
          {comparing && (
            <p className="text-muted-foreground flex items-center gap-1.5 text-xs">
              <Loader2 className="h-3 w-3 animate-spin" />
              Comparing against existing skills...
            </p>
          )}
        </div>
        <div className="text-muted-foreground flex gap-3 text-xs">
          <span className="flex items-center gap-1">
            <span className="inline-block h-2 w-2 rounded-full bg-green-500" />{" "}
            New
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block h-2 w-2 rounded-full bg-yellow-500" />{" "}
            Overlaps existing
          </span>
        </div>
      </div>

      {/* Skills List — expandable cards */}
      <div className="space-y-3">
        {skillsWithStatus.map((skill, index) => {
          const isExpanded = expandedIndex === index;
          const isEditing = editingIndex === index;

          return (
            <Collapsible
              key={index}
              open={isExpanded}
              onOpenChange={() => {
                if (!isEditing) toggleExpand(index);
              }}
            >
              <Card
                className={`transition-colors ${
                  skill.status === "exists"
                    ? "border-yellow-200"
                    : isExpanded
                      ? "border-primary/40"
                      : ""
                }`}
              >
                {/* ── Collapsed header row ── */}
                <CollapsibleTrigger asChild>
                  <div className="hover:bg-muted/30 flex cursor-pointer items-center gap-4 px-5 py-4 transition-colors">
                    {/* Expand chevron */}
                    <div className="text-muted-foreground shrink-0">
                      {isExpanded ? (
                        <ChevronDown className="h-4 w-4" />
                      ) : (
                        <ChevronRight className="h-4 w-4" />
                      )}
                    </div>

                    {/* Name + description */}
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <h3 className="truncate text-sm font-semibold">
                          {skill.skill_name}
                        </h3>
                        {skill.category_name && (
                          <Badge
                            variant="outline"
                            className="shrink-0 text-xs"
                          >
                            {coworkerName(skill.category_name)}
                          </Badge>
                        )}
                      </div>
                      <p className="text-muted-foreground mt-0.5 line-clamp-1 text-xs">
                        {skill.skill_description}
                      </p>
                    </div>

                    {/* Quick stats */}
                    <div className="text-muted-foreground hidden shrink-0 items-center gap-3 text-xs sm:flex">
                      {skill.tools_needed?.length > 0 && (
                        <span className="flex items-center gap-1">
                          <Wrench className="h-3 w-3" />{" "}
                          {skill.tools_needed.length}
                        </span>
                      )}
                      {skill.sample_utterances?.length > 0 && (
                        <span className="flex items-center gap-1">
                          <MessageSquare className="h-3 w-3" />{" "}
                          {skill.sample_utterances.length}
                        </span>
                      )}
                      {skill.guardrails?.length > 0 && (
                        <span className="flex items-center gap-1 text-red-500">
                          <AlertTriangle className="h-3 w-3" />{" "}
                          {skill.guardrails.length}
                        </span>
                      )}
                    </div>

                    {/* Status badge */}
                    {comparing ? (
                      <Loader2 className="text-muted-foreground h-4 w-4 shrink-0 animate-spin" />
                    ) : (
                      <Badge
                        className={`shrink-0 text-xs ${
                          skill.status === "exists"
                            ? "border-yellow-200 bg-yellow-100 text-yellow-700"
                            : "border-green-200 bg-green-100 text-green-700"
                        }`}
                        title={
                          skill.overlap_with
                            ? `Overlaps with: ${skill.overlap_with}`
                            : undefined
                        }
                      >
                        {skill.status === "exists" ? "⚠ Overlaps" : "✦ New"}
                      </Badge>
                    )}
                  </div>
                </CollapsibleTrigger>

                {/* ── Expanded content ── */}
                <CollapsibleContent>
                  <Separator />
                  <div className="space-y-5 px-5 py-4">
                    {isEditing ? (
                      /* ── EDIT MODE ── */
                      <div className="space-y-4">
                        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                          <div className="space-y-1.5">
                            <Label className="text-xs font-medium">
                              Coworker skill name
                            </Label>
                            <Input
                              value={editDraft.skill_name ?? ""}
                              onChange={(e) =>
                                setEditDraft((d) => ({
                                  ...d,
                                  skill_name: e.target.value,
                                }))
                              }
                              placeholder="expert-agent-name"
                              className="text-sm"
                            />
                          </div>
                          <div className="space-y-1.5">
                            <Label className="text-xs font-medium">
                              Coworker
                            </Label>
                            <Input
                              value={editDraft.category_name ?? ""}
                              onChange={(e) =>
                                setEditDraft((d) => ({
                                  ...d,
                                  category_name: e.target.value,
                                }))
                              }
                              placeholder="e.g. Poppy, Kota"
                              className="text-sm"
                            />
                          </div>
                        </div>

                        <div className="space-y-1.5">
                          <Label className="text-xs font-medium">
                            Description
                          </Label>
                          <Textarea
                            value={editDraft.skill_description ?? ""}
                            onChange={(e) =>
                              setEditDraft((d) => ({
                                ...d,
                                skill_description: e.target.value,
                              }))
                            }
                            rows={3}
                            className="text-sm"
                          />
                        </div>

                        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                          <div className="space-y-1.5">
                            <Label className="text-xs font-medium">
                              Guardrails (blocked topics)
                            </Label>
                            <Textarea
                              value={(editDraft.guardrails ?? []).join("\n")}
                              onChange={(e) =>
                                setEditDraft((d) => ({
                                  ...d,
                                  guardrails: e.target.value
                                    .split("\n")
                                    .filter(Boolean),
                                }))
                              }
                              rows={3}
                              placeholder={
                                "One per line: salary benchmarks\nstock options"
                              }
                              className="text-sm"
                            />
                          </div>
                          <div className="space-y-1.5">
                            <Label className="text-xs font-medium">
                              Escalation Triggers
                            </Label>
                            <Textarea
                              value={(editDraft.escalation_triggers ?? []).join(
                                "\n",
                              )}
                              onChange={(e) =>
                                setEditDraft((d) => ({
                                  ...d,
                                  escalation_triggers: e.target.value
                                    .split("\n")
                                    .filter(Boolean),
                                }))
                              }
                              rows={3}
                              placeholder={
                                "One per line: formal complaints\nharassment reports"
                              }
                              className="text-sm"
                            />
                          </div>
                        </div>

                        <div className="flex justify-end gap-2 pt-2">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={cancelEdit}
                          >
                            <X className="mr-1 h-3.5 w-3.5" /> Cancel
                          </Button>
                          <Button
                            size="sm"
                            onClick={() => saveEdit(index)}
                          >
                            <Check className="mr-1 h-3.5 w-3.5" /> Save Changes
                          </Button>
                        </div>
                      </div>
                    ) : (
                      /* ── VIEW MODE ── */
                      <div className="space-y-4">
                        {/* Overlap warning */}
                        {skill.status === "exists" && skill.overlap_with && (
                          <div className="rounded-md border border-yellow-200 bg-yellow-50 p-3 text-sm text-yellow-800">
                            <strong>
                              Overlaps with &ldquo;{skill.overlap_with}&rdquo;
                            </strong>
                            {skill.overlap_reason && (
                              <span className="text-yellow-700">
                                {" "}
                                — {skill.overlap_reason}
                              </span>
                            )}
                          </div>
                        )}

                        {/* Description */}
                        <div>
                          <Label className="text-muted-foreground text-xs font-medium tracking-wide uppercase">
                            Description
                          </Label>
                          <p className="mt-1 text-sm">
                            {skill.skill_description}
                          </p>
                        </div>

                        {/* Two-column: Guardrails + Escalation */}
                        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                          {/* Guardrails */}
                          <div>
                            <Label className="text-muted-foreground flex items-center gap-1 text-xs font-medium tracking-wide uppercase">
                              <ShieldAlert className="h-3 w-3" /> Guardrails
                            </Label>
                            {skill.guardrails?.length > 0 ? (
                              <ul className="mt-1 space-y-1">
                                {skill.guardrails.map((g, i) => (
                                  <li
                                    key={i}
                                    className="flex items-start gap-1.5 text-sm"
                                  >
                                    <span className="mt-0.5 text-red-400">
                                      •
                                    </span>
                                    {g}
                                  </li>
                                ))}
                              </ul>
                            ) : (
                              <p className="text-muted-foreground mt-1 text-xs italic">
                                No guardrails defined
                              </p>
                            )}
                          </div>

                          {/* Escalation Triggers */}
                          <div>
                            <Label className="text-muted-foreground flex items-center gap-1 text-xs font-medium tracking-wide uppercase">
                              <AlertTriangle className="h-3 w-3" /> Escalation
                              Triggers
                            </Label>
                            {skill.escalation_triggers?.length > 0 ? (
                              <ul className="mt-1 space-y-1">
                                {skill.escalation_triggers.map((t, i) => (
                                  <li
                                    key={i}
                                    className="flex items-start gap-1.5 text-sm"
                                  >
                                    <span className="mt-0.5 text-amber-400">
                                      •
                                    </span>
                                    {t}
                                  </li>
                                ))}
                              </ul>
                            ) : (
                              <p className="text-muted-foreground mt-1 text-xs italic">
                                No escalation triggers
                              </p>
                            )}
                          </div>
                        </div>

                        {/* Tools */}
                        {skill.tools_needed?.length > 0 && (
                          <div>
                            <Label className="text-muted-foreground flex items-center gap-1 text-xs font-medium tracking-wide uppercase">
                              <Wrench className="h-3 w-3" /> Tools Needed
                            </Label>
                            <div className="mt-1 flex flex-wrap gap-1.5">
                              {skill.tools_needed.map((t, i) => (
                                <Badge
                                  key={i}
                                  variant="outline"
                                  className="text-xs"
                                >
                                  {t}
                                </Badge>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Sample Utterances */}
                        {skill.sample_utterances?.length > 0 && (
                          <div>
                            <Label className="text-muted-foreground flex items-center gap-1 text-xs font-medium tracking-wide uppercase">
                              <MessageSquare className="h-3 w-3" /> Sample
                              Utterances ({skill.sample_utterances.length})
                            </Label>
                            <div className="mt-1 grid grid-cols-1 gap-1.5 md:grid-cols-2">
                              {skill.sample_utterances.map((u, i) => (
                                <div
                                  key={i}
                                  className="bg-muted/50 text-muted-foreground rounded px-2.5 py-1.5 text-xs"
                                >
                                  &ldquo;{u}&rdquo;
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Action buttons */}
                        <div className="flex gap-2 pt-1">
                          <Button
                            size="sm"
                            variant="default"
                            onClick={(e) => {
                              e.stopPropagation();
                              openInCreatePage(skill);
                            }}
                          >
                            <Pencil className="mr-1.5 h-3.5 w-3.5" />
                            Edit &amp; Create
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={(e) => {
                              e.stopPropagation();
                              startEdit(index);
                            }}
                          >
                            Quick Edit
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            className="text-destructive hover:text-destructive hover:bg-destructive/10"
                            onClick={(e) => {
                              e.stopPropagation();
                              deleteSkill(index);
                            }}
                          >
                            <Trash2 className="mr-1.5 h-3.5 w-3.5" />
                            Remove
                          </Button>
                        </div>
                      </div>
                    )}
                  </div>
                </CollapsibleContent>
              </Card>
            </Collapsible>
          );
        })}

        {/* Add Skill tile */}
        <div
          className="hover:border-primary hover:bg-muted/30 flex cursor-pointer items-center justify-center rounded-lg border-2 border-dashed py-6 transition-colors"
          onClick={addBlankSkill}
        >
          <div className="text-muted-foreground text-center">
            <Plus className="mx-auto mb-1 h-5 w-5" />
            <p className="text-sm">Add a coworker skill</p>
          </div>
        </div>
      </div>

      {/* Navigation */}
      <div className="flex justify-between border-t pt-4">
        <Button
          variant="outline"
          onClick={onBack}
        >
          ← Back
        </Button>
        <div className="flex items-center gap-3">
          <span className="text-muted-foreground text-sm">
            {skills.length} skill{skills.length !== 1 ? "s" : ""} selected
          </span>
          <Button
            onClick={onNext}
            disabled={skills.length === 0}
          >
            Review Tools →
          </Button>
        </div>
      </div>
    </div>
  );
}
